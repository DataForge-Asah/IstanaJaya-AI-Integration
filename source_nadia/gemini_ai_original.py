
import os
from google import genai
from dotenv import load_dotenv

# Membaca API Key dari .env
load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

def generate_deskripsi_barang(
    nama_barang,
    merek,
    kategori,
    tipe
):
    prompt = f"""
    Anda adalah asisten informasi produk
    pada Toko Istana Jaya Elektronik.

    Buatkan deskripsi produk berdasarkan
    informasi berikut:

    Nama Barang: {nama_barang}
    Merek: {merek}
    Kategori: {kategori}
    Tipe: {tipe}

    Ketentuan:
    1. Gunakan bahasa Indonesia yang baik.
    2. Buat deskripsi produk secara informatif.
    3. Jelaskan fungsi dan kegunaan barang.
    4. Jangan mengarang spesifikasi teknis
       yang tidak diberikan.
    5. Jika informasi tidak tersedia,
       nyatakan bahwa informasi perlu dikonfirmasi.
    6. Buat deskripsi dalam satu paragraf.
    """

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )

        return response.text

    except Exception as e:
        return f"Gagal menghasilkan deskripsi: {str(e)}"
