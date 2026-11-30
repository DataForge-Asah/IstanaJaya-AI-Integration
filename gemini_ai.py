
"""Generative AI adapter for Istana Jaya Elektronik."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv

# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash"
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

    Uses Gemini 3.5 Flash.
    Avoids inventing unsupported product specifications.
    """

    # --------------------------------------------------------
    # 1. Validate configuration
    # --------------------------------------------------------

    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise GeminiConfigurationError(
            "GEMINI_API_KEY belum diatur pada file .env."
        )

    if not GEMINI_MODEL:
        raise GeminiConfigurationError(
            "GEMINI_MODEL belum diatur pada file .env."
        )

    if not nama_barang or not nama_barang.strip():
        raise GeminiGenerationError(
            "Nama barang tidak boleh kosong."
        )

    # --------------------------------------------------------
    # 2. Initialize Gemini client
    # --------------------------------------------------------

    try:
        from google import genai

        client = genai.Client(api_key=api_key)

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

    # --------------------------------------------------------
    # 3. Prepare optimized prompt
    # --------------------------------------------------------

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

    # --------------------------------------------------------
    # 4. Generate description with limited retry
    # --------------------------------------------------------

    for attempt in range(1, MAX_ATTEMPTS + 1):

        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
            )

            generated_text = getattr(response, "text", None)

            if not generated_text or not generated_text.strip():
                raise GeminiGenerationError(
                    "Gemini tidak mengembalikan teks deskripsi."
                )

            logger.info(
                "Gemini description generated successfully. "
                "Model: %s",
                GEMINI_MODEL,
            )

            return generated_text.strip()

        except GeminiGenerationError:
            raise

        except Exception as exc:

            safe_message = sanitize_error(exc, api_key)

            retryable = is_retryable_error(exc)

            # Retry only temporary errors, once.
            if retryable and attempt < MAX_ATTEMPTS:

                logger.warning(
                    "Gemini temporarily unavailable. "
                    "Attempt %s/%s. Error: %s",
                    attempt,
                    MAX_ATTEMPTS,
                    safe_message,
                )

                time.sleep(RETRY_DELAY_SECONDS)
                continue

            # Log final error without exposing API credentials.
            logger.error(
                "GEMINI API ERROR [%s]: %s",
                type(exc).__name__,
                safe_message,
            )

            if retryable:
                raise GeminiGenerationError(
                    "Layanan Gemini sedang sibuk atau mengalami "
                    "keterbatasan kuota. Silakan coba kembali."
                ) from None

            raise GeminiGenerationError(
                "Gemini gagal menghasilkan deskripsi. "
                "Periksa API Key, nama model, dan konfigurasi layanan."
            ) from None

    raise GeminiGenerationError(
        "Gemini gagal menghasilkan deskripsi."
    )
