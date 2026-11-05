import { useEffect, useRef, useState } from "react";
import { stockPath, useLocation } from "../router.js";
import { Link } from "./Link.jsx";
import SearchBox from "./SearchBox.jsx";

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

export default function NavBar({ theme, onToggleTheme, watchlist }) {
  const { path } = useLocation();
  return (
    <header className="nav">
      <div className="nav-in">
        <Link to="/" className="logo" aria-label="Home">[LOGO]</Link>
        {path !== "/" && <SearchBox />}
        <span className="spacer" />
        <Link to="/browse" className="nav-link">Browse by family</Link>
        <Link to="/browse#top" className="nav-link">Top 10</Link>
        <WatchlistMenu watchlist={watchlist} />
        <button
          className="nav-btn"
          onClick={onToggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
        >
          {theme === "dark" ? "☀ Light" : "☾ Dark"}
        </button>
      </div>
    </header>
  );
}
