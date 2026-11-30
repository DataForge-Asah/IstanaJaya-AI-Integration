# Catatan file Nadia

Paket ini menyertakan dua bentuk file Nadia:

1. `source_nadia/gemini_ai_original.py` — salinan kode asli dari ZIP Nadia, disimpan tanpa perubahan sebagai arsip sumber.
2. `gemini_ai.py` — versi yang telah disesuaikan untuk dipanggil oleh FastAPI bersama model klasifikasi Revania.

`app.py` menggunakan fungsi `generate_deskripsi_barang` dari `gemini_ai.py` pada root, bukan file arsip di `source_nadia/`.

File `.env` asli dari ZIP Nadia tidak disertakan demi keamanan. Gunakan `.env.example` sebagai template.
