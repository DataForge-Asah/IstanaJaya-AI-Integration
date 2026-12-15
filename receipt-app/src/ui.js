// Gaya bersama (inline style, sesuai pola kode yang sudah ada).
export const C = {
  ink: "#1d2b2a",
  mute: "#5d6b69",
  line: "#d9ddd8",
  bg: "#f5f6f3",
  card: "#ffffff",
  primary: "#12625d",
  warnBg: "#fff4d6",
  warnLine: "#e0b44c",
  errBg: "#fde8e6",
  errLine: "#d9534f",
  okBg: "#e3f3ea",
  okLine: "#4c9a6a",
};

export const page = {
  maxWidth: "520px",
  margin: "0 auto",
  padding: "16px",
  fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif",
  color: C.ink,
  lineHeight: 1.45,
};

export const button = (kind = "ghost", disabled = false) => ({
  padding: "11px 14px",
  borderRadius: "8px",
  fontSize: "15px",
  cursor: disabled ? "not-allowed" : "pointer",
  border: kind === "primary" ? "none" : `1px solid ${C.line}`,
  background: disabled ? "#c9d0cd" : kind === "primary" ? C.primary : C.card,
  color: kind === "primary" ? "#fff" : C.ink,
});

export const field = {
  width: "100%",
  boxSizing: "border-box",
  padding: "8px 10px",
  border: `1px solid ${C.line}`,
  borderRadius: "6px",
  fontSize: "15px",
  background: "#fff",
  color: C.ink,
};

export const notice = (kind) => {
  const map = {
    warn: [C.warnBg, C.warnLine],
    error: [C.errBg, C.errLine],
    ok: [C.okBg, C.okLine],
  };
  const [bg, line] = map[kind] || map.warn;
  return {
    background: bg,
    border: `1px solid ${line}`,
    borderRadius: "8px",
    padding: "10px 12px",
    fontSize: "14px",
    marginBottom: "10px",
  };
};

export const fmt = (n) => new Intl.NumberFormat("id-ID").format(Number(n) || 0);
