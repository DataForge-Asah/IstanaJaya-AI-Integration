// Lapisan API untuk fitur scan faktur -> stok.
//
// Dua mode:
// 1) Backend tim (disarankan). Isi VITE_API_URL di .env. Kontrak endpoint:
//      POST {API_URL}/receipts/extract   body: { image_base64, mime, text }  -> JSON hasil ekstraksi
//      GET  {API_URL}/stock              -> [{ kode, nama_barang, kategori, qty }]
//      GET  {API_URL}/receipts/exists?supplier=..&invoice_number=..  -> { exists: boolean }
//      POST {API_URL}/stock/receive      body: { supplier, invoice_number, date, force, lines: [...] }
//                                        -> 200 { updated, created } | 409 jika faktur sudah pernah disimpan
//    Backend yang memanggil Gemini (pakai SYSTEM_PROMPT dan RESPONSE_SCHEMA dari receiptPrompt.js),
//    jadi API key tidak pernah sampai ke browser. Pengecekan faktur ganda juga harus ditegakkan
//    di backend, bukan hanya di browser.
//
// 2) Mode demo (VITE_API_URL kosong). Stok dibaca dari src/data/stock.json dan perubahan
//    disimpan di localStorage browser. Untuk mencoba alur tanpa backend.
//    Ekstraksi memanggil Gemini langsung memakai VITE_GEMINI_API_KEY. HANYA UNTUK DEV LOKAL:
//    key itu akan terbaca di browser dan tidak boleh dipakai pada aplikasi yang di-deploy.

import baseStock from "./data/stock.json";
import { SYSTEM_PROMPT, RESPONSE_SCHEMA } from "./receiptPrompt";
import { ALL_CATEGORIES } from "./categories";

const API_URL = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
const DEV_GEMINI_KEY = import.meta.env.VITE_GEMINI_API_KEY;
const GEMINI_MODEL = "gemini-2.5-flash";

export const isDemoMode = !API_URL;

// ---------- Normalisasi hasil ekstraksi ----------

function toNumber(v) {
  if (typeof v === "number") return Number.isFinite(v) ? v : 0;
  let s = String(v ?? "").replace(/[^\d,.-]/g, "");
  if (!s) return 0;
  if (s.includes(",") && s.includes(".")) s = s.replace(/\./g, "").replace(",", ".");
  else if (s.includes(",")) s = s.replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
  const n = parseFloat(s);
  return Number.isFinite(n) ? n : 0;
}

export function normalizeExtraction(raw) {
  const items = Array.isArray(raw?.items) ? raw.items : [];
  return {
    doc_type: ["pembelian_supplier", "penjualan", "tidak_jelas"].includes(raw?.doc_type)
      ? raw.doc_type
      : "tidak_jelas",
    supplier: String(raw?.supplier ?? "").trim(),
    invoice_number: String(raw?.invoice_number ?? "").trim(),
    date: String(raw?.date ?? "").trim(),
    printed_total: toNumber(raw?.printed_total),
    items: items.map((it) => ({
      name: String(it?.name ?? "").trim(),
      model_code: String(it?.model_code ?? "").trim(),
      // Tebakan AI. Nilai di luar daftar kategori dibuang.
      category: ALL_CATEGORIES.includes(it?.category) ? it.category : "",
      qty: toNumber(it?.qty),
      unit: String(it?.unit ?? "").trim() || "PCS",
      unit_price: toNumber(it?.unit_price),
      discount_percent: toNumber(it?.discount_percent),
      line_total: toNumber(it?.line_total),
      handwritten_note: String(it?.handwritten_note ?? "").trim(),
      uncertain: Boolean(it?.uncertain),
    })),
  };
}

// ---------- Ekstraksi ----------

