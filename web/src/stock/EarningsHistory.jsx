import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Hatch, Loading, Move, Segmented } from "../components/ui.jsx";
import { compactMoney, fmtDate, money, pct } from "../format.js";
import { PALETTE } from "../theme.js";

const METRICS = [
  ["eps", "EPS"],
  ["revenue", "Revenue"],
  ["net_income", "Net income"],
  ["margins", "Margins"],
];
const MARGINS = [
  ["gross_margin", "Gross"],
  ["operating_margin", "Operating"],
  ["net_margin", "Net"],
];
const fmt = { eps: (v) => money(v), revenue: compactMoney, net_income: compactMoney };

function Tip({ active, payload, metric }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <div className="chart-tip">
      <div className="muted">{r.label}, ended {fmtDate(r.end)}</div>
      {metric === "margins" ? (
        MARGINS.map(([k, l]) => r[k] != null && <div key={k} className="num">{l}: {pct(r[k])}</div>)
      ) : (
        <>
          <div className="num"><strong>{r[metric] != null ? fmt[metric](r[metric]) : "n/a"}</strong></div>
          {r.yoy != null && <div>vs a year earlier: <Move frac={r.yoy} /></div>}
        </>
      )}
    </div>
  );
}

// Finnhub's free tier has EPS against consensus for the last 4 quarters, keyed by quarter end. A release belongs to the
// quarter that ended 10 to 110 days before it.
function surpriseFor(released, quarters) {
  const day = Date.parse(released.slice(0, 10));
  return quarters?.find((q) => {
    const gap = (day - Date.parse(q.period)) / 86_400_000;
    return gap >= 10 && gap <= 110;
  });
}

export default function EarningsHistory({ financials, earnings, analyst, theme }) {
  const quarters = analyst?.beat?.quarters;
  const [metric, setMetric] = useState("eps");
  const [period, setPeriod] = useState("quarterly");
  const [full, setFull] = useState(false);
  const C = PALETTE[theme];
  const f = financials.data;

  let body;
  if (!f) body = <Loading height={280} error={financials.error} />;
  else {
    const all = f[period];
    const perYear = period === "quarterly" ? 4 : 1;
    const shown = full ? all : all.slice(-5 * perYear);
    const rows = shown.map((r) => {
      const i = all.indexOf(r);
      const prior = all[i - perYear];
      const k = metric === "margins" ? null : metric;
      const yoy = k && prior?.[k] && r[k] != null && prior[k] > 0 ? r[k] / prior[k] - 1 : null;
      return { ...r, yoy };
    });
    const axis = { tick: { fill: C.muted, fontSize: 12 }, tickLine: false };
    body = rows.length ? (
      <div style={{ height: 280 }}>
        <ResponsiveContainer width="100%" height="100%">
          {metric === "margins" ? (
            <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke={C.grid} />
              <XAxis dataKey="label" {...axis} axisLine={false} tickMargin={8} minTickGap={16} />
              <YAxis tickFormatter={(v) => pct(v, 0)} width={48} axisLine={false} {...axis} />
              <Tooltip content={<Tip metric="margins" />} cursor={{ stroke: C.line, strokeWidth: 1 }} />
              <Legend wrapperStyle={{ fontSize: 12, color: C.muted }} iconType="plainline" />
              {MARGINS.map(([k, l], i) => (
                <Line key={k} type="monotone" dataKey={k} name={l} dot={false} strokeWidth={2} isAnimationActive={false}
                  activeDot={{ r: 4, stroke: C.surface, strokeWidth: 2 }}
                  stroke={[C.s1, C.s2, C.s2][i]} strokeDasharray={i === 1 ? "5 4" : undefined} connectNulls />
              ))}
            </LineChart>
          ) : (
            <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke={C.grid} />
              <XAxis dataKey="label" {...axis} axisLine={false} tickMargin={8} minTickGap={16} />
              <YAxis tickFormatter={(v) => (metric === "eps" ? `$${v}` : compactMoney(v))} width={56} axisLine={false} {...axis} />
              <Tooltip content={<Tip metric={metric} />} cursor={{ fill: C.grid, fillOpacity: 0.6 }} />
              <defs><Hatch id="hatch-earnings" color={C.bar} /></defs>
              <Bar dataKey={metric} fill="url(#hatch-earnings)" stroke={C.bar} strokeWidth={1} radius={[1, 1, 0, 0]} maxBarSize={40} animationDuration={700} animationEasing="ease-out" />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    ) : (
      <Loading height={280}>No reported figures for this metric</Loading>
    );
  }

  const reports = earnings.data?.reports.slice(-8).reverse() ?? [];
  return (
    <Card
      title="Earnings history"
      className="sheet"
      action={
        <button type="button" className="ghost" onClick={() => setFull(!full)} disabled={!f}>
          {full ? "Show last 5 years" : "Expand to full history"}
        </button>
      }
    >
      <div className="controls chart-controls">
        <Segmented options={METRICS} value={metric} onChange={setMetric} label="Metric" />
        <Segmented options={[["quarterly", "Quarterly"], ["annual", "Annual"]]} value={period} onChange={setPeriod} label="Period" />
      </div>
      {body}
      <p className="note">
        Beat or miss against the consensus EPS estimate covers the last 4 quarters.
      </p>

      {reports.length > 0 && (
        <div className="scroll" style={{ marginTop: 24 }}>
          <table className="tight">
            <thead>
              <tr>
                <th>Released</th>
                <th className="hide-sm">Quarter</th>
                <th className="r">EPS</th>
                <th className="r">vs consensus</th>
                <th className="r hide-sm">Revenue</th>
                <th className="r">Next-session move</th>
              </tr>
            </thead>
            <tbody>
              {reports.map((r) => (
                <tr key={r.released}>
                  <td>
                    {fmtDate(r.released.slice(0, 10))}
                    <div className="muted small">{r.timing === "during market hours" ? "filed during market hours" : r.timing}</div>
                  </td>
                  <td className="hide-sm">{r.quarter ?? "n/a"}</td>
                  <td className="r num">{r.eps != null ? money(r.eps) : "n/a"}</td>
                  <td className="r small">
                    {(() => {
                      const s = surpriseFor(r.released, quarters);
                      if (!s) return <span className="muted">n/a</span>;
                      return (
                        <span className={s.beat ? "up" : "bad"} title={`Adjusted EPS ${money(s.actual)} vs consensus ${money(s.estimate)}`}>
                          {s.beat ? "Beat" : "Miss"} <span className="muted num">{money(s.estimate)}</span>
                        </span>
                      );
                    })()}
                  </td>
                  <td className="r num hide-sm">{compactMoney(r.revenue) ?? "n/a"}</td>
                  <td className="r">{r.reaction ? <Move frac={r.reaction.move} /> : <span className="muted">n/a</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
