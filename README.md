# IstanaJaya_AI_Integration — Unified AI Service (ML & Generative AI)

## 1. Deskripsi Singkat Proyek

**IstanaJaya_AI_Integration** adalah microservice AI berbasis **FastAPI** untuk proyek Capstone **Asah 2026 (Tim A26-CS182 — DataForge)**: *Digitalisasi Pencatatan dan Pemantauan Stok Barang pada Toko Istana Jaya Elektronik*.

Layanan ini menyediakan 3 kemampuan AI utama yang dikonsumsi oleh Backend Laravel (`Backend-IstanaJaya`):
1. **Klasifikasi Kategori Produk (`POST /classify`)** — Model Machine Learning 7 kategori (*Bola Lampu, Cat, Kran Air, Kuas, Meteran, Pipa, Lem*) berbasis TF-IDF character n-gram + Logistic Regression, lengkap dengan *out-of-scope guard* dan skor kepercayaan (`needs_manual_review` jika `< 0.60`).
2. **Pembuatan Deskripsi Produk (`POST /generate-description`)** — Generative AI berbasis Google Gemini (`google-genai`) untuk menghasilkan 1 paragraf deskripsi produk bahasa Indonesia secara otomatis.
3. **Ekstraksi & Kalkulasi Struk/Faktur (`POST /extract-receipt`)** — Gemini Vision multimodal untuk membaca foto atau teks struk/faktur, mengekstrak daftar barang & qty, serta mendeteksi asal struk (`dalam_toko` → `OUT` / stok berkurang, atau `luar_toko` → `IN` / stok bertambah).

---

## 2. Petunjuk Setup Environment

### Prasyarat
- **Python 3.11+** (diuji pada Python 3.13)
- **API Key Google Gemini** yang aktif (`GEMINI_API_KEY`)

### Langkah Setup
```bash
# 1. Masuk ke folder project
cd IstanaJaya_AI_Integration

# 2. Buat dan aktifkan virtual environment
python3 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows PowerShell

# 3. Install seluruh dependensi Python
pip install --upgrade pip
pip install -r requirements.txt

# 4. Salin template konfigurasi environment
cp .env.example .env
```

### Konfigurasi `.env`
Edit file `.env` dan isi API key serta model Gemini yang digunakan:
```env
GEMINI_API_KEY=ISI_API_KEY_GEMINI_ANDA
GEMINI_MODEL=gemini-2.5-flash
```
> **Catatan:** Jangan pernah men-commit file `.env` ke Git.

---

## 3. Tautan Model ML

Model klasifikasi kategori barang sudah disertakan di repositori ini dalam format `joblib`:

- **File Model (Lokal):** [`model_kategori_barang.joblib`](./model_kategori_barang.joblib)
- **Tautan Unduh Langsung (GitHub Raw):**  
  `https://github.com/DataForge-Asah/IstanaJaya-AI-Integration/raw/main/model_kategori_barang.joblib`
- **Halaman Repositori Model:**  
  `https://github.com/DataForge-Asah/IstanaJaya-AI-Integration/blob/main/model_kategori_barang.joblib`
- **Arsitektur & Performa:** `TfidfVectorizer(preprocessor=bersihkan_teks, analyzer="char_wb", ngram_range=(2, 5))` + `LogisticRegression(C=10.0, class_weight="balanced")` — 5-fold `StratifiedGroupKFold` Macro-F1 **99.24%** (lihat detail & batasan pada [`MODEL_NOTES.md`](./MODEL_NOTES.md) dan [`training_report_7_kategori.json`](./training_report_7_kategori.json)).

### Cara Memuat (*Load*) Model ML secara Programatis
Karena pipeline model menggunakan fungsi preprocessing custom [`bersihkan_teks`](./preprocessing.py), pastikan folder proyek ada di `sys.path` dan `preprocessing` ter-import sebelum memanggil `joblib.load()`:

```python
from pathlib import Path
import joblib
from preprocessing import bersihkan_teks  # Wajib di-import agar unpickle berhasil

model_path = Path("model_kategori_barang.joblib")
model = joblib.load(model_path)

probs = model.predict_proba(["BOLA LAMPU LED PHILIPS 12W"])[0]
best_idx = int(probs.argmax())
print("Kategori:", model.classes_[best_idx], "| Confidence:", round(float(probs[best_idx]), 4))
```

### Model Generative AI (Gemini)
- **Adapter:** [`gemini_ai.py`](./gemini_ai.py) menggunakan SDK resmi `google-genai`.
- **Model Default:** Dikonfigurasi via `GEMINI_MODEL` di `.env` (mis. `gemini-2.5-flash` atau `gemini-3.5-flash`).

---

## 4. Cara Menjalankan Aplikasi

### Menjalankan Server API AI (`http://127.0.0.1:8001`)
```bash
cd IstanaJaya_AI_Integration
.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8001 --reload
```

### Verifikasi Layanan & Endpoint
Buka terminal lain dan jalankan:
```bash
# Cek status kesehatan & model aktif
curl http://127.0.0.1:8001/health

# Tes klasifikasi kategori ML
curl -X POST http://127.0.0.1:8001/classify \
  -H "Content-Type: application/json" \
  -d '{"nama_barang":"BOLA LAMPU LED PHILIPS 12W"}'

# Tes generate deskripsi Gemini
curl -X POST http://127.0.0.1:8001/generate-description \
  -H "Content-Type: application/json" \
  -d '{"nama_barang":"BOLA LAMPU LED PHILIPS 12W","kategori":"Bola Lampu","satuan":"pcs"}'
```

Dokumentasi interaktif Swagger UI juga tersedia di `http://127.0.0.1:8001/docs` saat server berjalan.

### Menjalankan Unit Tests
```bash
cd IstanaJaya_AI_Integration
.venv/bin/python -m pytest -v
```
