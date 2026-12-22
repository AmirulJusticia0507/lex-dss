# Lex-DSS Backend

Backend API untuk Lex Decision Support System (Lex-DSS) - Sistem Pendukung Keputusan Berbasis AI untuk Analisis Hukum Indonesia.

## Teknologi

- **Framework**: FastAPI 0.109
- **Database**: PostgreSQL 16 + pgvector
- **ORM**: SQLAlchemy 2.0 (Async)
- **Migrasi**: Alembic
- **Auth**: JWT (python-jose) + bcrypt (passlib)
- **AI/ML**: LangChain, LlamaIndex, OpenAI API
- **Vector Search**: pgvector (1536 dimensi)

## Struktur Project

```
backend/
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── endpoints/     # API endpoints
│   │       └── router.py      # Main router
│   ├── core/
│   │   ├── config.py          # Settings & config
│   │   ├── database.py        # DB connection & session
│   │   └── security.py        # JWT & password hashing
│   ├── engine/
│   │   ├── lex_integrity.py   # Lex Integrity rules engine
│   │   ├── rag.py             # RAG pipeline
│   │   └── deviation.py       # Deviation scoring engine
│   ├── models/
│   │   ├── legal.py           # Legal hierarchy, articles, conflicts
│   │   ├── audit.py           # Audit logs, deviation reports
│   │   └── user.py            # User model
│   ├── services/
│   │   └── legal_domains.py   # HTN, Criminal, Civil law services
│   └── main.py                # FastAPI app entry point
├── alembic/
│   ├── env.py                 # Alembic config
│   ├── alembic.ini
│   └── versions/              # Migration scripts
├── requirements.txt
├── pyproject.toml
├── docker-compose.yml
├── Dockerfile
└── .env.example
```

## Quickstart

### 1. Environment Setup

```bash
cd backend
cp .env.example .env
# Edit .env dengan konfigurasi Anda
```

### 2. Database (PostgreSQL + pgvector)

**Local Development (Docker Compose):**
```bash
docker-compose up -d postgres redis
```
Default credentials:
- Host: `localhost`
- Port (host): `15432` (container port remains `5432`)
- User: `postgres`
- Password: `postgres`
- Database: `lex_dss`
- Connection URL: `postgresql+asyncpg://postgres:postgres@localhost:15432/lex_dss`

**Production (Neon PostgreSQL):**
```bash
# Set DATABASE_URL di .env atau environment variable
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/DATABASE
```
> **Note:** Untuk Neon, gunakan `postgresql+asyncpg://` scheme dan pastikan `sslmode=require` disertakan.

**Atau install lokal dengan pgvector extension.**

### 3. Install Dependencies

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 4. Run Migrations

```bash
alembic upgrade head
```

### 4a. Bootstrap Administrator

After the database is configured and migrated, create the first administrator from the backend directory:

```bash
python scripts/create_admin.py admin@example.org
```

The script prompts for the password without echoing it. Public registration creates only `user` accounts; only an administrator can assign the `auditor` or `admin` role.

### 5. Seed Initial Data (Optional)

```bash
# Data hierarki hukum sudah di-seed via migration 001
python scripts/seed_core_laws.py --apply

# Impor seluruh UU nasional dari katalog dan PDF resmi Ditjen PP:
# python scripts/import_national_laws.py --apply
# Uji lima UU pertama terlebih dahulu:
# python scripts/import_national_laws.py --apply --limit 5
# PDF yang tidak tersedia di Ditjen PP dapat dipetakan secara terverifikasi di:
# data/legal-seed/national-law-fallbacks.json (JDIHN, lalu JDIH BPK)

# Alternatif SQL manual:
# psql "$DATABASE_URL" -f data/legal-seed/core-laws.sql
```

### 6. Run Server

```bash
uvicorn app.main:app --reload --port 8010
```

Server berjalan di: http://localhost:8010

- **API Docs**: http://localhost:8010/docs (Swagger UI)
- **ReDoc**: http://localhost:8010/redoc
- **Health Check**: http://localhost:8010/health

