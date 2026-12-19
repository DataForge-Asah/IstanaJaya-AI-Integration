# Digitalisasi Pencatatan dan Pemantauan Stok Barang — AI Service

**Toko Istana Jaya Elektronik** · Tim **DataForge** (ID Tim **A26-CS182**) · Asah 2026 (Dicoding x GoTo)

## 1. Latar belakang dan masalah UMKM

Toko Istana Jaya Elektronik (Jl. Rama Setia No. 116, Lampaseh Kota, Banda Aceh) menjual perlengkapan elektronik rumah tangga, perlengkapan kelistrikan, bola lampu, serta perlengkapan bangunan dan pertukangan.

**Masalah prioritas:** pencatatan stok masih manual. Setiap pelanggan menanyakan ketersediaan barang, karyawan harus memeriksa rak dan gudang satu per satu. Satu kali pengecekan memakan sekitar **5 sampai 10 menit**, sehingga waktu kerja terbuang, ada risiko salah catat, dan pelayanan lebih lambat.

## 2. Scan faktur ke stok (`POST /extract-receipt`)

### 2.1 Alur
1. **Ambil dokumen:** foto faktur supplier/penjualan lewat kamera ponsel atau webcam, unggah dari galeri, atau tempel teks faktur. Gambar bisa diputar.
2. **Analisis:** gambar dikompres (sisi terpanjang maksimal 2000 px) lalu dikirim ke layanan AI (`/extract-receipt`) melalui proxy backend Laravel.
3. **Periksa:** pengguna memeriksa tiap baris, mencocokkan dengan barang di stok atau menambahkannya sebagai barang baru, dan memperbaiki jumlah serta kategori.
4. **Simpan:** stok bertambah (untuk faktur pembelian) atau berkurang (untuk struk penjualan). Layar akhir menampilkan jumlah barang yang diperbarui dan barang baru yang dibuat.

### 2.2 Cara kerja
- **Pembacaan:** model `gemini-2.5-flash` dengan keluaran JSON terstruktur dan `temperature: 0`. Tiap baris menghasilkan nama barang (disalin apa adanya), kode model, tebakan kategori, jumlah, satuan, harga satuan, diskon, total baris, catatan tulisan tangan, dan penanda `uncertain`. Instruksi AI melarang mengubah angka tercetak berdasarkan coretan dan melarang mengarang angka yang tidak terbaca.
- **Pencocokan dengan stok:** kode model yang sama dianggap bukti terkuat, selain itu memakai kemiripan kata (Dice coefficient). Merek yang sama bukan bukti: bila kedua nama punya token berangka (mis. `12W`, `06A`) dan tidak ada yang sama, skor dipotong. Pilihan otomatis hanya terisi bila satu kandidat jelas unggul (skor minimal 0,8 dan selisih minimal 0,1).
- **Saran kategori:** (1) aturan kata kunci pada nama barang, (2) kemiripan dengan barang di stok, (3) tebakan model ML / AI. Hanya saran, pengguna tetap bisa mengubahnya.

### 2.3 Pengaman sebelum menyimpan
- Jumlah harus lebih dari nol, barang baru wajib punya nama dan kategori.
- **Deteksi faktur ganda** berdasarkan supplier dan nomor faktur, dengan centang konfirmasi untuk menyimpan ulang.
- Peringatan bila jumlah semua baris berbeda lebih dari Rp 1 dengan total tercetak.
- Baris yang diragukan AI dan baris bertulisan tangan diberi peringatan (`needs_manual_review`).

## 3. Model AI

### 3.1 Masalah yang diselesaikan model
Model **menebak kategori barang dari nama barang** (contoh: `KUAS 3 XCELLENT` menjadi **Kuas**). Tujuannya agar saat barang baru ditambahkan, kategori terisi otomatis dan seragam sehingga pencatatan lebih cepat dan data lebih rapi. Model ini fitur pendukung: masalah utama toko (pengecekan stok yang lama) diselesaikan oleh aplikasi pencatatan stok, bukan oleh model ini.

### 3.2 Sumber data, library, dan layanan yang digunakan

