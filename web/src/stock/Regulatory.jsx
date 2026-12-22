import { useState } from "react";
import { paths, useData } from "../api.js";
import { Card, Loading, Move, Segmented } from "../components/ui.jsx";
import { companyName, compactMoney, fmtDate, pct } from "../format.js";
import { politicalTheme } from "./politics.js";

const SOURCE_LABEL = { SEC: "SEC", EU: "European Commission", Bill: "Bill", Hearing: "Hearing" };

// ---- revenue by segment (10-K XBRL) ------------------------------------------------------------------

export function Segments({ ticker }) {
  const { data, error } = useData(paths.segments(ticker));
  const [view, setView] = useState(null);
  if (!data) return error ? null : <Loading height={64} />;
  if (!data.views.length) {
    return <p className="muted small">The latest annual report does not break revenue down by segment.</p>;
  }
  const current = data.views.find((v) => v.key === view) ?? data.views[0];
  return (
    <div>
      <div className="card-head sub-head">
        <h3 className="h3">
          Revenue, fiscal year to {fmtDate(data.period_end)}: {compactMoney(data.total)}
        </h3>
        {data.views.length > 1 && (
          <Segmented label="Revenue split" options={data.views.map((v) => [v.key, v.title])} value={current.key} onChange={setView} />
        )}
      </div>
      <div role="table" aria-label={`Revenue ${current.title.toLowerCase()}`}>
        {current.slices.map((s) => (
          <div className="split-row" role="row" key={s.name} title={`${s.name}: ${compactMoney(s.value)}, ${pct(s.share)} of revenue`}>
            <span role="cell">{s.name}</span>
            <span role="cell" className="split-track" aria-hidden="true">
              <span className="split-fill" style={{ display: "block", width: `${Math.min(100, (s.share ?? 0) * 100)}%` }} />
            </span>
            <span role="cell" className="num">{compactMoney(s.value)} <span className="muted">({pct(s.share, 0)})</span></span>
            <span role="cell" className="small" title="Change from the fiscal year before">
              {s.growth != null ? <Move frac={s.growth} /> : <span className="muted">new</span>}
            </span>
          </div>
        ))}
      </div>
      {(current.others > 0 || current.overlaps || current.partial) && <p className="note">
        {current.others > 0 && `${current.others} smaller line${current.others === 1 ? "" : "s"} not shown. `}
        {current.overlaps && "Some lines overlap (the filing lists groups and their parts). "}
        {current.partial && "These lines cover only part of revenue."}
      </p>}
    </div>
  );
}

// ---- guidance (earnings press release) ---------------------------------------------------------------

const isSub = (l) => l.length < 80 && !/[.:;]$/.test(l) && !/\d%|\$\d/.test(l) && !l.includes("|");

export function Guidance({ ticker, compact = false }) {
  const { data, error } = useData(paths.guidance(ticker));
  if (!data) return <Loading height={120} error={error} />;
  const lines = compact ? data.lines.slice(0, 8) : data.lines;
  return (
    <div className="guidance">
      {data.kind === "none" && (
        <p className="muted"><span className="stamp inline est">No guidance</span> The latest earnings release gives no forward guidance.</p>
      )}
      {data.kind === "call" && <p className="muted" style={{ marginTop: 0 }}>{data.lines[0]}</p>}
      {(data.kind === "section" || data.kind === "sentences") && (
        <>
          <div className="muted small" style={{ marginBottom: 6 }}>
            {data.kind === "section" ? `"${data.heading}" section` : "Forward-looking sentences"} of the latest earnings
            release, verbatim
          </div>
          <ul style={{ paddingLeft: 18, margin: 0 }}>
            {lines.map((l, i) =>
              isSub(l) ? (
                <li key={i} className="sub">{l}</li>
              ) : (
                <li key={i} className="small">{l.split(" | ").join("  ·  ")}</li>
              ),
            )}
          </ul>
          {lines.length < data.lines.length && <div className="muted small">{data.lines.length - lines.length} more lines in the release</div>}
        </>
      )}
      {data.source && (
        <p className="note">
          <a href={data.source} target="_blank" rel="noreferrer">Read the full release</a>
        </p>
      )}
    </div>
  );
}

// ---- regulatory and political pressure ---------------------------------------------------------------

