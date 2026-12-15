// Kategori yang sudah ada di dataset stok tim (inventaris_clean).
export const EXISTING_CATEGORIES = [
  "Bola Lampu",
  "Cat",
  "Kuas",
  "Kran Air",
  "Meteran",
  "Pipa",
  "Lem",
];

// USULAN tim, belum dikonfirmasi PIC. Faktur supplier listrik berisi barang yang
// tidak punya kategori di dataset. Konfirmasi dulu ke M. Nauval Rianda sebelum dipakai
// sebagai label model klasifikasi.
export const PROPOSED_CATEGORIES = [
  "Stop Kontak & Steker",
  "Kabel",
  "MCB/Pengaman",
  "Lainnya",
];

export const ALL_CATEGORIES = [...EXISTING_CATEGORIES, ...PROPOSED_CATEGORIES];
