
"""Generative AI adapter for Istana Jaya Elektronik."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
).strip()

MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 1

logger = logging.getLogger("uvicorn.error")


# ============================================================
# CUSTOM ERRORS
# ============================================================

class GeminiConfigurationError(RuntimeError):
    """Raised when Gemini configuration is invalid."""


class GeminiGenerationError(RuntimeError):
    """Raised when Gemini cannot generate a description."""


DEFAULT_RECEIPT_CATEGORIES = [
    "Bola Lampu",
    "Cat",
    "Kuas",
    "Kran Air",
    "Meteran",
    "Pipa",
    "Lem",
    "Stop Kontak & Steker",
    "Kabel",
    "MCB/Pengaman",
    "Lainnya",
]

ALLOWED_IMAGE_MIMES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
}

MAX_RECEIPT_IMAGE_BYTES = 10 * 1024 * 1024


# ============================================================
# ERROR HANDLING
# ============================================================

def get_status_code(exc: Exception) -> int | None:
    """Extract HTTP status code from Gemini exceptions."""

    candidates = [
        getattr(exc, "code", None),
        getattr(exc, "status_code", None),
        getattr(getattr(exc, "response", None), "status_code", None),
    ]

    for value in candidates:
        try:
            code = int(value)
            if 100 <= code <= 599:
                return code
        except (TypeError, ValueError):
            continue

    return None


def is_retryable_error(exc: Exception) -> bool:
    """Identify temporary Gemini API errors."""

    status_code = get_status_code(exc)

    if status_code in (429, 500, 502, 503, 504):
        return True

    message = str(exc).upper()

    retryable_keywords = (
        "503",
        "UNAVAILABLE",
        "429",
        "RESOURCE_EXHAUSTED",
        "500",
        "502",
        "504",
        "INTERNAL",
        "DEADLINE_EXCEEDED",
        "SERVICE UNAVAILABLE",
        "TOO MANY REQUESTS",
    )

    return any(keyword in message for keyword in retryable_keywords)


def sanitize_error(exc: Exception, api_key: str) -> str:
    """Remove API credentials from error messages."""

    message = str(exc)

    if api_key:
        message = message.replace(api_key, "[API KEY DISEMBUNYIKAN]")

    return message


@lru_cache(maxsize=4)
def _get_cached_client(api_key: str) -> Any:
    from google import genai

    return genai.Client(api_key=api_key)


def _create_gemini_client() -> tuple[Any, str]:
    """Validate API configuration and initialize google-genai Client."""

    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise GeminiConfigurationError(
            "GEMINI_API_KEY belum diatur pada file .env."
        )

    if not GEMINI_MODEL:
        raise GeminiConfigurationError(
            "GEMINI_MODEL belum diatur pada file .env."
        )

    try:
        return _get_cached_client(api_key), api_key
    except ImportError:
        raise GeminiGenerationError(
            "Library google-genai belum terpasang. "
            "Jalankan pip install google-genai."
        ) from None
    except Exception as exc:
        logger.error(
            "Gemini initialization error [%s]: %s",
            type(exc).__name__,
            sanitize_error(exc, api_key),
        )
        raise GeminiGenerationError(
            "Gagal menginisialisasi layanan Gemini."
        ) from None


def _call_gemini_with_retry(
    api_key: str,
    invoke: Callable[[], str | None],
    *,
    operation: str,
    empty_message: str,
    failure_message: str,
) -> str:
    """Invoke Gemini with bounded retries and sanitized error logging."""

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            text = invoke()

            if not text or not text.strip():
                raise GeminiGenerationError(empty_message)

            logger.info(
                "Gemini %s succeeded. Model: %s",
                operation,
                GEMINI_MODEL,
            )

            return text.strip()

        except GeminiGenerationError:
            raise

        except Exception as exc:
            safe_message = sanitize_error(exc, api_key)
            retryable = is_retryable_error(exc)

            if retryable and attempt < MAX_ATTEMPTS:
                logger.warning(
                    "Gemini temporarily unavailable (%s). Attempt %s/%s. Error: %s",
                    operation,
                    attempt,
                    MAX_ATTEMPTS,
                    safe_message,
                )
                time.sleep(RETRY_DELAY_SECONDS)
                continue

            logger.error(
                "GEMINI API ERROR [%s] (%s): %s",
                type(exc).__name__,
                operation,
                safe_message,
            )

            if retryable:
                raise GeminiGenerationError(
                    "Layanan Gemini sedang sibuk atau mengalami "
                    "keterbatasan kuota. Silakan coba kembali."
                ) from None

            raise GeminiGenerationError(failure_message) from None

    raise GeminiGenerationError(failure_message)


def _to_number(value: Any) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = re.sub(r"[^\d,.-]", "", str(value or ""))
    if not text:
        return 0.0
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    elif re.match(r"^\d{1,3}(\.\d{3})+$", text):
        text = text.replace(".", "")
    try:
        return float(text)
    except ValueError:
        return 0.0


def _build_receipt_prompt_and_schema(categories: list[str]) -> tuple[str, dict[str, Any]]:
    category_list = ", ".join(categories)
    system_prompt = f"""Kamu adalah AI pembaca faktur dan struk untuk toko elektronik, perlengkapan kelistrikan, dan perlengkapan bangunan.
