import { useEffect, useMemo, useState } from "react";
import { findCandidates, suggestDecision, searchStock } from "./matchItems";
import { isDuplicateInvoice, receiveStock } from "./api";
import { EXISTING_CATEGORIES, PROPOSED_CATEGORIES } from "./categories";
import { suggestCategory } from "./categorize";
import { C, button, field, fmt, notice } from "./ui";

const SOURCE_LABEL = {
  rule: "dari nama barang",
  stock: "dari barang mirip di stok",
  ai: "tebakan AI",
};

function buildRows(items, candidates, stock) {
  return items.map((it, i) => {
    const guess = suggestCategory(it, stock);
    return {
      id: i,
      skip: false,
      qty: it.qty,
      unit: it.unit || "PCS",
      decision: suggestDecision(candidates[i]),
      newName: it.name,
      category: guess.category,
      categorySource: guess.source, // kosong jika kategori dipilih/diubah manual
      extra: [], // barang stok yang dipilih lewat pencarian manual
      query: "",
    };
  });
}

function CategorySelect({ value, onChange }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} style={field}>
      <option value="">Pilih kategori…</option>
      <optgroup label="Kategori yang sudah ada">
        {EXISTING_CATEGORIES.map((c) => (
          <option key={c} value={c}>{c}</option>
        ))}
      </optgroup>
      <optgroup label="Usulan baru (belum dikonfirmasi pemilik toko)">
        {PROPOSED_CATEGORIES.map((c) => (
          <option key={c} value={c}>{c}</option>
        ))}
      </optgroup>
    </select>
  );
}

