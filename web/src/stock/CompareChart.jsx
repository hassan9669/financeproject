import { CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { paths, usePoll } from "../api.js";
import { Loading, Move } from "../components/ui.jsx";
import { PALETTE } from "../theme.js";

export const BENCHMARKS = [
  ["SPY", "S&P 500"],
  ["QQQ", "Nasdaq-100"],
  ["DIA", "Dow 30"],
];
export const benchName = (t) => BENCHMARKS.find(([s]) => s === t)?.[1] ?? t;

const ET = "America/New_York";
const timeET = new Intl.DateTimeFormat("en-US", { timeZone: ET, hour: "numeric", minute: "2-digit" });
const dayET = new Intl.DateTimeFormat("en-US", { timeZone: ET, month: "short", day: "numeric" });
const fmtDay = (d, opts) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", ...opts });
const pctTick = (v) => `${v > 0 ? "+" : ""}${(v * 100).toFixed(Math.abs(v) < 0.1 ? 1 : 0)}%`;

// Both series rebased to the first moment they share, so the lines start together and the gap is the difference
function joined(a, b) {
  const other = new Map(b.points.map((p) => [p.t, p.close]));
  const rows = a.points.filter((p) => other.has(p.t)).map((p) => ({ t: p.t, a: p.close, b: other.get(p.t) }));
  if (!rows.length) return [];
  const [a0, b0] = [rows[0].a, rows[0].b];
  return rows.map((r, i) => ({ i, t: r.t, pa: r.a / a0 - 1, pb: r.b / b0 - 1 }));
}

function Tip({ active, payload, names, intraday }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  const when = intraday ? `${dayET.format(Date.parse(r.t))}, ${timeET.format(Date.parse(r.t))} ET`
    : fmtDay(r.t, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
  return (
    <div className="chart-tip">
      <div className="muted">{when}</div>
      <div className="num">{names[0]}: <Move frac={r.pa} digits={2} /></div>
      <div className="num">{names[1]}: <Move frac={r.pb} digits={2} /></div>
    </div>
  );
}

export default function CompareChart({ ticker, other, range, asOf, theme, height }) {
  const C = PALETTE[theme];
  const intraday = range === "1D" || range === "5D";
  const q = (t) => (asOf ? `${paths.history(t, range)}${intraday ? "" : `&as_of=${asOf}`}` : null);
  const a = usePoll(q(ticker), 0);
  const b = usePoll(q(other), 0);
  if (!a.data || !b.data) return <Loading height={height} error={a.error || b.error}>Loading both price histories…</Loading>;
  const rows = joined(a.data, b.data);
  if (rows.length < 2) return <Loading height={height}>No overlapping prices in this window</Loading>;
  const names = [ticker, benchName(other)];
  const last = rows.at(-1);
  const gap = last.pa - last.pb;
  const ticks = intraday
    ? rows.filter((r, i) => i === 0 || dayET.format(Date.parse(r.t)) !== dayET.format(Date.parse(rows[i - 1].t))).map((r) => r.i)
    : undefined;
  const xFmt = intraday
    ? (i) => (rows[i] ? (range === "1D" ? timeET.format(Date.parse(rows[i].t)) : dayET.format(Date.parse(rows[i].t))) : "")
    : (i) => (rows[i] ? fmtDay(rows[i].t, range === "1Y" || range === "5Y" ? { month: "short", year: "2-digit" } : { month: "short", day: "numeric" }) : "");
  return (
    <>
      <p className="compare-sum num">
        Over this window <strong>{names[0]}</strong> <Move frac={last.pa} digits={1} />,{" "}
        <strong>{names[1]}</strong> <Move frac={last.pb} digits={1} />:{" "}
        {Math.abs(gap) < 0.0005 ? "level" : `${gap > 0 ? "ahead" : "behind"} by ${(Math.abs(gap) * 100).toFixed(1)} points`}.
      </p>
      <div style={{ height: height - 28 }}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={C.grid} />
            <XAxis dataKey="i" type="number" domain={[0, rows.length - 1]} ticks={ticks} tickFormatter={xFmt}
              minTickGap={48} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} tickMargin={8} />
            <YAxis width={56} tickFormatter={pctTick} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false}
              domain={["auto", "auto"]} />
            <ReferenceLine y={0} stroke={C.muted} strokeDasharray="4 4" />
            <Tooltip content={<Tip names={names} intraday={intraday} />} cursor={{ stroke: C.line, strokeWidth: 1 }} />
            <Line type="monotone" dataKey="pb" stroke={C.ink} strokeWidth={1.5} strokeDasharray="5 3" dot={false} activeDot={{ r: 4, fill: C.ink, stroke: C.surface, strokeWidth: 2 }} isAnimationActive={false} />
            <Line type="monotone" dataKey="pa" stroke={C.accent} strokeWidth={2} dot={false} activeDot={{ r: 4, fill: C.accent, stroke: C.surface, strokeWidth: 2 }} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <div className="legend">
        <span><i style={{ background: C.accent }} />{names[0]}</span>
        <span><i style={{ background: C.ink }} />{names[1]} (dashed)</span>
      </div>
    </>
  );
}
