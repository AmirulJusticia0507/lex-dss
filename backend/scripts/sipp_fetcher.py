#!/usr/bin/env python3
"""Search SIPP case metadata through RuangAPI and import actual judgments.

Usage:
    python scripts/sipp_fetcher.py --help
"""
import argparse
import asyncio
import os
import re
import sys
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Dict, Any

import httpx
from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

_env = dotenv_values(BACKEND_DIR / ".env")
SIPP_API_BASE_URL = (os.getenv("SIPP_API_BASE_URL") or _env.get("SIPP_API_BASE_URL") or "").rstrip("/")
SIPP_API_KEY = os.getenv("SIPP_API_KEY") or _env.get("SIPP_API_KEY") or ""


def _sipp_api_url(path: str) -> str:
    if not SIPP_API_BASE_URL:
        raise RuntimeError(
            "SIPP_API_BASE_URL belum dikonfigurasi. Gunakan endpoint API SIPP yang "
            "telah diotorisasi; portal SIPP publik tidak menyediakan API anonim."
        )
    return f"{SIPP_API_BASE_URL}/{path.lstrip('/')}"


def _sipp_headers() -> Dict[str, str]:
    if not SIPP_API_KEY:
        raise RuntimeError("SIPP_API_KEY belum dikonfigurasi di backend/.env")
    return {
        "User-Agent": "Lex-DSS-SIPP-Importer/1.0",
        "x-api-key": SIPP_API_KEY,
    }


@dataclass
class CourtDecision:
    verdict_number: str
    case_number: str
    court_name: str
    judge: Optional[str] = None
    date: Optional[str] = None
    date_decided: Optional[str] = None
    summary: Optional[str] = None
    ratio_decidendi: Optional[str] = None
    verdict_amar: Optional[str] = None
    referenced_articles: List[str] = field(default_factory=list)
    content: Optional[str] = None
    meta_data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SIPPSearchResult:
    total: int
    page: int
    decisions: List[CourtDecision] = field(default_factory=list)


async def search_decisions(
    query: str,
    page: int = 1,
    per_page: int = 20,
    court_filter: Optional[str] = None,
) -> SIPPSearchResult:
    """Search SIPP cases through RuangAPI. This endpoint returns case metadata."""
    if not court_filter:
        raise ValueError("Kode pengadilan wajib diisi, contoh: pn-surabayakota")
    async with httpx.AsyncClient(
        timeout=60.0,
        follow_redirects=True,
        headers=_sipp_headers(),
    ) as client:
        params = {
            "query": query,
            "page": page,
        }
        if court_filter:
            params["court"] = court_filter

        try:
            response = await client.get(_sipp_api_url("search"), params=params)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as e:
            logger = __import__("logging").getLogger(__name__)
            logger.warning("SIPP search API failed: %s", e)
            raise RuntimeError("SIPP search gagal") from e

        # RuangAPI wraps the SIPP payload in `content`; tolerate a direct
        # payload too, since gateway envelope versions may differ.
        payload = data.get("content") or data.get("data") or data
        if not isinstance(payload, dict):
            raise RuntimeError("Format respons SIPP RuangAPI tidak dikenali")
        decisions_data = payload.get("items", [])
        total = payload.get("total", payload.get("count", len(decisions_data)))

        decisions = []
        for item in decisions_data:
            case_number = item.get("caseNumber") or item.get("case_number") or ""
            court_host = payload.get("court") or court_filter
            decision = CourtDecision(
                verdict_number=item.get("verdictNumber") or item.get("verdict_number") or case_number,
                case_number=case_number,
                court_name=item.get("court_name") or court_host,
                judge=item.get("judge"),
                date=item.get("registerDate") or item.get("date"),
                date_decided=item.get("date_decided"),
                summary=item.get("summary"),
                ratio_decidendi=item.get("ratio_decidendi"),
                verdict_amar=item.get("verdict_amar"),
                referenced_articles=item.get("referenced_articles", []),
                content=item.get("content") or item.get("full_text"),
                meta_data={
                    **(item.get("meta_data") or {}),
                    "status": item.get("status"),
                    "classification": item.get("classification"),
                    "detail_url": item.get("detailUrl") or item.get("detail_url"),
                    "detail_token": item.get("detailToken") or item.get("detail_token"),
                    "source": "RuangAPI SIPP",
                },
            )
            decisions.append(decision)

        return SIPPSearchResult(total=total, page=page, decisions=decisions)


