import { useEffect, useState } from "react";
import { PUBLIC } from "../edition.js";
import { readRecent } from "../recent.js";
import { stockPath, typing, useLocation } from "../router.js";
import { Link } from "./Link.jsx";
import { Icon } from "./ui.jsx";

const PAGES = [
  { to: "/", label: "Home", icon: "home", on: (p) => p === "/" },
  { to: "/browse", label: "Browse", icon: "grid", on: (p) => p === "/browse" },
  PUBLIC
    ? { to: "/activity", label: "Insiders & Congress", icon: "bars", on: (p) => p === "/activity" }
    : { to: "/top", label: "Most traded", icon: "bars", on: (p) => p === "/top" },
  { to: "/earnings", label: "Earnings", icon: "calendar", on: (p) => p === "/earnings" },
];
const FAMILIES = [
  ["NYSE", "/browse?family=NYSE"],
  ["Nasdaq", "/browse?family=Nasdaq"],
  ["S&P 500", "/browse?family=S%26P%20500"],
  ...(PUBLIC ? [["Nasdaq-100", "/browse?family=Nasdaq-100"]] : []),
  ["Dow 30", "/browse?family=Dow%2030"],
];
const KEY = "nav-collapsed";

function useRecent() {
  const [list, setList] = useState(readRecent);
  useEffect(() => {
    const on = (e) => setList(e.detail);
    window.addEventListener("recent-change", on);
    return () => window.removeEventListener("recent-change", on);
  }, []);
  return list;
}

export function useCollapsed() {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(KEY) === "1";
    } catch {
      return false;
    }
  });
  const set = (v) => {
    setCollapsed(v);
    try {
      localStorage.setItem(KEY, v ? "1" : "0");
    } catch {
      // kept for this visit only
    }
  };
  return [collapsed, set];
}

// The one navigation: pages, the Browse families, your watchlist and recently viewed stocks. Collapses to an icon
// strip ("[" toggles it); under 900px it is a drawer opened from the top bar's menu button.
export default function SideNav({ watchlist, collapsed, onCollapse, open, onClose }) {
  const { path, query } = useLocation();
  const recent = useRecent().filter((t) => !watchlist.list.includes(t));
  const here = path + (query.toString() ? `?${query}` : "");
  const family = path === "/browse" ? query.get("family") : null;
  const stock = path.startsWith("/stock/") ? decodeURIComponent(path.split("/")[2] ?? "").toUpperCase() : null;

  // close the drawer after navigating
  const [last, setLast] = useState(here);
  useEffect(() => {
    if (here === last) return;
    setLast(here);
    if (open) onClose();
  }, [here, last, open, onClose]);

  useEffect(() => {
    function onKey(e) {
      if (e.key === "Escape" && open) onClose();
      if (e.key !== "[" || e.metaKey || e.ctrlKey || e.altKey || typing(e.target)) return;
      onCollapse(!collapsed);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [collapsed, onCollapse, open, onClose]);

  const tickers = (title, icon, list, empty) => (
    <div className="side-group">
      <h2 className="side-label">
        <Icon name={icon} size={14} />
        <span className="side-text">{title}</span>
        {list.length > 0 && <span className="side-count num side-text">{list.length}</span>}
      </h2>
      {list.length ? (
        <ul className="side-list">
          {list.map((t) => (
            <li key={t}>
              <Link to={stockPath(t)} className="side-link side-ticker" aria-current={stock === t ? "page" : undefined} title={t}>
                <span className="side-mono">{t.slice(0, 4)}</span>
                <span className="side-text">{t}</span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        empty && <p className="side-empty side-text">{empty}</p>
      )}
    </div>
  );

  return (
    <>
      {open && <div className="side-scrim" onClick={onClose} aria-hidden="true" />}
      <aside className={`side${collapsed ? " collapsed" : ""}${open ? " open" : ""}`} aria-label="Navigation">
        <nav className="side-scroll" aria-label="Pages">
          <ul className="side-list">
            {PAGES.map((p) => (
              <li key={p.to}>
                <Link to={p.to} className="side-link" aria-current={p.on(path) && !(p.to === "/browse" && family) ? "page" : undefined} title={p.label}>
                  <Icon name={p.icon} size={16} />
                  <span className="side-text">{p.label}</span>
                </Link>
                {p.to === "/browse" && (
                  <ul className="side-sub side-text">
                    {FAMILIES.map(([label, to]) => (
                      <li key={label}>
                        <Link to={to} className="side-link" aria-current={family === label ? "page" : undefined}>{label}</Link>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
          {tickers("Watchlist", "star", watchlist.list, "Save stocks from any stock page.")}
          {recent.length > 0 && tickers("Recently viewed", "clock", recent)}
        </nav>
        <button
          type="button"
          className="side-collapse"
          onClick={() => onCollapse(!collapsed)}
          aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
          title={`${collapsed ? "Expand" : "Collapse"} navigation ( [ )`}
          aria-expanded={!collapsed}
        >
          <Icon name={collapsed ? "chevronRight" : "chevronLeft"} size={14} />
          <span className="side-text">Collapse</span>
        </button>
      </aside>
    </>
  );
}