export default function ReviewItems({ data, stock, image, onDone, onBack }) {
  const [head, setHead] = useState({
    doc_type: data.doc_type,
    supplier: data.supplier,
    invoice_number: data.invoice_number,
    date: data.date,
  });
  const candidates = useMemo(
    () => data.items.map((it) => findCandidates(it, stock)),
    [data, stock]
  );
  const byKode = useMemo(() => new Map(stock.map((s) => [s.kode, s])), [stock]);
  const [rows, setRows] = useState(() => buildRows(data.items, candidates, stock));
  const [dup, setDup] = useState(false);
  const [force, setForce] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let off = false;
    setDup(false);
    setForce(false);
    isDuplicateInvoice(head.supplier, head.invoice_number).then((v) => {
      if (!off) setDup(v);
    });
    return () => {
      off = true;
    };
  }, [head.supplier, head.invoice_number]);

  const patchHead = (p) => setHead((h) => ({ ...h, ...p }));
  const patchRow = (i, p) => setRows((rs) => rs.map((r, k) => (k === i ? { ...r, ...p } : r)));

  const sumLines = data.items.reduce((a, it) => a + (it.line_total || 0), 0);
  const totalMismatch = data.printed_total > 0 && Math.abs(sumLines - data.printed_total) > 1;

  const active = rows.filter((r) => !r.skip);
  const problems = [];
  if (head.doc_type === "penjualan") {
    problems.push("Pengurangan stok dari struk penjualan belum didukung. Ubah jenis dokumen jika ini sebenarnya faktur pembelian.");
  } else if (head.doc_type !== "pembelian_supplier") {
    problems.push("Pilih jenis dokumen: faktur pembelian dari supplier.");
  }
  if (!active.length) problems.push("Tidak ada baris yang akan disimpan.");
  const undecided = active.filter((r) => !r.decision.type).length;
  if (undecided) problems.push(`${undecided} barang belum ditentukan: cocokkan dengan stok atau tambah sebagai barang baru.`);
  const badQty = active.filter((r) => !(Number(r.qty) > 0)).length;
  if (badQty) problems.push(`${badQty} barang punya qty kosong atau nol.`);
  const badNew = active.filter(
    (r) => r.decision.type === "new" && (!r.newName.trim() || !r.category)
  ).length;
  if (badNew) problems.push(`${badNew} barang baru perlu nama dan kategori.`);
  if (dup && !force) problems.push("Faktur ini sudah pernah disimpan. Centang konfirmasi di atas jika ingin menyimpan lagi.");

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const lines = active.map((r) => {
        const it = data.items[r.id];
        const base = {
          name: it.name,
          qty: Number(r.qty),
          unit: r.unit,
          unit_price: it.unit_price,
          discount_percent: it.discount_percent,
        };
        return r.decision.type === "match"
          ? { action: "match", kode: r.decision.kode, ...base }
          : { action: "new", ...base, name: r.newName.trim(), category: r.category, model_code: it.model_code };
      });
      const result = await receiveStock({
        supplier: head.supplier,
        invoice_number: head.invoice_number,
        date: head.date,
        force,
        lines,
      });
      onDone({ ...result, lines: lines.length, supplier: head.supplier, invoice_number: head.invoice_number });
    } catch (e) {
      if (e.message === "DUPLICATE") {
        setDup(true);
        setError("Faktur ini sudah pernah disimpan, jadi tidak disimpan lagi.");
      } else {
        setError(e.message || "Gagal menyimpan.");
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <h2 style={{ margin: "0 0 4px" }}>Periksa hasil scan</h2>
      <p style={{ margin: "0 0 12px", color: C.mute, fontSize: "14px" }}>
        Stok baru bertambah setelah kamu menekan Simpan ke stok. Cek tiap barang dengan fakturnya.
      </p>

      {image && (
        <details style={{ marginBottom: "12px" }}>
          <summary style={{ cursor: "pointer", fontSize: "14px" }}>Lihat foto faktur</summary>
          <img src={image.dataUrl} alt="Foto faktur" style={{ width: "100%", marginTop: "8px", borderRadius: "8px", border: `1px solid ${C.line}` }} />
        </details>
      )}

      {/* Data faktur */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px", marginBottom: "12px" }}>
        <label style={{ fontSize: "13px", color: C.mute }}>
          Supplier
          <input style={field} value={head.supplier} onChange={(e) => patchHead({ supplier: e.target.value })} />
        </label>
        <label style={{ fontSize: "13px", color: C.mute }}>
          Nomor faktur
          <input style={field} value={head.invoice_number} onChange={(e) => patchHead({ invoice_number: e.target.value })} />
        </label>
        <label style={{ fontSize: "13px", color: C.mute }}>
          Tanggal
          <input style={field} value={head.date} onChange={(e) => patchHead({ date: e.target.value })} />
        </label>
        <label style={{ fontSize: "13px", color: C.mute }}>
          Jenis dokumen
          <select style={field} value={head.doc_type} onChange={(e) => patchHead({ doc_type: e.target.value })}>
            <option value="pembelian_supplier">Faktur pembelian (stok bertambah)</option>
            <option value="penjualan">Struk penjualan</option>
            <option value="tidak_jelas">Belum jelas</option>
          </select>
        </label>
      </div>

      {!head.invoice_number.trim() && (
        <div style={notice("warn")}>
          Nomor faktur kosong, jadi aplikasi tidak bisa mendeteksi faktur yang discan dua kali. Isi nomornya jika terlihat di faktur.
        </div>
      )}
      {dup && (
        <div style={notice("warn")}>
          Faktur dari supplier ini dengan nomor yang sama sudah pernah disimpan.
          <label style={{ display: "block", marginTop: "6px" }}>
            <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} /> Simpan lagi, saya sudah memastikan ini bukan faktur yang sama
          </label>
        </div>
      )}
      {totalMismatch && (
        <div style={notice("warn")}>
          Jumlah semua baris (Rp {fmt(sumLines)}) berbeda dengan total di faktur (Rp {fmt(data.printed_total)}). Bisa karena pajak atau ongkir, bisa juga ada angka yang salah terbaca.
        </div>
      )}
      {!data.printed_total && (
        <div style={{ ...notice("warn"), background: "#f1f3f0", borderColor: C.line }}>
          Total faktur tidak terbaca, jadi jumlah baris tidak bisa dicek. Jumlah semua baris: Rp {fmt(sumLines)}.
        </div>
      )}

      {/* Baris barang */}
      {data.items.map((it, i) => {
        const r = rows[i];
        const cands = candidates[i];
        const options = [
          ...cands.map((c) => ({ item: c.item, score: c.score })),
          ...r.extra.filter((x) => !cands.some((c) => c.item.kode === x.kode)).map((x) => ({ item: x, score: null })),
        ];
        const picked = r.decision.type === "match" ? byKode.get(r.decision.kode) : null;
        const results = r.query.trim().length >= 2 ? searchStock(r.query, stock) : [];
        const selectValue = r.decision.type === "match" ? `m:${r.decision.kode}` : r.decision.type === "new" ? "new" : "";

        return (
          <div
            key={i}
            style={{
              border: `1px solid ${it.uncertain && !r.skip ? C.warnLine : C.line}`,
              borderRadius: "10px",
              padding: "12px",
              marginBottom: "10px",
              background: r.skip ? "#eceeea" : C.card,
              opacity: r.skip ? 0.6 : 1,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", gap: "8px" }}>
              <div>
                <strong>{it.name || "(tanpa nama)"}</strong>
                {it.model_code && (
                  <span style={{ marginLeft: "8px", fontSize: "12px", padding: "1px 6px", borderRadius: "10px", background: "#e8ecea" }}>
                    {it.model_code}
                  </span>
                )}
              </div>
              <label style={{ fontSize: "13px", whiteSpace: "nowrap" }}>
                <input type="checkbox" checked={r.skip} onChange={(e) => patchRow(i, { skip: e.target.checked })} /> Abaikan
              </label>
            </div>

            <div style={{ fontSize: "13px", color: C.mute, margin: "2px 0 8px" }}>
              Di faktur: {fmt(it.qty)} {it.unit} × Rp {fmt(it.unit_price)}
              {it.discount_percent > 0 ? ` − ${it.discount_percent}%` : ""} = Rp {fmt(it.line_total)}
            </div>

            {it.uncertain && <div style={{ ...notice("warn"), padding: "6px 10px" }}>AI kurang yakin dengan baris ini. Cek lagi dengan faktur.</div>}
            {it.handwritten_note && (
              <div style={{ ...notice("warn"), padding: "6px 10px" }}>
                Ada tulisan tangan: {it.handwritten_note}. Pastikan qty di bawah adalah jumlah yang benar-benar diterima.
              </div>
            )}

            {!r.skip && (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px", marginBottom: "8px" }}>
                  <label style={{ fontSize: "13px", color: C.mute }}>
                    Qty diterima
                    <input
                      type="number" min="0" step="any" inputMode="decimal" style={field}
                      value={r.qty} onChange={(e) => patchRow(i, { qty: e.target.value })}
                    />
                  </label>
                  <label style={{ fontSize: "13px", color: C.mute }}>
                    Satuan
                    <input style={field} value={r.unit} onChange={(e) => patchRow(i, { unit: e.target.value })} />
                  </label>
                </div>

                <label style={{ fontSize: "13px", color: C.mute }}>
                  Masuk ke barang
                  <select
                    style={field}
                    value={selectValue}
                    onChange={(e) => {
                      const v = e.target.value;
                      if (v === "") patchRow(i, { decision: { type: "", kode: "" } });
                      else if (v === "new") patchRow(i, { decision: { type: "new", kode: "" } });
                      else patchRow(i, { decision: { type: "match", kode: v.slice(2) } });
                    }}
                  >
                    <option value="">Pilih…</option>
                    {options.map(({ item, score }) => (
                      <option key={item.kode} value={`m:${item.kode}`}>
                        {item.nama_barang} (stok {fmt(item.qty)}){score ? ` · cocok ${Math.round(score * 100)}%` : ""}
                      </option>
                    ))}
                    <option value="new">Tambah sebagai barang baru</option>
                  </select>
                </label>

                {picked && Number(r.qty) > 0 && (
                  <div style={{ fontSize: "13px", marginTop: "6px" }}>
                    Stok {picked.nama_barang}: {fmt(picked.qty)} → <strong>{fmt(picked.qty + Number(r.qty))}</strong>
                  </div>
                )}

                {r.decision.type === "new" && (
                  <div style={{ marginTop: "8px", display: "grid", gap: "8px" }}>
                    <label style={{ fontSize: "13px", color: C.mute }}>
                      Nama barang baru
                      <input style={field} value={r.newName} onChange={(e) => patchRow(i, { newName: e.target.value })} />
                    </label>
                    <label style={{ fontSize: "13px", color: C.mute }}>
                      Kategori
                      <CategorySelect value={r.category} onChange={(v) => patchRow(i, { category: v, categorySource: "" })} />
                      {r.category && r.categorySource && (
                        <span style={{ display: "block", fontSize: "12px", color: C.mute, marginTop: "2px" }}>
                          Kategori otomatis ({SOURCE_LABEL[r.categorySource]}). Ubah jika kurang tepat.
                        </span>
                      )}
                    </label>
                  </div>
                )}

                <details style={{ marginTop: "8px" }}>
                  <summary style={{ cursor: "pointer", fontSize: "13px", color: C.mute }}>Cari barang lain di stok</summary>
                  <input
                    style={{ ...field, marginTop: "6px" }}
                    placeholder="Ketik nama atau kode barang"
                    value={r.query}
                    onChange={(e) => patchRow(i, { query: e.target.value })}
                  />
                  {results.map((s) => (
                    <button
                      key={s.kode}
                      type="button"
                      style={{ ...button("ghost"), display: "block", width: "100%", textAlign: "left", marginTop: "6px", padding: "8px 10px", fontSize: "14px" }}
                      onClick={() =>
                        patchRow(i, {
                          decision: { type: "match", kode: s.kode },
                          extra: r.extra.some((x) => x.kode === s.kode) ? r.extra : [...r.extra, s],
                          query: "",
                        })
                      }
                    >
                      {s.nama_barang} (stok {fmt(s.qty)})
                    </button>
                  ))}
                  {r.query.trim().length >= 2 && !results.length && (
                    <div style={{ fontSize: "13px", color: C.mute, marginTop: "6px" }}>Tidak ada barang yang cocok.</div>
                  )}
                </details>
              </>
            )}
          </div>
        );
      })}

      {error && <div style={notice("error")}>{error}</div>}
      {problems.length > 0 && (
        <ul style={{ ...notice("warn"), paddingLeft: "28px", margin: "0 0 10px" }}>
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}

      <div style={{ display: "flex", gap: "10px" }}>
        <button style={{ ...button("ghost"), flex: 1 }} onClick={onBack} disabled={saving}>
          Scan ulang
        </button>
        <button
          style={{ ...button("primary", saving || problems.length > 0), flex: 2 }}
          disabled={saving || problems.length > 0}
          onClick={save}
        >
          {saving ? "Menyimpan…" : "Simpan ke stok"}
        </button>
      </div>
    </div>
  );
}