Baca dokumen pada gambar atau teks, lalu ekstrak SETIAP baris barang apa adanya.

Aturan umum:
- Foto bisa miring atau terputar. Baca sesuai arah tulisan.
- Salin "name" persis seperti tertulis di dokumen. Jangan menerjemahkan, memperbaiki, atau memperluas singkatan (contoh: tetap "S/K", jangan diubah jadi "stop kontak").
- "model_code" adalah kode model/seri yang ada di nama barang (contoh: ST-118, SC-38, MB 282, 6100, 06A). Jika tidak ada, isi "".
- "qty" berupa angka. "unit" adalah satuan yang tertulis di kolom jumlah barang (PCS, ROL, METER, DUS, SET, dll). Jika satuan tidak tertulis, isi "PCS".
- "unit_price" adalah harga satuan sebagaimana tercetak, SEBELUM diskon. Angka saja, tanpa titik, koma, atau simbol.
- "discount_percent" adalah diskon dalam persen pada baris itu. Isi 0 jika kolom diskon kosong.
- "line_total" adalah angka pada kolom jumlah/total baris sebagaimana tercetak (biasanya sudah sesudah diskon). Salin saja, jangan dihitung sendiri.
- "category" adalah kategori barang, pilih TEPAT SATU dari daftar: {category_list}. Tentukan dari jenis barangnya (contoh: "S/K" dan steker -> Stop Kontak & Steker; MCB dan sekring -> MCB/Pengaman; kabel -> Kabel). Pilih "Lainnya" jika tidak cocok dengan kategori mana pun. Jangan membuat kategori baru.
- Abaikan kolom nomor urut dan "Pack No". Jangan masukkan PPN, pajak, ongkir, biaya admin, subtotal, atau total sebagai barang.
- "printed_total" adalah total akhir faktur yang tercetak. Isi 0 jika tidak terbaca jelas.

Tulisan tangan dan coretan:
- Faktur sering berisi centang, lingkaran, coretan, atau angka tulisan tangan. Jangan mengubah nilai tercetak berdasarkan tulisan tangan.
- Jika sebuah baris punya tulisan tangan atau coretan, jelaskan singkat apa yang terlihat di "handwritten_note" (contoh: "ada angka tulisan tangan 12 di dekat qty"). Jika tidak ada, isi "".

Ketidakpastian:
- Jika ada angka atau nama yang tidak terbaca jelas, tetap isi sebaik mungkin dan set "uncertain": true pada baris itu. Jangan mengarang.

Dokumen & Asal Struk (PENTING untuk kalkulasi stok):
- Nama toko kita adalah "Istana Jaya" / "Istana Jaya Elektronik".
- "doc_type":
  * "penjualan" jika struk/nota BERASAL DARI TOKO kita (header/penerbit bertuliskan Istana Jaya atau struk kasir penjualan kepada pembeli/pelanggan) -> artinya barang KELUAR dari toko (stok berkurang).
  * "pembelian_supplier" jika faktur/nota BERASAL DARI LUAR TOKO (diterbitkan oleh pemasok/distributor/toko lain kepada Istana Jaya atau toko kita sebagai pembeli) -> artinya barang MASUK ke toko (stok bertambah).
  * "tidak_jelas" hanya jika benar-benar tidak bisa ditentukan siapa penerbit struknya.
- "supplier": nama toko/pemasok yang MENERBITKAN dokumen (bukan penerima).
- "invoice_number": nomor faktur/struk. Isi "" jika tidak terbaca jelas.
- "date": tanggal dokumen, format YYYY-MM-DD jika bisa, jika tidak salin apa adanya.

