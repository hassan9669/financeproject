import { useEffect, useId, useState } from "react";
import { companyName } from "../format.js";
import { TICKER, getJSON, paths } from "../api.js";
import { readRecent } from "../recent.js";
import { navigate, stockPath } from "../router.js";

// the "/" shortcut only means something where there is a keyboard and a pointer
const HAS_KEYBOARD = typeof window !== "undefined" && window.matchMedia("(hover: hover) and (pointer: fine)").matches;

// Ticker or company search with suggestions from the SEC company list
export default function SearchBox({ big = false, placeholder = HAS_KEYBOARD ? "Search a ticker or company   ( / )" : "Search a ticker or company", button = "Go" }) {
  const [value, setValue] = useState("");
  const [results, setResults] = useState([]);
  const [active, setActive] = useState(-1);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [recent, setRecent] = useState([]);
  const listId = useId();

  useEffect(() => {
    const q = value.trim();
    if (!q) return undefined;
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      getJSON(paths.search(q), ctrl.signal)
        .then((body) => {
          setResults(body.results);
          setActive(-1);
        })
        .catch(() => {});
    }, 150);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [value]);

  // an empty box offers the stocks you looked at last, so going back to one takes no typing
  const shown = !open ? [] : value.trim() ? results : recent;

  function go(ticker) {
    setValue("");
    setResults([]);
    setOpen(false);
    setError("");
    navigate(stockPath(ticker));
  }

  function submit(e) {
    e.preventDefault();
    if (active >= 0 && shown[active]) return go(shown[active].ticker);
    const t = value.trim().toUpperCase();
    if (TICKER.test(t)) return go(t);
    if (shown[0]) return go(shown[0].ticker);
    setError("No match. Try a ticker like AAPL or a company name.");
  }

  function onKey(e) {
    if (!shown.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(a + 1, shown.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, -1));
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  }

  return (
    <form className={`search ${big ? "big" : ""}`} onSubmit={submit} role="search">
      <div className="search-field">
      <input
        value={value}
        onChange={(e) => {
          setValue(e.target.value);
          setOpen(true);
          if (error) setError("");
        }}
        onKeyDown={onKey}
        onFocus={() => {
          setRecent(readRecent().map((ticker) => ({ ticker, name: "Recently viewed" })));
          setActive(-1);
          setOpen(true);
        }}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        placeholder={placeholder}
        aria-keyshortcuts="/"
        aria-label="Ticker or company"
        aria-invalid={!!error}
        aria-autocomplete="list"
        aria-controls={listId}
        aria-expanded={shown.length > 0}
        role="combobox"
        autoComplete="off"
        spellCheck={false}
      />
      {shown.length > 0 && (
        <ul className="suggest" id={listId} role="listbox">
          {shown.map((r, i) => (
            <li
              key={r.ticker}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                go(r.ticker);
              }}
              onMouseEnter={() => setActive(i)}
            >
              <span className="t">{r.ticker}</span>
              <span className="n">{companyName(r.name)}</span>
              <span className="muted small">{r.exchange}</span>
            </li>
          ))}
        </ul>
      )}
      </div>
      <button type="submit">{button}</button>
      {error && <div className="search-error" role="alert">{error}</div>}
    </form>
  );
}
