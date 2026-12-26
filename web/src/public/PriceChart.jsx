import { useId, useState } from "react";
import { Area, CartesianGrid, ComposedChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Loading, Segmented } from "../components/ui.jsx";
import { MeasureLabel, hasSpan, spanColor, useMeasure } from "../components/measure.jsx";
import { fmtDate, money } from "../format.js";
import { useIntro } from "../motion.js";
import { PALETTE } from "../theme.js";

const DAY = 86_400_000;
const RANGES = [["3M", 92], ["6M", 183], ["1Y", 365], ["5Y", 1827]];
const HEIGHT = 340;
// sessions ahead -> calendar days, for placing the usual range on a time axis
const AHEAD = [["1", 1.4, "1 session"], ["5", 7, "5 sessions"], ["21", 30.4, "21 sessions"]];

const at = (d) => Date.parse(`${d}T00:00:00Z`);
const iso = (x) => new Date(x).toISOString().slice(0, 10);

function ticksFor(lo, hi) {
  const raw = (hi - lo) / 6;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((k) => k * mag).find((s) => s >= raw);
  const out = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) out.push(+t.toFixed(6));
  return out;
}

function Tip({ active, payload }) {
  const r = active && payload?.[0]?.payload;
  if (!r) return null;
  const rng = (x) => `${money(x[0])} to ${money(x[1])}`;
  return (
    <div className="chart-tip">
      <div className="muted">{r.label ? `${r.label} on` : fmtDate(iso(r.x), { weekday: "short", month: "short", day: "numeric", year: "numeric" })}</div>
      {r.close != null && <div className="num"><strong>{money(r.close)}</strong></div>}
      {r.label && (
        <div className="num">
          <div>68%: {rng(r.r68)}</div>
          <div>95%: {rng(r.r95)}</div>
        </div>
      )}
    </div>
  );
}

// SEC closes, with the usual range opening from the newest one
export default function PriceChart({ price, theme }) {
  const [range, setRange] = useState("6M");
  const [sel, setSel, measure] = useMeasure();
  const intro = useIntro(1600);
  const wash = `wash${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const { data, error } = price;
  const C = PALETTE[theme];
  if (!data) {
    return <Card title="Closing prices" className="sheet"><Loading height={HEIGHT} error={error} /></Card>;
  }
  const end = at(data.as_of);
  const days = RANGES.find(([r]) => r === range)[1];
  const rows = data.points.filter(([d]) => at(d) >= end - days * DAY).map(([d, close]) => ({ x: at(d), close }));
  const last = rows.at(-1);
  if (data.moves && range !== "5Y") {
    Object.assign(last, { lo95: last.close, w95: 0, lo68: last.close, w68: 0 });
    for (const [h, ahead, label] of AHEAD) {
      const [m68, m95] = data.moves[h].map((m) => [last.close * Math.exp(-m), last.close * Math.exp(m)]);
      rows.push({
        x: end + ahead * DAY, label, r68: m68, r95: m95,
        lo68: m68[0], w68: m68[1] - m68[0], lo95: m95[0], w95: m95[1] - m95[0],
      });
    }
  }
  const values = rows.flatMap((r) => [r.close, r.lo95, r.lo95 != null ? r.lo95 + r.w95 : null]).filter((v) => v != null);
  const pad = (Math.max(...values) - Math.min(...values)) * 0.06 || values[0] * 0.01;
  const domain = [Math.min(...values) - pad, Math.max(...values) + pad];
  const axis = { tick: { fill: C.muted, fontSize: 12 }, tickLine: false, axisLine: false, tickMargin: 8 };
  const area = (key, stack, fill, edge) => (
    <Area type="monotone" className="fan" dataKey={key} stackId={stack} fill={fill} connectNulls isAnimationActive={false} activeDot={false}
      stroke={edge ? C.accent : "none"} strokeOpacity={edge === "95" ? 0.45 : 0.8} strokeWidth={1} strokeDasharray={edge === "95" ? "3 3" : undefined} />
  );
  const span = hasSpan(sel) ? spanColor(sel, "x", C) : null;
  return (
    <Card title="Closing prices" className="sheet" action={<span className="muted small">SEC, through {fmtDate(data.as_of)}</span>}>
      <div className="controls chart-controls">
        <Segmented options={RANGES.map(([r]) => r)} value={range} onChange={(r) => { setRange(r); setSel(null); }} label="Range" />
      </div>
      <div className={`chart-wrap${intro ? " intro" : ""}`} style={{ height: HEIGHT }}>
        {span && <MeasureLabel sel={sel} xKey="x" label={(r) => fmtDate(iso(r.x))} />}
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} {...measure(rows)}>
            <defs>
              <linearGradient id={`${wash}95`} x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor={C.accent} stopOpacity={0.05} />
                <stop offset="100%" stopColor={C.accent} stopOpacity={0.14} />
              </linearGradient>
              <linearGradient id={`${wash}68`} x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor={C.accent} stopOpacity={0.22} />
                <stop offset="100%" stopColor={C.accent} stopOpacity={0.38} />
              </linearGradient>
              <pattern id={`${wash}p`} width="6" height="3" patternUnits="userSpaceOnUse">
                <line x1="0" y1="0.5" x2="6" y2="0.5" stroke={C.accent} strokeOpacity={0.32} strokeWidth={0.8} />
              </pattern>
            </defs>
            <CartesianGrid vertical={false} stroke={C.grid} />
            <XAxis dataKey="x" type="number" scale="time" domain={["dataMin", "dataMax"]} minTickGap={48} {...axis}
              tickFormatter={(x) => fmtDate(iso(x), days > 200 ? { month: "short", year: "2-digit" } : { month: "short", day: "numeric" })} />
            <YAxis domain={domain} ticks={ticksFor(...domain)} width={64} allowDataOverflow {...axis}
              tickFormatter={(v) => `$${v.toLocaleString("en-US", { maximumFractionDigits: v < 10 ? 2 : v % 1 ? 1 : 0 })}`} />
            <Tooltip content={<Tip />} cursor={{ stroke: C.line, strokeWidth: 1 }} />
            {area("lo95", "a", "transparent", "95")}
            {area("w95", "a", `url(#${wash}95)`, "95")}
            {area("lo68", "b", "transparent", "68")}
            {area("w68", "b", `url(#${wash}68)`, "68")}
            {span && <ReferenceArea x1={sel.a.x} x2={sel.b.x} fill={span} fillOpacity={0.12} stroke={span} strokeOpacity={0.45} />}
            <Area type="monotone" dataKey="close" stroke={C.accent} strokeWidth={2} fill={`url(#${wash}p)`} dot={false}
              activeDot={{ r: 4, fill: C.accent, stroke: C.surface, strokeWidth: 2 }} isAnimationActive={intro} animationDuration={1100} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {data.moves && range !== "5Y" && (
        <ul className="record-key muted small" style={{ marginBottom: 0 }}>
          <li><span className="swatch" style={{ background: C.band68 }} />Usual range, 68%</li>
          <li><span className="swatch" style={{ background: C.band95 }} />95%</li>
          <li>Next 1, 5 and 21 sessions after {fmtDate(data.as_of, { month: "short", day: "numeric" })}</li>
        </ul>
      )}
    </Card>
  );
}