## API Endpoints

### Authentication
- `POST /api/v1/auth/register` - Register user
- `POST /api/v1/auth/login` - Login & get JWT token
- `GET /api/v1/auth/me` - Current user profile
- `GET /api/v1/auth/profile` - Current user profile
- `PATCH /api/v1/auth/profile` - Update own name, email, or institution
- `PUT /api/v1/auth/password` - Change own password
- `GET/PUT/DELETE /api/v1/auth/preferences` - Read, save, or clear own settings
- `/api/v1/users` - Admin-only account CRUD and role/permission listing

### Legal Articles
- `POST /api/v1/legal-articles/hierarchy` - Create hierarchy type
- `GET /api/v1/legal-articles/hierarchy` - List hierarchy types
- `POST /api/v1/legal-articles/` - Create legal article
- `GET /api/v1/legal-articles/` - List articles (paginated, filterable)
- `GET /api/v1/legal-articles/{id}` - Get article detail
- `PATCH /api/v1/legal-articles/{id}` - Update article
- `DELETE /api/v1/legal-articles/{id}` - Delete article

### Norm Conflicts (Lex Integrity)
- `POST /api/v1/norm-conflicts/` - Create conflict record
- `GET /api/v1/norm-conflicts/` - List conflicts (filterable)
- `GET /api/v1/norm-conflicts/{id}` - Get conflict detail
- `DELETE /api/v1/norm-conflicts/{id}` - Delete conflict

### Audit Logs (Transparency)
- `POST /api/v1/audit/` - Create audit log
- `GET /api/v1/audit/` - List audit logs
- `GET /api/v1/audit/{id}` - Get audit log detail
- `GET /api/v1/audit/deviations/summary` - Deviation statistics

### Deviation Scoring (DAS)
- `POST /api/v1/deviation/score` - Calculate deviation score
- `POST /api/v1/deviation/score/document` - Queue a PDF/DOCX verdict analysis
- `GET /api/v1/deviation/reports` - List reports
- `GET /api/v1/deviation/reports/{id}` - Get report detail
- `POST /api/v1/deviation/reports/{id}/ky-flag` - Submit, dismiss, or escalate KY flag
- `GET /api/v1/deviation/reports/{id}/export` - Export JSON, CSV, or PDF
- `GET /api/v1/deviation/statistics` - Risk level statistics

### RAG Pipeline
- `POST /api/v1/rag/search` - Semantic search legal articles
- `POST /api/v1/rag/embedding` - Generate embedding for text
- `POST /api/v1/rag/articles/{id}/embedding` - Update article embedding
- `POST /api/v1/rag/articles/batch-embeddings` - Batch update embeddings

## Core Engines

### Lex Integrity Engine
Deteksi kontradiksi norma berdasarkan:
- **Lex Superior**: Hierarki perundang-undangan (Pasal 7 UU 12/2011)
- **Lex Specialis**: Aturan khusus vs umum
- **Lex Posterior**: Aturan baru vs lama
- **Direct Contradiction**: Kontradiksi langsung

### Deviation Alert System (DAS)
Scoring deviasi putusan (0-100):
- **Hierarchy Violation** (35%): Pelanggaran hierarki norma
- **Jurisprudence Anomaly** (25%): Penyimpangan dari yurisprudensi
- **Evidence Gap** (25%): Kesenjangan unsur hukum vs amar
- **Procedural Flaw** (15%): Cacat prosedural/AUPB

Risk Levels:
- **GREEN** (0-29): Selaras dengan logika hukum murni
- **YELLOW** (30-59): Anomali moderat, perlu catatan pengawasan
- **RED** (60-100): HIGH RISK, auto-flag ke Komisi Yudisial

### RAG Pipeline
- Semantic search dengan pgvector
- Hybrid search (vector + keyword)
- Batch embedding generation

## Legal Domain Services

### Korpus dan provenance

