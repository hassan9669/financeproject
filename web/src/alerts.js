import { useSyncExternalStore } from "react";

// Alert rules, saved in this browser (there are no accounts yet). One shared store, so the masthead menu, the stock
// page panel and the background checker always agree.

const KEY = "alerts";
const listeners = new Set();
let cache = null;

function read() {
  if (cache) return cache;
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    cache = Array.isArray(v) ? v : [];
  } catch {
    cache = [];
  }
  return cache;
}

function write(next) {
  cache = next;
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // kept for this visit only
  }
  listeners.forEach((l) => l());
}

// another tab changed the rules
window.addEventListener("storage", (e) => {
  if (e.key === KEY) {
    cache = null;
    listeners.forEach((l) => l());
  }
});

const subscribe = (l) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

export const KINDS = {
  above: { label: "Price rises above", needs: "price" },
  below: { label: "Price falls below", needs: "price" },
  out68: { label: "Price leaves today's 68% range" },
  out95: { label: "Price leaves today's 95% range" },
  earnings: { label: "Earnings within", needs: "days" },
};

export function describe(a) {
  if (a.kind === "above" || a.kind === "below") return `${KINDS[a.kind].label} $${Number(a.value).toFixed(2)}`;
  if (a.kind === "earnings") return `Earnings within ${a.value} day${a.value === 1 ? "" : "s"}`;
  return KINDS[a.kind].label;
}

export function useAlerts() {
  const list = useSyncExternalStore(subscribe, read);
  return {
    list,
    add: (a) => write([...read(), { id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, fired: null, ...a }]),
    remove: (id) => write(read().filter((a) => a.id !== id)),
    markFired: (ids, at) => write(read().map((a) => (ids.includes(a.id) ? { ...a, fired: at } : a))),
  };
}

const DAY = 86_400_000;

// Which rules a watchlist row (price, ranges, next earnings) sets off right now; each rule fires once
export function triggered(alerts, row, now = Date.now()) {
  if (!row || row.error) return [];
  return alerts.filter((a) => {
    if (a.fired || a.ticker !== row.ticker) return false;
    const p = row.price;
    switch (a.kind) {
      case "above":
        return p >= a.value;
      case "below":
        return p <= a.value;
      case "out68":
        return row.range68 && (p < row.range68[0] || p > row.range68[1]);
      case "out95":
        return row.range95 && (p < row.range95[0] || p > row.range95[1]);
      case "earnings": {
        if (!row.next_earnings) return false;
        const days = (Date.parse(`${row.next_earnings}T00:00:00Z`) - now) / DAY;
        return days >= -1 && days <= a.value;
      }
      default:
        return false;
    }
  });
}
