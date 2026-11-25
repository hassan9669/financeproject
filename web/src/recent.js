// Remembers the last 6 stocks opened, in this browser only. The stock page calls remember() once the company is
// confirmed real, so a mistyped ticker never lands in the list. Listeners hear "recent-change" with the new list.

const KEY = "recent";
const EVENT = "recent-change";

export function readRecent() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((t) => typeof t === "string") : [];
  } catch {
    return [];
  }
}

export function remember(ticker) {
  const next = [ticker, ...readRecent().filter((t) => t !== ticker)].slice(0, 6);
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // kept for this visit only
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: next }));
}
