"""Import legal products from Lex-Integrity's public rules API."""

import asyncio
import json
import logging
import re
from typing import Any

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session_maker
from app.models.legal import LegalArticle

logger = logging.getLogger("lex_integrity_sync")
PAGE_SIZE = 500
NON_INDONESIAN_PREFIXES = {"ILC", "KR", "JP"}


def _content_text(value: Any) -> str:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return str(parsed.get("content") or parsed.get("text") or value)
        except (json.JSONDecodeError, TypeError):
            pass
        return value
    if isinstance(value, dict):
        return str(value.get("content") or value.get("text") or json.dumps(value, ensure_ascii=False))
    return ""


def _split_articles(content: str) -> list[tuple[str, str]]:
    matches = list(re.finditer(r"(?im)^\s*(Pasal\s+[\w./-]+)\b", content))
    if not matches:
        text = content.strip()
        return [("NASKAH", text)] if text else []
    result = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(content)
        number = re.sub(r"\s+", " ", match.group(1)).strip()
        text = content[match.start():end].strip()
        if text:
            result.append((number[:50], text))
    return result


def _domain(rule: dict[str, Any]) -> str | None:
    category = str(rule.get("category") or "").strip().lower()
    regime = str(rule.get("regime") or "").strip().lower()
    text = f"{category} {regime} {rule.get('title', '')}".lower()
    if "pidana" in text or "criminal" in text:
        return "PIDANA"
    if "perdata" in text or "civil" in text or "ketenagakerjaan" in text:
        return "PERDATA"
    if any(term in text for term in ("tata negara", "administrasi", "pemerintahan", "konstitusi")):
        return "HTN"
    return category.upper()[:50] or None


async def _sync_rule(rule: dict[str, Any]) -> int:
    code = str(rule.get("rule_code") or "").strip()
    title = str(rule.get("title") or code).strip()[:255]
    content = _content_text(rule.get("content"))
    if not code or not title or not content.strip():
        return 0

    articles = _split_articles(content)
    source_url = rule.get("source_url") or rule.get("pdf_url")
    domain = _domain(rule)
    saved = 0
    async with async_session_maker() as db:
        for article_number, article_content in articles:
            metadata = {
                "source": "lex-integrity",
                "source_rule_code": code,
                "source_article_number": article_number,
                "source_url": source_url,
                "pdf_url": rule.get("pdf_url"),
                "regime": rule.get("regime"),
                "category": rule.get("category"),
                # Lex Integrity is the provenance source, but this importer does
                # not compare extracted text against the official source document.
                "verification_status": "source_imported",
                "content_verification_status": "not_independently_checked",
                "synced_from": settings.LEX_INTEGRITY_URL.rstrip("/"),
            }
            result = await db.execute(
                select(LegalArticle).where(
                    LegalArticle.meta_data["source_rule_code"].astext == code,
                    LegalArticle.meta_data["source_article_number"].astext == article_number,
                )
            )
            record = result.scalar_one_or_none()
            if record is None:
                db.add(LegalArticle(
                    document_title=title,
                    article_number=article_number,
                    content=article_content,
                    domain=domain,
                    meta_data=metadata,
                ))
            else:
                record.document_title = title
                record.content = article_content
                record.domain = domain
                record.meta_data = metadata
            saved += 1
        await db.commit()
    return saved


async def main() -> None:
    base_url = settings.LEX_INTEGRITY_URL.rstrip("/")
    endpoint = f"{base_url}/api/rules"
    totals = {"rules": 0, "articles": 0, "skipped": 0}
    totals["foreign"] = 0
    async with httpx.AsyncClient(timeout=httpx.Timeout(90.0)) as client:
        page = 1
        while True:
            try:
                response = await client.get(endpoint, params={"page": page, "limit": PAGE_SIZE, "is_active": "true"})
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    raise SystemExit(
                        f"API Lex-Integrity tidak ditemukan di {endpoint}. "
                        "Pastikan server Express Lex-Integrity aktif dan LEX_INTEGRITY_URL "
                        "menunjuk ke port backend-nya, bukan port frontend."
                    ) from None
                raise SystemExit(
                    f"API Lex-Integrity membalas HTTP {exc.response.status_code} pada {exc.request.url}. "
                    "Periksa server sumber lalu jalankan sinkronisasi kembali."
                ) from None
            except httpx.RequestError as exc:
                raise SystemExit(
                    f"Tidak dapat terhubung ke API Lex-Integrity ({exc}). "
                    "Pastikan server sumber hidup dan LEX_INTEGRITY_URL benar."
                ) from None
            content_type = response.headers.get("content-type", "").lower()
            if "json" not in content_type:
                raise SystemExit(
                    f"Endpoint {endpoint} membalas {content_type or 'format tanpa Content-Type JSON'}, bukan JSON. "
                    "Gunakan port backend Lex-Integrity (bukan frontend); backend saat ini berjalan di port 3003."
                )
            try:
                payload = response.json()
            except ValueError:
                raise SystemExit(f"Respons dari {endpoint} bukan JSON yang valid.") from None
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise SystemExit(f"Format respons {endpoint} tidak memiliki daftar produk pada field 'data'.")
            rules = payload.get("data") or []
            if not rules:
                break
            for rule in rules:
                prefix = str(rule.get("rule_code") or "").split("-", 1)[0].upper()
                if prefix in NON_INDONESIAN_PREFIXES:
                    totals["foreign"] += 1
                    continue
                count = await _sync_rule(rule)
                totals["rules"] += 1
                totals["articles"] += count
                totals["skipped"] += int(count == 0)
            pagination = payload.get("pagination") or {}
            print(f"Halaman {page}: {len(rules)} produk diproses; {totals['articles']} pasal tersimpan")
            if page >= int(pagination.get("pages") or page) or len(rules) < PAGE_SIZE:
                break
            page += 1
    print(
        f"Selesai: {totals['rules']} produk Indonesia diproses, {totals['articles']} pasal disimpan, "
        f"{totals['foreign']} produk luar negeri dilewati, {totals['skipped']} produk kosong dilewati."
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
