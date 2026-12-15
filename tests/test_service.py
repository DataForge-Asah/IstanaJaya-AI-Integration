from fastapi.testclient import TestClient

from app import app, get_ml_model

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_model_contains_seven_inventory_categories():
    expected = {"Bola Lampu", "Cat", "Kran Air", "Kuas", "Meteran", "Pipa", "Lem"}
    assert set(map(str, get_ml_model().classes_)) == expected


def test_classify_known_products_in_all_seven_categories():
    samples = {
        "BOLA LAMPU LED PHILIPS 12 W": "Bola Lampu",
        "CAT TEMBOK AVIAN 5 KG": "Cat",
        "KRAN AIR PVC 1/2": "Kran Air",
        "KUAS CAT RB 2 INCH": "Kuas",
        "METERAN 5 M": "Meteran",
        "PIPA PVC 3/4": "Pipa",
        "LEM FOX 300 GR": "Lem",
    }
    for name, expected_category in samples.items():
        response = client.post("/classify", json={"nama_barang": name})
        assert response.status_code == 200, (name, response.text)
        data = response.json()
        assert data["predicted_category"] == expected_category, (name, data)
        assert data["classification_method"] == "tfidf_logistic_regression_7kelas"
        assert 0 <= data["confidence_score"] <= 1


def test_lem_variants_are_predicted_by_ml_model():
    for item_name in [
        "LEM PIPA TETES RUGLUE 60 GR",
        "LEM FOX 300 GR",
        "LEM PIPA PVC 100 GR",
        "FOX GLUE 250 ML",
        "PEREKAT KAYU 1 KG",
        "LEM TEMBAK STICK 7 MM",
    ]:
        response = client.post("/classify", json={"nama_barang": item_name})
        assert response.status_code == 200
        data = response.json()
        assert data["predicted_category"] == "Lem"
        assert data["classification_method"] == "tfidf_logistic_regression_7kelas"
        assert data["confidence_score"] is not None


def test_lemari_is_flagged_for_manual_review_not_classified_as_lem():
    response = client.post("/classify", json={"nama_barang": "LEMARI PLASTIK 3 SUSUN"})
    assert response.status_code == 200
    data = response.json()
    assert data["predicted_category"] == "Tidak Teridentifikasi"
    assert data["needs_manual_review"] is True
    assert data["classification_method"] == "out_of_scope_guard"


def test_classify_rejects_short_name():
    response = client.post("/classify", json={"nama_barang": "A"})
    assert response.status_code == 422


def test_generate_description_requires_api_key_when_missing(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    response = client.post(
        "/generate-description",
        json={"nama_barang": "LAMPU LED 12W", "kategori": "Bola Lampu"},
    )
    assert response.status_code == 503


def test_generate_description_returns_laravel_contract(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    import gemini_ai

    monkeypatch.setattr(
        gemini_ai,
        "generate_deskripsi_barang",
        lambda **kwargs: "Lampu LED untuk penerangan. Detail spesifikasi perlu dikonfirmasi.",
    )
    response = client.post(
        "/generate-description",
        json={
            "nama_barang": "LAMPU LED 12W",
            "kategori": "Bola Lampu",
            "harga": 35000,
            "satuan": "pcs",
        },
    )
    assert response.status_code == 200
    assert response.json()["deskripsi"].startswith("Lampu LED")
    assert response.json()["model_name"] == gemini_ai.GEMINI_MODEL


def test_extract_receipt_requires_api_key_when_missing(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    response = client.post(
        "/extract-receipt",
        json={"text": "BOLA LAMPU LED 12W 5 PCS"},
    )
    assert response.status_code == 503


def test_extract_receipt_requires_image_or_text(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    response = client.post("/extract-receipt", json={"text": "   "})
    assert response.status_code == 422


def test_extract_receipt_rejects_invalid_base64(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    response = client.post(
        "/extract-receipt",
        json={"image_base64": "not-valid-base64!!!", "mime": "image/jpeg"},
    )
    assert response.status_code == 422


def test_extract_receipt_returns_structured_contract(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    import gemini_ai

    monkeypatch.setattr(
        gemini_ai,
        "extract_receipt_with_gemini",
        lambda **kwargs: {
            "doc_type": "pembelian_supplier",
            "receipt_origin": "luar_toko",
            "stock_direction": "IN",
            "supplier": "Makmur Jaya Listrik",
            "invoice_number": "INV-2026-001",
            "date": "2026-12-14",
            "printed_total": 150000,
            "total_qty": 10,
            "model_name": gemini_ai.GEMINI_MODEL,
            "items": [
                {
                    "name": "BOLA LAMPU LED 12W",
                    "model_code": "12W",
                    "category": "Bola Lampu",
                    "qty": 10,
                    "unit": "PCS",
                    "unit_price": 15000,
                    "discount_percent": 0,
                    "line_total": 150000,
                    "handwritten_note": "",
                    "uncertain": False,
                }
            ],
        },
    )

    response = client.post(
        "/extract-receipt",
        json={"text": "Faktur Makmur Jaya INV-2026-001\nBOLA LAMPU LED 12W 10 PCS 15000"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["doc_type"] == "pembelian_supplier"
    assert data["receipt_origin"] == "luar_toko"
    assert data["stock_direction"] == "IN"
    assert data["total_qty"] == 10
    assert data["invoice_number"] == "INV-2026-001"
    assert len(data["items"]) == 1
    assert data["items"][0]["category"] == "Bola Lampu"
