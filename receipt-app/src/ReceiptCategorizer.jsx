import { useCallback, useEffect, useRef, useState } from "react";
import { prepareFromDataUrl, prepareFromFile, rotateImage } from "./imageUtils";
import { extractReceipt, getStock, isDemoMode, resetDemoData } from "./api";
import ReviewItems from "./ReviewItems";
import { C, button, field, notice, page } from "./ui";

// Alur: capture (foto/unggah) -> review (periksa & cocokkan) -> done.
export default function ReceiptCategorizer() {
  const [stage, setStage] = useState("capture");
  const [image, setImage] = useState(null); // { dataUrl, base64, mime }
  const [receiptText, setReceiptText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [extraction, setExtraction] = useState(null);
  const [stock, setStock] = useState([]);
  const [result, setResult] = useState(null);

  const [showCamera, setShowCamera] = useState(false);
  const [cameraError, setCameraError] = useState("");
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);

  const galleryRef = useRef(null);
  const mobileRef = useRef(null);
  const videoRef = useRef(null);
  const canvasRef = useRef(null);

  // Webcam (laptop). Dimulai dan dihentikan oleh effect supaya tidak bocor.
  useEffect(() => {
    if (!showCamera) return undefined;
    let cancelled = false;
    let stream = null;
    (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1080 } },
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        if (videoRef.current) videoRef.current.srcObject = stream;
      } catch (err) {
        console.error(err);
        if (!cancelled) setCameraError("Kamera tidak bisa dibuka. Pastikan izin kamera sudah diberikan.");
      }
    })();
    return () => {
      cancelled = true;
      if (stream) stream.getTracks().forEach((t) => t.stop());
    };
  }, [showCamera]);

  const openWebcam = () => {
    setCameraError("");
    setShowCamera(true);
  };
  const closeWebcam = () => {
    setShowCamera(false);
    setCameraError("");
  };

  const handleFile = async (file) => {
    if (!file) return;
    setError("");
    try {
      setImage(await prepareFromFile(file));
    } catch (e) {
      setError(e.message);
    }
  };

  const capturePhoto = useCallback(async () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || !video.videoWidth) return;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    try {
      setImage(await prepareFromDataUrl(canvas.toDataURL("image/jpeg", 0.92)));
      setShowCamera(false);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  const rotate = async () => {
    if (!image) return;
    try {
      setImage(await rotateImage(image, 90));
    } catch (e) {
      setError(e.message);
    }
  };

  const resetAll = () => {
    setStage("capture");
    setImage(null);
    setReceiptText("");
    setExtraction(null);
    setResult(null);
    setError("");
  };

  const analyze = async () => {
    if (!image && !receiptText.trim()) {
      setError("Foto faktur atau tempel teksnya dulu.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [data, stockList] = await Promise.all([
        extractReceipt({ base64: image?.base64, mime: image?.mime, text: receiptText.trim() }),
        getStock(),
      ]);
      if (!data.items.length) {
        setError("Tidak ada barang yang terbaca. Coba foto lebih dekat dan tegak, tanpa bayangan.");
        return;
      }
      setExtraction(data);
      setStock(stockList);
      setStage("review");
    } catch (e) {
      console.error(e);
      setError(e.message || "Gagal membaca faktur.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={page}>
      <h2 style={{ margin: "0 0 4px" }}>Scan faktur ke stok</h2>

      {isDemoMode && (
        <div style={{ ...notice("warn"), marginTop: "8px" }}>
          Mode demo: stok disimpan di browser ini saja, bukan di database toko.{" "}
          <button
            style={{ ...button("ghost"), padding: "2px 8px", fontSize: "12px" }}
            onClick={() => {
              resetDemoData();
              resetAll();
            }}
          >
            Reset data demo
          </button>
        </div>
      )}

      {error && <div style={notice("error")}>{error}</div>}

      {stage === "capture" && (
        <>
          <p style={{ margin: "0 0 12px", color: C.mute, fontSize: "14px" }}>
            Foto faktur dari supplier. Letakkan di tempat rata, pastikan semua kolom terlihat dan tidak ada bayangan.
          </p>

          {!showCamera && !image && (
            <div style={{ display: "flex", gap: "10px", marginBottom: "12px" }}>
              <button style={{ ...button("ghost"), flex: 1 }} onClick={() => galleryRef.current.click()}>
                Pilih dari galeri
              </button>
              <input
                ref={galleryRef} type="file" accept="image/*" style={{ display: "none" }}
                onChange={(e) => handleFile(e.target.files[0])}
              />
              {isMobile ? (
                <>
                  <button style={{ ...button("ghost"), flex: 1 }} onClick={() => mobileRef.current.click()}>
                    Foto faktur
                  </button>
                  <input
                    ref={mobileRef} type="file" accept="image/*" capture="environment" style={{ display: "none" }}
                    onChange={(e) => handleFile(e.target.files[0])}
                  />
                </>
              ) : (
                <button style={{ ...button("ghost"), flex: 1 }} onClick={openWebcam}>
                  Foto faktur
                </button>
              )}
            </div>
          )}

          {showCamera && (
            <div style={{ marginBottom: "12px" }}>
              {cameraError ? (
                <div style={notice("error")}>{cameraError}</div>
              ) : (
                <video ref={videoRef} autoPlay playsInline muted style={{ width: "100%", borderRadius: "8px", background: "#000" }} />
              )}
              <canvas ref={canvasRef} style={{ display: "none" }} />
              <div style={{ display: "flex", gap: "10px", marginTop: "8px" }}>
                {!cameraError && (
                  <button style={{ ...button("primary"), flex: 1 }} onClick={capturePhoto}>
                    Ambil foto
                  </button>
                )}
                <button style={{ ...button("ghost"), flex: 1 }} onClick={closeWebcam}>
                  Batal
                </button>
              </div>
            </div>
          )}

          {image && !showCamera && (
            <div style={{ marginBottom: "12px" }}>
              <img src={image.dataUrl} alt="Foto faktur" style={{ width: "100%", borderRadius: "8px", border: `1px solid ${C.line}` }} />
              <div style={{ display: "flex", gap: "8px", marginTop: "8px" }}>
                <button style={button("ghost")} onClick={rotate}>Putar 90°</button>
                <button style={button("ghost")} onClick={() => setImage(null)}>Ganti foto</button>
              </div>
              <div style={{ fontSize: "13px", color: C.mute, marginTop: "6px" }}>
                Putar sampai tulisan terbaca tegak. Hasil AI lebih akurat dengan foto yang tegak.
              </div>
            </div>
          )}

          {!showCamera && (
            <>
              <details style={{ marginBottom: "12px" }}>
                <summary style={{ cursor: "pointer", fontSize: "14px", color: C.mute }}>Atau tempel teks faktur</summary>
                <textarea
                  value={receiptText}
                  onChange={(e) => setReceiptText(e.target.value)}
                  placeholder="Tempel teks faktur di sini"
                  style={{ ...field, minHeight: "100px", marginTop: "6px" }}
                />
              </details>
              <button
                style={{ ...button("primary", loading), width: "100%" }}
                disabled={loading}
                onClick={analyze}
              >
                {loading ? "Membaca faktur…" : "Baca faktur"}
              </button>
            </>
          )}
        </>
      )}

      {stage === "review" && extraction && (
        <ReviewItems
          data={extraction}
          stock={stock}
          image={image}
          onBack={() => setStage("capture")}
          onDone={(r) => {
            setResult(r);
            setStage("done");
          }}
        />
      )}

      {stage === "done" && result && (
        <div>
          <div style={notice("ok")}>
            Stok tersimpan: {result.updated} barang ditambah jumlahnya, {result.created} barang baru dibuat.
            {result.invoice_number ? ` Faktur ${result.invoice_number}.` : ""}
          </div>
          <button style={{ ...button("primary"), width: "100%" }} onClick={resetAll}>
            Scan faktur lain
          </button>
        </div>
      )}
    </div>
  );
}
