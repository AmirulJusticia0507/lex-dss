
# Lex Decision Support System (Lex-DSS)

Sistem Pendukung Keputusan Berbasis AI untuk Analisis Harmonisasi, Kontradiksi, dan Rekomendasi Legal Opinion Hukum Indonesia.

---

## 🏛️ Latar Belakang & Konsep Hukum

Sistem ini memadukan modul **Lex Integrity** (pendeteksi kontradiksi internal/eksternal norma hukum) ke dalam platform AI Decision Support System. Penilaian dan rekomendasi keputusan AI didasarkan pada tiga sistem hukum utama di Indonesia:

1. **Hukum Tata Negara & Administrasi:**
   - Evaluasi hierarki perundang-undangan sesuai **Pasal 7 UU No. 12/2011** (*Lex Superior Derogat Legi Inferiori*).
   - Penilaian asas *Lex Specialis Derogat Legi Generali* dan *Lex Posterior Derogat Legi Priori*.
2. **Hukum Pidana:**
   - Evaluasi asas legalitas (**Pasal 1 ayat 1 KUHP / KUHP Baru UU No. 1/2023**).
   - Analisis kontradiksi unsur-unsur tindak pidana dan sanksi (*overlapping penalty*).
3. **Hukum Perdata:**
   - Analisis keabsahan syarat sah perjanjian (**Pasal 1320 KUHPerdata**).
   - Deteksi klausula baku atau pasal perundangan yang bertentangan dengan ketertiban umum/kesusilaan (**Pasal 1337 KUHPerdata**).

---

## 🏗️ Arsitektur Teknologi

- **Frontend:** Vue.js 3 (Options/Composition API, Pinia, TailwindCSS/Element Plus)
- **Backend:** Python (FastAPI / LangChain / LlamaIndex / PyTorch)
- **Vector & relational Store:** PostgreSQL + `pgvector`
- **AI Engine:** Retrieval-Augmented Generation (RAG) + LLM Fine-Tuned / Prompted for Indonesian Law

---

## 📁 Struktur Direktori Project

```text
lex-dss/
├── docs/
│   ├── ARCHITECTURE.md       # Dokumentasi Arsitektur Sistem & Alur AI
│   ├── LEGAL_ONTOLOGY.md     # Taksonomi & Ontologi Hukum Indonesia
│   └── API_SPECIFICATION.md  # Spesifikasi Endpoint API
├── backend/
│   ├── app/
│   │   ├── api/              # Route & Handlers FastAPI
│   │   ├── core/             # Configuration, Security, DB
│   │   ├── engine/           # AI Core, RAG, & Lex Integrity Rules Engine
│   │   ├── models/           # ORM SQLAlchemy & Pydantic Schemas
│   │   └── services/         # Business Logic (Pidana, Perdata, HTN)
│   ├── alembic/              # Database Migrations
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/       # UI Components (Analysis Viewer, Matrix)
│   │   ├── stores/           # Pinia Stores
│   │   ├── views/            # Dashboard, Conflict Checker, DSS Panel
│   │   └── App.vue
│   ├── package.json
│   └── vite.config.js
└── README.md
```



## ⚡ Fitur Utama

1. **Cross-Norm Conflict Detection (Lex Integrity):** Menguji klausa baru terhadap basis data UU, PP, Perpres, dan Perda secara langsung.
2. **AI Legal Assistant & Reasoner:** Memberikan rekomendasi pertimbangan hukum ( *Legal Opinion* ) lengkap dengan rasio decidendi.
3. **Hierarchy Validation Engine:** Otomatis mendeteksi jika Perda atau Perpres bertentangan dengan UU di atasnya.
4. **Citation & Traceability:** AI selalu melampirkan rujukan pasal dan bunyi norma yang valid (mencegah  *hallucination* ).

## 🚀 Panduan Memulai (Quickstart)

### Windows PowerShell

Prasyarat: Python 3.11+, Node.js, dan Docker Desktop. Dari root repo, siapkan konfigurasi backend satu kali:

```powershell
Copy-Item backend/.env.example backend/.env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Salin hasil perintah kedua ke `SECRET_KEY` di `backend/.env`. Jalankan database:

```powershell
Set-Location backend
docker compose up -d postgres
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts/seed_core_laws.py --apply
.\.venv\Scripts\python.exe scripts/create_admin.py admin@example.org
```

Jalankan backend di terminal PowerShell pertama. Jika [Task](https://taskfile.dev/) sudah terpasang, dari root project gunakan:

```powershell
task dev
```

`task dev` menjalankan Uvicorn dengan auto-reload pada port `8010`. Untuk menjalankan tanpa auto-reload, gunakan `task run`. Task tersebut memakai Python virtual environment di `backend/.venv`.

Tanpa Task, perintah langsungnya tetap bisa digunakan:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8010
```

Di terminal PowerShell kedua jalankan frontend:

```powershell
Set-Location frontend
npm install
npm run dev
```

Buka `http://localhost:3000`. API dan dokumentasi tersedia di `http://localhost:8010/health` dan `http://localhost:8010/docs`. Buat admin saat setup pertama; login dengan email tersebut dan password yang diminta skrip. Fitur AI dapat memerlukan provider/model yang dikonfigurasi di `backend/.env`.

Redis tidak diperlukan untuk quickstart lokal saat ini. Jika folder `.venv` sudah ada, gunakan Python di dalamnya dan lewati langkah pembuatan virtual environment.
