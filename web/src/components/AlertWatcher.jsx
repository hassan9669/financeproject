import { useEffect, useRef, useState } from "react";
import { describe, triggered, useAlerts } from "../alerts.js";
import { paths, usePoll } from "../api.js";
import { money } from "../format.js";
import { stockPath } from "../router.js";
import { Link } from "./Link.jsx";

const EVERY = 30_000;

// Checks the alert rules every 30 seconds while the site is open, then fires each matching rule once: a desktop
// notification when allowed, and a notice in the corner of the page either way.
export default function AlertWatcher() {
  const alerts = useAlerts();
  const live = alerts.list.filter((a) => !a.fired);
  const tickers = [...new Set(live.map((a) => a.ticker))];
  const { data } = usePoll(paths.watchlist(tickers), EVERY);
  const [notes, setNotes] = useState([]);
  const seen = useRef(new Set());

  useEffect(() => {
    if (!data) return;
    const hits = data.rows.flatMap((row) => triggered(live, row).map((a) => ({ a, row })));
    const fresh = hits.filter(({ a }) => !seen.current.has(a.id));
    if (!fresh.length) return;
    fresh.forEach(({ a }) => seen.current.add(a.id));
    alerts.markFired(fresh.map(({ a }) => a.id), new Date().toISOString());
    for (const { a, row } of fresh) {
      const body = `${describe(a)}. Now ${money(row.price)}.`;
      if (typeof Notification !== "undefined" && Notification.permission === "granted") {
        new Notification(`${a.ticker} alert`, { body, tag: a.id });
      }
    }
    setNotes((n) => [...fresh.map(({ a, row }) => ({ id: a.id, ticker: a.ticker, text: describe(a), price: row.price })), ...n].slice(0, 4));
  }, [data]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!notes.length) return null;
  return (
    <div className="toasts" role="status" aria-live="polite">
      {notes.map((n) => (
        <div key={n.id} className="toast">
          <div>
            <Link to={stockPath(n.ticker)}><strong>{n.ticker}</strong></Link> {n.text}.{" "}
            <span className="muted num">Now {money(n.price)}.</span>
          </div>
          <button type="button" className="link-btn" onClick={() => setNotes((all) => all.filter((x) => x.id !== n.id))}>
            Dismiss
          </button>
        </div>
      ))}
    </div>
  );
}
