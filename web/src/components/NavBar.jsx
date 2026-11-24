import { useEffect, useRef, useState } from "react";
import { stockPath, useLocation } from "../router.js";
import { Link } from "./Link.jsx";
import SearchBox from "./SearchBox.jsx";
import { Icon } from "./ui.jsx";
import { describe, useAlerts } from "../alerts.js";

function WatchlistMenu({ watchlist }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const { path } = useLocation();
  const [lastPath, setLastPath] = useState(path);
  if (path !== lastPath) {
    // close after navigating
    setLastPath(path);
    setOpen(false);
  }

  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => {
      if (e.type === "keydown" ? e.key === "Escape" : !ref.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <div className="menu" ref={ref}>
      <button className="nav-btn" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}>
        Watchlist ({watchlist.list.length})
      </button>
      {open && (
        <ul className="menu-list">
          {watchlist.list.length === 0 && <li className="menu-empty">Nothing saved yet. Use + Watchlist on any stock.</li>}
          {watchlist.list.map((t) => (
            <li key={t}>
              <Link to={stockPath(t)}>
                <strong>{t}</strong>
                <span className="muted">Open</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// Every alert rule in one place, each linked to its stock, with the fired ones greyed out
function AlertsMenu() {
  const alerts = useAlerts();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const { path } = useLocation();
  const [lastPath, setLastPath] = useState(path);
  if (path !== lastPath) {
    setLastPath(path);
    setOpen(false);
  }
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => {
      if (e.type === "keydown" ? e.key === "Escape" : !ref.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  const active = alerts.list.filter((a) => !a.fired).length;
  return (
    <div className="menu" ref={ref}>
      <button className="nav-btn" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}>
        Alerts ({active})
      </button>
      {open && (
        <ul className="menu-list" style={{ minWidth: 300 }}>
          {alerts.list.length === 0 && <li className="menu-empty">No alerts yet. Add one from the Alerts button on any stock.</li>}
          {alerts.list.map((a) => (
            <li key={a.id} className="alert-row">
              <Link to={stockPath(a.ticker)} style={{ flex: 1 }}>
                <strong>{a.ticker}</strong> <span className={a.fired ? "muted" : ""}>{describe(a)}{a.fired ? " · fired" : ""}</span>
              </Link>
              <button type="button" className="link-btn" onClick={() => alerts.remove(a.id)} aria-label={`Remove ${a.ticker}: ${describe(a)}`}>
                <Icon name="cross" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function NavBar({ theme, onToggleTheme, watchlist }) {
  const { path } = useLocation();
  const here = (on) => (on ? "page" : undefined);
  return (
    <header className="nav">
      <div className="nav-in">
        <Link to="/" className="logo" aria-current={here(path === "/")}>Expected Move</Link>
        <nav className="nav-links" aria-label="Pages">
          <Link to="/" className="nav-link" aria-current={here(path === "/")}>Home</Link>
          <Link to="/browse" className="nav-link" aria-current={here(path === "/browse")}>Browse by family</Link>
          <Link to="/top" className="nav-link" aria-current={here(path === "/top")}>Most traded</Link>
          <Link to="/earnings" className="nav-link" aria-current={here(path === "/earnings")}>Earnings</Link>
        </nav>
        <span className="spacer" />
        {path !== "/" && <SearchBox />}
        <div className="nav-tools">
          <AlertsMenu />
          <WatchlistMenu watchlist={watchlist} />
          <button
            className="nav-btn"
            onClick={onToggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          >
            <Icon name={theme === "dark" ? "sun" : "moon"} size={13} />
            <span className="nav-btn-label"> {theme === "dark" ? "Light" : "Dark"}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
