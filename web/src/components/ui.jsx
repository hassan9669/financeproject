// Small shared pieces for every page

import { useState } from "react";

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

// Bracketed slot text, e.g. [00.0], for a single value with no source yet
export function Slot({ children }) {
  return <span className="slot">{children}</span>;
}

export function KV({ label, children, hint }) {
  return (
    <div className="kv">
      <span title={hint}>{label}</span>
      <span className="num">{children ?? <span className="muted">n/a</span>}</span>
    </div>
  );
}

// Up/down always carries a triangle, never colour alone
export function Change({ value, pct, suffix = "" }) {
  if (value == null) return null;
  const dir = value > 0 ? "up" : value < 0 ? "down" : "";
  const arrow = value > 0 ? "▲ " : value < 0 ? "▼ " : "";
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return (
    <span className={`num ${dir}`}>
      <span aria-hidden="true">{arrow}</span>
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
      <span aria-hidden="true">{v > 0 ? "▲ " : v < 0 ? "▼ " : ""}</span>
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

export function Loading({ height = 120, error, children = "Loading…" }) {
  return (
    <div className="loading" style={{ minHeight: height }} role={error ? "alert" : "status"}>
      {error ? <span className="error">{error.message}</span> : children}
    </div>
  );
}

export function Spark({ values, width = 120, height = 32, color = "currentColor" }) {
  if (!values || values.length < 2) return null;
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
        <span aria-hidden="true" className="th-arrow">{on ? (sort.dir === "asc" ? "▲" : "▼") : ""}</span>
      </button>
    </th>
  );
}