Importer `scripts/import_national_laws.py` mengambil katalog dan PDF dari Ditjen PP. Teks hasil ekstraksi otomatis disimpan dengan `verification_status=requires_legal_review`; ekstraksi PDF bukan verifikasi isi hukum. API pustaka mengembalikan metadata sumber agar UI dapat menampilkan tautan dokumen dan status review. Tinjau teks terhadap dokumen resmi sebelum dipakai sebagai dasar analisis.

### Pencarian perkara SIPP

Halaman Case Law dapat mencari metadata perkara langsung melalui RuangAPI. Atur `SIPP_API_BASE_URL=https://api.ruangapi.id/v1/indonesia:sipp` dan `SIPP_API_KEY` di `backend/.env`, lalu isi kode pengadilan seperti `pn-surabayakota` di halaman Case Law. Hasil online tidak disimpan ke database. Endpoint pencarian SIPP memberikan metadata perkara; tanggalnya tanggal pendaftaran dan tidak selalu menyertakan naskah putusan.

Importer `scripts/sipp_fetcher.py` memakai kredensial yang sama dan hanya menyimpan hasil yang menyediakan teks atau ringkasan putusan substantif:

```bash
SIPP_API_BASE_URL=https://api.ruangapi.id/v1/indonesia:sipp
SIPP_API_KEY=<key-anda>
python scripts/sipp_fetcher.py --court pn-surabayakota --query "putusan" --import-to-db --max-pages 1
```

Jangan commit API key atau menaruhnya di frontend.

### HTN Service (`HTNService`)
- Validasi hierarki perundang-undangan
- Cek Lex Superior/Lex Specialis/Lex Posterior

### Criminal Law Service (`CriminalLawService`)
- Analisis Anatomie Van Delict (unsur obyektif/subjektif)
- Cek overlapping penalty (ne bis in idem)

### Civil Law Service (`CivilLawService`)
- Validasi syarat sah perjanjian (Pasal 1320 KUHPerdata)
- Deteksi klausula exoneration (Pasal 1337 KUHPerdata)
- Cek klausula baku tidak adil

## Development

### Code Quality

```bash
# Linting
ruff check .

# Formatting
black .
isort .

# Type checking
mypy .
```

### Testing

```bash
pytest tests/ -v --cov=app
```

### New Migration

```bash
alembic revision --autogenerate -m "description"
alembic upgrade head
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `POSTGRES_SERVER` | Database host (local) | localhost |
| `POSTGRES_PORT` | Database port (local) | 15432 |
| `POSTGRES_USER` | Database user (local) | postgres |
| `POSTGRES_PASSWORD` | Database password (local) | postgres |
| `POSTGRES_DB` | Database name (local) | lex_dss |
| `DATABASE_URL` | Full connection string (production/override) | - |
| `SECRET_KEY` | JWT secret key | (required) |
| `OPENAI_API_KEY` | API key untuk layanan OpenAI-compatible yang dipilih | (required for embeddings / cloud LLM) |
| `STT_API_KEY` | API key provider batch speech-to-text | - |
| `STT_API_BASE` | OpenAI-compatible audio API base URL | https://api.openai.com/v1 |
| `STT_MODEL` | Model transkripsi audio/video | whisper-1 |
| `STT_MAX_UPLOAD_MB` | Batas ukuran media per job | 25 |
| `EMBEDDING_MODEL` | OpenAI embedding model | text-embedding-3-small |
| `LLM_MODEL` | Model untuk provider OpenAI-compatible | solar-pro4 |

Untuk memakai Griphub Router, set `LLM_PROVIDER=bazaarlink`, `OPENAI_API_BASE=https://griphubrouter.web.id/v1`, `OPENAI_API_KEY` ke key lokal Anda, dan `LLM_MODEL` ke slug model yang tersedia (contoh `solar-pro4`). Nilai key hanya disimpan di `backend/.env`, jangan commit file tersebut. Conflict Checker menyediakan tombol **Buat dengan AI** untuk menyusun draf melalui provider ini.

