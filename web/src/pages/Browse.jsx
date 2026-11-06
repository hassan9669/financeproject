import { useEffect, useState } from "react";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { marketEvery, paths, useData, usePoll } from "../api.js";
import { Card, Loading, Move, Placeholder, Tabs } from "../components/ui.jsx";
import { fmtDate, money } from "../format.js";
import { navigate, stockPath, useLocation } from "../router.js";
import { Link } from "../components/Link.jsx";
import { PALETTE } from "../theme.js";
import { TopTable } from "./Home.jsx";

const FAMILIES = [
  { key: "NYSE", exchange: "NYSE" },
  { key: "Nasdaq", exchange: "Nasdaq", composite: true },
  { key: "S&P 500", etf: "SPY", count: 500 },
  { key: "Dow 30", etf: "DIA", count: 30 },
];
const RANGES = ["1D", "1M", "1Y", "5Y"];

// An ETF's price, or with `composite` the Nasdaq Composite index level (no dollar sign)
function EtfChart({ etf, range, theme, composite = false }) {
  const { data, error } = useData(composite ? paths.composite(range) : paths.history(etf, range));
  const fmtV = composite ? (v) => Math.round(v).toLocaleString("en-US") : money;
  const C = PALETTE[theme];
  if (!data) return <Loading height={180} error={error} />;
  const pts = data.points.map((p) => ({ t: p.t, close: p.close }));
  if (pts.length < 2) return <Loading height={180}>No data yet for this range</Loading>;
  const first = pts[0].close;
  const last = pts.at(-1).close;
  const fmtT = data.intraday
    ? (t) => new Date(t).toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" })
    : (t) => fmtDate(t, { month: "short", year: range === "5Y" ? "2-digit" : undefined, day: range === "5Y" ? undefined : "numeric" });
  return (
    <>
      <div style={{ height: 180 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={pts} margin={{ top: 6, right: 6, bottom: 0, left: 0 }}>
            <XAxis dataKey="t" tickFormatter={fmtT} minTickGap={48} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={{ stroke: C.line }} />
            <YAxis domain={["auto", "auto"]} width={composite ? 60 : 52} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} tickFormatter={(v) => (composite ? Math.round(v).toLocaleString("en-US") : `$${Math.round(v)}`)} />
            <Tooltip content={({ active, payload }) => active && payload?.length ? (
              <div className="chart-tip num">{fmtT(payload[0].payload.t)}: {fmtV(payload[0].value)}</div>
            ) : null} />
            <Line dataKey="close" stroke={C.accent} dot={false} strokeWidth={2} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="muted small">
        {composite ? "Nasdaq Composite" : etf} {fmtV(last)}, <Move frac={last / first - 1} /> over {range === "1D" ? "the day" : range}
      </div>
    </>
  );
}

function MoversTable({ exchange, index }) {
  const { data, error } = usePoll(index ? paths.indexMovers(index) : paths.movers(exchange), marketEvery);
  if (!data) return <Loading height={120} error={error} />;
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
      <table style={{ minWidth: 360 }}>
        <thead>
          <tr><th>Top movers</th><th className="r">Price</th><th className="r">Change</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.ticker}>
              <td><Link to={stockPath(r.ticker)}><strong>{r.ticker}</strong></Link> <span className="muted small">{r.name}</span></td>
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
    <Card title={`All ${exchange} companies`} action={data && <span className="muted small">{data.count.toLocaleString()} listed</span>}>
      <input
        className="tab"
        style={{ width: "100%", maxWidth: 360, padding: "8px 12px", marginBottom: 12, cursor: "text" }}
        placeholder="Filter by ticker or name"
        value={q}
        onChange={(e) => { setQ(e.target.value); setPage(1); }}
        aria-label={`Filter ${exchange} companies`}
      />
      {!data ? <Loading error={error} /> : (
        <>
          <div className="grid4" style={{ gap: "4px 16px" }}>
            {data.companies.map((c) => (
              <Link key={c.ticker} to={stockPath(c.ticker)} style={{ display: "flex", gap: 8, minWidth: 0, padding: "4px 0" }}>
                <strong style={{ minWidth: 52 }}>{c.ticker}</strong>
                <span className="muted" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{c.name}</span>
              </Link>
            ))}
          </div>
          {pages > 1 && (
            <div className="tabs" style={{ marginTop: 12 }}>
              <button className="tab" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span className="muted small">Page {page} of {pages}</span>
              <button className="tab" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          )}
        </>
      )}
    </Card>
  );
}

