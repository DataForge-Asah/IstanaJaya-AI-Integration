"""Unified AI service for Istana Jaya.

Endpoints:
- GET  /health
- POST /classify
- POST /generate-description

ML classification: Revania's seven-category model.
Generative AI: Nadia's Gemini implementation.

The Gemini model name is imported from gemini_ai.py so the health
endpoint and generation endpoint always report/use the same model.
"""

from __future__ import annotations

import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Values in this project's .env take precedence over stale
# environment variables from a previously activated terminal.
load_dotenv(BASE_DIR / ".env", override=True)

MODEL_PATH = BASE_DIR / "model_kategori_barang.joblib"
MODEL_NAME = "tfidf-char-ngram-logistic-regression-revania-7kelas"

EXPECTED_CLASSES = {
    "Bola Lampu",
    "Cat",
    "Kran Air",
    "Kuas",
    "Meteran",
    "Pipa",
    "Lem",
}

OUT_OF_SCOPE_TERMS = {"lemari"}

# Required by Revania's serialized sklearn pipeline.
from preprocessing import bersihkan_teks  # noqa: E402

# Single source of truth for the Gemini model and adapter.
import gemini_ai  # noqa: E402
from gemini_ai import (  # noqa: E402
    GEMINI_MODEL,
    GeminiConfigurationError,
    GeminiGenerationError,
)


# ============================================================
# 2. FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="Istana Jaya Unified AI Service",
    version="1.2.0",
    description=(
        "Unified AI service for Istana Jaya Inventory Management. "
        "Combines Revania's seven-category ML classification "
        "and Nadia's Gemini generative AI."
    ),
)


# ============================================================
# 3. REQUEST SCHEMAS
# ============================================================

class ClassifyRequest(BaseModel):
    nama_barang: str = Field(min_length=2, max_length=150)


class GenerateDescriptionRequest(BaseModel):
    nama_barang: str = Field(min_length=2, max_length=150)
    kategori: str | None = Field(default=None, max_length=100)
    harga: int | None = Field(default=None, ge=0)
    satuan: str | None = Field(default=None, max_length=30)
    merek: str | None = Field(default=None, max_length=100)
    tipe: str | None = Field(default=None, max_length=100)


class ExtractReceiptRequest(BaseModel):
    image_base64: str | None = Field(default=None, max_length=15_000_000)
    mime: str | None = Field(default=None, max_length=50)
    text: str | None = Field(default=None, max_length=50_000)
    categories: list[str] | None = Field(default=None, max_length=100)


# ============================================================
# 4. MACHINE LEARNING MODEL
# ============================================================

@lru_cache(maxsize=1)
def get_ml_model():
    """Load the saved seven-category sklearn model once."""

    if not MODEL_PATH.is_file():
        raise RuntimeError(
            f"File model tidak ditemukan: {MODEL_PATH.name}. "
            "Letakkan model_kategori_barang.joblib "
            "di folder yang sama dengan app.py."
        )

    try:
        import joblib
        model = joblib.load(MODEL_PATH)
    except Exception as exc:
        raise RuntimeError(
            "Model klasifikasi gagal dimuat. "
            "Periksa instalasi scikit-learn dan joblib "
            "sesuai requirements.txt."
        ) from exc

    model_classes = set(map(str, getattr(model, "classes_", [])))

    if model_classes != EXPECTED_CLASSES:
        raise RuntimeError(
            "Model harus memiliki tepat tujuh kelas: "
            "Bola Lampu, Cat, Kran Air, Kuas, Meteran, Pipa, dan Lem. "
            f"Kelas pada file model: {sorted(model_classes)}"
        )

    return model


# ============================================================
# 5. OUT-OF-SCOPE DETECTION
# ============================================================

def detect_out_of_scope_term(name: str) -> str | None:
    """Prevent known out-of-scope terms being forced into a class."""

    cleaned_name = bersihkan_teks(name) or ""
    tokens = set(re.findall(r"[a-z0-9]+", cleaned_name))

    for term in OUT_OF_SCOPE_TERMS:
        if term in tokens:
            return term

    return None


# ============================================================
# 6. HEALTH CHECK
# ============================================================

@app.get("/health")
def health() -> dict[str, Any]:
    """Report service status and the actual configured Gemini model."""

    return {
        "status": "ok",
        "service": "istana-jaya-ai",
        "version": app.version,
        "ml_model_file_present": MODEL_PATH.is_file(),
        "gemini_api_key_configured": bool(
            os.getenv("GEMINI_API_KEY", "").strip()
        ),
        "ml_model_name": MODEL_NAME,
        # Imported from gemini_ai.py: same value used for generation.
        "generative_model_name": GEMINI_MODEL,
    }


