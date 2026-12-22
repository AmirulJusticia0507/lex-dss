from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from typing import Optional
import uuid
from datetime import datetime

from app.core.database import get_db
from app.core.security import get_current_active_user, require_roles
from app.models.user import User
from app.engine.rag import keyword_search

router = APIRouter()


class ContractAnalysisBase(BaseModel):
    contract_title: str
    contract_type: str
    parties: Optional[list] = []
    content: Optional[str] = None
    analysis_result: Optional[dict] = None


class ContractAnalysisCreate(ContractAnalysisBase):
    pass


class ContractAnalysisResponse(ContractAnalysisBase):
    id: str
    created_at: str
    risk_score: Optional[int] = None
    risk_level: Optional[str] = None

    class Config:
        from_attributes = True


class ContractAnalyzeRequest(BaseModel):
    contract_type: str = Field(default="general", min_length=1, max_length=100)
    contract_title: str = Field(default="Untitled Contract", min_length=1, max_length=500)
    content: str = Field(default="", max_length=200000)


@router.post("/analyze", response_model=dict)
async def analyze_contract(
    request: ContractAnalyzeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    analysis = _perform_contract_analysis(request.contract_type, request.content)
    type_terms = {
        "employment": "ketenagakerjaan perjanjian kerja upah pemutusan hubungan kerja",
        "nda": "rahasia dagang perlindungan data kerahasiaan informasi",
        "lease": "sewa menyewa pemilik penyewa uang sewa",
        "sales": "jual beli barang pembayaran penjual pembeli",
        "partnership": "kemitraan kerja sama perseroan",
        "service": "jasa penyedia layanan konsumen",
    }.get(request.contract_type, "perjanjian kontrak kewajiban hak ganti rugi")
    matches = await keyword_search(
        db,
        query=f"{type_terms} {request.content[:5000]}",
        top_k=8,
    ) if request.content.strip() else []
    analysis["legal_references"] = [
        {
            "id": str(article.id),
            "law": article.document_title,
            "article": article.article_number,
            "description": article.content[:700],
            "relevance_score": round(score, 3),
            "source_name": (article.meta_data or {}).get("source"),
            "source_url": (article.meta_data or {}).get("source_url") or (article.meta_data or {}).get("pdf_url"),
            "verification_status": (article.meta_data or {}).get("verification_status"),
        }
        for article, score in matches
    ]

    return {
        "contract_title": request.contract_title,
        "contract_type": request.contract_type,
        "risk_score": analysis["risk_score"],
        "risk_level": analysis["risk_level"],
        "risk_factors": analysis["risk_factors"],
        "suggestions": analysis["suggestions"],
        "clauses_analyzed": analysis["clauses_analyzed"],
        "legal_references": analysis["legal_references"],
    }


@router.get("/", response_model=dict)
async def list_analyses(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    contract_type: str = "",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    from app.models.legal import ContractAnalysis

    query = select(ContractAnalysis)
    if contract_type:
        query = query.where(ContractAnalysis.contract_type == contract_type)

    query = query.order_by(ContractAnalysis.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    analyses = result.scalars().all()

    return {
        "items": [
            {
                "id": str(a.id),
                "contract_title": a.contract_title,
                "contract_type": a.contract_type,
                "risk_score": a.risk_score,
                "risk_level": a.risk_level,
                "parties": a.parties or [],
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in analyses
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": len(analyses),
            "total_pages": max(1, (len(analyses) + page_size - 1) // page_size),
        },
    }


def _perform_contract_analysis(contract_type: str, content: str) -> dict:
    risk_factors = []
    suggestions = []
    legal_references = []
    clauses_analyzed = 0

    risk_keywords = {
        "high": [
            "tidak dapat dicabut", "kekal", "tidak dapat diganggu gugat",
            "menyerahkan hak", "bebas dari tanggung jawab", "tidak bertanggung jawab",
            "hak sepenuhnya", "tanpa persetujuan", "sepihak",
        ],
        "medium": [
            "pemberitahuan tertulis", "jangka waktu", "denda", "ganti rugi",
            "kerahasiaan", "non-kompetisi", "force majeure", "arbitrase",
        ],
    }

    content_lower = content.lower() if content else ""

    for keyword in risk_keywords["high"]:
        if keyword in content_lower:
            risk_factors.append({
                "type": "HIGH",
                "keyword": keyword,
                "description": f"Klausula berisiko tinggi terdeteksi: '{keyword}'",
            })

    for keyword in risk_keywords["medium"]:
        if keyword in content_lower:
            risk_factors.append({
                "type": "MEDIUM",
                "keyword": keyword,
                "description": f"Klausula perlu review: '{keyword}'",
            })

    if not content:
        risk_factors.append({
            "type": "LOW",
            "keyword": "-",
            "description": "Tidak ada konten kontrak untuk dianalisis",
        })
        suggestions.append("Upload atau paste kontrak untuk analisis lebih detail")

    clauses_analyzed = max(1, len(content.split(".")) if content else 0)

    risk_score = min(100, len([f for f in risk_factors if f["type"] == "HIGH"]) * 25 +
                        len([f for f in risk_factors if f["type"] == "MEDIUM"]) * 10)

    if risk_score >= 75:
        risk_level = "TINGGI"
    elif risk_score >= 50:
        risk_level = "SEDANG"
    elif risk_score >= 25:
        risk_level = "RENDAH"
    else:
        risk_level = "SANGAT RENDAH"

    if risk_factors:
        suggestions.append("Review klausula berisiko tinggi dengan legal counsel")
        suggestions.append("Pastikan klausula tidak bertentangan dengan hukum yang berlaku")
        suggestions.append("Verifikasi kewajiban dan hak kedua bel pihak seimbang")

    return {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "risk_factors": risk_factors,
        "suggestions": suggestions,
        "clauses_analyzed": clauses_analyzed,
        "legal_references": legal_references,
    }


from sqlalchemy import select, func
