import { useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { paths, useData } from "../api.js";
import { Card, Hatch, Icon, Loading, Pending, Segmented } from "../components/ui.jsx";
import { fmtDate, pct, timeAgo } from "../format.js";
import { PALETTE } from "../theme.js";
import { Guidance, PoliticalRisk, RegulatoryPressure } from "./Regulatory.jsx";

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
            {n.source && <span className="cap">{n.source}</span>}, {timeAgo(n.time)}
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
    <div className="seg-row">
      <Segmented
        label="Filter by outlet"
        value={source ?? ""}
        onChange={(v) => onPick(v || null)}
        options={[["", <>All <span className="seg-count">{items.length}</span></>],
          ...top.map(([s, n]) => [s, <><span className="cap">{s}</span> <span className="seg-count">{n}</span></>])]}
      />
    </div>
  );
}

function News({ ticker, theme }) {
  const { data, error } = useData(paths.news(ticker));
  const [source, setSource] = useState(null);
  const [limit, setLimit] = useState(15);
  const C = PALETTE[theme];
  if (!data) return <Card className="sheet" title="News coverage"><Loading error={error} /></Card>;
  const days = perDay(data.items);
  return (
    <Card className="sheet" title="News coverage">
      {days.length > 1 && (
        <div style={{ height: 120 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={days} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
              <XAxis dataKey="day" tickFormatter={(d) => fmtDate(d, { month: "short", day: "numeric" })} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} tickMargin={6} minTickGap={24} />
              <YAxis allowDecimals={false} width={28} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fill: C.grid, fillOpacity: 0.6 }} content={({ active, payload }) => active && payload?.length ? (
                <div className="chart-tip">{fmtDate(payload[0].payload.day)}: {payload[0].value} article{payload[0].value === 1 ? "" : "s"}</div>
              ) : null} />
              <defs><Hatch id="hatch-news" color={C.bar} gap={3} /></defs>
              <Bar dataKey="count" fill="url(#hatch-news)" stroke={C.bar} strokeWidth={1} radius={[1, 1, 0, 0]} maxBarSize={20} animationDuration={700} animationEasing="ease-out" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <p className="note">
        Articles per day for the latest {data.items.length} stories mentioning {ticker}.
      </p>
      {data.items.length ? (
        <>
          <SourceFilter items={data.items} source={source} onPick={(s) => { setSource(s); setLimit(15); }} />
          <NewsList items={source ? data.items.filter((n) => n.source === source) : data.items} limit={limit} />
          {(source ? data.items.filter((n) => n.source === source) : data.items).length > limit && (
            <button type="button" className="ghost more" onClick={() => setLimit(limit + 15)}>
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
function Lean({ lean, className = "" }) {
  const dir = lean === "Positive" ? "up" : lean === "Negative" ? "down" : null;
  return <strong className={`${toneClass(lean)} ${className}`}>{dir && <><Icon name={dir} /> </>}{lean}</strong>;
}

function FilingToneGauge({ tone }) {
  const { data, error } = tone;
  return (
    <div className="sheet glance">
      <h2 className="tile-label">Filing tone</h2>
      {!data ? (
        <>
          <strong className="tile-value">{error ? "Unavailable" : <Pending w="7em" />}</strong>
          <div className="muted small">{error ? error.message : "Reading recent 8-Ks"}</div>
        </>
      ) : data.lean ? (
        <>
          <Lean lean={data.lean} className="tile-value" />
          <div className="muted small">Latest {data.n} non-earnings 8-K{data.n === 1 ? "" : "s"}</div>
        </>
      ) : (
        <>
          <strong className="tile-value">No reading</strong>
          <div className="muted small">{data.available ? "No recent non-earnings 8-Ks" : "Not available yet"}</div>
        </>
      )}
    </div>
  );
}

function FilingTone({ tone, ticker }) {
  const { data, error } = tone;
  if (!data) return <Card className="sheet" title="Filing tone"><Loading error={error} /></Card>;
  return (
    <Card className="sheet" title="Filing tone">
      {data.filings.length ? (
        <ul className="list">
          {data.filings.map((f) => (
            <li key={f.accession} className="news-item">
              <div style={{ flex: "1 1 240px", minWidth: 0 }}>
                {f.url ? <a href={f.url} target="_blank" rel="noreferrer">{f.topic}</a> : f.topic}
              </div>
              <div className="news-meta">
                {f.earnings ? <span className="muted">Not scored</span> : f.lean ? <Lean lean={f.lean} /> : <span className="muted">No text</span>}
                , {fmtDate(f.filed)}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{data.available ? `No 8-Ks on file for ${ticker}.` : "Filing tone is not available yet."}</p>
      )}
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
      className="rating-bar"
      role="img"
      aria-label={`${s.buy} buy, ${s.hold} hold, ${s.sell} sell`}
    >
      {seg(s.buy, "var(--up)")}
      {seg(s.hold, "var(--hold)")}
      {seg(s.sell, "var(--down)")}
    </div>
  );
}

function WallStreetGauge({ analyst }) {
  const r = analyst.data?.ratings?.[0];
  if (!r) {
    return (
      <div className="sheet glance">
        <h2 className="tile-label">Wall Street</h2>
        <strong className="tile-value">{analyst.loading ? <Pending w="7em" /> : "No ratings"}</strong>
        <div className="muted small">{analyst.loading ? "Reading analyst ratings" : "No analyst ratings for this stock"}</div>
      </div>
    );
  }
  const s = split(r);
  const lean = s.buy / s.total >= 0.6 ? "Buy-leaning" : s.sell / s.total >= 0.3 ? "Sell-leaning" : "Mixed";
  return (
    <div className="sheet glance">
      <h2 className="tile-label">Wall Street</h2>
      <strong className="tile-value">{lean}</strong>
      <div className="muted small">{pct(s.buy / s.total, 0)} buy of {s.total} analysts</div>
      <div className="tile-bar"><RatingBar r={r} /></div>
    </div>
  );
}

// Enforcement actions and congressional attention over 5 years, from the same source as the card below
function RegulatoryGauge({ ticker }) {
  const { data, error } = useData(paths.regulatory(ticker));
  if (!data) {
    return (
      <div className="sheet glance">
        <h2 className="tile-label">Regulatory pressure</h2>
        <strong className="tile-value">{error ? "Unavailable" : <Pending w="7em" />}</strong>
        <div className="muted small">{error ? error.message : "Loading regulatory records"}</div>
      </div>
    );
  }
  const { enforcement, congress } = data.counts;
  const level = enforcement >= 3 ? "High" : enforcement > 0 || congress >= 5 ? "Elevated" : "Low";
  return (
    <div className="sheet glance">
      <h2 className="tile-label">Regulatory pressure</h2>
      <strong className={`tile-value ${level === "High" ? "bad" : ""}`}>{level}</strong>
      <div className="muted small">{enforcement} enforcement, {congress} in Congress, 5 years</div>
    </div>
  );
}

function Analysts({ analyst }) {
  const rows = analyst.data?.ratings ?? [];
  return (
    <Card className="sheet" title="Wall Street analysts">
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
                    <td className="nowrap">{fmtDate(r.period, { month: "short", year: "numeric" })}</td>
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

export default function Sentiment({ ticker, theme, profile }) {
  const analyst = useData(paths.analyst(ticker));
  const tone = useData(paths.filingTone(ticker));
  return (
    <>
      <div className="sheet-grid three" role="group" aria-label="Sentiment at a glance">
        <WallStreetGauge analyst={analyst} />
        <FilingToneGauge tone={tone} />
        <RegulatoryGauge ticker={ticker} />
      </div>
      <div className="stock-grid">
        <News ticker={ticker} theme={theme} />
        <div className="side-stack">
          <Analysts analyst={analyst} />
          <FilingTone tone={tone} ticker={ticker} />
        </div>
      </div>
      <PoliticalRisk ticker={ticker} profile={profile} />
      <div className="sheet-grid two pack">
        <RegulatoryPressure ticker={ticker} />
        <Card className="sheet" title="Company guidance">
          <Guidance ticker={ticker} />
        </Card>
      </div>
    </>
  );
}
