import { useEffect, useRef, useState } from "react";
import { stockPath, useLocation } from "../router.js";
import { Link } from "./Link.jsx";
import Seal from "./Seal.jsx";
import SearchBox from "./SearchBox.jsx";
import { Icon } from "./ui.jsx";
import { describe, useAlerts } from "../alerts.js";
import { PUBLIC } from "../edition.js";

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
        Alerts <span className="count num">{active}</span>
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

export default function NavBar({ theme, onToggleTheme, onMenu, menuOpen }) {
  const { path } = useLocation();
  return (
    <header className="nav">
      <div className="nav-in">
        <button type="button" className="nav-btn icon-btn nav-menu" onClick={onMenu} aria-label="Show or hide the menu"
          aria-expanded={menuOpen} aria-keyshortcuts="[" title="Show or hide the menu ([)">
          <Icon name="menu" size={16} />
        </button>
        <Link to="/" className="logo" aria-current={path === "/" ? "page" : undefined}>
          {/* the mark is a seal, like every stock's: this one belongs to the site */}
          <Seal ticker="EM" move={0.025} mini size={26} className="logo-mark" />
          Expected Move
        </Link>
        {path !== "/" && <SearchBox />}
        <span className="spacer" />
        <div className="nav-tools">
          {!PUBLIC && <AlertsMenu />}
          <button
            className="nav-btn icon-btn"
            onClick={onToggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          >
            <Icon name={theme === "dark" ? "sun" : "moon"} size={15} />
          </button>
        </div>
      </div>
    </header>
  );
}
