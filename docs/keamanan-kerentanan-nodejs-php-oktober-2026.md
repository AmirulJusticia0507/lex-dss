# Antisipasi Kerentanan Keamanan Oktober 2026 — Lex-DSS

Tanggal dokumentasi: 23 Oktober 2026

Pembaruan terakhir: 26 Oktober 2026

Sumber verifikasi: advisory resmi Go (20–21 Oktober 2026), rilis keamanan resmi Node.js (21 Oktober 2026), pengumuman PHP (21 Oktober 2026), dan peringatan CERT-EU 2026-018 (21 Oktober 2026).

Dokumen ini mencatat tiga berita kerentanan yang diterbitkan sekitar 21–22 Oktober 2026 dan menilai relevansinya terhadap **Lex Decision Support System (Lex-DSS)**, beserta temuan audit dependensi aktual proyek.

> **Catatan revisi:** Versi sebelumnya dokumen ini disusun untuk proyek _SiTani DIY_ (Go + Next.js) dan menyebut stack yang tidak ada hubungannya dengan repositori ini. Dokumen ditulis ulang sepenuhnya berdasarkan `README.md`, `backend/requirements.txt`, `backend/pyproject.toml`, `backend/Dockerfile`, `frontend/package.json`, dan `vercel.json` yang benar-benar ada di repositori Lex-DSS.

---

## 1. Ringkasan Kerentanan

| # | Produk | Tanggal Rilis Keamanan | ID Kerentanan | Tingkat Tertinggi | Versi Terkena Dampak | Versi Perbaikan |
|---|--------|------------------------|---------------|-------------------|----------------------|-----------------|
| 1 | Go (Golang) | 20–21 Oktober 2026 | CVE-2026-111943 | HIGH / Critical | Go 1.26, 1.27, dan 1.25 atau lebih lama | Go 1.26.10, Go 1.27.3 |
| 2 | Node.js | 21 Oktober 2026 | CVE-2026-111497 dan 9 CVE lain | HIGH | 26.x, 24.x, 22.x | v22.23.4, v24.22.1, v26.12.1 |
| 3 | PHP | 21–22 Oktober 2026 | CVE-2026-109618, CVE-2026-109619 | Critical (CVSS 9.2) | 8.5 < 8.5.12, 8.4 < 8.4.27, 8.3 < 8.3.36, 8.2 < 8.2.35, cabang EOL | 8.5.12, 8.4.27, 8.3.36, 8.2.35 |

---

## 2. Stack Aktual Lex-DSS

Berdasarkan berkas konfigurasi aktual di repositori:

| Komponen | Teknologi (sesuai repositori) | Bukti Berkas |
|----------|-------------------------------|--------------|
| Backend API | **Python** + FastAPI, uvicorn | `backend/requirements.txt`, `backend/pyproject.toml` (`requires-python = ">=3.11"`) |
| Runtime backend (container) | `python:3.11-slim` | `backend/Dockerfile` |
| Deployment backend | Dockerfile di **Railway** | `backend/railway.json` |
| Frontend Web | **Vue 3 + Vite 5** (SPA), Element Plus, Pinia, ECharts | `frontend/package.json` |
| Deployment frontend | Vercel (framework `vite`, region `sin1`) | `frontend/vercel.json`, `vercel.json` |
| Database | PostgreSQL + `pgvector` | `backend/docker-compose.yml` (`pgvector/pgvector:pg16`) |
| Cache/Queue | Redis 7 | `backend/docker-compose.yml` |
| Runtime lokal terverifikasi | Node v22.23.2, npm 10.9.8, Python 3.13.0, Go 1.26.2, PHP 8.5.10 | `node --version`, `python --version`, `go version`, `php --version` |

**Go dan PHP tidak termasuk stack aplikasi ini.** Tidak ditemukan `go.mod`, `go.sum`, maupun berkas `*.php` di dalam repositori.

---

## 3. Dampak terhadap Lex-DSS