async def fetch_verdict_detail(verdict_number: str) -> Optional[CourtDecision]:
    """Fetch detailed verdict data from SIPP using verdict number."""
    async with httpx.AsyncClient(
        timeout=60.0,
        follow_redirects=True,
        headers=_sipp_headers(),
    ) as client:
        params = {"detailToken": verdict_number}

        try:
            response = await client.get(_sipp_api_url("detail"), params=params)
            response.raise_for_status()
            envelope = response.json()
            data = envelope.get("content") or envelope.get("data") or envelope
        except httpx.HTTPError as e:
            logger = __import__("logging").getLogger(__name__)
            logger.warning(f"SIPP verdict detail API failed for {verdict_number}: {e}")
            return None

        decision = CourtDecision(
            verdict_number=data.get("verdict_number", verdict_number),
            case_number=data.get("case_number", ""),
            court_name=data.get("court_name", ""),
            judge=data.get("judge"),
            date=data.get("date"),
            date_decided=data.get("date_decided"),
            summary=data.get("summary"),
            ratio_decidendi=data.get("ratio_decidendi"),
            verdict_amar=data.get("verdict_amar"),
            referenced_articles=data.get("referenced_articles", []),
            content=data.get("content"),
            meta_data=data.get("meta_data", {}),
        )
        return decision


async def batch_fetch_decisions(verdict_numbers: List[str]) -> List[Optional[CourtDecision]]:
    """Fetch multiple verdict details in batch."""
    results: List[Optional[CourtDecision]] = []

    async with httpx.AsyncClient(
        timeout=60.0,
        follow_redirects=True,
            headers=_sipp_headers(),
    ) as client:
        for verdict_number in verdict_numbers:
            params = {"detailToken": verdict_number}

            try:
                response = await client.get(_sipp_api_url("detail"), params=params)
                response.raise_for_status()
                envelope = response.json()
                data = envelope.get("content") or envelope.get("data") or envelope

                decision = CourtDecision(
                    verdict_number=data.get("verdict_number", verdict_number),
                    case_number=data.get("case_number", ""),
                    court_name=data.get("court_name", ""),
                    judge=data.get("judge"),
                    date=data.get("date"),
                    date_decided=data.get("date_decided"),
                    summary=data.get("summary"),
                    ratio_decidendi=data.get("ratio_decidendi"),
                    verdict_amar=data.get("verdict_amar"),
                    referenced_articles=data.get("referenced_articles", []),
                    content=data.get("content"),
                    meta_data=data.get("meta_data", {}),
                )
                results.append(decision)
            except Exception as e:
                logger = __import__("logging").getLogger(__name__)
                logger.warning(f"Failed to fetch {verdict_number}: {e}")
                results.append(None)

    return results


def extract_legal_elements(text: str) -> Dict[str, any]:
    """Extract legal elements from verdict text for deviation analysis."""
    if not text:
        return {
            "hierarchy_keywords": [],
            "precedent_indicators": [],
            "detected_domains": [],
        }

    hierarchy_keywords = {
        "UUD": ["UUD 1945", "undang-undang dasar", "konstitusi"],
        "UU": ["undang-undang", "UU No."],
        "PP": ["peraturan pemerintah", "PP No."],
        "PERPRES": ["peraturan presiden", "Perpres No."],
        "PERMEN": ["peraturan menteri", "Permen No."],
        "PERDA": ["peraturan daerah", "Perda No."],
    }

    mentioned_hierarchies = []
    for level, keywords in hierarchy_keywords.items():
        for kw in keywords:
            if kw.lower() in text.lower():
                mentioned_hierarchies.append(level)
                break

    precedent_indicators = [
        "putusan mahkamah agung",
        "putusan mahkamah konstitusi",
        "yurisprudensi",
        "precedent",
        "stare decisis",
        "putusan nomor",
        "putusan mk",
        "putusan ma",
    ]
    has_precedent = any(ind in text.lower() for ind in precedent_indicators)

    element_keywords = {
        "pidana": ["unsur", "dolus", "culpa", "opzet", "schuld", "anschuldig", "kejahatan", "pidana"],
        "perdata": ["wanprestasi", "force majeure", "kewajiban", "hak", "perjanjian", "kontrak"],
        "htn": ["kewenangan", "wewenang", "asas", "aadb", "auupb", "detournement"],
    }

    detected_domains = []
    for domain, keywords in element_keywords.items():
        if any(kw in text.lower() for kw in keywords):
            detected_domains.append(domain)

    return {
        "hierarchy_keywords": mentioned_hierarchies,
        "precedent_indicators": has_precedent,
        "detected_domains": detected_domains,
    }


