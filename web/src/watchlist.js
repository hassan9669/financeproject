import { useState } from "react";

// Saved in this browser only, until there are user accounts
const KEY = "watchlist";

function load() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((t) => typeof t === "string") : [];
  } catch {
    return [];
  }
}

export function useWatchlist() {
  const [list, setList] = useState(load);
  function save(next) {
    setList(next);
    try {
      localStorage.setItem(KEY, JSON.stringify(next));
    } catch {
      // kept for this visit only
    }
  }
  return {
    list,
    has: (t) => list.includes(t),
    toggle: (t) => save(list.includes(t) ? list.filter((x) => x !== t) : [...list, t]),
  };
}