| Komponen | Terpengaruh CVE Go? | Terpengaruh CVE Node.js? | Terpengaruh CVE PHP? |
|----------|---------------------|--------------------------|----------------------|
| Backend API (Python/FastAPI) | Tidak | Tidak | Tidak |
| Frontend Web (Vue + Vite) | Tidak | **Sebagian** (runtime/build Node.js) | Tidak |
| Database (PostgreSQL + pgvector) | Tidak | Tidak | Tidak |
| Cache (Redis) | Tidak | Tidak | Tidak |

### 3.1 Kesimpulan dampak

1. **CVE Go (CVE-2026-111943) — TIDAK relevan.** Backend menggunakan Python, bukan Go. `go version go1.26.2` yang terpasang di workstation hanya tooling global dan tidak dipakai untuk membangun aplikasi ini.
2. **CVE Node.js — DAMPAK RENDAH, tetapi tetap perlu pembaruan.** Frontend adalah SPA Vue yang di-*build* dengan Vite dan disajikan sebagai aset statis di Vercel. Tidak ada server Node.js produksi yang menerima permintaan pengguna secara langsung, sehingga jalur eksploitasi paling berbahaya (Brotli decoder out-of-bounds write pada runtime yang melayani request) tidak terbuka. Namun Node v22.23.2 masih di bawah patch **v22.23.4** dan harus diperbarui sebagai bagian dari higiene keamanan.
3. **CVE PHP (PHP2Shell) — TIDAK relevan bagi aplikasi.** Tidak ada komponen PHP. Instalasi PHP 8.5.10 yang ada di mesin lokal berasal dari Laragon dan **tidak melayani Lex-DSS**. Risiko tersebut hanya berlaku jika Laragon dipakai untuk aplikasi PHP lain (lihat §4.3).
4. **Python adalah stack utama dan justru paling terekspos.** Dokumen versi lama menganggap Python "bukan stack inti"; pada kenyataannya Python adalah backend API Lex-DSS yang berjalan di Railway dan melakukan panggilan HTTPS keluar ke OpenAI API. Rilis keamanan Python Oktober 2026 memperbaiki isu `ssl`, `urllib`, dan pemblokiran intermediate CA eMudhra yang dikompromikan — relevan untuk jalur TLS keluar ini.

### 3.2 Temuan audit aktual (26 Oktober 2026)

**Status awal — frontend, `npm audit --omit=dev`: 4 kerentanan (2 HIGH, 2 moderate)**

| Paket | Tingkat | Isu | Status setelah remediasi |
|-------|---------|-----|--------------------------|
| `source-map-js` | **HIGH** | Event-loop DoS via indexed source-map section offsets (GHSA-68fv-2mgg-jv7q) | ✅ Diperbaiki (1.2.2) |
| `follow-redirects` | **HIGH** | Array-form headers mem-bypass cross-origin credential stripping | ✅ Diperbaiki (1.16.2) |
| `echarts` | moderate | XSS pada Apache ECharts | ✅ Dihapus (dependensi mati) |
| `vue-echarts` | moderate | Tertarik dari advisori `echarts` | ✅ Dihapus (dependensi mati) |

**Status awal — backend Python, `pip-audit` (lingkup dependensi proyek): 20 kerentanan**

| Paket | Versi awal | Advisori | Status setelah remediasi |
|-------|-----------|----------|--------------------------|
| `starlette` | 0.38.6 | PYSEC-2026-161/1941/1943/2280/2281/248/249 | ✅ 1.10.0 |
| `python-dotenv` | 1.0.1 | PYSEC-2026-2270 | ✅ 1.2.4 |
| `urllib3` | 2.7.0 | PYSEC-2026-4175/4176/4177 | ✅ 2.8.0 |
| `python-jose` | 3.5.0 | PYSEC-2026-4298 (CVSS 9.3) | ⚠️ Tetap — tidak ada rilis perbaikan (lihat §4.2) |

Temuan ini **tidak** tercantum pada versi dokumen sebelumnya yang mengklaim "0 kerentanan dependensi produksi", karena klaim tersebut dibuat untuk proyek lain.

---

## 4. Langkah Antisipasi dan Remediasi

