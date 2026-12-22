"""Background scan of imported Lex-Integrity articles for possible conflicts."""

import asyncio
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import select, func

from app.core.database import async_session_maker
from app.models.legal import LegalArticle, NormConflict
from app.services.lex_integrity_service import LexIntegrityService

_state: dict[str, Any] = {
    "status": "idle",
    "total": 0,
    "processed": 0,
    "candidates_evaluated": 0,
    "conflicts_created": 0,
    "conflicts_existing": 0,
    "started_at": None,
    "finished_at": None,
    "error": None,
}
_state_lock = asyncio.Lock()
_scan_run_lock = asyncio.Lock()
SCAN_SOURCE = "lex_integrity_import_batch"
TOP_K = 12
MAX_POSTING_SIZE = 1000
CANDIDATE_POOL_SIZE = 200
BATCH_SIZE = 100


def get_scan_state() -> dict[str, Any]:
    return dict(_state)


async def queue_imported_conflict_scan() -> bool:
    async with _state_lock:
        if _state["status"] in {"queued", "running"}:
            return False
        _state.update({
            "status": "queued",
            "total": 0,
            "processed": 0,
            "candidates_evaluated": 0,
            "conflicts_created": 0,
            "conflicts_existing": 0,
            "started_at": datetime.utcnow().isoformat(),
            "finished_at": None,
            "error": None,
        })
        return True


async def run_imported_conflict_scan() -> None:
    async with _scan_run_lock:
        async with _state_lock:
            if _state["status"] != "queued":
                return
            _state["status"] = "running"

    source_filter = LegalArticle.meta_data["source"].astext == "lex-integrity"
    code_filter = LegalArticle.meta_data["source_rule_code"].astext.is_not(None)
    try:
        async with async_session_maker() as db:
            total = await db.scalar(
                select(func.count(LegalArticle.id)).where(source_filter, code_filter)
            )
            _state["total"] = total or 0
            service = LexIntegrityService(db)
            hierarchy_map = await service.hierarchy_map()
            articles = (await db.execute(
                select(LegalArticle)
                .where(source_filter, code_filter)
                .order_by(LegalArticle.created_at, LegalArticle.id)
            )).scalars().all()
            tokens_by_id = {
                article.id: set(service.engine.keywords(article.content, limit=40))
                for article in articles
            }
            postings: dict[str, set[uuid.UUID]] = defaultdict(set)
            for article_id, tokens in tokens_by_id.items():
                for token in tokens:
                    postings[token].add(article_id)
            norms_by_id = {
                article.id: service.article_to_norm(article, hierarchy_map)
                for article in articles
            }

            # Keep existing and newly created pairs in memory so a repeated scan
            # does not create duplicate dashboard counts.
            existing_rows = await db.execute(
                select(
                    NormConflict.source_article_id,
                    NormConflict.target_article_id,
                    NormConflict.conflict_type,
                )
            )
            conflict_keys = {
                (min(str(row[0]), str(row[1])), max(str(row[0]), str(row[1])), row[2])
                for row in existing_rows.all()
            }

            for index, article in enumerate(articles):
                source_tokens = tokens_by_id[article.id]
                # Use only rare terms for retrieval. Common boilerplate terms
                # can otherwise make each article compare against most of the corpus.
                retrieval_tokens = sorted(
                    source_tokens, key=lambda token: len(postings[token])
                )[:8]
                candidate_scores: dict[uuid.UUID, float] = defaultdict(float)
                for token in retrieval_tokens:
                    related_ids = postings[token]
                    if len(related_ids) > MAX_POSTING_SIZE:
                        continue
                    token_weight = 1 / len(related_ids)
                    for candidate_id in related_ids:
                        if candidate_id != article.id:
                            candidate_scores[candidate_id] += token_weight
                candidate_ids = sorted(
                    candidate_scores,
                    key=candidate_scores.get,
                    reverse=True,
                )[:CANDIDATE_POOL_SIZE]
                scored_candidates = []
                for candidate_id in candidate_ids:
                    other_tokens = tokens_by_id[candidate_id]
                    overlap = len(source_tokens & other_tokens) / max(len(source_tokens | other_tokens), 1)
                    scored_candidates.append((overlap, candidate_id))
                scored_candidates.sort(key=lambda item: item[0], reverse=True)
                candidate_norms = [
                    norms_by_id[candidate_id]
                    for overlap, candidate_id in scored_candidates[:TOP_K]
                    if overlap > 0
                ]

                current_norm = norms_by_id[article.id]
                detected = service.engine.analyze_conflicts(current_norm, candidate_norms)
                if article.domain in {"PIDANA", "PERDATA"}:
                    detected = service._apply_domain_rules(
                        current_norm, candidate_norms, detected, article.domain
                    )

                for conflict in detected:
                    key = (
                        min(str(conflict.source_norm.id), str(conflict.target_norm.id)),
                        max(str(conflict.source_norm.id), str(conflict.target_norm.id)),
                        conflict.conflict_type.value,
                    )
                    if key in conflict_keys:
                        _state["conflicts_existing"] += 1
                        continue
                    conflict_keys.add(key)
                    db.add(NormConflict(
                        source_article_id=uuid.UUID(str(conflict.source_norm.id)),
                        target_article_id=uuid.UUID(str(conflict.target_norm.id)),
                        conflict_type=conflict.conflict_type.value,
                        severity=conflict.severity.value,
                        description=conflict.description,
                        status="OPEN",
                        meta_data={
                            "analysis_source": SCAN_SOURCE,
                            "review_status": "needs_legal_review",
                            "confidence": conflict.confidence,
                            "evidence": conflict.evidence,
                            "legal_basis": conflict.legal_basis,
                            "recommended_action": conflict.recommended_action,
                            "candidate_retrieval": "keyword_overlap",
                        },
                    ))
                    _state["conflicts_created"] += 1

                _state["candidates_evaluated"] += len(candidate_norms)
                _state["processed"] += 1
                if (index + 1) % BATCH_SIZE == 0:
                    await db.commit()

            await db.commit()

        _state["status"] = "completed"
    except Exception as exc:
        _state["status"] = "failed"
        _state["error"] = f"{type(exc).__name__}. Periksa log backend."
    finally:
        _state["finished_at"] = datetime.utcnow().isoformat()
