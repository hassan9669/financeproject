// Small shared pieces for every page

import { useId, useLayoutEffect, useRef, useState } from "react";

// One drawn icon set: a 12-unit grid, 1.6 stroke or solid fill, sized to the text and sitting on its baseline
const ICONS = {
  up: <path d="M6 2.5 10.5 9.5H1.5Z" fill="currentColor" />,
  down: <path d="M6 9.5 1.5 2.5h9Z" fill="currentColor" />,
  check: <path d="M2 6.4 4.8 9 10 3" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />,
  cross: <path d="M3 3l6 6M9 3 3 9" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />,
  dash: <path d="M3 6h6" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />,
  plus: <path d="M6 2.5v7M2.5 6h7" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />,
  sun: (
    <g fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round">
      <circle cx="6" cy="6" r="2.3" />
      <path d="M6 .8v1.2M6 10v1.2M.8 6H2M10 6h1.2M2.3 2.3l.9.9M8.8 8.8l.9.9M2.3 9.7l.9-.9M8.8 3.2l.9-.9" />
    </g>
  ),
  moon: <path d="M9.8 7.6A4.3 4.3 0 0 1 4.4 2.2a4.3 4.3 0 1 0 5.4 5.4Z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />,
  home: <path d="M1.8 5.6 6 2l4.2 3.6V10a.5.5 0 0 1-.5.5H7.6V7.6H4.4v2.9H2.3a.5.5 0 0 1-.5-.5Z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />,
  grid: <path d="M2 2h3.2v3.2H2ZM6.8 2H10v3.2H6.8ZM2 6.8h3.2V10H2ZM6.8 6.8H10V10H6.8Z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />,
  bars: <path d="M2.5 10V6.5M6 10V2.5M9.5 10V5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />,
  calendar: <path d="M2 3.2h8v6.8H2ZM2 5.4h8M4.2 2v2M7.8 2v2" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />,
  star: <path d="M6 1.8 7.3 4.5l2.9.4-2.1 2 .5 2.9L6 8.4 3.4 9.8l.5-2.9-2.1-2 2.9-.4Z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />,
  clock: <g fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"><circle cx="6" cy="6" r="4.2" /><path d="M6 3.6V6l1.6 1" /></g>,
  chevronLeft: <path d="M7.5 2.5 4 6l3.5 3.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />,
  chevronRight: <path d="M4.5 2.5 8 6l-3.5 3.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />,
  menu: <path d="M2 3.2h8M2 6h8M2 8.8h8" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />,
};

export function Icon({ name, size = "0.8em", className = "" }) {
  return (
    <svg className={`icon ${className}`} viewBox="0 0 12 12" width={size} height={size} aria-hidden="true" focusable="false">
      {ICONS[name]}
    </svg>
  );
}