function Timeline({ quarters }) {
  const [hover, setHover] = useState(null);
  const max = Math.max(1, ...quarters.map((q) => q.enforcement + q.congress));
  return (
    <div>
      <div className="legend">
        <span><i style={{ background: "var(--s1)" }} />Enforcement (SEC, EU)</span>
        <span><i style={{ background: "var(--s2)" }} />Congress (bills, hearings)</span>
      </div>
      {/* each quarter is focusable, so the counts reach keyboard and screen-reader users, not only the mouse */}
      <div className="reg-bars" role="list" aria-label="Items per quarter">
        {quarters.map((q, i) => (
          <div
            key={q.quarter}
            className="reg-bar"
            role="listitem"
            tabIndex={0}
            aria-label={`${q.quarter}: ${q.enforcement} enforcement, ${q.congress} Congress`}
            onMouseEnter={() => setHover(i)}
            onMouseLeave={() => setHover(null)}
            onFocus={() => setHover(i)}
            onBlur={() => setHover(null)}
          >
            {q.enforcement > 0 && <span style={{ height: `${(q.enforcement / max) * 100}%`, background: "var(--s1)" }} />}
            {q.congress > 0 && <span style={{ height: `${(q.congress / max) * 100}%`, background: "var(--s2)" }} />}
            {hover === i && (
              <div className="reg-tip">
                <strong>{q.quarter}</strong>: {q.enforcement} enforcement, {q.congress} Congress
              </div>
            )}
          </div>
        ))}
      </div>
      <div className="reg-axis">
        <span>{quarters[0]?.quarter}</span>
        <span>{quarters.at(-1)?.quarter}</span>
      </div>
    </div>
  );
}

function ItemList({ items, limit }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, limit);
  return (
    <>
      <ul className="list">
        {shown.map((it) => (
          <li key={it.url}>
            <div>
              <span className="tag">{SOURCE_LABEL[it.source] ?? it.source}</span>{" "}
              <a href={it.url} target="_blank" rel="noreferrer">{it.title}</a>
            </div>
            <div className="muted small">
              {fmtDate(it.date)} · {it.detail}
              {it.status && <> · {it.status}</>}
            </div>
          </li>
        ))}
      </ul>
      {items.length > limit && (
        <button type="button" className="ghost more" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${items.length}`}</button>
      )}
    </>
  );
}

function failed(sources) {
  const bad = Object.entries(sources).filter(([, v]) => v !== "ok");
  return bad.length ? <p className="note">Unavailable right now: {bad.map(([k, v]) => `${k} (${v})`).join(", ")}.</p> : null;
}

export function RegulatoryPressure({ ticker }) {
  const { data, error } = useData(paths.regulatory(ticker));
  if (!data) return <Card className="sheet" title="Regulatory and political pressure"><Loading height={180} error={error} /></Card>;
  const { enforcement, congress } = data.counts;
  return (
    <Card className="sheet" title="Regulatory and political pressure">
      <p className="muted small" style={{ marginTop: 0 }}>
        {enforcement} enforcement item{enforcement === 1 ? "" : "s"} and {congress} congressional item
        {congress === 1 ? "" : "s"} naming {data.terms.join(" or ")} since {fmtDate(data.since)}
      </p>
      <Timeline quarters={data.by_quarter} />
      <div style={{ height: 12 }} />
      {data.items.length ? <ItemList items={data.items} limit={6} /> : <p className="muted">Nothing found.</p>}
      {failed(data.sources)}
    </Card>
  );
}

// How politics could hit the company's industry (a sector theme, speculative by design), then what is actually on
// record for the company itself: bills, hearings and enforcement actions naming it
export function PoliticalRisk({ ticker, profile }) {
  const { data } = useData(paths.regulatory(ticker));
  const theme = politicalTheme(profile?.sic);
  const name = profile?.name ? companyName(profile.name) : ticker;
  const c = data?.counts;
  const latest = data?.items.find((i) => i.kind === "congress");
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  return (
    <Card className="sheet wide sheet-gap" title="Political and legal risk">
      <h3 className="h3 political-h">{theme.title}</h3>
      <div className="prose">
        <p>{theme.text}</p>
        {c && (
          <p>
            On record for {name}: {c.congress === 1 ? "1 bill or hearing" : `${c.congress} bills or hearings`} in Congress and{" "}
            {plural(c.enforcement, "enforcement action")} over the last five years
            {latest ? <>, most recently <a href={latest.url} target="_blank" rel="noreferrer">{latest.title}</a> ({fmtDate(latest.date)})</> : ""}.
          </p>
        )}
      </div>
    </Card>
  );
}

export function LegalIssues({ ticker }) {
  const { data, error } = useData(paths.regulatory(ticker));
  if (!data) return <Card className="sheet" title="Legal issues and investigations"><Loading height={200} error={error} /></Card>;
  const items = data.items.filter((i) => i.kind === "enforcement");
  return (
    <Card className="sheet" title="Legal issues and investigations">
      {items.length ? (
        <ItemList items={items} limit={6} />
      ) : (
        <p className="muted">No enforcement actions naming {data.terms.join(" or ")} since {fmtDate(data.since)}.</p>
      )}
      {failed(data.sources)}
    </Card>
  );
}
