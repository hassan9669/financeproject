import { useEffect, useId, useState } from "react";
import { Area, AreaChart, CartesianGrid, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { marketEvery, paths, useData, usePoll } from "../api.js";
import { Card, Loading, Move, Pending, Segmented, SortTh, useSort } from "../components/ui.jsx";
import { fmtDate, money, companyName } from "../format.js";
import { navigate, stockPath, useLocation } from "../router.js";
import { Link } from "../components/Link.jsx";
import { PALETTE } from "../theme.js";
import { MeasureLabel, hasSpan, spanColor, useMeasure } from "../components/measure.jsx";
import IndexTiles, { points } from "../components/IndexTiles.jsx";
import BrowseRail from "./BrowseRail.jsx";

// Every family charts its real index in points (Yahoo: ^NYA, ^IXIC, ^GSPC, ^DJI); the key doubles as the index name
const FAMILIES = [
  { key: "NYSE", exchange: "NYSE" },
  { key: "Nasdaq", exchange: "Nasdaq" },
  { key: "S&P 500", count: 500 },
  { key: "Dow 30", count: 30 },
];
const FAMILY_OPTIONS = [["all", "All"], ...FAMILIES.map((f) => [f.key, f.key])];
const RANGES = ["1D", "1M", "1Y", "5Y"];
const OVER = { "1D": "today", "1M": "over 1M", "1Y": "over 1Y", "5Y": "over 5Y" };

// The family's index level in points: the key figure and its move over the range, then a smooth line over a wash of
// its direction's colour
function IndexChart({ index, range, theme }) {
  const { data, error } = useData(paths.composite(range, index));
  const [sel, setSel, measure] = useMeasure();
  const [lastRange, setLastRange] = useState(range);
  // recharts takes the gradient as url(#id), so the id has to be plain letters and digits
  const grad = `wash${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  if (range !== lastRange) {
    setLastRange(range);
    setSel(null);
  }
  const fmtV = (v) => points(v);
  const C = PALETTE[theme];
  if (!data) return <Loading height={276} error={error} />;
  const pts = data.points.map((p) => ({ t: p.t, close: p.close }));
  if (pts.length < 2) return <Loading height={276}>No data yet for this range</Loading>;
  const first = pts[0].close;
  const last = pts.at(-1).close;
  const fmtT = data.intraday
    ? (t) => new Date(t).toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" })
    : (t) => fmtDate(t, { month: "short", year: range === "5Y" ? "2-digit" : undefined, day: range === "5Y" ? undefined : "numeric" });
  const tipT = data.intraday ? fmtT : (t) => fmtDate(t, { month: "short", day: "numeric", year: "numeric" });
  const span = hasSpan(sel) ? spanColor(sel, "t", C) : null;
  const line = last >= first ? C.up : C.down;
  return (
    <>
      <div className="keyfig">
        <span className="keyfig-label">{data.label}</span>
        <span className="keyfig-value num">{fmtV(last)}</span>
        <span className="keyfig-move">
          <Move frac={last / first - 1} /> <span className="muted">{OVER[range]}</span>
        </span>
      </div>
      <div className="chart-wrap" style={{ height: 200 }}>
        {span && <MeasureLabel sel={sel} xKey="t" label={(r) => tipT(r.t)} fmt={fmtV} left={64} />}
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={pts} margin={{ top: 6, right: 4, bottom: 0, left: 0 }} {...measure(pts)}>
            <defs>
              <linearGradient id={grad} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={line} stopOpacity={0.18} />
                <stop offset="100%" stopColor={line} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke={C.grid} />
            <XAxis dataKey="t" tickFormatter={fmtT} minTickGap={48} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} tickMargin={8} />
            <YAxis
              domain={["auto", "auto"]}
              width={56}
              tickCount={4}
              tick={{ fill: C.muted, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v) => points(v, 0)}
            />
            <Tooltip
              content={({ active, payload }) => active && payload?.length ? (
                <div className="chart-tip num">{tipT(payload[0].payload.t)}: {fmtV(payload[0].value)}</div>
              ) : null}
              cursor={{ stroke: C.line, strokeWidth: 1 }}
            />
            {span && <ReferenceArea x1={sel.a.t} x2={sel.b.t} fill={span} fillOpacity={0.1} stroke="none" />}
            <Area
              type="monotone"
              dataKey="close"
              stroke={line}
              strokeWidth={2}
              fill={`url(#${grad})`}
              dot={false}
              activeDot={{ r: 4, fill: line, stroke: C.surface, strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <p className="hint">Drag across the chart to measure a move.</p>
    </>
  );
}

function MoversTable({ exchange, index }) {
  const { data, error } = usePoll(index ? paths.indexMovers(index) : paths.movers(exchange), marketEvery);
  if (!data) return <Loading height={160} error={error} />;
  const rows = [...data.gainers.slice(0, 3), ...data.losers.slice(0, 3)];
  if (!rows.length) {
    return (
      <p className="muted small">
        {index ? `No ${index} price changes yet today.` : `No ${exchange} stocks above $5 among today's biggest movers.`}
      </p>
    );
  }
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr><th>Top movers today</th><th className="r">Price</th><th className="r">Change</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.ticker}>
              <td><Link to={stockPath(r.ticker)} className="co-link"><strong>{r.ticker}</strong> <span className="muted small">{companyName(r.name)}</span></Link></td>
              <td className="r num">{money(r.price)}</td>
              <td className="r"><Move percent={r.change_pct} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CompanyList({ exchange }) {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const { data, error } = useData(paths.family(exchange, q.trim(), page));
  const pages = data ? Math.ceil(data.count / 50) : 1;
  return (
    <Card className="sheet wide sheet-gap" title={`All ${exchange} companies`} action={data && <span className="muted small">{data.count.toLocaleString()} listed</span>}>
      <input
        className="field"
        placeholder="Filter by ticker or name"
        value={q}
        onChange={(e) => { setQ(e.target.value); setPage(1); }}
        aria-label={`Filter ${exchange} companies`}
      />
      {!data ? <Loading error={error} /> : (
        <>
          <div className="link-grid">
            {data.companies.map((c) => (
              <Link key={c.ticker} to={stockPath(c.ticker)}>
                <strong>{c.ticker}</strong>
                <span className="muted">{companyName(c.name)}</span>
              </Link>
            ))}
          </div>
          {pages > 1 && (
            <div className="pager">
              <button type="button" className="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span className="muted small num">Page {page} of {pages}</span>
              <button type="button" className="ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          )}
        </>
      )}
    </Card>
  );
}

// Every member of an index with live price and today's change; sortable and filterable
function MembersList({ index }) {
  const { data, error } = usePoll(paths.members(index), marketEvery);
  const [q, setQ] = useState("");
  const filtered = (data?.rows ?? []).filter(
    (r) => !q || r.ticker.includes(q.toUpperCase()) || (r.name ?? "").toUpperCase().includes(q.toUpperCase()),
  );
  const [rows, sortBy] = useSort(
    filtered,
    { ticker: (r) => r.ticker, exchange: (r) => r.exchange, price: (r) => r.price, change: (r) => r.change_pct },
    { key: "change", dir: "desc" },
  );
  return (
    <Card className="sheet wide sheet-gap" title={`${index} members`} action={data && <span className="muted small">{data.rows.length} with prices today</span>}>
      <div className="controls" style={{ marginBottom: 16 }}>
        <input
          className="field"
          placeholder="Filter by ticker or name"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label={`Filter ${index} members`}
        />
        <span className="muted small">Click a column heading to sort</span>
      </div>
      {!data ? <Loading error={error} /> : (
        <div className="scroll" style={{ maxHeight: 560, overflowY: "auto" }}>
          <table className={rows.length > 12 ? "long" : ""}>
            <thead>
              <tr>
                <SortTh {...sortBy} col="ticker" text>Company</SortTh>
                <SortTh {...sortBy} col="exchange" text>Family</SortTh>
                <SortTh {...sortBy} col="price" className="r">Price</SortTh>
                <SortTh {...sortBy} col="change" className="r">Today</SortTh>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.ticker}>
                  <td><Link to={stockPath(r.ticker)} className="co-link"><strong>{r.ticker}</strong> <span className="muted small">{companyName(r.name)}</span></Link></td>
                  <td className="small muted">{r.exchange}</td>
                  <td className="r num">{money(r.price)}</td>
                  <td className="r"><Move percent={r.change_pct} digits={2} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function FamilyCard({ f, range, theme, wide }) {
  const count = useData(f.exchange ? paths.family(f.exchange, "", 1) : null);
  return (
    <Card className={wide ? "sheet wide" : "sheet"} title={f.key} action={<span className="muted small">{f.exchange ? (count.data ? `${count.data.count.toLocaleString()} listed companies` : <Pending w="9em" />) : `${f.count} companies`}</span>}>
      <IndexChart index={f.key} range={range} theme={theme} />
      <div style={{ marginTop: 24 }}>
        {f.exchange ? <MoversTable exchange={f.exchange} /> : <MoversTable index={f.key} />}
      </div>
    </Card>
  );
}

function useMainWidth() {
  const [width, setWidth] = useState(() => document.querySelector(".layout-main")?.clientWidth ?? window.innerWidth);
  useEffect(() => {
    const el = document.querySelector(".layout-main");
    if (!el) return undefined;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return width;
}

export default function Browse({ theme, watchlist }) {
  const { query } = useLocation();
  const family = query.get("family") ?? "all";
  const [range, setRange] = useState("1Y");
  const shown = family === "all" ? FAMILIES : FAMILIES.filter((f) => f.key === family);
  const single = shown.length === 1 ? shown[0] : null;
  // the right rail only exists where the page would otherwise sit in a sea of paper: 1600px of room for content,
  // measured beside the side navigation (so collapsing it can bring the rail in)
  const rail = useMainWidth() >= 1600;

  return (
    <main className={`wrap${rail ? " with-rail" : ""}`}>
      <h1 className="page-title">Markets by family</h1>
      <div className="controls">
        <Segmented
          options={FAMILY_OPTIONS}
          value={family}
          onChange={(k) => navigate(k === "all" ? "/browse" : `/browse?family=${encodeURIComponent(k)}`)}
          label="Family"
        />
        <Segmented options={RANGES} value={range} onChange={setRange} label="Chart range" />
      </div>

      <div className="browse-layout">
        <div className="browse-main">
          <IndexTiles sheets />

          <div className={`sheet-grid${single ? "" : " two pack"}`}>
            {shown.map((f) => <FamilyCard key={f.key} f={f} range={range} theme={theme} wide={!!single} />)}
          </div>

          {single?.exchange && <CompanyList exchange={single.exchange} />}
          {single && !single.exchange && <MembersList index={single.key} />}

          <p className="page-foot">
            Looking for the biggest names? See the <Link to="/top">most traded stocks</Link> or{" "}
            <Link to="/earnings">this week's earnings</Link>.
          </p>
        </div>
        {rail && <BrowseRail watchlist={watchlist} />}
      </div>
    </main>
  );
}
