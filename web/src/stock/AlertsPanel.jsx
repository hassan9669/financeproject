import { useEffect, useRef, useState } from "react";
import { KINDS, describe, useAlerts } from "../alerts.js";
import { Icon } from "../components/ui.jsx";

// "Alert me" on a stock: a small form under the byline button, plus this stock's rules with a way to remove them
export default function AlertsPanel({ ticker, price }) {
  const alerts = useAlerts();
  const mine = alerts.list.filter((a) => a.ticker === ticker);
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState("above");
  const [value, setValue] = useState("");
  const ref = useRef(null);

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

  const needs = KINDS[kind].needs;
  const num = Number(value);
  const valid = !needs || (Number.isFinite(num) && num > 0 && (needs !== "days" || Number.isInteger(num)));

  function add(e) {
    e.preventDefault();
    if (!valid) return;
    alerts.add({ ticker, kind, value: needs ? num : null });
    setValue("");
    // ask once, on the first rule, so the browser prompt follows a deliberate action
    if (typeof Notification !== "undefined" && Notification.permission === "default") Notification.requestPermission();
  }

  return (
    <div className="menu" ref={ref}>
      <button type="button" className="ghost" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}>
        Alerts{mine.length > 0 && <> <span className="count num">{mine.length}</span></>}
      </button>
      {open && (
        <div className="menu-list alert-panel">
          <form onSubmit={add} className="alert-form">
            <select className="field" value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Alert type">
              {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
            {needs && (
              <input
                className="field"
                inputMode="decimal"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder={needs === "days" ? "days" : price ? price.toFixed(2) : "price"}
                aria-label={needs === "days" ? "Days before earnings" : "Price"}
                style={{ width: 90, cursor: "text" }}
              />
            )}
            <button type="submit" className="ghost" disabled={!valid}>Add</button>
          </form>
          {mine.length > 0 ? (
            <ul className="list">
              {mine.map((a) => (
                <li key={a.id} className="alert-row">
                  <span className={a.fired ? "muted" : ""}>
                    {describe(a)}
                    {a.fired && " · fired"}
                  </span>
                  <button type="button" className="link-btn" onClick={() => alerts.remove(a.id)} aria-label={`Remove: ${describe(a)}`}>
                    <Icon name="cross" />
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted small" style={{ margin: "8px 0 0" }}>
              Checked every 30 seconds while this site is open in a tab. Each rule fires once.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
