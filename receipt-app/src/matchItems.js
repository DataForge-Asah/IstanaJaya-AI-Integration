// Pencocokan barang di faktur dengan barang yang sudah ada di stok.
// Tanpa library tambahan.
//
// Prinsip:
// 1. Kode model (misal ST-118, MB 282) adalah bukti terkuat.
// 2. Kemiripan nama memakai token (Dice coefficient).
// 3. Merek yang sama BUKAN bukti. "HANNOCHS MCB 06A" tidak boleh cocok dengan
//    "LAMPU HANNOCHS SUPRA 12W". Jika kedua nama punya token spesifikasi (berisi angka)
//    dan tidak ada satu pun yang sama, skor dipotong besar.
// 4. Hasil hanya SARAN. Pengguna tetap mengonfirmasi tiap baris di layar review.

const STOP = new Set(["PCS", "PC", "BUAH", "UNIT", "DAN", "DGN"]);
const UNIT_RE = /(\d)\s+(W|A|V|MM|CM|M|KG|GR|L|X|INCH|IN)\b/g;

export function normalize(s = "") {
  return String(s)
    .toUpperCase()
    .replace(/S\/K/g, "SK")
    .replace(/[^A-Z0-9.\/+\s-]/g, " ")
    .replace(UNIT_RE, "$1$2") // "5 W" -> "5W"
    .replace(/\s+/g, " ")
    .trim();
}

function tokens(s) {
  return normalize(s)
    .split(/[\s/+]+/)
    .map((t) => t.replace(/-/g, "").replace(/^\.+|\.+$/g, ""))
    .filter((t) => t && !STOP.has(t));
}

const compact = (s) => normalize(s).replace(/[^A-Z0-9]/g, "");
const hasDigit = (t) => /\d/.test(t);

export function scoreOne(scanned, stockName) {
  const A = new Set(tokens(scanned.name));
  const B = new Set(tokens(stockName));

  // 1) Kode model muncul di nama stok
  const mc = compact(scanned.model_code || "");
  if (mc.length >= 4 && hasDigit(mc) && (B.has(mc) || compact(stockName).includes(mc))) {
    return 0.95;
  }

  // 2) Kemiripan token
  let inter = 0;
  A.forEach((t) => {
    if (B.has(t)) inter += 1;
  });
  if (inter === 0) return 0;
  let score = (2 * inter) / (A.size + B.size);

  // 3) Spesifikasi (token berangka) yang sama sekali berbeda => kemungkinan barang lain
  const specA = [...A].filter(hasDigit);
  const specB = [...B].filter(hasDigit);
  if (specA.length && specB.length && !specA.some((t) => B.has(t))) {
    score *= 0.35;
  }
  return score;
}

export function findCandidates(scanned, stock, { limit = 3, min = 0.35 } = {}) {
  return stock
    .map((item) => ({ item, score: scoreOne(scanned, item.nama_barang) }))
    .filter((c) => c.score >= min)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit);
}

// Pilihan awal di layar review. Hanya terisi otomatis jika satu kandidat jelas unggul.
// Selain itu: kosong (pengguna harus memilih) atau "new" jika tidak ada kandidat sama sekali.
export function suggestDecision(candidates) {
  if (!candidates.length) return { type: "new", kode: "" };
  const [top, second] = candidates;
  if (top.score >= 0.8 && (!second || top.score - second.score >= 0.1)) {
    return { type: "match", kode: top.item.kode };
  }
  return { type: "", kode: "" };
}

// Pencarian manual oleh pengguna ("Cari barang lain").
export function searchStock(query, stock, limit = 5) {
  const q = normalize(query);
  if (q.length < 2) return [];
  const byScore = findCandidates({ name: query, model_code: "" }, stock, { limit, min: 0.2 }).map(
    (c) => c.item
  );
  const bySubstring = stock.filter((s) => normalize(s.nama_barang).includes(q));
  const seen = new Set();
  return [...bySubstring, ...byScore]
    .filter((s) => (seen.has(s.kode) ? false : (seen.add(s.kode), true)))
    .slice(0, limit);
}