# ============================================================
# 7. ENDPOINT: PRODUCT CLASSIFICATION
# ============================================================

@app.post("/classify")
def classify(payload: ClassifyRequest) -> dict[str, Any]:
    nama_barang = payload.nama_barang.strip()

    if not nama_barang:
        raise HTTPException(
            status_code=422,
            detail="Nama barang tidak boleh kosong.",
        )

    # Do not force known out-of-scope items into supported categories.
    out_of_scope_term = detect_out_of_scope_term(nama_barang)

    if out_of_scope_term is not None:
        return {
            "predicted_category": "Tidak Teridentifikasi",
            "confidence_score": None,
            "model_name": MODEL_NAME,
            "classification_method": "out_of_scope_guard",
            "needs_manual_review": True,
            "classification_note": (
                "Nama barang mengandung istilah di luar "
                "tujuh kategori inventaris. "
                "Periksa dan pilih kategori secara manual."
            ),
        }

    try:
        model = get_ml_model()
        probabilities = model.predict_proba([nama_barang])[0]
        best_index = int(probabilities.argmax())

        predicted_category = str(model.classes_[best_index])
        confidence = round(float(probabilities[best_index]), 4)

    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=(
                "Terjadi kesalahan saat model klasifikasi "
                "memproses nama barang."
            ),
        ) from exc

    return {
        "predicted_category": predicted_category,
        "confidence_score": confidence,
        "model_name": MODEL_NAME,
        "classification_method": "tfidf_logistic_regression_7kelas",
        # Logistic Regression probability is an indicator, not a guarantee.
        "needs_manual_review": confidence < 0.60,
    }


# ============================================================
# 8. ENDPOINT: GENERATIVE AI PRODUCT DESCRIPTION
# ============================================================

@app.post("/generate-description")
def generate_description(
    payload: GenerateDescriptionRequest,
) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail=(
                "GEMINI_API_KEY belum diatur "
                "pada file .env layanan AI."
            ),
        )

    nama_barang = payload.nama_barang.strip()

    if not nama_barang:
        raise HTTPException(
            status_code=422,
            detail="Nama barang tidak boleh kosong.",
        )

    try:
        description = gemini_ai.generate_deskripsi_barang(
            nama_barang=nama_barang,
            merek=payload.merek,
            kategori=payload.kategori,
            tipe=payload.tipe or payload.satuan,
            harga=payload.harga,
        )

    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except GeminiGenerationError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        # Keep internal exception details out of the API response.
        raise HTTPException(
            status_code=502,
            detail=(
                "Generative AI gagal menghasilkan deskripsi. "
                "Periksa koneksi dan konfigurasi Gemini."
            ),
        ) from exc

    if not description or not description.strip():
        raise HTTPException(
            status_code=502,
            detail="Generative AI mengembalikan deskripsi kosong.",
        )

    return {
        "deskripsi": description.strip(),
        # Same imported setting used by gemini_ai.py for the API call.
        "model_name": GEMINI_MODEL,
    }


# ============================================================
# 9. ENDPOINT: RECEIPT / INVOICE EXTRACTION (GEMINI VISION)
# ============================================================

@app.post("/extract-receipt")
def extract_receipt(
    payload: ExtractReceiptRequest,
) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail=(
                "GEMINI_API_KEY belum diatur "
                "pada file .env layanan AI."
            ),
        )

    if not (payload.image_base64 and payload.image_base64.strip()) and not (
        payload.text and payload.text.strip()
    ):
        raise HTTPException(
            status_code=422,
            detail="Foto faktur atau teks faktur wajib diisi.",
        )

    try:
        return gemini_ai.extract_receipt_with_gemini(
            image_base64=payload.image_base64,
            mime_type=payload.mime,
            text=payload.text,
            categories=payload.categories,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except GeminiGenerationError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Generative AI gagal membaca faktur. "
                "Periksa koneksi dan konfigurasi Gemini."
            ),
        ) from exc


# ============================================================
# 10. END OF UNIFIED AI SERVICE
# ============================================================
if __name__ == "__main__":
    import gradio as gr
    import uvicorn

    with gr.Blocks(title="Istana Jaya AI Service") as demo:
        gr.Markdown("# Istana Jaya AI Service\nStatus: **Running** (`POST /extract-receipt`, `GET /health`).")

    mounted_app = gr.mount_gradio_app(app, demo, path="/ui")
    uvicorn.run(mounted_app, host="0.0.0.0", port=int(os.getenv("PORT", "7860")))