async def import_sipp_decisions(
    query: str,
    per_page: int = 50,
    max_pages: int = 5,
    court_filter: Optional[str] = None,
    db_session=None,
) -> int:
    """Import SIPP decisions into the database for deviation analysis."""
    from sqlalchemy import select
    from app.core.database import async_session_maker
    from app.models.case_law import CaseLaw

    total_imported = 0
    total_skipped_metadata_only = 0

    async with httpx.AsyncClient(
        timeout=60.0,
        follow_redirects=True,
        headers=_sipp_headers(),
    ) as client:
        for page in range(1, max_pages + 1):
            search_result = await search_decisions(
                query=query,
                page=page,
                per_page=per_page,
                court_filter=court_filter,
            )

            if not search_result.decisions:
                break

            imported_on_page = 0
            async with async_session_maker() as session:
                for decision in search_result.decisions:
                    # RuangAPI's search endpoint yields case tracking metadata;
                    # don't present it as a judgment unless actual judgment text
                    # or a substantive summary is available.
                    if not (decision.content or decision.summary or decision.verdict_amar):
                        total_skipped_metadata_only += 1
                        continue
                    if not decision.case_number:
                        continue
                    result = await session.execute(
                        select(CaseLaw).where(CaseLaw.case_number == decision.case_number)
                    )
                    existing = result.scalar_one_or_none()
                    if existing:
                        continue

                    legal_elements = extract_legal_elements(
                        decision.content or decision.summary or ""
                    )
                    case_type = (legal_elements["detected_domains"] or ["unknown"])[0]
                    session.add(CaseLaw(
                        case_number=decision.case_number or decision.verdict_number,
                        case_title=(decision.summary or decision.verdict_number or decision.case_number or "Putusan Pengadilan")[:500],
                        court_name=decision.court_name or "Tidak diketahui",
                        case_type=case_type,
                        verdict_date=_parse_date(decision.date_decided or decision.date),
                        judge_name=decision.judge,
                        legal_articles=decision.referenced_articles,
                        summary=decision.summary,
                        full_text=decision.content,
                        source_url=decision.meta_data.get("source_url") or decision.meta_data.get("detail_url"),
                        created_at=datetime.utcnow(),
                    ))
                    total_imported += 1
                    imported_on_page += 1

                await session.commit()
            print(
                f"Halaman {page}: {len(search_result.decisions)} perkara ditemukan, "
                f"{imported_on_page} putusan diimpor"
            )

    print(
        f"Selesai: {total_imported} putusan diimpor; "
        f"{total_skipped_metadata_only} perkara dilewati karena respons hanya berisi metadata."
    )
    return total_imported


def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    for format_string in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value[:10], format_string)
        except ValueError:
            pass
    return None


def main():
    parser = argparse.ArgumentParser(description="SIPP data fetcher for Lex-DSS")
    parser.add_argument("--query", type=str, help="Search query for SIPP")
    parser.add_argument("--per-page", type=int, default=50, help="Results per page")
    parser.add_argument("--max-pages", type=int, default=5, help="Maximum pages to fetch")
    parser.add_argument("--court", type=str, required=True, help="Kode pengadilan RuangAPI, contoh: pn-surabayakota")
    parser.add_argument("--import-to-db", action="store_true", help="Import to database")
    parser.add_argument("--verdict-numbers", type=str, nargs="+", help="Specific verdict numbers to fetch")

    args = parser.parse_args()

    if args.query:
        if args.import_to_db:
            asyncio.run(
                import_sipp_decisions(
                    query=args.query,
                    per_page=args.per_page,
                    max_pages=args.max_pages,
                    court_filter=args.court,
                )
            )
        else:
            result = asyncio.run(search_decisions(query=args.query, court_filter=args.court))
            print(f"SIPP Search results for '{args.query}':")
            print(f"Total: {result.total}")
            for d in result.decisions[:5]:
                print(f"  - {d.case_number} | {d.court_name} | {d.meta_data.get('status')} | {d.meta_data.get('classification')}")
                if d.meta_data.get("detail_url"):
                    print(f"    Detail: {d.meta_data['detail_url']}")

    if args.verdict_numbers:
        results = asyncio.run(batch_fetch_decisions(args.verdict_numbers))
        for i, decision in enumerate(results):
            if decision:
                print(f"[{i+1}] {decision.verdict_number}")
                print(f"    Court: {decision.court_name}")
                print(f"    Date: {decision.date_decided}")
                print(f"    Summary: {decision.summary[:200] if decision.summary else 'N/A'}...")
            else:
                print(f"[{i+1}] FAILED to fetch")


if __name__ == "__main__":
    main()