export async function extractReceipt({ base64, mime, text }) {
  if (API_URL) {
    const res = await fetch(`${API_URL}/receipts/extract`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image_base64: base64 || null, mime: mime || null, text: text || "" }),
    });
    if (!res.ok) throw new Error(`Backend menolak permintaan (${res.status}).`);
    return normalizeExtraction(await res.json());
  }

  if (!DEV_GEMINI_KEY) {
    throw new Error(
      "Belum ada backend maupun API key dev. Isi VITE_API_URL (backend) atau VITE_GEMINI_API_KEY (hanya dev lokal) di .env."
    );
  }

  const parts = [];
  if (base64) parts.push({ inline_data: { mime_type: mime, data: base64 } });
  if (text) parts.push({ text: `Teks dokumen:\n${text}` });
  parts.push({ text: "Ekstrak dokumen ini sesuai aturan." });

  const res = await fetch(
    `https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:generateContent?key=${DEV_GEMINI_KEY}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        system_instruction: { parts: [{ text: SYSTEM_PROMPT }] },
        contents: [{ parts }],
        generationConfig: {
          responseMimeType: "application/json",
          responseSchema: RESPONSE_SCHEMA,
          temperature: 0,
        },
      }),
    }
  );

  if (!res.ok) {
    if (res.status === 429) throw new Error("Terlalu banyak permintaan. Tunggu sebentar lalu coba lagi.");
    let detail = "";
    try {
      detail = (await res.json())?.error?.message || "";
    } catch {
      /* abaikan */
    }
    throw new Error(`Gemini error ${res.status}${detail ? `: ${detail}` : ""}`);
  }

  const data = await res.json();
  const rawText = data?.candidates?.[0]?.content?.parts?.[0]?.text;
  if (!rawText) throw new Error("AI tidak mengembalikan hasil. Coba foto ulang.");
  let parsed;
  try {
    parsed = JSON.parse(rawText.replace(/```json|```/g, "").trim());
  } catch {
    throw new Error("Hasil AI tidak bisa dibaca. Coba foto ulang dengan pencahayaan lebih baik.");
  }
  return normalizeExtraction(parsed);
}

// ---------- Mode demo: penyimpanan lokal ----------

const DEMO_KEY = "stock_demo_v1";
const emptyDemo = () => ({ delta: {}, added: [], receipts: [], log: [] });

function readDemo() {
  try {
    return JSON.parse(localStorage.getItem(DEMO_KEY)) || emptyDemo();
  } catch {
    return emptyDemo();
  }
}

function writeDemo(state) {
  try {
    localStorage.setItem(DEMO_KEY, JSON.stringify(state));
  } catch {
    /* penyimpanan penuh atau diblokir: abaikan di mode demo */
  }
}

export function resetDemoData() {
  try {
    localStorage.removeItem(DEMO_KEY);
  } catch {
    /* abaikan */
  }
}

const keyPart = (s) => String(s || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
const receiptKey = (supplier, invoice) => `${keyPart(supplier)}|${keyPart(invoice)}`;

// ---------- Stok ----------

export async function getStock() {
  if (API_URL) {
    const res = await fetch(`${API_URL}/stock`);
    if (!res.ok) throw new Error(`Gagal mengambil data stok (${res.status}).`);
    const list = await res.json();
    return list.map((s) => ({
      kode: String(s.kode),
      nama_barang: String(s.nama_barang),
      kategori: s.kategori || "",
      qty: Number(s.qty) || 0,
    }));
  }
  const s = readDemo();
  return [...baseStock, ...s.added].map((it) => ({
    ...it,
    qty: (Number(it.qty) || 0) + (s.delta[it.kode] || 0),
  }));
}

export async function isDuplicateInvoice(supplier, invoiceNumber) {
  if (!keyPart(invoiceNumber)) return false; // tanpa nomor faktur, tidak bisa dicek
  if (API_URL) {
    try {
      const q = new URLSearchParams({ supplier, invoice_number: invoiceNumber });
      const res = await fetch(`${API_URL}/receipts/exists?${q}`);
      if (!res.ok) return false;
      return Boolean((await res.json()).exists);
    } catch {
      return false;
    }
  }
  return readDemo().receipts.includes(receiptKey(supplier, invoiceNumber));
}

// payload: { supplier, invoice_number, date, force, lines: [
//   { action: "match", kode, name, qty, unit, unit_price, discount_percent } |
//   { action: "new", name, category, model_code, qty, unit, unit_price, discount_percent } ] }
export async function receiveStock(payload) {
  if (API_URL) {
    const res = await fetch(`${API_URL}/stock/receive`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.status === 409) throw new Error("DUPLICATE");
    if (!res.ok) throw new Error(`Gagal menyimpan ke stok (${res.status}).`);
    return res.json();
  }

  const s = readDemo();
  const key = receiptKey(payload.supplier, payload.invoice_number);
  if (keyPart(payload.invoice_number) && s.receipts.includes(key) && !payload.force) {
    throw new Error("DUPLICATE");
  }

  let updated = 0;
  let created = 0;
  for (const line of payload.lines) {
    let kode = line.kode;
    if (line.action === "new") {
      kode = `BARU-${String(s.added.length + 1).padStart(4, "0")}`;
      s.added.push({
        kode,
        nama_barang: line.name,
        kategori: line.category,
        unit: line.unit,
        qty: 0,
      });
      created += 1;
    } else {
      updated += 1;
    }
    s.delta[kode] = (s.delta[kode] || 0) + Number(line.qty);
    s.log.push({
      at: new Date().toISOString(),
      kode,
      qty_change: Number(line.qty),
      source: "scan_faktur",
      invoice: payload.invoice_number || "",
    });
  }
  if (keyPart(payload.invoice_number) && !s.receipts.includes(key)) s.receipts.push(key);
  writeDemo(s);
  return { updated, created };
}
