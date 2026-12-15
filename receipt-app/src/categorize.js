// Menebak kategori barang dari faktur secara otomatis. Hasilnya hanya SARAN:
// pengguna tetap bisa mengubahnya di dropdown kategori.
//
// Urutan sumber (dari yang paling bisa dipercaya):
// 1) "rule"  : kata kunci pada nama barang. Kata kunci yang muncul paling awal menang,
//              karena di nama barang kata benda utama biasanya di depan
//              ("LEM PIPA" = Lem, "KUAS CAT" = Kuas, "PIPA LISTRIK" = Pipa).
// 2) "stock" : kemiripan nama dengan barang di stok yang sudah punya kategori.
// 3) "ai"    : tebakan AI yang ikut keluar saat faktur dibaca.
// Jika semuanya gagal, kategori dikosongkan dan pengguna memilih sendiri.

import { ALL_CATEGORIES } from "./categories";
import { normalize, findCandidates } from "./matchItems";

// Urutan array = prioritas jika dua kata kunci muncul di posisi yang sama.
const RULES = [
  ["Lem", [/\bLEM\b/, /\bGLUE\b/, /\bRUGLUE\b/]],
  ["Kuas", [/\bKUAS\b/, /\bROLLER\b/, /\bROL CAT\b/]],
  ["Meteran", [/\bMETERAN\b/, /\bMETER GULUNG\b/]],
  ["Kran Air", [/\bKRAN\b/, /\bKERAN\b/, /\bFAUCET\b/]],
  ["Bola Lampu", [/\bBOLA LAMPU\b/, /\bLAMPU\b/, /\bBOHLAM\b/, /\bLED\b/]],
  ["MCB/Pengaman", [/\bMCB\b/, /\bMCCB\b/, /\bSEKRING\b/, /\bSIKRING\b/, /\bPENGAMAN\b/, /\bELCB\b/]],
  ["Kabel", [/\bKABEL\b/, /\bKBL\b/, /\bNYM\b/, /\bNYA\b/, /\bNYYHY\b/, /\bKABEL ROL\b/]],
  ["Stop Kontak & Steker", [/\bSK\b/, /\bSTOP KONTAK\b/, /\bSTEKER\b/, /\bSTECKER\b/, /\bCOLOKAN\b/, /\bTERMINAL\b/]],
  ["Pipa", [/\bPIPA\b/, /\bPVC\b/]],
  ["Cat", [/\bCAT\b/, /\bPLAMUR\b/, /\bTHINNER\b/, /\bPELITUR\b/]],
];

function byRule(name) {
  const text = normalize(name);
  let best = null;
  for (const [category, patterns] of RULES) {
    for (const re of patterns) {
      const m = re.exec(text);
      if (m && (best === null || m.index < best.index)) best = { category, index: m.index };
    }
  }
  return best ? best.category : "";
}

function byStock(item, stock) {
  const [top] = findCandidates(item, stock, { limit: 1, min: 0.6 });
  return top?.item.kategori || "";
}

// item: baris hasil ekstraksi ({ name, model_code, category? }). stock: [{ nama_barang, kategori }].
// Mengembalikan { category, source } dengan source: "rule" | "stock" | "ai" | "".
export function suggestCategory(item, stock = []) {
  const rule = byRule(item.name);
  if (rule) return { category: rule, source: "rule" };

  const fromStock = byStock(item, stock);
  if (fromStock && ALL_CATEGORIES.includes(fromStock)) return { category: fromStock, source: "stock" };

  if (item.category && ALL_CATEGORIES.includes(item.category)) {
    return { category: item.category, source: "ai" };
  }
  return { category: "", source: "" };
}