function FamilyCard({ f, range, theme }) {
  const count = useData(f.exchange ? paths.family(f.exchange, "", 1) : null);
  return (
    <Card title={f.key} action={<span className="muted small">{f.exchange ? (count.data ? `${count.data.count.toLocaleString()} listed companies` : "…") : `${f.count} companies`}</span>}>
      {f.etf || f.composite ? (
        <EtfChart etf={f.etf} range={range} theme={theme} composite={f.composite} />
      ) : (
        <Placeholder height={180} needs="a free NYSE Composite data source (none found yet)">
          {f.key} Composite index chart
        </Placeholder>
      )}
      <div style={{ marginTop: 12 }}>
        {f.exchange ? <MoversTable exchange={f.exchange} /> : <MoversTable index={f.key} />}
      </div>
    </Card>
  );
}

function TopTen() {
  const { data, error } = usePoll(paths.marketTop, marketEvery);
  return (
    <Card title="Top 10 stocks" id="top" action={data && <span className="muted small">Ranked by: {data.ranking.toLowerCase()}</span>}>
      {data ? (
        <TopTable
          rows={data.rows}
          extra={{
            head: [<th key="f">Family</th>, <th key="e">Next earnings</th>],
            cell: (r) => [<td key="f"><span className="chip">{r.exchange}</span></td>, <NextEarningsCell key="e" ticker={r.ticker} />],
          }}
        />
      ) : (
        <Loading error={error} />
      )}
    </Card>
  );
}

function NextEarningsCell({ ticker }) {
  const { data, error } = useData(paths.earnings(ticker));
  const next = data?.next;
  return (
    <td className="small num" style={{ whiteSpace: "nowrap" }}>
      {next ? `${fmtDate(next.date, { month: "short", day: "numeric" })} (est.)` : error || data ? <span className="muted">n/a</span> : "…"}
    </td>
  );
}

export default function Browse({ theme }) {
  const { query } = useLocation();
  const family = query.get("family") ?? "all";
  const [range, setRange] = useState("1Y");
  const shown = family === "all" ? FAMILIES : FAMILIES.filter((f) => f.key === family);
  const single = shown.length === 1 ? shown[0] : null;

  useEffect(() => {
    if (window.location.hash === "#top") document.getElementById("top")?.scrollIntoView();
  }, []);

  return (
    <main className="wrap">
      <h1 style={{ margin: "4px 0 16px", fontSize: 28, letterSpacing: "-.015em" }}>Markets by family</h1>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0 24px", alignItems: "center" }}>
        <Tabs
          options={[["all", "All families"], ...FAMILIES.map((f) => [f.key, f.key])]}
          value={family}
          onChange={(k) => navigate(k === "all" ? "/browse" : `/browse?family=${encodeURIComponent(k)}`)}
          label="Family"
        />
        <Tabs options={RANGES} value={range} onChange={setRange} label="Chart range" />
      </div>

      <div className="row" style={{ marginTop: 4 }}>
        {shown.map((f) => (
          <div key={f.key} className="half"><FamilyCard f={f} range={range} theme={theme} /></div>
        ))}
      </div>

      {single?.exchange && <div className="row"><div className="main"><CompanyList exchange={single.exchange} /></div></div>}
      {single?.etf && (
        <div className="row">
          <div className="main">
            <Card title={`${single.key} members`}>
              <Placeholder height={120} needs="an index constituents list">All {single.count} companies with price and change</Placeholder>
            </Card>
          </div>
        </div>
      )}

      <div className="row"><div className="main"><TopTen /></div></div>
    </main>
  );
}