Kembalikan HANYA JSON valid sesuai schema."""

    schema = {
        "type": "OBJECT",
        "properties": {
            "doc_type": {"type": "STRING", "enum": ["pembelian_supplier", "penjualan", "tidak_jelas"]},
            "supplier": {"type": "STRING"},
            "invoice_number": {"type": "STRING"},
            "date": {"type": "STRING"},
            "printed_total": {"type": "NUMBER"},
            "items": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "name": {"type": "STRING"},
                        "model_code": {"type": "STRING"},
                        "category": {"type": "STRING", "enum": categories},
                        "qty": {"type": "NUMBER"},
                        "unit": {"type": "STRING"},
                        "unit_price": {"type": "NUMBER"},
                        "discount_percent": {"type": "NUMBER"},
                        "line_total": {"type": "NUMBER"},
                        "handwritten_note": {"type": "STRING"},
                        "uncertain": {"type": "BOOLEAN"},
                    },
                    "required": [
                        "name",
                        "model_code",
                        "category",
                        "qty",
                        "unit",
                        "unit_price",
                        "discount_percent",
                        "line_total",
                        "handwritten_note",
                        "uncertain",
                    ],
                },
            },
        },
        "required": ["doc_type", "supplier", "invoice_number", "date", "printed_total", "items"],
    }

    return system_prompt, schema


# ============================================================
# PRODUCT DESCRIPTION GENERATION
# ============================================================

def generate_deskripsi_barang(
    nama_barang: str,
    merek: str | None = None,
    kategori: str | None = None,
    tipe: str | None = None,
    harga: int | None = None,
) -> str:
    """
    Generate one Indonesian product-description paragraph.

    Avoids inventing unsupported product specifications.
    """

    if not nama_barang or not nama_barang.strip():
        raise GeminiGenerationError(
            "Nama barang tidak boleh kosong."
        )

    client, api_key = _create_gemini_client()

    prompt = f"""
Anda adalah asisten informasi produk Toko Istana Jaya Elektronik.

Buat SATU paragraf deskripsi produk dalam bahasa Indonesia.
Gunakan bahasa yang natural, profesional, jelas, dan informatif.

DATA PRODUK:
Nama barang: {nama_barang.strip()}
Merek: {merek or 'Tidak diberikan'}
Kategori: {kategori or 'Tidak diberikan'}
Tipe: {tipe or 'Tidak diberikan'}

ATURAN:
1. Jelaskan fungsi produk berdasarkan informasi yang tersedia.
2. Jangan mengarang ukuran, bahan, voltase, daya, kapasitas,
   sertifikasi, garansi, atau spesifikasi teknis.