### 4.1 Frontend (Node.js + Vite) — prioritas eksekusi tertinggi

Perbaikan ini **bukan** akibat CVE Oktober 2026, melainkan temuan audit dependensi aktual yang harus didahulukan.

1. **Perbarui runtime Node.js lokal** dari v22.23.2 ke minimal **v22.23.4**
   (atau 24.x → ≥ v24.22.1; 26.x → ≥ v26.12.1).
   ```powershell
   node --version
   nvm install 22.23.4
   nvm use 22.23.4
   ```

2. **Perbaiki dua kerentanan HIGH (non-breaking):**
   ```powershell
   cd frontend
   npm ci
   npm audit fix
   npm audit --omit=dev
   ```

3. **Evaluasi upgrade major untuk kerentanan moderate `echarts`:**
   ```powershell
   npm install echarts@^6.1.0 vue-echarts@^8.3.2
   ```
   Ini melompati versi major; verifikasi ulang komponen grafik dan matriks konflik Lex Integrity sebelum di-merge.

4. **Verifikasi build frontend:**
   ```powershell
   cd frontend
   npm run build
   npm run lint
   ```

5. **Catatan deployment:** tidak ada base image Node.js yang perlu dipatch di Vercel, karena build memakai runtime yang dikelola platform. Cukup pastikan build sukses terhadap dependensi yang sudah diperbarui.

### 4.2 Backend Python — paling relevan secara keamanan

1. **Perbarui Python lokal** ke **3.13.18 atau lebih baru** (atau gunakan cabang 3.14/3.15 dengan patch terbaru). Hindari Python 3.10 karena EOL per 1 Oktober 2026.

2. **Perbarui `certifi`** minimal ke **2026.10.19** agar trust store ikut memblokir intermediate CA eMudhra yang dikompromikan:
   ```powershell
   cd backend
   pip install --upgrade "certifi>=2026.10.19"
   ```
   Jalankan juga di image container dan jalankan ulang deployment Railway agar trust store terpakai.

3. **Pin base image backend** di `backend/Dockerfile`:
   ```dockerfile
   # dari: FROM python:3.11-slim
   FROM python:3.11-slim-bookworm
   ```
   Atau, jika memungkinkan, naikkan ke cabang yang masih mendapat dukungan penuh (3.12/3.13) dan pin ke patch spesifik. Tag `slim` tanpa patch membuat build tidak reprodusibel dan menyulitkan audit versi.

4. **Audit dependensi Python** — komponen paling terekspos di proyek ini:
   ```powershell
   cd backend
   pip install pip-audit
   pip-audit
   ```
   Catatan: `requirements.txt` dan `pyproject.toml` sebagian besar memakai batas bawah longgar (`>=`), sehingga versi terpasang bisa berbeda antar environment. Pertimbangkan mengunci versi (`pip freeze` atau `uv`/`pip-tools`) untuk audit yang konsisten.

5. **Periksa pemakaian `httpx` dan `openai`** untuk panggilan keluar. Pastikan verifikasi TLS tidak dinonaktifkan (`verify=False`) pada konfigurasi mana pun.

6. **Verifikasi backend:**
   ```powershell
   cd backend
   pytest
   ```

7. **`python-jose` (PYSEC-2026-4298, CVSS 9.3) — belum ada rilis perbaikan.** Algoritma-confusion memungkinkan token HS256 dipalsukan bila `algorithms=` tidak dibatasi. **Saat ini sudah termitigasi** karena kedua lokasi dekode memakai `algorithms=[settings.ALGORITHM]` eksplisit dengan `ALGORITHM=HS256`:
   ```python
   # app/core/security.py & app/api/v1/endpoints/auth.py
   payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
   ```
   Tindakan pencegahan: **jangan pernah** memakai `algorithms` dari input pengguna atau header token, dan pertimbangkan migrasi ke `PyJWT` atau `joserfc` saat ada kesempatan refactor.

### 4.3 PHP — di luar lingkup aplikasi, tetapi relevan untuk server lokal

