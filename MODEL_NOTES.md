# Catatan model Machine Learning 7 kategori — Istana Jaya

perintah Running program AI = 
.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8001 --reload

## Perubahan dataset

Dataset inventaris operasional tetap berisi 158 barang asli. Sheet `dataset_klasifikasi` sekarang berisi 182 baris untuk training: 158 data asli (termasuk satu produk Lem) dan 24 contoh augmentasi sintetis untuk kategori Lem. Contoh sintetis tersedia secara terpisah pada sheet `augmentasi_lem` dan diberi `sumber=augmentasi_sintetis`. Contoh ini bukan transaksi atau stok aktual toko.

Variasi sintetis Lem mencakup delapan keluarga teks: perekat pipa/PVC, lem serbaguna, lem kayu, lem instan, epoxy, silikon/sealant, lem tembak, serta lem kertas/kontak. Satu produk Lem asli yang berasal dari inventaris adalah `LEM PIPA TETES RUGLUE 60 GR`.

## Model

- Tujuh kelas: Bola Lampu, Cat, Kran Air, Kuas, Meteran, Pipa, dan Lem.
- Fitur: TF-IDF character n-gram (`char_wb`, n-gram 2–5).
- Klasifier: Logistic Regression dengan `class_weight=balanced`.
- Pemilihan nilai C: cross-validation lima lipatan `StratifiedGroupKFold`, menggunakan `grup_barang` agar variasi dalam keluarga produk tidak tersebar sembarangan antara train dan test.
- Preprocessing: fungsi asli Revania pada `preprocessing.py` dipertahankan.

## Batasan dan interpretasi

1. Kelas Lem hanya memiliki satu contoh inventaris asli. Dua puluh empat nama tambahan dibuat sebagai augmentasi sintetis berdasarkan keluarga produk perekat yang umum.
2. Karena sebagian besar contoh Lem adalah sintetis, skor cross-validation tidak boleh dipresentasikan sebagai bukti akurasi produksi atau validasi eksternal kelas Lem.
3. Kumpulkan nama produk Lem tambahan dari katalog/POS toko dan konfirmasi labelnya kepada PIC. Setelah tersedia, ganti atau lengkapi contoh sintetis dengan data nyata, lalu latih dan evaluasi ulang.
4. `confidence_score` Logistic Regression adalah skor probabilitas model, bukan jaminan kebenaran. Prediksi di bawah ambang 0.60 ditandai `needs_manual_review=true`.
5. Model hanya ditujukan untuk tujuh kategori inventaris yang ditentukan. Istilah di luar kategori dapat perlu diperiksa manual. Guard untuk kata `lemari` mencegahnya dipaksa menjadi kategori Lem; guard ini bukan kelas kedelapan.

## Contoh uji

- `LEM PIPA TETES RUGLUE 60 GR` → Lem
- `LEM FOX 300 GR` → Lem
- `FOX GLUE 250 ML` → Lem
- `PEREKAT KAYU 1 KG` → Lem
- `LEMARI PLASTIK 3 SUSUN` → Tidak Teridentifikasi / perlu pemeriksaan manual

Lihat `training_report_7_kategori.json` dan `evaluasi_cv_7_kategori_ringkasan.csv` untuk hasil cross-validation.