3. Jika spesifikasi tidak tersedia, sarankan konfirmasi kepada pemasok.
4. Jangan mencantumkan harga.
5. Hindari klaim promosi yang tidak terbukti.
6. Maksimal 80 kata.
7. Hanya keluarkan satu paragraf tanpa judul, bullet, atau markdown.
"""

    from google.genai import types

    desc_config = types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_budget=0),
    ) if "2.5" in GEMINI_MODEL else None

    return _call_gemini_with_retry(
        api_key,
        lambda: getattr(
            client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=desc_config,
            ),
            "text",
            None,
        ),
        operation="description",
        empty_message="Gemini tidak mengembalikan teks deskripsi.",
        failure_message=(
            "Gemini gagal menghasilkan deskripsi. "
            "Periksa API Key, nama model, dan konfigurasi layanan."
        ),
    )


# ============================================================
# RECEIPT / INVOICE EXTRACTION (VISION + TEXT)
# ============================================================

def extract_receipt_with_gemini(
    *,
    image_base64: str | None = None,
    mime_type: str | None = None,
    text: str | None = None,
    categories: list[str] | None = None,
) -> dict[str, Any]:
    """Extract structured invoice/receipt items from image and/or text via Gemini."""

    clean_text = (text or "").strip()
    clean_b64 = (image_base64 or "").strip()

    if not clean_b64 and not clean_text:
        raise ValueError("Foto faktur atau teks faktur wajib diisi.")

    image_bytes: bytes | None = None
    clean_mime = (mime_type or "image/jpeg").strip().lower()

    if clean_b64:
        if clean_b64.startswith("data:") and "," in clean_b64:
            header, clean_b64 = clean_b64.split(",", 1)
            if ";" in header and ":" in header:
                clean_mime = header.split(":", 1)[1].split(";", 1)[0].strip().lower()

        if clean_mime == "image/jpg":
            clean_mime = "image/jpeg"

        if clean_mime not in ALLOWED_IMAGE_MIMES:
            raise ValueError(
                f"Format gambar tidak didukung ({clean_mime}). Gunakan JPEG, PNG, atau WEBP."
            )

        try:
            image_bytes = base64.b64decode(clean_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Data gambar base64 tidak valid.") from exc

        if not image_bytes:
            raise ValueError("Data gambar kosong.")

        if len(image_bytes) > MAX_RECEIPT_IMAGE_BYTES:
            raise ValueError("Ukuran gambar melebihi batas maksimal 10 MB.")

    active_categories = list(DEFAULT_RECEIPT_CATEGORIES)
    if categories:
        for cat in categories:
            c = str(cat).strip()
            if c and c not in active_categories:
                active_categories.append(c)

    client, api_key = _create_gemini_client()
    from google.genai import types

    system_prompt, response_schema = _build_receipt_prompt_and_schema(active_categories)

    parts: list[Any] = []
    if image_bytes is not None:
        parts.append(types.Part.from_bytes(data=image_bytes, mime_type=clean_mime))
    if clean_text:
        parts.append(f"Teks dokumen:\n{clean_text}")
    parts.append("Ekstrak dokumen ini sesuai aturan.")

    config_kwargs: dict[str, Any] = {
        "system_instruction": system_prompt,
        "response_mime_type": "application/json",
        "response_schema": response_schema,
        "temperature": 0,
    }
    if "2.5" in GEMINI_MODEL:
        config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)

    config = types.GenerateContentConfig(**config_kwargs)

    raw_text = _call_gemini_with_retry(
        api_key,
        lambda: getattr(
            client.models.generate_content(
                model=GEMINI_MODEL,
                contents=parts,
                config=config,
            ),
            "text",
            None,
        ),
        operation="receipt-extraction",
        empty_message="AI tidak mengembalikan hasil. Coba foto ulang.",
        failure_message="Gemini gagal membaca faktur. Periksa koneksi dan konfigurasi layanan.",
    )

    cleaned_json = re.sub(r"```json|```", "", raw_text).strip()
    try:
        parsed = json.loads(cleaned_json)
    except json.JSONDecodeError as exc:
        raise GeminiGenerationError(
            "Hasil AI tidak bisa dibaca sebagai JSON. Coba foto ulang dengan pencahayaan lebih baik."
        ) from exc

    if not isinstance(parsed, dict):
        raise GeminiGenerationError("Format respons ekstraksi faktur tidak valid.")

    doc_type = parsed.get("doc_type")
    if doc_type not in ("pembelian_supplier", "penjualan", "tidak_jelas"):
        doc_type = "tidak_jelas"

    supplier_name = str(parsed.get("supplier") or "").strip()
    if doc_type == "tidak_jelas" and "istana jaya" in supplier_name.lower():
        doc_type = "penjualan"

    if doc_type == "penjualan":
        receipt_origin = "dalam_toko"
        stock_direction = "OUT"
    elif doc_type == "pembelian_supplier":
        receipt_origin = "luar_toko"
        stock_direction = "IN"
    else:
        receipt_origin = "tidak_jelas"
        stock_direction = "UNKNOWN"

    allowed_cat_set = set(active_categories)
    normalized_items: list[dict[str, Any]] = []
    total_qty = 0.0
    for item in parsed.get("items") or []:
        if not isinstance(item, dict):
            continue
        raw_cat = str(item.get("category") or "").strip()
        qty_val = _to_number(item.get("qty"))
        total_qty += qty_val
        normalized_items.append({
            "name": str(item.get("name") or "").strip(),
            "model_code": str(item.get("model_code") or "").strip(),
            "category": raw_cat if raw_cat in allowed_cat_set else "",
            "qty": qty_val,
            "unit": str(item.get("unit") or "").strip() or "PCS",
            "unit_price": _to_number(item.get("unit_price")),
            "discount_percent": _to_number(item.get("discount_percent")),
            "line_total": _to_number(item.get("line_total")),
            "handwritten_note": str(item.get("handwritten_note") or "").strip(),
            "uncertain": bool(item.get("uncertain")),
        })

    return {
        "doc_type": doc_type,
        "receipt_origin": receipt_origin,
        "stock_direction": stock_direction,
        "supplier": supplier_name,
        "invoice_number": str(parsed.get("invoice_number") or "").strip(),
        "date": str(parsed.get("date") or "").strip(),
        "printed_total": _to_number(parsed.get("printed_total")),
        "total_qty": round(total_qty, 2) if total_qty % 1 else int(total_qty),
        "items": normalized_items,
        "model_name": GEMINI_MODEL,
    }
