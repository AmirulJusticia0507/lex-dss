from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from pydantic import BaseModel, Field
from typing import Optional
import uuid
from datetime import datetime
import httpx

from app.core.database import get_db
from app.core.security import get_current_active_user, require_roles
from app.models.user import User
from app.core.config import settings

router = APIRouter()


class CaseLawBase(BaseModel):
    case_number: str
    case_title: str
    court_name: str
    case_type: str
    verdict_date: Optional[str] = None
    judge_name: Optional[str] = None
    legal_articles: list = Field(default_factory=list)
    summary: Optional[str] = None
    full_text: Optional[str] = None
    source_url: Optional[str] = None


class CaseLawCreate(CaseLawBase):
    pass


class CaseLawResponse(CaseLawBase):
    id: str
    created_at: str

    class Config:
        from_attributes = True


@router.get("/", response_model=dict)
async def list_case_law(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str = "",
    court_name: str = "",
    case_type: str = "",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.models.case_law import CaseLaw

    query = select(CaseLaw)
    count_query = select(func.count(CaseLaw.id))

    if search:
        query = query.where(
            (CaseLaw.case_title.ilike(f"%{search}%")) |
            (CaseLaw.case_number.ilike(f"%{search}%")) |
            (CaseLaw.summary.ilike(f"%{search}%"))
        )
        count_query = count_query.where(
            (CaseLaw.case_title.ilike(f"%{search}%")) |
            (CaseLaw.case_number.ilike(f"%{search}%")) |
            (CaseLaw.summary.ilike(f"%{search}%"))
        )

    if court_name:
        query = query.where(CaseLaw.court_name == court_name)
        count_query = count_query.where(CaseLaw.court_name == court_name)

    if case_type:
        query = query.where(CaseLaw.case_type == case_type)
        count_query = count_query.where(CaseLaw.case_type == case_type)

    total_result = await db.execute(count_query)
    total = total_result.scalar()

    query = query.order_by(CaseLaw.verdict_date.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    cases = result.scalars().all()

    return {
        "items": [
            {
                "id": str(c.id),
                "case_number": c.case_number,
                "case_title": c.case_title,
                "court_name": c.court_name,
                "case_type": c.case_type,
                "verdict_date": c.verdict_date.isoformat() if c.verdict_date else None,
                "judge_name": c.judge_name,
                "legal_articles": c.legal_articles or [],
                "summary": c.summary,
                "source_url": c.source_url,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in cases
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
        },
    }


@router.get("/sipp/search")
async def search_sipp_cases(
    court: str = Query(..., min_length=2, max_length=120),
    query: str = Query("", max_length=200),
    page: int = Query(1, ge=1, le=50),
    current_user: User = Depends(get_current_active_user),
):
    """Search live SIPP case metadata through RuangAPI; does not persist results."""
    base_url = (settings.SIPP_API_BASE_URL or "").rstrip("/")
    api_key = settings.SIPP_API_KEY or ""
    if not base_url or not api_key:
        raise HTTPException(status_code=503, detail="Integrasi RuangAPI SIPP belum dikonfigurasi")

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.get(
                f"{base_url}/search",
                params={"court": court, "query": query, "page": page},
                headers={"x-api-key": api_key, "User-Agent": "Lex-DSS/1.0"},
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Tidak dapat terhubung ke RuangAPI SIPP") from exc

    if response.status_code == 429:
        raise HTTPException(status_code=429, detail="Batas request RuangAPI tercapai. Coba lagi setelah jeda.")
    if response.status_code >= 500:
        raise HTTPException(status_code=503, detail="RuangAPI SIPP sedang tidak tersedia")
    if response.is_error:
        raise HTTPException(status_code=response.status_code, detail="RuangAPI menolak pencarian SIPP")
    try:
        envelope = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="Respons RuangAPI bukan JSON yang valid") from exc

    payload = envelope.get("content") or envelope.get("data") or {}
    if not isinstance(payload, dict) or not isinstance(payload.get("items", []), list):
        raise HTTPException(status_code=502, detail="Format respons pencarian SIPP tidak dikenali")

    items = []
    for item in payload.get("items", []):
        case_number = item.get("caseNumber") or item.get("case_number")
        if not case_number:
            continue
        detail_url = item.get("detailUrl") or item.get("detail_url")
        items.append({
            "id": f"sipp-{item.get('detailToken') or case_number}",
            "case_number": case_number,
            "case_title": item.get("summary") or case_number,
            "court_name": payload.get("court") or court,
            "case_type": item.get("classification") or "Tidak diklasifikasikan",
            "verdict_date": None,
            "register_date": item.get("registerDate"),
            "judge_name": None,
            "legal_articles": [],
            "summary": " · ".join(filter(None, [
                f"Status: {item.get('status')}" if item.get("status") else None,
                f"Klasifikasi: {item.get('classification')}" if item.get("classification") else None,
                f"Lama proses: {item.get('processDuration')}" if item.get("processDuration") else None,
            ])),
            "source_url": detail_url,
            "detail_token": item.get("detailToken") or item.get("detail_token"),
            "source": "RuangAPI SIPP",
        })

    return {
        "items": items,
        "pagination": {
            "page": payload.get("page", page),
            "page_size": payload.get("count", len(items)),
            "has_more": bool(payload.get("hasMore", False)),
            "next_page": payload.get("nextPage"),
        },
    }


@router.get("/sipp/detail")
async def get_sipp_case_detail(
    court: str = Query(..., min_length=2, max_length=120),
    token: str = Query(..., min_length=8, max_length=2000),
    current_user: User = Depends(get_current_active_user),
):
    """Fetch SIPP case metadata by RuangAPI detail token; never returns party data."""
    base_url = (settings.SIPP_API_BASE_URL or "").rstrip("/")
    api_key = settings.SIPP_API_KEY or ""
    if not base_url or not api_key:
        raise HTTPException(status_code=503, detail="Integrasi RuangAPI SIPP belum dikonfigurasi")

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.get(
                f"{base_url}/detail",
                params={"court": court, "token": token},
                headers={"x-api-key": api_key, "User-Agent": "Lex-DSS/1.0"},
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Tidak dapat terhubung ke RuangAPI SIPP") from exc

    if response.status_code == 429:
        raise HTTPException(status_code=429, detail="Batas request RuangAPI tercapai. Coba lagi setelah jeda.")
    if response.status_code >= 500:
        raise HTTPException(status_code=503, detail="RuangAPI SIPP sedang tidak tersedia")
    if response.is_error:
        raise HTTPException(status_code=response.status_code, detail="Detail perkara tidak tersedia dari RuangAPI")
    try:
        envelope = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="Respons detail SIPP bukan JSON yang valid") from exc

    detail = envelope.get("content") or envelope.get("data") or {}
    if not isinstance(detail, dict):
        raise HTTPException(status_code=502, detail="Format detail perkara SIPP tidak dikenali")
    judges = detail.get("judgePanel") or detail.get("judges") or detail.get("panel") or detail.get("judge") or []
    if isinstance(judges, str):
        judges = [name.strip() for name in judges.splitlines() if name.strip()]
    elif isinstance(judges, dict):
        judges = [str(value) for value in judges.values() if value]
    elif not isinstance(judges, list):
        judges = []

    return {
        "court": detail.get("court") or court,
        "case_number": detail.get("caseNumber") or detail.get("case_number"),
        "status": detail.get("status"),
        "sipp_version": detail.get("sippVersion"),
        "register_date": detail.get("registerDate"),
        "classification": detail.get("classification"),
        "parties_published": detail.get("partiesPublished"),
        "judge_panel": judges,
        "source_url": f"https://{detail.get('court') or court}/show_detil/{token}",
    }


@router.get("/{case_id}", response_model=CaseLawResponse)
async def get_case_law(
    case_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.models.case_law import CaseLaw

    result = await db.execute(select(CaseLaw).where(CaseLaw.id == case_id))
    case = result.scalar_one_or_none()

    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    return CaseLawResponse.model_validate(case)


@router.post("/", response_model=CaseLawResponse, status_code=201)
async def create_case_law(
    case: CaseLawCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    from app.models.case_law import CaseLaw

    db_case = CaseLaw(
        id=str(uuid.uuid4()),
        **case.model_dump(),
        created_at=datetime.utcnow(),
    )
    db.add(db_case)
    await db.commit()
    await db.refresh(db_case)
    return db_case


@router.get("/stats/summary")
async def get_case_law_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.models.case_law import CaseLaw

    total_result = await db.execute(select(func.count(CaseLaw.id)))
    total = total_result.scalar()

    court_result = await db.execute(
        select(CaseLaw.court_name, func.count(CaseLaw.id))
        .group_by(CaseLaw.court_name)
        .order_by(func.count(CaseLaw.id).desc())
        .limit(10)
    )
    courts = [{"name": row[0], "count": row[1]} for row in court_result.fetchall()]

    type_result = await db.execute(
        select(CaseLaw.case_type, func.count(CaseLaw.id))
        .group_by(CaseLaw.case_type)
    )
    types = [{"name": row[0], "count": row[1]} for row in type_result.fetchall()]

    return {
        "total_cases": total,
        "by_court": courts,
        "by_type": types,
    }