export function Card({ title, action, children, className = "", ...rest }) {
  return (
    <section className={`card ${className}`} {...rest}>
      {(title || action) && (
        <div className="card-head">
          {title && <h2 className="h">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

// Striped box standing in for a section whose data source doesn't exist yet. `needs` names the missing source.
export function Placeholder({ height, children, needs }) {
  return (
    <div className="placeholder" style={{ height }}>
      <div>
        {children}
        {needs && <div className="needs">Needs: {needs}</div>}
      </div>
    </div>
  );
}

// Engraved fill for chart marks: diagonal line work in the series colour over a faint wash, like the shading on a
// certificate. Put it inside the chart's <defs> and fill with url(#id).
export function Hatch({ id, color, gap = 4, wash = 0.18 }) {
  return (
    <pattern id={id} width={gap} height={gap} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width={gap} height={gap} fill={color} fillOpacity={wash} />
      <line x1="0" y1="0" x2="0" y2={gap} stroke={color} strokeWidth={gap / 2.2} />
    </pattern>
  );
}

// A value still on its way: a shimmering bar the width of a typical answer, read out as "Loading". It holds the
// value's place without claiming anything, unlike "n/a", which means the source answered without one.
export function Pending({ w = "4em" }) {
  return (
    <span className="skel" style={{ width: w }}>
      <span className="sr-only">Loading</span>
    </span>
  );
}

// `loading`: the source has not answered yet, so an empty value is a Pending bar, not a claim that there is no data
// `hint`: what the figure means, behind a small "?" that opens it under the row
export function KV({ label, children, hint, loading = false }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="kv">
      <span>
        {label}
        {hint && (
          <button type="button" className="hint-btn" aria-expanded={open} aria-label={`What ${label} means`} onClick={() => setOpen(!open)}>
            ?
          </button>
        )}
      </span>
      <span className="num">{children ?? (loading ? <Pending /> : <span className="muted">n/a</span>)}</span>
      {hint && open && <p className="kv-hint">{hint}</p>}
    </div>
  );
}

// Up/down always carries a triangle, never colour alone
export function Change({ value, pct, suffix = "" }) {
  if (value == null) return null;
  const dir = value > 0 ? "up" : value < 0 ? "down" : "";
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return (
    <span className={`num ${dir}`}>
      {dir && <Icon name={dir} />}
      <span className="sr-only">{dir === "up" ? "up " : dir === "down" ? "down " : ""}</span>
      {sign}
      {Math.abs(value).toFixed(2)}
      {pct != null && ` (${sign}${Math.abs(pct).toFixed(2)}%)`}
      {suffix}
    </span>
  );
}

// A percentage move with its arrow, from a fraction (0.031) or a percent (3.1)
export function Move({ frac, percent, digits = 1 }) {
  const v = frac != null ? frac * 100 : percent;
  if (v == null) return null;
  const dir = v > 0 ? "up" : v < 0 ? "down" : "";
  return (
    <span className={`num ${dir}`}>
      {dir && <Icon name={dir} />}
      <span className="sr-only">{dir === "up" ? "up " : dir === "down" ? "down " : ""}</span>
      {v > 0 ? "+" : v < 0 ? "−" : ""}
      {Math.abs(v).toFixed(digits)}%
    </span>
  );
}

export function Toggle({ on, onClick, disabled, title, children }) {
  return (
    <button type="button" className="tab" aria-pressed={on} onClick={onClick} disabled={disabled} title={title}>
      {children}
    </button>
  );
}

export function Tabs({ options, value, onChange, label }) {
  return (
    <div className="tabs" role="group" aria-label={label}>
      {options.map((o) => {
        const [v, text] = Array.isArray(o) ? o : [o, o];
        return (
          <Toggle key={v} on={value === v} onClick={() => onChange(v)}>
            {text}
          </Toggle>
        );
      })}
    </div>
  );
}

// The one control for filters and ranges: a pill track whose on-state is a raised thumb that slides to the chosen
// item. The thumb is measured from the pressed button, so it follows font loading, resizes and sideways scroll.
// Until the first measure (and if it never runs) the pressed button paints its own thumb.
export function Segmented({ options, value, onChange, label }) {
  const group = useRef(null);
  const thumb = useRef(null);
  useLayoutEffect(() => {
    const g = group.current;
    const place = () => {
      const on = g.querySelector('[aria-pressed="true"]');
      if (!on || !thumb.current) return;
      thumb.current.style.width = `${on.offsetWidth}px`;
      thumb.current.style.transform = `translateX(${on.offsetLeft}px)`;
      g.dataset.measured = "";
    };
    place();
    // transitions only after the first placement, so the thumb never slides in from the left edge on load
    const raf = requestAnimationFrame(() => { g.dataset.ready = ""; });
    const ro = new ResizeObserver(place);
    ro.observe(g);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, [value, options]);
  return (
    <div className="seg" role="group" aria-label={label} ref={group}>
      <span className="seg-thumb" ref={thumb} aria-hidden="true" />
      {options.map((o) => {
        const [v, text] = Array.isArray(o) ? o : [o, o];
        return (
          <button key={v} type="button" className="seg-item" aria-pressed={value === v} onClick={() => onChange(v)}>
            {text}
          </button>
        );
      })}
    </div>
  );
}

export function Loading({ height = 120, error, children = "Loading…" }) {
  // still waiting (its message ends in an ellipsis): shimmer; an empty state or an error stays still
  const busy = !error && /…$/.test(String(children));
  return (
    <div className={`loading${busy ? " shimmer" : ""}`} style={{ minHeight: height }} role={error ? "alert" : "status"}>
      {error ? <span className="error">{error.message}</span> : children}
    </div>
  );
}

// Monotone cubic through the points (Fritsch-Carlson, the same curve as recharts' "monotone"): smooth, but it never
// overshoots a high or low, so the drawn extremes stay the real ones
function monotonePath(p) {
  const n = p.length;
  const d = [];
  for (let i = 0; i < n - 1; i++) d.push((p[i + 1][1] - p[i][1]) / (p[i + 1][0] - p[i][0]));
  const m = [d[0], ...d.slice(1).map((v, i) => (v * d[i] <= 0 ? 0 : (v + d[i]) / 2)), d[n - 2]];
  for (let i = 0; i < n - 1; i++) {
    if (d[i] === 0) {
      m[i] = 0;
      m[i + 1] = 0;
      continue;
    }
    const a = m[i] / d[i];
    const b = m[i + 1] / d[i];
    const s = a * a + b * b;
    if (s > 9) {
      const t = 3 / Math.sqrt(s);
      m[i] = t * a * d[i];
      m[i + 1] = t * b * d[i];
    }
  }
  let path = `M${p[0][0].toFixed(1)},${p[0][1].toFixed(1)}`;
  for (let i = 0; i < n - 1; i++) {
    const h = (p[i + 1][0] - p[i][0]) / 3;
    path += `C${(p[i][0] + h).toFixed(1)},${(p[i][1] + m[i] * h).toFixed(1)} ${(p[i + 1][0] - h).toFixed(1)},${(p[i + 1][1] - m[i + 1] * h).toFixed(1)} ${p[i + 1][0].toFixed(1)},${p[i + 1][1].toFixed(1)}`;
  }
  return path;
}

// `smooth`: the calm chart style, a monotone line over a wash of its colour fading to transparent
export function Spark({ values, width = 120, height = 32, color = "currentColor", smooth = false }) {
  const id = `spark${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  if (!values || values.length < 2) return null;
  if (smooth) {
    const min = Math.min(...values);
    const span = Math.max(...values) - min || 1;
    const pad = 2; // keeps the stroke inside the box at the high and low
    const pts = values.map((v, i) => [(i / (values.length - 1)) * width, pad + (1 - (v - min) / span) * (height - pad * 2)]);
    const line = monotonePath(pts);
    return (
      <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true" className="spark">
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" style={{ stopColor: color, stopOpacity: 0.18 }} />
            <stop offset="100%" style={{ stopColor: color, stopOpacity: 0 }} />
          </linearGradient>
        </defs>
        <path d={`${line}L${width},${height}L0,${height}Z`} fill={`url(#${id})`} />
        <path d={line} fill="none" stroke={color} strokeWidth="1.75" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      </svg>
    );
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const pts = values
    .map((v, i) => `${((i / (values.length - 1)) * width).toFixed(1)},${(height - ((v - min) / span) * height).toFixed(1)}`)
    .join(" ");
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true" className="spark">
      <polyline points={pts} fill="none" stroke={color} strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

// Click-to-sort tables. `get` maps a column key to a value getter; a first click sorts the natural way for the
// column (numbers high to low, text A to Z), a second click reverses. Missing values always sink to the bottom.
// Returns the sorted rows and the props every <SortTh> of that table shares.
export function useSort(rows, get, initial = null) {
  const [sort, setSort] = useState(initial);
  let sorted = rows;
  if (sort && get[sort.key]) {
    const f = get[sort.key];
    sorted = [...rows].sort((a, b) => {
      const x = f(a);
      const y = f(b);
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
      const c = typeof x === "string" ? x.localeCompare(y) : x - y;
      return sort.dir === "asc" ? c : -c;
    });
  }
  return [sorted, { sort, setSort }];
}

// Declared once at module level, so a re-sort never remounts the header and the focused button keeps focus
export function SortTh({ sort, setSort, col, children, className = "", text = false }) {
  const on = sort?.key === col;
  const next = on ? (sort.dir === "asc" ? "desc" : "asc") : text ? "asc" : "desc";
  return (
    <th className={className} aria-sort={on ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" className="th-sort" onClick={() => setSort({ key: col, dir: next })}>
        {children}
        <span className="th-arrow">{on && <Icon name={sort.dir === "asc" ? "up" : "down"} size={8} />}</span>
      </button>
    </th>
  );
}
