// -0.004 would print as "$-0.00": anything that rounds to zero is zero, and the sign goes before the $
export const money = (v) => {
  const r = Math.abs(v) < 0.005 ? 0 : v;
  return `${r < 0 ? "-" : ""}$${Math.abs(r).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
};

// $2.95T, $478.8B, $96.3M, $12.4K
export function compactMoney(v) {
  if (v == null) return null;
  const a = Math.abs(v);
  const sign = v < 0 ? "−" : "";
  for (const [n, s] of [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]]) {
    if (a >= n) return `${sign}$${(a / n).toFixed(a / n >= 100 ? 0 : 1)}${s}`;
  }
  return `${sign}$${a.toFixed(0)}`;
}

export function compactNumber(v) {
  if (v == null) return null;
  const a = Math.abs(v);
  for (const [n, s] of [[1e9, "B"], [1e6, "M"], [1e3, "K"]]) {
    if (a >= n) return `${(v / n).toFixed(a / n >= 100 ? 0 : 1)}${s}`;
  }
  return Math.round(v).toLocaleString("en-US");
}

export const pct = (v, digits = 1) => (v == null ? null : `${(v * 100).toFixed(digits)}%`);
export const signedPct = (v, digits = 1) =>
  v == null ? null : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v * 100).toFixed(digits)}%`;

// "2026-11-05" -> "Nov 5, 2026" (dates without a time are formatted in UTC so they don't shift a day)
export const fmtDate = (d, opts = { month: "short", day: "numeric", year: "numeric" }) =>
  new Date(d.length === 10 ? `${d}T00:00:00Z` : d).toLocaleDateString("en-US", {
    timeZone: d.length === 10 ? "UTC" : "America/New_York",
    ...opts,
  });

export function timeAgo(iso) {
  const s = (Date.now() - Date.parse(iso)) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 7 * 86400) return `${Math.floor(s / 86400)} d ago`;
  return fmtDate(iso);
}

// SEC names arrive as filed: "KOHLS Corp", "ABERCROMBIE & FITCH CO /DE/". Drop the state-of-incorporation tag and
// set all-caps names in title case, keeping short acronyms (IBM, AMD, AT&T) and suffixes like Inc., Corp. readable.
const KEEP_CAPS = /^(?:[A-Z]{1,3}|[A-Z]+&[A-Z]+|[A-Z]\.[A-Z.]+|(?=\w*\d)\w+)$/;
const BRANDS = { JPMORGAN: "JPMorgan", SPDR: "SPDR", ISHARES: "iShares", ELI: "Eli" }; // names title case gets wrong
const SMALL = new Set(["INC", "INC.", "CO", "CO.", "CORP", "CORP.", "LTD", "LTD.", "THE", "AND", "OF", "FOR", "NEW", "ONE", "TWO", "BIG", "WEB"]);
export function companyName(name) {
  if (!name) return name;
  const n = name.replace(/\s*\/[A-Z]{2,3}\/?\s*$/, "").trim();
  if (/[a-z]/.test(n.replace(/\b(Inc|Corp|Co|Ltd|Holdings|Group|Company)\b\.?/g, ""))) return n;
  return n
    .split(/(\s+)/)
    .map((w) => {
      if (BRANDS[w]) return BRANDS[w];
      if (/^\s+$/.test(w) || (KEEP_CAPS.test(w.replace(/[,.]$/, "")) && !SMALL.has(w.replace(/,$/, "")))) return w;
      return w.charAt(0) + w.slice(1).toLowerCase();
    })
    .join("");
}