| Item | Jenis | Sumber / keterangan |
|---|---|---|
| Data stok toko | Data primer | Layar sistem kasir Mega Software milik toko, difoto 23 November 2026 lalu diketik ulang oleh tim Data Science. Izin pemakaian dari pemilik/PIC toko. Tidak ada data pelanggan |
| Gemini API (`gemini-2.5-flash`) | API proprietary | Google. Dipakai untuk membaca faktur (`/extract-receipt`) dan membuat deskripsi produk (`gemini_ai.py`) |
| `google-genai` | Library Python (Generative AI) | PyPI, SDK resmi untuk Gemini API |
| `python-dotenv` | Library Python | PyPI, membaca `GEMINI_API_KEY` dari `.env` |
| scikit-learn, pandas, numpy, matplotlib, joblib | Library Python (pelatihan & inferensi model) | PyPI, versi di `requirements.txt` |
| FastAPI & Uvicorn | Library Python (REST API layanan AI) | PyPI, versi di `requirements.txt` |
| React 18, React DOM 18, Vite 6 | Frontend Web | Terintegrasi di `Istana_Jaya_Inventory_Frontend_React` (deploy di Vercel) |
| Laravel 13, PHP 8.4, MySQL 8.0 | Backend API & Database | Berjalan sebagai container terpisah bersama layanan AI di AWS EC2 |
| Docker & Docker Compose | Alat container | Dipakai pada deployment produksi 24/7 di AWS EC2 (bagian 4) |

### 3.3 Preprocessing dan pembagian data

**Pembersihan teks** (`preprocessing.py`, fungsi `bersihkan_teks`), karena nama barang ditulis tidak seragam:
1. Huruf diubah menjadi huruf kecil.
2. Tanda kutip `"` diubah menjadi `inch`.
3. Koma desimal diubah menjadi titik (`4,6` menjadi `4.6`).
4. Simbol yang tidak diperlukan dibuang.
5. Angka dan satuan dipisah (`5kg` menjadi `5 kg`).
6. Spasi berlebih dirapikan.

**Teks menjadi angka:** TF-IDF berbasis karakter (n-gram 2 sampai 5 huruf, `analyzer="char_wb"`), sehingga salah ketik kecil dan singkatan tetap bisa dikenali.

**Pembagian data:** 5-fold *Stratified Group Cross-Validation* (`StratifiedGroupKFold`, `random_state=42`) per `grup_barang`. Barang kembar atau sangat mirip selalu berada di sisi yang sama (latih atau uji) agar tidak terjadi kebocoran data. Cross-validation dipilih karena data hanya 157 baris, sehingga satu kali pembagian latih dan uji menghasilkan angka yang tidak stabil. Pada tiap lipatan, TF-IDF hanya dipelajari dari data latih.

**Metrik:** Accuracy, Precision, Recall, dan F1-Score (rata-rata makro), dirata-rata dari 5 lipatan.

### 3.4 Keseimbangan kelas
Distribusi `dataset_klasifikasi` (157 barang):

| Kategori | Jumlah |
|---|---|
| Cat | 36 |
| Kuas | 34 |
| Kran Air | 34 |
| Bola Lampu | 19 |
| Meteran | 17 |
| Pipa | 17 |

Kelas terbanyak sekitar 2,1 kali kelas tersedikit, jadi ketimpangannya ringan. **Penanganan:** `class_weight="balanced"` pada Logistic Regression dan Linear SVM, serta F1-Score rata-rata makro sebagai metrik utama agar semua kelas dinilai adil.

### 3.5 Perbandingan model

Tiga model dibandingkan dengan data, preprocessing, pembagian data, dan metrik yang sama. Hasil rata-rata 5 lipatan pada skenario normal:

| Model | Accuracy | Precision | Recall | F1-Score |
|---|---|---|---|---|
| **Logistic Regression** (terpilih) | 1.000 | 1.000 | 1.000 | 1.000 |
| Linear SVM | 1.000 | 1.000 | 1.000 | 1.000 |
| Naive Bayes | 1.000 | 1.000 | 1.000 | 1.000 |

Ketiganya diuji lagi dengan dua skenario yang lebih sulit (F1-Score):

| Model | Normal | Typo | Tanpa kata kategori |
|---|---|---|---|
| Logistic Regression | 1.000 | 0.986 | 0.973 |
| Linear SVM | 1.000 | 0.995 | 0.977 |
| Naive Bayes | 1.000 | 0.991 | 0.936 |

