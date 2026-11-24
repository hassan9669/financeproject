import { useEffect, useState } from "react";
import { stockPath, useLocation } from "../router.js";
import { Link } from "./Link.jsx";

// Left-hand navigation that fills the empty edge on wide screens (hidden below 1200px, where the top bar is enough)

const KEY = "recent";
const PAGES = [
  ["/", "Home"],
  ["/browse", "Browse by family"],
  ["/top", "Most traded"],
  ["/earnings", "Earnings, next 7 days"],
];
const FAMILIES = ["NYSE", "Nasdaq", "S&P 500", "Dow 30"];
const SECTIONS = [
  ["", "Overview"],
  ["financials", "Financials & risk"],
  ["ownership", "Ownership & filings"],
  ["sentiment", "Sentiment & news"],
];
const STOCK = /^\/stock\/([^/]+)(?:\/(financials|ownership|sentiment))?\/?$/;

function readRecent() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((t) => typeof t === "string") : [];
  } catch {
    return [];
  }
}

// Remembers the last 6 stocks opened, in this browser only. The stock page calls remember() once the company is
// confirmed real, so a mistyped ticker never lands in the list.
const EVENT = "recent-change";

export function remember(ticker) {
  const next = [ticker, ...readRecent().filter((t) => t !== ticker)].slice(0, 6);
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // kept for this visit only
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: next }));
}

function useRecent() {
  const [list, setList] = useState(readRecent);
  useEffect(() => {
    const onChange = (e) => setList(e.detail);
    window.addEventListener(EVENT, onChange);
    return () => window.removeEventListener(EVENT, onChange);
  }, []);
  return list;
}

function Item({ to, on, children }) {
  return (
    <li>
      <Link to={to} className="rail-link" aria-current={on ? "page" : undefined}>
        {children}
      </Link>
    </li>
  );
}

export default function SideRail({ watchlist }) {
  const { path, query } = useLocation();
  const m = path.match(STOCK);
  const ticker = m ? decodeURIComponent(m[1]).toUpperCase() : null;
  const section = m?.[2] ?? "";
  const recent = useRecent();
  const family = path === "/browse" ? query.get("family") : null;

  return (
    <aside className="rail" aria-label="Site sections">
      {/* section links only for a confirmed company: the stock page remembers it once its record loads */}
      {ticker && recent.includes(ticker) && (
        <>
          <h2 className="rail-h">{ticker}</h2>
          <ul className="rail-list">
            {SECTIONS.map(([sub, label]) => (
              <Item key={sub} to={stockPath(ticker, sub)} on={section === sub}>{label}</Item>
            ))}
          </ul>
        </>
      )}

      <h2 className="rail-h">Pages</h2>
      <ul className="rail-list">
        {PAGES.map(([to, label]) => (
          <Item key={to} to={to} on={path === to && !(to === "/browse" && family)}>{label}</Item>
        ))}
      </ul>

      <h2 className="rail-h">Families</h2>
      <ul className="rail-list">
        {FAMILIES.map((f) => (
          <Item key={f} to={`/browse?family=${encodeURIComponent(f)}`} on={family === f}>{f}</Item>
        ))}
      </ul>

      <h2 className="rail-h">Watchlist</h2>
      {watchlist.list.length ? (
        <ul className="rail-list">
          {watchlist.list.map((t) => (
            <Item key={t} to={stockPath(t)} on={ticker === t}>{t}</Item>
          ))}
        </ul>
      ) : (
        <p className="rail-empty">Use + Watchlist on any stock to pin it here.</p>
      )}

      {recent.length > 0 && (
        <>
          <h2 className="rail-h">Recently viewed</h2>
          <ul className="rail-list">
            {recent.map((t) => (
              <Item key={t} to={stockPath(t)} on={ticker === t}>{t}</Item>
            ))}
          </ul>
        </>
      )}
    </aside>
  );
}
