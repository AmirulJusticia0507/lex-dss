from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import uuid
import json
from datetime import datetime, timedelta, timezone
import logging

from app.core.database import get_db
from app.core.config import settings
from app.core.security import get_current_active_user, require_roles
from app.models.legal import LegalArticle, LegalHierarchy, NormConflict
from app.models.audit import DecisionAuditLog, JudicialDeviationReport
from app.models.user import User
from app.engine.lex_integrity import lex_integrity_engine, LegalNorm, ConflictType, SEVERITY_ORDER
from app.services.lex_integrity_service import LexIntegrityService
from app.services.imported_conflict_scan import (
    get_scan_state,
    queue_imported_conflict_scan,
    run_imported_conflict_scan,
)
from app.engine.rag import (
    search_similar_articles, 
    hybrid_search, 
    generate_llm_response,
    keyword_search,
)
from app.engine.deviation import calculate_deviation_score, DeviationScoreRequest

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/imported-conflicts/scan", status_code=status.HTTP_202_ACCEPTED)
async def start_imported_conflict_scan(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_roles("admin")),
):
    queued = await queue_imported_conflict_scan()
    if queued:
        background_tasks.add_task(run_imported_conflict_scan)
    return {"queued": queued, **get_scan_state()}


@router.get("/imported-conflicts/scan", dependencies=[Depends(require_roles("admin"))])
async def imported_conflict_scan_status():
    return get_scan_state()


@router.get("/draft-sources")
async def list_imported_draft_sources(
    search: Optional[str] = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    source = LegalArticle.meta_data["source"].astext
    rule_code = LegalArticle.meta_data["source_rule_code"].astext
    query = (
        select(
            rule_code.label("rule_code"),
            LegalArticle.document_title.label("document_title"),
            func.count(LegalArticle.id).label("article_count"),
        )
        .where(source == "lex-integrity", rule_code.is_not(None))
        .group_by(rule_code, LegalArticle.document_title)
        .order_by(LegalArticle.document_title.asc())
        .limit(limit)
    )
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            LegalArticle.document_title.ilike(term) | rule_code.ilike(term)
        )

    rows = (await db.execute(query)).all()
    return {
        "items": [
            {
                "rule_code": row.rule_code,
                "document_title": row.document_title,
                "article_count": row.article_count,
            }
            for row in rows
        ]
    }