PHP **tidak** digunakan oleh Lex-DSS. Namun mesin pengembangan memiliki **PHP 8.5.10 (ZTS, Laragon)**, yang berada di bawah patch **8.5.12** untuk CVE-2026-109618 dan CVE-2026-109619 (PHP2Shell, CVSS 9.2, sudah dieksploitasi di liar).

1. Jika Laragon hanya dipakai untuk keperluan non-web atau tidak melayani aplikasi apa pun, risiko praktis sangat rendah (tidak menghadap internet).
2. Jika Laragon melayani aplikasi PHP lain, **perbarui ke ≥ 8.5.12** dan restart worker PHP.
3. Untuk cabang EOL (8.1 dan lebih lama), gunakan backport vendor atau upgrade cabang.
4. Tidak ada perubahan konfigurasi PHP yang sepenuhnya menjadi mitigasi; pembaruan adalah satu-satunya solusi yang memadai.

### 4.4 Go — tidak berlaku

Tidak ada kode Go di repositori. Tidak ada `go.mod` atau `go.sum`. `go version` 1.26.2 di workstation bersifat global dan tidak perlu ditindaklanjuti untuk proyek ini.

### 4.5 Hardening umum (tetap berlaku terlepas dari CVE di atas)

1. Konfigurasi header keamanan pada `frontend/vercel.json` (CSP, `X-Content-Type-Options`, `Referrer-Policy`) — saat ini hanya ada aturan `Cache-Control`.
2. Autentikasi API (`python-jose` + `passlib[bcrypt]`) dan validasi input FastAPI/Pydantic untuk setiap endpoint.
3. Pastikan variabel rahasia (`OPENAI_API_KEY`, kredensial PostgreSQL) hanya berada di secret manager Railway/Vercel, tidak di `backend/.env` yang ter-commit. `backend/.env` ada di disk lokal — pastikan tetap tercakup `.gitignore`.
4. Pantau rilis keamanan Python (`security-announce@python.org`), Node.js (`nodejs-sec`), dan advisory npm.

---

## 5. Log Eksekusi Remediasi (26 Oktober 2026)

Perubahan berikut **sudah diterapkan** dan diverifikasi pada lingkungan lokal.

| # | Tindakan | Hasil |
|---|----------|-------|
| 1 | `npm audit fix` di `frontend/` | `source-map-js` → 1.2.2, `follow-redirects` → 1.16.2 (2 HIGH hilang) |
| 2 | `npm uninstall echarts vue-echarts` | Kedua paket adalah dependensi mati (0 referensi di `src/`); app memakai D3. 2 moderate hilang |
| 3 | `pip install --upgrade fastapi` | FastAPI 0.115.0 → 0.162.0, Starlette 0.38.6 → 1.10.0 (7 adv. hilang) |
| 4 | `pip install --upgrade urllib3 python-dotenv certifi` | urllib3 2.8.0, python-dotenv 1.2.4, certifi **2026.10.23** |
| 5 | `backend/Dockerfile` | `python:3.11-slim` → `python:3.11-slim-bookworm` (varian eksplisit) |

**Verifikasi pasca-perubahan:**

| Pemeriksaan | Hasil |
|-------------|-------|
| `npm audit --omit=dev` | **0 vulnerabilities** (sebelumnya 4) |
| `npm run build` | ✅ Berhasil (13,6 dtk) |
| `pip-audit` (lingkup proyek) | **1 kerentanan** dari 20 (tersisa `python-jose`, lihat §4.2) |
| `pytest` | ✅ **69 passed** (sebelum dan sesudah upgrade) |
| `from app.main import app` | ✅ Aplikasi berhasil dimuat |

### 5.1 Item yang sengaja TIDAK dikerjakan

