import { useState } from "react";
import { Icon } from "./ui.jsx";
import { money, signedPct } from "../format.js";

// Click, hold and drag across a recharts chart to measure the move between two points.
// Used by the stock price chart and the index charts on Browse.

// Recharts 3 reports the hovered row as an index into the chart data
const rowAt = (rows, e) => {
  const i = Number(e?.activeIndex ?? e?.activeTooltipIndex);
  return Number.isInteger(i) && rows[i]?.close != null ? rows[i] : null;
};

export function useMeasure() {
  const [sel, setSel] = useState(null); // { a, b, dragging }
  const handlers = (rows) => {
    const down = (e) => {
      const r = rowAt(rows, e);
      setSel(r ? { a: r, b: r, dragging: true } : null);
    };
    const move = (e) => {
      const r = rowAt(rows, e);
      if (r) setSel((s) => (s?.dragging ? { ...s, b: r } : s));
    };
    const up = () => setSel((s) => (s && s.a !== s.b ? { ...s, dragging: false } : null));
    // touch works the same way: press, slide a finger, lift
    return {
      onMouseDown: down, onMouseMove: move, onMouseUp: up,
      onMouseLeave: () => setSel((s) => (s?.dragging ? { ...s, dragging: false } : s)),
      onTouchStart: down, onTouchMove: move, onTouchEnd: up,
    };
  };
  return [sel, setSel, handlers];
}

export const hasSpan = (sel) => sel && sel.a !== sel.b;

// Earlier and later point of the selection, by the chart's x key
export function ordered(sel, key) {
  return sel.a[key] <= sel.b[key] ? [sel.a, sel.b] : [sel.b, sel.a];
}

// Green when the selected span went up, red when it went down
export function spanColor(sel, key, C) {
  const [from, to] = ordered(sel, key);
  return to.close >= from.close ? C.up : C.down;
}

export function MeasureLabel({ sel, xKey, label, fmt = money, left = 72 }) {
  const [from, to] = ordered(sel, xKey);
  const diff = to.close - from.close;
  const pct = diff / from.close;
  const dir = diff > 0 ? "up" : diff < 0 ? "down" : "";
  return (
    <div className="chart-tip measure" style={{ left }}>
      <strong className={`num ${dir}`}>
        {dir && <Icon name={dir} />}
        {signedPct(pct, 2)} ({diff >= 0 ? "+" : "−"}
        {fmt(Math.abs(diff))})
      </strong>
      <div className="muted small">
        {label(from)} to {label(to)}
      </div>
    </div>
  );
}
