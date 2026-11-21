import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Loading, Move, Tabs } from "../components/ui.jsx";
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

export default function EarningsHistory({ financials, earnings, theme }) {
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
              <XAxis dataKey="label" {...axis} axisLine={{ stroke: C.line }} minTickGap={16} />
              <YAxis tickFormatter={(v) => pct(v, 0)} width={48} axisLine={false} {...axis} />
              <Tooltip content={<Tip metric="margins" />} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {MARGINS.map(([k, l], i) => (
                <Line key={k} dataKey={k} name={l} dot={false} strokeWidth={2} isAnimationActive={false}
                  stroke={[C.accent, C.muted, C.ink][i]} strokeDasharray={i === 1 ? "5 4" : undefined} connectNulls />
              ))}
            </LineChart>
          ) : (
            <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke={C.grid} />
              <XAxis dataKey="label" {...axis} axisLine={{ stroke: C.line }} minTickGap={16} />
              <YAxis tickFormatter={(v) => (metric === "eps" ? `$${v}` : compactMoney(v))} width={56} axisLine={false} {...axis} />
              <Tooltip content={<Tip metric={metric} />} cursor={{ fill: C.grid }} />
              <Bar dataKey={metric} fill={C.bar} radius={[1, 1, 0, 0]} isAnimationActive={false} />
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
      action={
        <button className="btn" onClick={() => setFull(!full)} disabled={!f}>
          {full ? "Show last 5 years" : "Expand to full history"}
        </button>
      }
    >
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0 16px" }}>
        <Tabs options={METRICS} value={metric} onChange={setMetric} label="Metric" />
        <Tabs options={[["quarterly", "Quarterly"], ["annual", "Annual"]]} value={period} onChange={setPeriod} label="Period" />
      </div>
      {body}
      <p className="note">
        Reported figures from SEC filings. Q4 is the annual figure minus the first three quarters. Analyst estimates and
        beat or miss labels need an estimates data source.
      </p>

      {reports.length > 0 && (
        <div className="scroll" style={{ marginTop: 16 }}>
          <table className="tight">
            <thead>
              <tr>
                <th>Released</th>
                <th className="hide-sm">Quarter</th>
                <th className="r">EPS</th>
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