**Alasan memilih Logistic Regression:**
- Selisihnya dengan Linear SVM sangat kecil (F1 0,973 dibanding 0,977 pada tes tersulit), sementara Naive Bayes paling lemah.
- Logistic Regression dapat memberi **tingkat keyakinan** (`predict_proba`) untuk setiap tebakan, yang dipakai untuk menandai tebakan yang kurang yakin (`needs_manual_review`).
- Model sederhana, cepat, dan mudah dijelaskan.

### 3.6 Peningkatan kinerja model (penyetelan hyperparameter)

Pengaturan terbaik: n-gram `(2, 5)` dan `C = 100`, menaikkan F1 pada skenario tersulit dari `0.973` menjadi `0.982`. Model final dilatih ulang dengan seluruh data memakai pengaturan ini dan disimpan sebagai `model_kategori_barang.joblib`.

### 3.7 Pengujian pada data uji

Setiap lipatan cross-validation menguji model pada data yang tidak dipakai untuk melatihnya. Hasil rata-rata F1-Score: **1.000** (normal), **0.986** (typo), dan **0.973 sampai 0.982** (tanpa kata kategori).

### 3.8 REST API layanan AI

Layanan AI dibangun dengan **FastAPI** dan berjalan di port `8001`. Endpoint utama:
- `GET /health` — cek status service, ketersediaan model `.joblib`, dan konfigurasi `GEMINI_API_KEY`.
- `POST /classify` — klasifikasi kategori barang dari nama barang.
- `POST /generate-description` — generate deskripsi produk menggunakan Gemini API.
- `POST /extract-receipt` — ekstraksi item faktur/struk dari gambar atau teks menggunakan Gemini Vision.

### 3.9 Fitur Generative AI

Fitur ini memakai **Google Gemini API** (`gemini-2.5-flash`) melalui SDK `google-genai` dan `python-dotenv`. Kunci API dibaca dari variabel lingkungan `GEMINI_API_KEY` dan tidak pernah ditulis di kode atau di-commit ke GitHub.

### 3.10 Keterbatasan model
- Hanya mengenal kategori yang ada di data latih. Barang di luar itu tetap diberi salah satu kategori yang ada dengan tingkat keyakinan rendah, sehingga hasil model hanya dianggap **saran** yang bisa diubah pengguna.
- Data latih sekitar 157–158 barang, sehingga hasil belum tentu sama untuk barang yang jauh berbeda.
- Model tidak memprediksi jumlah stok atau permintaan dan tidak menggantikan pengecekan stok fisik.

---

## 4. Setup Environment, Menjalankan Lokal, & Deployment Produksi

### 4.1 Menjalankan Secara Lokal
```bash
cd IstanaJaya_AI_Integration
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Isi GEMINI_API_KEY dan GEMINI_MODEL=gemini-2.5-flash di .env

# Jalankan server FastAPI
.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8001 --reload

# Jalankan unit & integration tests
.venv/bin/python -m pytest -v
```

### 4.2 Deployment Produksi (AWS EC2 Docker Compose — 24/7 Live)
Service AI berjalan 24/7 menggunakan `Dockerfile` (`python:3.13-slim`, `--workers 1`, port `8001`) di **AWS EC2** bersama container Backend Laravel, MySQL 8.0, dan Caddy HTTPS dalam satu jaringan Docker Compose (`http://ai:8001`).

**Environment Variables Produksi:**
- `PORT=8001`
- `GEMINI_API_KEY=<GEMINI_API_KEY>`
- `GEMINI_MODEL=gemini-2.5-flash`

### 4.3 Tautan Model ML (`model_kategori_barang.joblib`)
- **Tautan Unduh Model (Google Drive):** `<ISI_LINK_GOOGLE_DRIVE_MODEL_ML>`
- **Akses Penilai:** Pastikan folder/file Google Drive tersebut sudah diberikan akses *Viewer/Download* ke akun **`capstone@student.devacademy.id`**.
- **Cara Memuat Model:** Simpan file `model_kategori_barang.joblib` di root folder `IstanaJaya_AI_Integration/` (sejajar dengan `app.py`), lalu jalankan `app.py` — model akan otomatis dimuat oleh `joblib.load()`.
