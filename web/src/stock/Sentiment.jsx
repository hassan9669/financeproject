import { useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { paths, useData } from "../api.js";
import { Card, Loading, Toggle } from "../components/ui.jsx";
import { fmtDate, pct, timeAgo } from "../format.js";
import { PALETTE } from "../theme.js";
import { Guidance, RegulatoryPressure } from "./Regulatory.jsx";

function perDay(items) {
  const by = new Map();
  for (const n of items) {
    const d = new Date(n.time).toLocaleDateString("en-CA", { timeZone: "America/New_York" });
    by.set(d, (by.get(d) ?? 0) + 1);
  }
  return [...by].map(([day, count]) => ({ day, count })).sort((a, b) => a.day.localeCompare(b.day));
}

export function NewsList({ items, limit = 50 }) {
  return (
    <ul className="list">
      {items.slice(0, limit).map((n) => (
        <li key={n.id} className="news-item">
          <div style={{ flex: "1 1 360px", minWidth: 0 }}>
            <a href={n.url} target="_blank" rel="noreferrer">{n.headline}</a>
            {n.summary && <div className="muted small" style={{ marginTop: 2 }}>{n.summary}</div>}
          </div>
          <div className="news-meta">
            {n.source && <span style={{ textTransform: "capitalize" }}>{n.source}</span>}, {timeAgo(n.time)}
          </div>
        </li>
      ))}
    </ul>
  );
}

// The stock's recent stories: 15 at a time, filterable by outlet, instead of one 50-story wall
function SourceFilter({ items, source, onPick }) {
  const counts = new Map();
  for (const n of items) if (n.source) counts.set(n.source, (counts.get(n.source) ?? 0) + 1);
  const top = [...counts].sort((a, b) => b[1] - a[1]).slice(0, 6);
  if (top.length < 2) return null;
  return (
    <div className="tabs" role="group" aria-label="Filter by outlet" style={{ marginTop: 12 }}>
      <Toggle on={!source} onClick={() => onPick(null)}>All {items.length}</Toggle>
      {top.map(([s, n]) => (
        <Toggle key={s} on={source === s} onClick={() => onPick(source === s ? null : s)}>
          <span style={{ textTransform: "capitalize" }}>{s}</span> {n}
        </Toggle>
      ))}
    </div>
  );
}

function News({ ticker, theme }) {
  const { data, error } = useData(paths.news(ticker));
  const [source, setSource] = useState(null);
  const [limit, setLimit] = useState(15);
  const C = PALETTE[theme];
  if (!data) return <Card title="News coverage"><Loading error={error} /></Card>;
  const days = perDay(data.items);
  return (
    <Card title="News coverage">
      {days.length > 1 && (
        <div style={{ height: 120 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={days} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
              <XAxis dataKey="day" tickFormatter={(d) => fmtDate(d, { month: "short", day: "numeric" })} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={{ stroke: C.line }} minTickGap={24} />
              <YAxis allowDecimals={false} width={28} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fill: C.grid }} content={({ active, payload }) => active && payload?.length ? (
                <div className="chart-tip">{fmtDate(payload[0].payload.day)}: {payload[0].value} article{payload[0].value === 1 ? "" : "s"}</div>
              ) : null} />
              <Bar dataKey="count" fill={C.bar} radius={[1, 1, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <p className="note">
        Articles per day for the latest {data.items.length} stories mentioning {ticker}. Scoring each story as positive,
        negative or neutral needs a sentiment model.
      </p>
      {data.items.length ? (
        <>
          <SourceFilter items={data.items} source={source} onPick={(s) => { setSource(s); setLimit(15); }} />
          <NewsList items={source ? data.items.filter((n) => n.source === source) : data.items} limit={limit} />
          {(source ? data.items.filter((n) => n.source === source) : data.items).length > limit && (
            <button className="btn btn-small" style={{ marginTop: 12 }} onClick={() => setLimit(limit + 15)}>
              Show more stories
            </button>
          )}
        </>
      ) : (
        <p className="muted">No recent stories mention {ticker}.</p>
      )}
    </Card>
  );
}

// Tone of the latest 8-Ks from our own model (trained on how stocks reacted to 8-K wording, 2016-2021; validated on
// 2022-2026 non-earnings filings). Earnings releases are not scored: their move is about the numbers, not the words.
const toneClass = (lean) => (lean === "Positive" ? "up" : lean === "Negative" ? "down" : "");

function FilingToneGauge({ tone }) {
  const { data, error } = tone;
  if (!data) return error ? <div className="tile muted small" style={{ minHeight: 92 }}>Filing tone unavailable</div> : <Loading height={92} />;
  return (
    <div className="tile" style={{ minHeight: 92 }}>
      <div className="h">Filing tone</div>
      {data.lean ? (
        <>
          <strong className={toneClass(data.lean)}>{data.lean}</strong>{" "}
          <span className="muted small">latest {data.n} non-earnings 8-K{data.n === 1 ? "" : "s"}</span>
        </>
      ) : (
        <span className="muted small">{data.available ? "No recent non-earnings 8-Ks" : "Model not built"}</span>
      )}
    </div>
  );
}

function FilingTone({ tone, ticker }) {
  const { data, error } = tone;
  if (!data) return <Card title="Filing tone"><Loading error={error} /></Card>;
  return (
    <Card title="Filing tone">
      {data.filings.length ? (
        <ul className="list">
          {data.filings.map((f) => (
            <li key={f.accession} className="news-item">
              <div style={{ flex: "1 1 240px", minWidth: 0 }}>
                {f.url ? <a href={f.url} target="_blank" rel="noreferrer">{f.topic}</a> : f.topic}
              </div>
              <div className="news-meta">
                {f.earnings ? <span className="muted">Not scored</span> : f.lean ? <strong className={toneClass(f.lean)}>{f.lean}</strong> : <span className="muted">No text</span>}
                , {fmtDate(f.filed)}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{data.available ? `No 8-Ks on file for ${ticker}.` : "The filing tone model has not been built on this server."}</p>
      )}
      <p className="note">
        Our own model, trained on how stocks moved the day each 8-K came out. On 2022-2026 filings it matched the
        direction of the day's move more often than chance, but weakly, and it says nothing about the days after.
        Earnings releases are not scored: their move depends on the numbers against expectations, not the wording.
      </p>
    </Card>
  );
}

// Buy / hold / sell split of analyst ratings, from Finnhub's monthly recommendation trends
const split = (r) => {
  const buy = r.strong_buy + r.buy;
  const sell = r.sell + r.strong_sell;
  return { buy, hold: r.hold, sell, total: buy + r.hold + sell };
};

function RatingBar({ r }) {
  const s = split(r);
  if (!s.total) return null;
  const seg = (n, color) => n > 0 && <div style={{ flex: n, background: color }} />;
  return (
    <div
      style={{ display: "flex", height: 10, overflow: "hidden", border: "1px solid var(--line)" }}
      role="img"
      aria-label={`${s.buy} buy, ${s.hold} hold, ${s.sell} sell`}
    >
      {seg(s.buy, "var(--up)")}
      {seg(s.hold, "var(--line)")}
      {seg(s.sell, "var(--down)")}
    </div>
  );
}

function WallStreetGauge({ analyst }) {
  const r = analyst.data?.ratings?.[0];
  if (!r) {
    return analyst.loading ? (
      <Loading height={92} />
    ) : (
      <div className="tile" style={{ minHeight: 92 }}>
        <div className="h">Wall Street</div>
        <span className="muted small">No analyst ratings for this stock</span>
      </div>
    );
  }
  const s = split(r);
  const lean = s.buy / s.total >= 0.6 ? "Buy-leaning" : s.sell / s.total >= 0.3 ? "Sell-leaning" : "Mixed";
  return (
    <div className="tile" style={{ minHeight: 92 }}>
      <div className="h">Wall Street</div>
      <strong>{lean}</strong> <span className="muted small">{pct(s.buy / s.total, 0)} buy of {s.total} analysts</span>
      <div style={{ marginTop: 10 }}><RatingBar r={r} /></div>
    </div>
  );
}

// Enforcement actions and congressional attention over 5 years, from the same source as the card below
function RegulatoryGauge({ ticker }) {
  const { data, error } = useData(paths.regulatory(ticker));
  if (!data) return error ? <div className="tile muted small" style={{ minHeight: 92 }}>Regulatory data unavailable</div> : <Loading height={92} />;
  const { enforcement, congress } = data.counts;
  const level = enforcement >= 3 ? "High" : enforcement > 0 || congress >= 5 ? "Elevated" : "Low";
  return (
    <div className="tile" style={{ minHeight: 92 }}>
      <div className="h">Regulatory pressure</div>
      <strong className={level === "High" ? "down" : ""}>{level}</strong>{" "}
      <span className="muted small">
        {enforcement} enforcement, {congress} in Congress, 5 years
      </span>
    </div>
  );
}

function Analysts({ analyst }) {
  const rows = analyst.data?.ratings ?? [];
  return (
    <Card title="Wall Street analysts">
      {rows.length ? (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Month</th>
                <th className="r">Buy</th>
                <th className="r">Hold</th>
                <th className="r">Sell</th>
                <th style={{ width: "40%" }} />
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const s = split(r);
                return (
                  <tr key={r.period}>
                    <td>{fmtDate(r.period, { month: "short", year: "numeric" })}</td>
                    <td className="r num">{s.buy}</td>
                    <td className="r num">{s.hold}</td>
                    <td className="r num">{s.sell}</td>
                    <td><RatingBar r={r} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : analyst.loading ? (
        <Loading height={120} />
      ) : (
        <p className="muted">{analyst.error?.message ?? "No analyst coverage."}</p>
      )}
    </Card>
  );
}

export default function Sentiment({ ticker, theme }) {
  const analyst = useData(paths.analyst(ticker));
  const tone = useData(paths.filingTone(ticker));
  return (
    <>
      <Card title="Sentiment at a glance">
        <div className="grid4">
          <WallStreetGauge analyst={analyst} />
          <FilingToneGauge tone={tone} />
          <RegulatoryGauge ticker={ticker} />
        </div>
      </Card>
      <div className="row">
        <div className="main"><News ticker={ticker} theme={theme} /></div>
        <div className="side">
          <Analysts analyst={analyst} />
          <FilingTone tone={tone} ticker={ticker} />
        </div>
      </div>
      <div className="row">
        <div className="half">
          <RegulatoryPressure ticker={ticker} />
        </div>
        <div className="half">
          <Card title="Company guidance">
            <Guidance ticker={ticker} />
          </Card>
        </div>
      </div>
    </>
  );
}