@router.get("/draft-sources/{rule_code}")
async def get_imported_draft_source(
    rule_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(
        select(LegalArticle)
        .where(
            LegalArticle.meta_data["source"].astext == "lex-integrity",
            LegalArticle.meta_data["source_rule_code"].astext == rule_code,
        )
        .order_by(LegalArticle.article_number.asc())
    )
    articles = result.scalars().all()
    if not articles:
        raise HTTPException(status_code=404, detail="Produk hukum impor tidak ditemukan.")

    title = articles[0].document_title
    draft_text = f"{title}\nKode Produk: {rule_code}\n\n" + "\n\n".join(
        f"{article.article_number}\n{article.content}" for article in articles
    )
    return {
        "rule_code": rule_code,
        "document_title": title,
        "article_count": len(articles),
        "draft_text": draft_text,
    }


class AnalyzeConflictRequest(BaseModel):
    draft_text: str = Field(..., min_length=50)
    analysis_type: str = Field(default="comprehensive", pattern="^(comprehensive|hierarchy|contradiction|criminal|civil)$")
    domain: Optional[str] = Field(None, max_length=50)
    jurisdiction: str = Field(default="indonesia")


class GenerateDraftRequest(BaseModel):
    brief: str = Field(..., min_length=10, max_length=4000)
    analysis_type: str = Field(default="comprehensive", pattern="^(comprehensive|hierarchy|contradiction|criminal|civil)$")
    domain: Optional[str] = Field(None, max_length=50)
    jurisdiction: str = Field(default="indonesia", max_length=100)


class GenerateDraftResponse(BaseModel):
    draft_text: str
    references: List[Dict[str, Any]]


class ConflictItem(BaseModel):
    id: str
    conflict_type: str
    severity: str
    description: str
    source_article: Dict[str, Any]
    target_article: Dict[str, Any]
    created_at: str


class ReferenceItem(BaseModel):
    id: str
    document_title: str
    article_number: str
    content: str
    domain: str
    hierarchy_rank: int
    similarity_score: float
    source_url: Optional[str] = None
    source_name: Optional[str] = None
    verification_status: str = "unverified_source"
    is_verified: bool = False


class LegalBasisItem(BaseModel):
    id: int
    article_reference: str
    explanation: str


class AIRecommendationResponse(BaseModel):
    summary: str
    risk_level: str
    confidence_score: float
    legal_basis: List[LegalBasisItem]
    ratio_decidendi: str
    recommendations: List[str]


class RiskFactor(BaseModel):
    id: int
    title: str
    description: str
    severity: str


class RiskAssessmentResponse(BaseModel):
    score: int
    level: str
    factors: List[RiskFactor]
    mitigation: List[str]


class AnalyzeConflictResponse(BaseModel):
    conflicts: List[ConflictItem]
    references: List[ReferenceItem]
    ai_recommendation: AIRecommendationResponse
    risk_assessment: RiskAssessmentResponse
    analysis_id: str


@router.post("/analyze-conflict", response_model=AnalyzeConflictResponse)
async def analyze_conflict(
    request: AnalyzeConflictRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    analysis_id = f"ANL-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    
    domain = request.domain
    if not domain and request.analysis_type == "criminal":
        domain = "PIDANA"
    elif not domain and request.analysis_type == "civil":
        domain = "PERDATA"
    elif not domain and request.analysis_type == "hierarchy":
        domain = "HTN"

    legal_articles = await _extract_articles_from_draft(db, request.draft_text, domain)

    conflicts = await _detect_conflicts(db, request.draft_text, legal_articles, request.analysis_type, domain)
    
    references = await _find_relevant_references(db, request.draft_text, domain, legal_articles)
    
    ai_recommendation = await _generate_ai_recommendation(
        request.draft_text, conflicts, references, request.analysis_type
    )

    risk_assessment = _generate_risk_assessment(conflicts, references, request.analysis_type)
    await _save_audit_log(
        db,
        current_user,
        request.draft_text,
        ai_recommendation,
        risk_assessment,
        analysis_details={
            "source": "conflict_checker",
            "analysis_id": analysis_id,
            "conflicts": [item.model_dump() for item in conflicts],
            "references": [item.model_dump() for item in references],
            "ai_recommendation": ai_recommendation.model_dump(),
            "risk_assessment": risk_assessment.model_dump(),
        },
    )
    return AnalyzeConflictResponse(
        conflicts=conflicts,
        references=references,
        ai_recommendation=ai_recommendation,
        risk_assessment=risk_assessment,
        analysis_id=analysis_id,
    )


@router.post("/generate-draft", response_model=GenerateDraftResponse)
async def generate_draft(
    request: GenerateDraftRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    domain = request.domain
    if not domain and request.analysis_type == "criminal":
        domain = "PIDANA"
    elif not domain and request.analysis_type == "civil":
        domain = "PERDATA"
    elif not domain and request.analysis_type == "hierarchy":
        domain = "HTN"

    results = await hybrid_search(
        db=db,
        query=request.brief,
        domain=domain,
        top_k=6,
        alpha=0.7,
    )
    references = [
        {
            "document_title": article.document_title,
            "article_number": article.article_number,
            "content": article.content[:500],
            "source_url": (article.meta_data or {}).get("source_url"),
            "verification_status": (article.meta_data or {}).get("verification_status", "unverified_source"),
        }
        for article, _score in results
    ]
    source_context = "\n".join(
        f"- {item['document_title']} {item['article_number']}: {item['content']}"
        for item in references
    ) or "Tidak ada norma relevan yang ditemukan di korpus lokal."

    prompt = f"""Susun draf hukum Indonesia berdasarkan kebutuhan berikut.

KEBUTUHAN:
{request.brief}

JENIS ANALISIS: {request.analysis_type}
DOMAIN: {domain or 'UMUM'}
YURISDIKSI: {request.jurisdiction}

KONTEKS NORMA DARI KORPUS LOKAL:
{source_context}

Ketentuan:
- Tulis dalam Bahasa Indonesia formal dan struktur yang mudah disunting.
- Buat judul, konsiderans/pembukaan yang sesuai, dan pasal bernomor bila jenis draf berupa peraturan atau perjanjian.
- Jangan mengarang nomor atau bunyi pasal hukum. Jika dasar hukum belum ditemukan, beri penanda [PERLU VERIFIKASI DASAR HUKUM].
- Jangan mengklaim draf ini telah sah atau telah harmonis.
- Keluarkan hanya teks draf, tanpa pengantar atau komentar di luar draf."""

    generated = await generate_llm_response(
        prompt=prompt,
        system_prompt=settings.SYSTEM_PROMPT,
        temperature=0.35,
    )
    if not generated.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model AI belum merespons. Periksa konfigurasi provider dan coba lagi.",
        )
    return GenerateDraftResponse(draft_text=generated.strip(), references=references)


async def _extract_articles_from_draft(
    db: AsyncSession, 
    draft_text: str, 
    domain: Optional[str]
) -> List[LegalArticle]:
    results = await hybrid_search(
        db=db,
        query=draft_text[:2000],
        domain=domain,
        top_k=20,
        alpha=0.6,
    )
    return [article for article, _ in results]


async def _detect_conflicts(
    db: AsyncSession,
    draft_text: str,
    legal_articles: List[LegalArticle],
    analysis_type: str,
    domain: Optional[str] = None,
) -> List[ConflictItem]:
    service = LexIntegrityService(db)
    hierarchy_map = await service.hierarchy_map()
    candidate_norms = [service.article_to_norm(article, hierarchy_map) for article in legal_articles]
    draft_norm = LegalNorm(
        id=f"draft:{uuid.uuid4()}",
        document_title="Draf yang Dianalisis",
        article_number="Draf",
        content=draft_text[:20000],
        domain=domain,
        hierarchy_rank=lex_integrity_engine.get_hierarchy_rank(draft_text[:500]),
    )

    detected = lex_integrity_engine.analyze_conflicts(draft_norm, candidate_norms)
    if domain in {"PIDANA", "PERDATA"}:
        detected = service._apply_domain_rules(draft_norm, candidate_norms, detected, domain)

    type_filters = {
        "hierarchy": {ConflictType.LEX_SUPERIOR},
        "contradiction": {ConflictType.DIRECT_CONTRADICTION},
    }
    if analysis_type in type_filters:
        detected = [item for item in detected if item.conflict_type in type_filters[analysis_type]]
    detected = sorted(
        detected,
        key=lambda item: SEVERITY_ORDER[item.severity.value],
        reverse=True,
    )[:10]

    def article_payload(norm: LegalNorm) -> Dict[str, Any]:
        return {
            "id": str(norm.id),
            "document_title": norm.document_title,
            "article_number": norm.article_number,
            "content": norm.content[:300],
            "domain": norm.domain,
            "hierarchy_rank": norm.hierarchy_rank,
        }

    return [
        ConflictItem(
            id=f"CONF-{index:03d}",
            conflict_type=item.conflict_type.value,
            severity=item.severity.value,
            description=item.description,
            source_article=article_payload(item.source_norm),
            target_article=article_payload(item.target_norm),
            created_at=datetime.utcnow().isoformat(),
        )
        for index, item in enumerate(detected, start=1)
    ]


async def _find_relevant_references(
    db: AsyncSession,
    draft_text: str,
    domain: Optional[str],
    legal_articles: List[LegalArticle],
) -> List[ReferenceItem]:
    references = []
    used_ids = set()
    hierarchy_map = await LexIntegrityService(db).hierarchy_map()

    def hierarchy_rank(article: LegalArticle) -> int:
        hierarchy = hierarchy_map.get(article.hierarchy_id)
        return hierarchy.rank if hierarchy else 99
    
    for article in legal_articles[:5]:
        if article.id not in used_ids:
            references.append(ReferenceItem(
                id=f"REF-{len(references)+1:03d}",
                document_title=article.document_title,
                article_number=article.article_number,
                content=article.content[:500],
                domain=article.domain or "UMUM",
                hierarchy_rank=hierarchy_rank(article),
                similarity_score=0.85,
                source_url=(article.meta_data or {}).get("source_url"),
                source_name=(article.meta_data or {}).get("source"),
                verification_status=(article.meta_data or {}).get("verification_status", "unverified_source"),
                is_verified=(article.meta_data or {}).get("verification_status") == "verified",
            ))
            used_ids.add(article.id)
    
    search_results = await hybrid_search(
        db=db,
        query=draft_text[:2000],
        domain=domain,
        top_k=10,
        alpha=0.7,
    )
    
    for article, similarity in search_results:
        if article.id not in used_ids and len(references) < 8:
            references.append(ReferenceItem(
                id=f"REF-{len(references)+1:03d}",
                document_title=article.document_title,
                article_number=article.article_number,
                content=article.content[:500],
                domain=article.domain or "UMUM",
                hierarchy_rank=hierarchy_rank(article),
                similarity_score=round(similarity, 2),
                source_url=(article.meta_data or {}).get("source_url"),
                source_name=(article.meta_data or {}).get("source"),
                verification_status=(article.meta_data or {}).get("verification_status", "unverified_source"),
                is_verified=(article.meta_data or {}).get("verification_status") == "verified",
            ))
            used_ids.add(article.id)
    
    return references


async def _generate_ai_recommendation(
    draft_text: str,
    conflicts: List[ConflictItem],
    references: List[ReferenceItem],
    analysis_type: str,
) -> AIRecommendationResponse:
    high_conflicts = [c for c in conflicts if c.severity == "HIGH"]
    medium_conflicts = [c for c in conflicts if c.severity == "MEDIUM"]
    
    if high_conflicts:
        risk_level = "HIGH"
    elif medium_conflicts:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"
    
    legal_basis = []
    for i, ref in enumerate(references[:5]):
        legal_basis.append(LegalBasisItem(
            id=i+1,
            article_reference=f"{ref.document_title} - {ref.article_number}",
            explanation=f"Relevan untuk analisis {analysis_type}: {ref.content[:200]}...",
        ))
    
    conflict_summary = "; ".join([f"{c.conflict_type} ({c.severity})" for c in conflicts[:3]])
    
    analysis_scope = {
        "comprehensive": "analisis menyeluruh hierarki, asas hukum, kontradiksi, dan rekomendasi",
        "hierarchy": "analisis hierarki peraturan (Lex Superior) saja",
        "contradiction": "analisis kontradiksi langsung antar norma saja",
        "criminal": "analisis hukum pidana, asas legalitas, dan tumpang tindih delik/sanksi",
        "civil": "analisis hukum perdata, syarat sah perjanjian, dan klausula baku",
    }.get(analysis_type, "analisis hukum menyeluruh")

    prompt = f"""Analisis draf hukum berikut dengan fokus: {analysis_scope}.
Gunakan hanya referensi yang tercantum. Jangan mengarang nomor pasal atau sumber hukum; jika referensi tidak tersedia, nyatakan keterbatasan basis data.

DRAFT TEKS:
{draft_text[:2000]}

KONTRADIKSI TERDETEKSI ({len(conflicts)} total):
{chr(10).join([f"- {c.conflict_type} ({c.severity}): {c.description}" for c in conflicts[:5]])}

REFERENSI HUKUM RELEVAN:
{chr(10).join([f"- {r.document_title} {r.article_number}: {r.content[:200]}..." for r in references[:5]])}

TUGAS: Berikan analisis dalam Bahasa Indonesia sesuai fokus analisis mencakup:
1. Ringkasan eksekutif (2-3 kalimat)
2. Ratio decidendi (penalaran hukum bertahap)
3. Dasar hukum (pasal-pasal spesifik)
4. Rekomendasi perbaikan konkret (5-7 poin)
5. Tingkat risiko (HIGH/MEDIUM/LOW) dan confidence score (0.0-1.0)

Kembalikan HANYA JSON valid dengan struktur:
{{
  "summary": "...",
  "risk_level": "HIGH|MEDIUM|LOW",
  "confidence_score": 0.0-1.0,
  "legal_basis": [{{"id": 1, "article_reference": "...", "explanation": "..."}}],
  "ratio_decidendi": "...",
  "recommendations": ["...", "..."]
}}"""
    
    llm_response = await generate_llm_response(
        prompt=prompt,
        format_json=True,
        temperature=0.2,
    )
    
    try:
        import json
        ai_data = json.loads(llm_response)

        # Accept explicit legal bases only when the exact document/article was
        # retrieved. This prevents a model-generated citation from appearing as
        # a grounded corpus reference.
        allowed_basis = {
            f"{ref.document_title} - {ref.article_number}".casefold(): ref
            for ref in references
        }
        grounded_basis = []
        for item in ai_data.get("legal_basis", []):
            label = " ".join(str(item.get("article_reference", "")).split()).casefold()
            ref = allowed_basis.get(label)
            if ref:
                grounded_basis.append(LegalBasisItem(
                    id=len(grounded_basis) + 1,
                    article_reference=f"{ref.document_title} - {ref.article_number}",
                    explanation=str(item.get("explanation", "")),
                ))
        confidence = max(0.0, min(1.0, float(ai_data.get("confidence_score", 0.8))))
        if any(not ref.is_verified for ref in references):
            confidence = min(confidence, 0.5)
        
        return AIRecommendationResponse(
            summary=ai_data.get("summary", "Analisis tidak tersedia"),
            risk_level=ai_data.get("risk_level", risk_level),
            confidence_score=confidence,
            legal_basis=grounded_basis,
            ratio_decidendi=ai_data.get("ratio_decidendi", "Ratio decidendi tidak tersedia"),
            recommendations=ai_data.get("recommendations", [
                "Lakukan review menyeluruh terhadap pasal yang bermasalah",
                "Koordinasi dengan Kemenkumham untuk harmonisasi",
                "Sesuaikan dengan hierarki perundang-undangan (Pasal 7 UU No. 12/2011)",
            ]),
        )
    except Exception as e:
        logger.warning(f"LLM response parsing failed: {e}, using fallback")
        
        ratio_parts = [
            f"Berdasarkan analisis Lex Integrity Engine terdeteksi {len(conflicts)} kontradiksi norma: {conflict_summary}.",
        ]
        
        for conflict in conflicts[:3]:
            ratio_parts.append(
                f"{conflict.conflict_type}: {conflict.description}"
            )
        
        ratio_parts.append(
            "Rekomendasi: Perbaiki draf sesuai hierarki perundang-undangan dan asas-asas hukum yang berlaku."
        )
        
        recommendations = [
            "Lakukan review menyeluruh terhadap pasal yang bermasalah",
            "Koordinasi dengan Kemenkumham untuk harmonisasi",
            "Sesuaikan dengan hierarki perundang-undangan (Pasal 7 UU No. 12/2011)",
        ]

        if not references:
            ratio_parts.append(
                "Basis data tidak menyediakan referensi hukum yang relevan; kesimpulan ini bersifat awal dan perlu diverifikasi."
            )
        
        for conflict in conflicts[:2]:
            if conflict.conflict_type == "LEX_SUPERIOR":
                recommendations.append(
                    f"Hapus/revisi {conflict.target_article['article_number']} {conflict.target_article['document_title']} "
                    f"yang bertentangan dengan {conflict.source_article['article_number']} {conflict.source_article['document_title']}"
                )
            elif conflict.conflict_type == "DIRECT_CONTRADICTION":
                recommendations.append(
                    f"Harmonisasi {conflict.target_article['article_number']} dengan {conflict.source_article['article_number']}"
                )
        
        summary = f"Draf mengandung {len(high_conflicts)} kontradiksi HIGH, {len(medium_conflicts)} MEDIUM. "
        if high_conflicts:
            summary += "Perlu revisi substansial sebelum disahkan. "
        summary += "Detail lihat ratio decidendi."
        
        return AIRecommendationResponse(
            summary=summary,
            risk_level=risk_level,
            confidence_score=0.35 if not references else 0.8,
            legal_basis=legal_basis,
            ratio_decidendi="\n\n".join(ratio_parts),
            recommendations=recommendations,
        )


def _generate_risk_assessment(
    conflicts: List[ConflictItem],
    references: List[ReferenceItem],
    analysis_type: str,
) -> RiskAssessmentResponse:
    high_count = len([c for c in conflicts if c.severity == "HIGH"])
    medium_count = len([c for c in conflicts if c.severity == "MEDIUM"])
    low_count = len([c for c in conflicts if c.severity == "LOW"])
    
    base_score = min(high_count * 25 + medium_count * 15 + low_count * 5, 95)
    if base_score == 0:
        base_score = 10
    
    if base_score >= 75:
        level = "TINGGI"
    elif base_score >= 50:
        level = "SEDANG"
    elif base_score >= 25:
        level = "RENDAH"
    else:
        level = "SANGAT RENDAH"
    
    factors = []
    factor_id = 1
    
    if high_count > 0:
        factors.append(RiskFactor(
            id=factor_id,
            title="Pelanggaran Hierarki Perundangan (Lex Superior)",
            description=f"{high_count} kontradiksi tingkat HIGH: norma level lebih rendah mengatur hal yang dilarang oleh norma level lebih tinggi",
            severity="HIGH",
        ))
        factor_id += 1
    
    if medium_count > 0:
        factors.append(RiskFactor(
            id=factor_id,
            title="Tumpang Tindih / Ketidaksesuaian Norma",
            description=f"{medium_count} kontradiksi tingkat MEDIUM: lex specialis, lex posterior, atau kontradiksi langsung",
            severity="MEDIUM",
        ))
        factor_id += 1
    
    type_specific = {
        "criminal": (
            "Pelanggaran Asas Legalitas",
            "Pidana diatur tanpa dasar undang-undang atau tumpang tindih sanksi (ne bis in idem)",
            {"ANATOMIE_DELICT_OVERLAP", "LEX_SUPERIOR"},
        ),
        "civil": (
            "Klausula Tidak Sah Perjanjian",
            "Waiver hak, force majeure tidak adil, atau denda tanpa batas maksimum",
            {"KLAUSULA_BAKU_TIDAK_SAH", "SYARAT_PERJANJIAN_TIDAK_TERPENUHI"},
        ),
        "hierarchy": (
            "Ketidaksesuaian Hierarki",
            "Peraturan level rendah mengatur kewenangan level tinggi",
            {"LEX_SUPERIOR"},
        ),
    }

    if analysis_type in type_specific:
        title, desc, relevant_types = type_specific[analysis_type]
        relevant_count = sum(1 for conflict in conflicts if conflict.conflict_type in relevant_types)
    else:
        relevant_count = 0

    if analysis_type in type_specific and relevant_count:
        factors.append(RiskFactor(
            id=factor_id,
            title=title,
            description=f"{relevant_count} temuan: {desc}",
            severity="HIGH" if analysis_type in ["criminal", "hierarchy"] else "MEDIUM",
        ))
        factor_id += 1
    
    factors.append(RiskFactor(
        id=factor_id,
        title="Ketidaksesuaian Prosedur Pembentukan",
        description="Proses pembentukan peraturan tidak mengikuti UU No. 12/2011 (akademik, RIA, musyawarah)",
        severity="LOW",
    ))
    
    mitigation = [
        "Identifikasi semua pasal bermasalah dari hasil analisis",
        "Revisi pasal yang melanggar hierarki (Lex Superior)",
        "Harmonisasi norma yang tumpang tindih (Lex Specialis/Posterior)",
        "Konsultasi dengan Kemenkumham dan stakeholder terkait",
        "Lakukan Regulatory Impact Assessment (RIA) jika diperlukan",
    ]
    
    return RiskAssessmentResponse(
        score=base_score,
        level=level,
        factors=factors,
        mitigation=mitigation,
    )


async def _save_audit_log(
    db: AsyncSession,
    user: User,
    draft_text: str,
    ai_recommendation: AIRecommendationResponse,
    risk_assessment: RiskAssessmentResponse,
    analysis_details: Optional[Dict[str, Any]] = None,
):
    log = DecisionAuditLog(
        case_title=f"Analisis Draf - {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}",
        ai_recommendation=ai_recommendation.ratio_decidendi,
        ai_risk_score=risk_assessment.score,
        human_decision=None,
        is_deviated=False,
        deviation_justification=None,
        user_id=user.id,
        meta_data={
            "analysis_type": "conflict_analysis",
            "source": "conflict_checker",
            "conflicts_count": len((analysis_details or {}).get("conflicts", [])),
            "risk_level": risk_assessment.level,
            "draft_text": draft_text,
            **(analysis_details or {}),
        },
    )
    db.add(log)
    await db.commit()


class StatsResponse(BaseModel):
    total_conflicts: int
    high_severity: int
    medium_severity: int
    low_severity: int
    total_articles: int
    articles_added_last_7_days: int
    analyzed_documents: int
    conflict_checks_today: int
    checked_conflicts_high: int
    checked_conflicts_medium: int
    checked_conflicts_low: int
    recent_checked_conflicts: List[Dict[str, Any]]
    by_domain: Dict[str, int]
    by_hierarchy: Dict[str, int]


@router.get("/stats", response_model=StatsResponse)
async def get_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    total_conflicts = await db.scalar(select(func.count(NormConflict.id)))
    high_severity = await db.scalar(select(func.count(NormConflict.id)).where(NormConflict.severity == "HIGH"))
    medium_severity = await db.scalar(select(func.count(NormConflict.id)).where(NormConflict.severity == "MEDIUM"))
    low_severity = await db.scalar(select(func.count(NormConflict.id)).where(NormConflict.severity == "LOW"))
    
    total_articles = await db.scalar(select(func.count(LegalArticle.id)))
    recent_cutoff = datetime.utcnow() - timedelta(days=7)
    articles_added_last_7_days = await db.scalar(
        select(func.count(LegalArticle.id)).where(LegalArticle.created_at >= recent_cutoff)
    )
    
    audit_count = await db.scalar(select(func.count(DecisionAuditLog.id)))
    jakarta_today_start_utc = (
        datetime.now(timezone(timedelta(hours=7)))
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
    )
    conflict_checks_today = await db.scalar(
        select(func.count(DecisionAuditLog.id)).where(
            DecisionAuditLog.meta_data["source"].astext == "conflict_checker",
            DecisionAuditLog.timestamp >= jakarta_today_start_utc,
        )
    )
    checked_rows = (await db.execute(
        select(
            DecisionAuditLog.timestamp,
            DecisionAuditLog.meta_data["analysis_id"].astext,
            DecisionAuditLog.meta_data["conflicts"].astext,
        )
        .where(DecisionAuditLog.meta_data["source"].astext == "conflict_checker")
        .order_by(DecisionAuditLog.timestamp.desc())
        .limit(5000)
    )).all()
    checked_by_severity = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    recent_checked_conflicts: List[Dict[str, Any]] = []
    for checked_at, analysis_id, raw_conflicts in checked_rows:
        if not raw_conflicts:
            continue
        try:
            findings = json.loads(raw_conflicts) if isinstance(raw_conflicts, str) else raw_conflicts
        except (TypeError, json.JSONDecodeError):
            continue
        if not isinstance(findings, list):
            continue
        for finding in findings:
            if not isinstance(finding, dict):
                continue
            severity = str(finding.get("severity", "")).upper()
            if severity in checked_by_severity:
                checked_by_severity[severity] += 1
            if len(recent_checked_conflicts) < 10:
                recent_checked_conflicts.append({
                    **finding,
                    "id": f"{analysis_id or checked_at.isoformat()}-{finding.get('id', len(recent_checked_conflicts))}",
                    "created_at": finding.get("created_at") or checked_at.isoformat(),
                    "analysis_id": analysis_id,
                    "analysis_source": "conflict_checker",
                })
    
    domain_result = await db.execute(
        select(LegalArticle.domain, func.count(LegalArticle.id))
        .where(LegalArticle.domain.is_not(None))
        .group_by(LegalArticle.domain)
    )
    by_domain = {row[0]: row[1] for row in domain_result.all()}
    
    hierarchy_result = await db.execute(
        select(LegalHierarchy.type_name, func.count(LegalArticle.id))
        .join(LegalArticle, LegalArticle.hierarchy_id == LegalHierarchy.id)
        .group_by(LegalHierarchy.type_name)
    )
    by_hierarchy = {row[0]: row[1] for row in hierarchy_result.all()}
    
    return StatsResponse(
        total_conflicts=total_conflicts or 0,
        high_severity=high_severity or 0,
        medium_severity=medium_severity or 0,
        low_severity=low_severity or 0,
        total_articles=total_articles or 0,
        articles_added_last_7_days=articles_added_last_7_days or 0,
        analyzed_documents=audit_count or 0,
        conflict_checks_today=conflict_checks_today or 0,
        checked_conflicts_high=checked_by_severity["HIGH"],
        checked_conflicts_medium=checked_by_severity["MEDIUM"],
        checked_conflicts_low=checked_by_severity["LOW"],
        recent_checked_conflicts=recent_checked_conflicts,
        by_domain=by_domain,
        by_hierarchy=by_hierarchy,
    )


class ArticleSearchRequest(BaseModel):
    query: str
    domain: Optional[str] = None
    hierarchy_ids: Optional[List[int]] = None
    top_k: int = Field(10, ge=1, le=50)
    similarity_threshold: float = Field(0.5, ge=0.0, le=1.0)
    search_mode: str = Field("hybrid", pattern="^(vector|keyword|hybrid)$")


@router.post("/articles/search")
async def search_articles_endpoint(
    request: ArticleSearchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.engine.rag import search_similar_articles, keyword_search
    
    if request.search_mode == "vector":
        results = await search_similar_articles(
            db=db,
            query=request.query,
            domain=request.domain,
            hierarchy_ids=request.hierarchy_ids,
            top_k=request.top_k,
            similarity_threshold=request.similarity_threshold,
        )
    elif request.search_mode == "keyword":
        results = await keyword_search(
            db=db,
            query=request.query,
            domain=request.domain,
            hierarchy_ids=request.hierarchy_ids,
            top_k=request.top_k,
        )
    else:
        results = await hybrid_search(
            db=db,
            query=request.query,
            domain=request.domain,
            hierarchy_ids=request.hierarchy_ids,
            top_k=request.top_k,
        )
    
    return {
        "query": request.query,
        "results": [
            {
                "id": str(article.id),
                "document_title": article.document_title,
                "article_number": article.article_number,
                "content": article.content[:500] + ("..." if len(article.content) > 500 else ""),
                "domain": article.domain,
                "hierarchy_type": article.hierarchy.type_name if article.hierarchy else None,
                "hierarchy_rank": article.hierarchy.rank if article.hierarchy else None,
                "similarity": round(score, 4),
            }
            for article, score in results
        ],
        "total_found": len(results),
        "search_mode": request.search_mode,
    }


@router.get("/conflicts")
async def get_conflicts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    conflict_type: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "auditor")),
):
    query = select(NormConflict).options(
        selectinload(NormConflict.source_article),
        selectinload(NormConflict.target_article),
    )
    
    if conflict_type:
        query = query.where(NormConflict.conflict_type == conflict_type)
    if severity:
        query = query.where(NormConflict.severity == severity)
    
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)
    
    query = query.order_by(NormConflict.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    conflicts = result.scalars().all()
    
    return {
        "data": [
            {
                "id": str(c.id),
                "conflict_type": c.conflict_type,
                "severity": c.severity,
                "description": c.description,
                "source_article": {
                    "id": str(c.source_article.id) if c.source_article else None,
                    "document_title": c.source_article.document_title if c.source_article else None,
                    "article_number": c.source_article.article_number if c.source_article else None,
                },
                "target_article": {
                    "id": str(c.target_article.id) if c.target_article else None,
                    "document_title": c.target_article.document_title if c.target_article else None,
                    "article_number": c.target_article.article_number if c.target_article else None,
                },
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in conflicts
        ],
        "total": total or 0,
        "page": page,
        "page_size": page_size,
    }


@router.get("/conflicts/{conflict_id}")
async def get_conflict_detail(
    conflict_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "auditor")),
):
    result = await db.execute(
        select(NormConflict)
        .options(
            selectinload(NormConflict.source_article),
            selectinload(NormConflict.target_article),
        )
        .where(NormConflict.id == conflict_id)
    )
    conflict = result.scalar_one_or_none()
    if not conflict:
        raise HTTPException(status_code=404, detail="Conflict not found")
    
    return {
        "data": {
            "id": str(conflict.id),
            "conflict_type": conflict.conflict_type,
            "severity": conflict.severity,
            "description": conflict.description,
            "source_article": {
                "id": str(conflict.source_article.id) if conflict.source_article else None,
                "document_title": conflict.source_article.document_title if conflict.source_article else None,
                "article_number": conflict.source_article.article_number if conflict.source_article else None,
                "content": conflict.source_article.content if conflict.source_article else None,
                "domain": conflict.source_article.domain if conflict.source_article else None,
            },
            "target_article": {
                "id": str(conflict.target_article.id) if conflict.target_article else None,
                "document_title": conflict.target_article.document_title if conflict.target_article else None,
                "article_number": conflict.target_article.article_number if conflict.target_article else None,
                "content": conflict.target_article.content if conflict.target_article else None,
                "domain": conflict.target_article.domain if conflict.target_article else None,
            },
            "created_at": conflict.created_at.isoformat() if conflict.created_at else None,
        }
    }


