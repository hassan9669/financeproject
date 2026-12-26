import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Loading, Move } from "../components/ui.jsx";
import { fmtDate } from "../format.js";
import { PALETTE } from "../theme.js";
import { PUBLIC } from "../edition.js";

const pc = (log) => (Math.exp(log) - 1) * 100;
const share = (n, of) => `${Math.round((n / of) * 100)}%`;
const day = (d) => fmtDate(d, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
const outcome = (r) => (r.out === 2 ? "Outside both ranges" : r.out ? "Outside the 68% range, inside the 95%" : "Inside the 68% range");

function Tip({ active, payload }) {
  const r = active && payload?.[0]?.payload;
  if (!r) return null;
  return (
    <div className="chart-tip">
      <div className="muted">{day(r.d)}</div>
      <div><strong><Move percent={r.r} digits={2} /></strong></div>
      <div className="num">Expected ±{r.b68[1].toFixed(1)}%</div>
      <div className="muted">{outcome(r)}</div>
    </div>
  );
}

// What the 68% share says about the ranges, against the 68 it promises
function reading(p) {
  if (p < 0.63) return "Fewer than promised: this stock has been moving more than its forecast.";
  if (p > 0.73) return "More than promised: its ranges have run wider than they needed to.";
  return "";
}

// Sessions that were earnings reactions, so a surprise can name its cause
const earningsDays = (earnings) => new Set((earnings?.reports ?? []).map((r) => r.reaction?.date).filter(Boolean));

export default function ForecastRecord({ record, earnings, theme }) {
  const { data, error } = record;
  if (error?.status === 404) return null; // too young to score
  if (!data) return <Card title="Forecast record" className="sheet"><Loading height={360} error={error} /></Card>;

  const C = PALETTE[theme];
  const rows = data.days.map((d) => ({
    d: d.d,
    r: pc(d.r),
    b68: [pc(-d.h68), pc(d.h68)],
    b95: [pc(-d.h95), pc(d.h95)],
    size: Math.abs(d.r) / d.h68,
    out: Math.abs(d.r) > d.h95 ? 2 : Math.abs(d.r) > d.h68 ? 1 : 0,
  }));
  // the scale fits the ranges and all but the wildest days; those sit on the edge with their size written beside them,
  // so one freak day never flattens the other 249
  const sizes = rows.map((r) => Math.abs(r.r)).sort((a, b) => a - b);
  const top = 2 * Math.ceil(Math.max(rows.map((r) => r.b95[1]).sort((a, b) => a - b)[Math.floor(rows.length * 0.97)], sizes[Math.floor(sizes.length * 0.98)]) / 2);
  for (const r of rows) r.y = Math.max(-top, Math.min(top, r.r));
  const reacted = earningsDays(earnings);
  const surprises = [...rows].sort((a, b) => b.size - a.size).slice(0, 5);
  const dot = ({ cx, cy, payload, key }) =>
    payload.y !== payload.r ? (
      <g key={key}>
        <circle cx={cx} cy={cy} r={4} fill={C.ink} stroke={C.surface} strokeWidth={2} />
        <text x={cx - 8} y={cy + (payload.r > 0 ? 9 : -2)} textAnchor="end" fill={C.ink} fontSize={11} fontWeight={600}>
          {payload.r > 0 ? "+" : "−"}{Math.abs(payload.r).toFixed(0)}%
        </text>
      </g>
    ) : payload.out === 2
      ? <circle key={key} cx={cx} cy={cy} r={4} fill={C.ink} stroke={C.surface} strokeWidth={2} />
      : <circle key={key} cx={cx} cy={cy} r={payload.out ? 2.4 : 1.6} fill={C.ink} fillOpacity={payload.out ? 0.9 : 0.55} />;

  return (
    <Card title="Forecast record" className="sheet" action={<span className="muted small">Backtest</span>}>
      <p className="record-score">
        The close landed inside the 68% range on <strong>{data.inside68} of {PUBLIC ? "" : "the last "}{data.sessions} sessions</strong>{PUBLIC ? " over the last year " : " "}
        ({share(data.inside68, data.sessions)}), and inside the 95% range on <strong>{data.inside95}</strong>{" "}
        ({share(data.inside95, data.sessions)}). {reading(data.inside68 / data.sessions)}
      </p>
      <div className="record-chart" role="img"
        aria-label={`Daily moves against the expected range, ${day(rows[0].d)} to ${day(rows.at(-1).d)}. ${rows.filter((r) => r.out === 2).length} closed outside the 95% range.`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 10, right: 10, bottom: 6, left: 0 }}>
            <CartesianGrid vertical={false} stroke={C.grid} />
            <XAxis dataKey="d" tickFormatter={(d) => fmtDate(d, { month: "short", year: "2-digit" })} minTickGap={56}
              tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} tickMargin={8} />
            <YAxis domain={[-top, top]} ticks={[-top, -top / 2, 0, top / 2, top]} allowDataOverflow width={52} tickFormatter={(v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}%`}
              tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} tickMargin={8} />
            <Tooltip content={<Tip />} cursor={{ stroke: C.muted, strokeWidth: 1 }} />
            <Area type="step" dataKey="b95" fill={C.band95} fillOpacity={0.75} stroke="none" isAnimationActive={false} activeDot={false} />
            <Area type="step" dataKey="b68" fill={C.band68} fillOpacity={0.75} stroke="none" isAnimationActive={false} activeDot={false} />
            <ReferenceLine y={0} stroke={C.muted} strokeOpacity={0.5} />
            <Line dataKey="y" stroke="none" dot={dot} activeDot={{ r: 5, fill: C.ink, stroke: C.surface, strokeWidth: 2 }} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <ul className="record-key muted small">
        <li><span className="swatch" style={{ background: C.band68 }} />68% range</li>
        <li><span className="swatch" style={{ background: C.band95 }} />95% range</li>
        <li><span className="record-dot" />The day&apos;s move</li>
        <li><span className="record-dot miss" />Outside both</li>
      </ul>
      <h3 className="h3 record-sub">Biggest surprises</h3>
      <div className="scroll">
        <table className="tight">
          <thead>
            <tr><th>Session</th><th className="r">Move</th><th className="r">Expected</th><th className="r">Vs normal</th></tr>
          </thead>
          <tbody>
            {surprises.map((r) => (
              <tr key={r.d}>
                <td>
                  {fmtDate(r.d)}
                  {reacted.has(r.d) && <span className="muted"> after earnings</span>}
                </td>
                <td className="r"><Move percent={r.r} digits={1} /></td>
                <td className="r num">±{r.b68[1].toFixed(1)}%</td>
                <td className="r num"><strong>{r.size.toFixed(1)}×</strong></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