### Sinkronisasi produk hukum dari Lex-Integrity

Conflict Checker membaca norma dari tabel `legal_articles` milik Lex-DSS. Jalankan backend Express Lex-Integrity pada terminal terpisah. Jika port `3000` bentrok dengan aplikasi lain, dari folder `lex-integrity\server` jalankan:

```powershell
$env:PORT = "3003"
npm run dev
```

Pastikan `http://localhost:3003/api/rules?page=1&limit=1` mengembalikan JSON. Lalu set `LEX_INTEGRITY_URL=http://localhost:3003` di `lex-dss\backend\.env` (URL backend/API, bukan frontend). Sinkronisasi melewati kode produk Korea, Jepang, dan dokumen ILC PBB agar hanya produk Indonesia masuk. Dari folder `lex-dss\backend` jalankan:

```powershell
.\.venv\Scripts\python.exe -m scripts.sync_lex_integrity_products
```

Perintah mengambil produk aktif lewat `GET /api/rules`, memecah isi menjadi pasal, lalu menyimpan atau memperbarui record berdasarkan kode produk dan nomor pasal sumber. Aman dijalankan ulang; data sumber ditandai `source=lex-integrity` dan alamat sumbernya tetap tersimpan sebagai metadata. Sinkronisasi tidak menghapus record lokal. Setelah selesai, tombol pencarian/analisis dan **Buat dengan AI** memakai korpus lokal yang sudah diperbarui.

**Production DATABASE_URL example (Neon):**
```
postgresql+asyncpg://neondb_owner:npg_IfWBbCGaL8O2@ep-polished-unit-b51c91ak-pooler.c-7.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require
```

### External integration secrets

`SIPP_API_KEY`, `JDIHN_API_KEY`, `OSS_API_CLIENT_ID`, `OSS_API_CLIENT_SECRET`,
`DJP_API_CLIENT_ID`, `DJP_API_CLIENT_SECRET`, `KEMENPERIN_API_KEY`, dan
`DPR_API_KEY` dapat dibuat dengan generator lokal (semua karakter `[a-zA-Z0-9]`):

```bash
python scripts/generate_integration_keys.py            # tampilkan saja
python scripts/generate_integration_keys.py --write    # tulis ke .env (backup otomatis)
python scripts/generate_integration_keys.py --write --force   # rotasi key yang sudah ada
python scripts/generate_integration_keys.py --score    # pilih yang terbaik dari N kandidat
python scripts/generate_integration_keys.py --batch    # uji anti-kolisi (default 100k draw)
python scripts/generate_integration_keys.py --verify   # audit .env + kesiapan akses
```

Nilai lama tidak ditimpa tanpa `--force`, dan `*_API_BASE_URL` hanya diisi
placeholder domain resmi yang tetap harus disesuaikan setelah ada perjanjian
akses formal. Gunakan `--env-file PATH` untuk menulis ke file lain.

**Tiga batasan yang perlu dipahami:**

| Mode | Artinya |
|------|---------|
| `--score N` | Memilih nilai paling "bersih" dari N kandidat (tanpa blok berulang, deret, kata umum). Ini **tidak menambah entropi** — hanya membersihkan pola yang mencurigakan secara visual. |
| `--batch N` | Membuktikan tidak ada kolisi: N nilai digenerate, hanya digest SHA-256 yang disimpan, duplikat dihitung. Pada 48 karakter peluang kolisi ≈ 10⁻⁷⁶. |
| `--verify` | Melaporkan bahwa key yang digenerate **tidak** akan diterima SIPP/JDIHN/OSS/DJP/Kemenperin/DPR — key tersebut harus diterbitkan instansi pemilik sistem. Yang benar-benar valid dari generator ini adalah `INTERNAL_API_KEY`, `ENETIZEN_HMAC_SECRET`, dan `STT_API_KEY`. |

## Deployment

```bash
# Build image
docker build -t lex-dss-backend .

# Run with docker-compose
docker-compose up -d
```

## License

Proprietary - Lex-DSS Team