| Item | Alasan |
|------|--------|
| `python-jose` → `PyJWT`/`joserfc` | Butuh refactor jalur autentikasi. Risiko aktual **sudah termitigasi** karena `jwt.decode` memakai `algorithms=["HS256"]` eksplisit di `app/core/security.py` dan `app/api/v1/endpoints/auth.py` |
| Upgrade dev-deps frontend (Vite 5→8, Tailwind 3→4, eslint-plugin-vue 9→10) | 6 kerentanan tersisa (5 moderate, 1 HIGH `esbuild`) **semuanya dev-only**, tidak terkirim ke browser. Butuh migrasi major yang harus diuji terpisah |
| Upgrade Python lokal 3.13.0 → 3.13.18 | Bersifat lingkungan pengembang, bukan kode repositori |
| Pin patch persis pada image Docker | Perlu keputusan koordinasi dengan jadwal rilis Railway |
| Header keamanan `vercel.json` | Perubahan konfigurasi produksi, sebaiknya diuji di preview deployment dulu |

### 5.2 Catatan temuan tambahan

- **Script `npm run lint` di `frontend/package.json` tidak berfungsi sejak awal** (tidak ada konfigurasi `.eslintrc`/`eslint.config.js`). Masalah ini sudah ada sebelum perubahan keamanan dan tidak berkaitan dengan remediasi ini, tetapi perlu diperbaiki agar pipeline lint dapat dipercaya.
- `requirements.txt` dan `pyproject.toml` memakai batas bawah longgar (`>=`), sehingga versi yang terpasang tidak reprodusibel antar environment. Disarankan menambahkan lock file.

---

## 6. Catatan Verifikasi

- Informasi kerentanan (Go, Node.js, PHP) diverifikasi dari sumber resmi Go, Node.js, PHP, dan CERT-EU pada 23 Oktober 2026.
- Bagian dampak dan temuan aktual diperiksa ulang pada 26 Oktober 2026 memakai: isi `README.md`, `backend/requirements.txt`, `backend/pyproject.toml`, `backend/Dockerfile`, `backend/docker-compose.yml`, `backend/railway.json`, `frontend/package.json`, `frontend/vercel.json`, `vercel.json`, hasil `npm audit --omit=dev`, `npm ls`, `pip-audit`, serta `node --version`, `python --version`, `go version`, `php --version`.
- Dokumen versi sebelumnya berjudul untuk proyek "SiTani DIY" dengan stack Go 1.26 + Next.js 16. Stack tersebut **tidak ada** di repositori ini; seluruh bagian yang bergantung padanya telah dibuang atau ditandai tidak berlaku.
- Tidak ada kredensial, token, atau data pribadi yang dicatat dalam dokumen ini.

---

## Referensi

1. Go Security Advisory — CVE-2026-111943: https://github.com/golang/go/issues/82345
2. Go Vulnerability Database: https://pkg.go.dev/vuln/list
3. Mozilla Advisory — eMudhra Intermediate CA Compromise: https://www.mozilla.org/en-US/security/advisories/mfsa2026-111/
4. Node.js Security Releases — Oktober 2026: https://nodejs.org/en/blog/vulnerability/october-2026-security-releases
5. CERT-EU Security Advisory 2026-018 — Critical Vulnerabilities in PHP: https://cert.europa.eu/publications/security-advisories/2026-018
6. watchTowr PHP2Shell FAQ — CVE-2026-109618 & CVE-2026-109619: https://watchtowr.com/intelligence/php-cve-2026-109618-faq/
7. NVD — CVE-2026-109618: https://nvd.nist.gov/vuln/detail/CVE-2026-109618
8. NVD — CVE-2026-109619: https://nvd.nist.gov/vuln/detail/CVE-2026-109619
9. PHP Security Advisory — GHSA-w8hw-w9fx-j79w: https://github.com/php/php-src/security/advisories/GHSA-w8hw-w9fx-j79w
10. PHP Security Advisory — GHSA-6wmf-4rv5-p3rp: https://github.com/php/php-src/security/advisories/GHSA-6wmf-4rv5-p3rp
11. GHSA-68fv-2mgg-jv7q — `source-map-js` event-loop DoS: https://github.com/advisories/GHSA-68fv-2mgg-jv7q
12. Python Security Releases: https://www.python.org/downloads/
13. `pip-audit`: https://pypi.org/project/pip-audit/