@router.get("/articles")
async def get_legal_articles(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    domain: Optional[str] = Query(None),
    hierarchy_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = select(LegalArticle).options(selectinload(LegalArticle.hierarchy))
    
    if domain:
        query = query.where(LegalArticle.domain == domain)
    if hierarchy_id:
        query = query.where(LegalArticle.hierarchy_id == hierarchy_id)
    if search:
        query = query.where(
            LegalArticle.document_title.ilike(f"%{search}%") |
            LegalArticle.content.ilike(f"%{search}%")
        )
    
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)
    
    query = query.order_by(LegalArticle.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    articles = result.scalars().all()
    
    return {
        "data": [
            {
                "id": str(a.id),
                "document_title": a.document_title,
                "article_number": a.article_number,
                "content": a.content,
                "meta_data": a.meta_data or {},
                "domain": a.domain,
                "hierarchy_id": a.hierarchy_id,
                "hierarchy": {
                    "id": a.hierarchy.id,
                    "type_name": a.hierarchy.type_name,
                    "rank": a.hierarchy.rank,
                } if a.hierarchy else None,
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "updated_at": a.updated_at.isoformat() if a.updated_at else None,
            }
            for a in articles
        ],
        "total": total or 0,
        "page": page,
        "page_size": page_size,
    }


@router.get("/articles/{article_id}")
async def get_article_detail(
    article_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(
        select(LegalArticle)
        .options(selectinload(LegalArticle.hierarchy))
        .where(LegalArticle.id == article_id)
    )
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    
    return {
        "data": {
            "id": str(article.id),
            "document_title": article.document_title,
            "article_number": article.article_number,
            "content": article.content,
            "meta_data": article.meta_data or {},
            "domain": article.domain,
            "hierarchy_id": article.hierarchy_id,
            "hierarchy": {
                "id": article.hierarchy.id,
                "type_name": article.hierarchy.type_name,
                "rank": article.hierarchy.rank,
            } if article.hierarchy else None,
            "created_at": article.created_at.isoformat() if article.created_at else None,
            "updated_at": article.updated_at.isoformat() if article.updated_at else None,
        }
    }


@router.get("/hierarchy")
async def get_hierarchy(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(select(LegalHierarchy).order_by(LegalHierarchy.rank))
    hierarchy = result.scalars().all()
    
    return {
        "data": [
            {
                "id": h.id,
                "type_name": h.type_name,
                "rank": h.rank,
                "description": h.description,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in hierarchy
        ]
    }
