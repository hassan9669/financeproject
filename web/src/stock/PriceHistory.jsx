import { useId, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { paths, usePoll } from "../api.js";
import { Card, Placeholder, Segmented } from "../components/ui.jsx";
import { money } from "../format.js";
import { MeasureLabel, hasSpan, spanColor, useMeasure } from "../components/measure.jsx";
import { PALETTE } from "../theme.js";
import { useIntro } from "../motion.js";
import CompareChart, { BENCHMARKS, benchName } from "./CompareChart.jsx";

const RANGES = ["1D", "5D", "1M", "6M", "1Y", "5Y"];
const INTRADAY = new Set(["1D", "5D"]);
const HEIGHT = 340;
const ET = "America/New_York";

const timeET = new Intl.DateTimeFormat("en-US", { timeZone: ET, hour: "numeric", minute: "2-digit" });
const dayET = new Intl.DateTimeFormat("en-US", { timeZone: ET, weekday: "short", month: "short", day: "numeric" });
// daily points are plain dates, so format them in UTC to avoid shifting a day
const fmtDate = (d, opts) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", ...opts });
const shortDay = (d) => fmtDate(d, { month: "short", day: "numeric" });
const shortMonth = (d) => fmtDate(d, { month: "short", year: "2-digit" });

const EMPTY_BAND = { lo95: null, w95: null, lo68: null, w68: null };
const bandOf = (b, horizon) => ({
  lo95: b["95"][0], w95: b["95"][1] - b["95"][0], r95: b["95"],
  lo68: b["68"][0], w68: b["68"][1] - b["68"][0], r68: b["68"],
  horizon,
});

// ---- rows for each chart mode --------------------------------------------------------------------------

function dailyRows(hist, quote, bands, show) {
  const rows = hist.points.map((p) => ({ t: p.t, close: p.close }));
  const last = rows.at(-1);
  // today's session in progress: extend the line to the live price
  if (quote?.status === "open" && quote.session > last.t) rows.push({ t: quote.session, close: quote.price, live: true });

  const wantBand = bands && bands.as_of === last.t && (show.d1 || show.d5) && (show.p68 || show.p95);
  if (!wantBand) return rows;
  // the fan starts as a single point at the last finished close
  Object.assign(last, { lo95: last.close, w95: 0, lo68: last.close, w68: 0 });
  bands.sessions.slice(0, show.d5 ? 5 : 1).forEach((date, i) => {
    const b = i === 0 && show.d1 ? bandOf(bands["1d"], "Next session") : i === 4 ? bandOf(bands["5d"], "5 sessions") : null;
    const existing = rows.find((r) => r.t === date);
    if (existing) Object.assign(existing, b ?? {});
    else rows.push({ t: date, ...(b ?? EMPTY_BAND) });
  });
  return rows;
}

function intradayRows(hist, quote) {
  const rows = hist.points.map((p, i) => ({ i, x: Date.parse(p.t), close: p.close }));
  const lastSession = hist.sessions.at(-1);
  if (quote?.status === "open" && quote.trade_time && quote.session === lastSession.date) {
    const x = Date.parse(quote.trade_time);
    if (!rows.length || x > rows.at(-1).x) rows.push({ i: rows.length, x, close: quote.price, live: true });
  }
  return rows;
}

function yDomain(values) {
  const v = values.filter((x) => x != null && Number.isFinite(x));
  const min = Math.min(...v);
  const max = Math.max(...v);
  const pad = (max - min) * 0.06 || max * 0.005;
  return [min - pad, max + pad];
}

const yTick = (v) => (v >= 1000 ? `$${Math.round(v).toLocaleString("en-US")}` : `$${v.toFixed(v < 10 ? 2 : 0)}`);

// ---- tooltip -------------------------------------------------------------------------------------------

function Tip({ active, payload, mode }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  const rng = (x) => `${money(x[0])} to ${money(x[1])}`;
  const when = mode === "daily" ? fmtDate(r.t, { weekday: "short", month: "short", day: "numeric", year: "numeric" })
    : mode === "5D" ? `${dayET.format(r.x)}, ${timeET.format(r.x)} ET`
    : `${timeET.format(r.x)} ET`;
  return (
    <div className="chart-tip">
      <div className="muted">{when}{r.live && " · live"}</div>
      {r.close != null && <div className="num"><strong>{money(r.close)}</strong></div>}
      {r.horizon && (
        <div className="num">
          <div className="muted">{r.horizon} expected range</div>
          <div>68%: {rng(r.r68)}</div>
          <div>95%: {rng(r.r95)}</div>
        </div>
      )}
    </div>
  );
}

// The previous-close label sits at the right end on a surface-coloured plate, so the price line never runs through it
function PrevCloseLabel({ viewBox, text, fill, bg }) {
  if (!viewBox) return null;
  const w = text.length * 6.2 + 10;
  const x = viewBox.x + viewBox.width - w - 4;
  return (
    <g>
      <rect x={x} y={viewBox.y - 17} width={w} height={15} rx={3} fill={bg} fillOpacity={0.92} />
      <text x={x + 5} y={viewBox.y - 6} fill={fill} fontSize={11}>{text}</text>
    </g>
  );
}

// ---- component -----------------------------------------------------------------------------------------

export default function PriceHistory({ ticker, quote, live, asOf, bands, theme }) {
  // outside market hours the 1D chart has no band to draw, so open on a daily range that shows the forecast fan
  const [range, setRange] = useState(live ? "1D" : "1M");
  const [show, setShow] = useState({ d1: true, d5: true, p68: true, p95: true });
  const [sel, setSel, measure] = useMeasure();
  const intro = useIntro(1600); // the forecast fan unfolds on first show only, never on a range switch
  const pickRange = (r) => {
    setRange(r);
    setSel(null);
  };
  const [cmp, setCmp] = useState(null); // ticker drawn against this one, or null
  const [cmpText, setCmpText] = useState("");
  const submitCompare = (e) => {
    e.preventDefault();
    const t = cmpText.trim().toUpperCase();
    if (/^[A-Z][A-Z0-9.-]{0,9}$/.test(t) && t !== ticker) setCmp(t);
    setCmpText("");
  };
  const C = PALETTE[theme];
  const wash = `wash${useId().replace(/[^a-zA-Z0-9]/g, "")}`;

  const intraday = INTRADAY.has(range);
  // intraday bars refresh every 15s while trading; daily bars only when a new session settles (asOf changes)
  const path = asOf ? `${paths.history(ticker, range)}${intraday ? "" : `&as_of=${asOf}`}` : null;
  const hist = usePoll(path, intraday && live ? 15_000 : 0);
  const b = bands.data;

  let chart = null;
  let xKey = "t";
  let label = (r) => r.t;
  const h = hist.data;
  if (h && h.points.length) {
    const axis = { tick: { fill: C.muted, fontSize: 12 }, tickLine: false, axisLine: false, tickMargin: 8 };
    const grid = (
      <>
        <defs>
          {/* engraved shading under the price: fine horizontal line work, as on a certificate's vignette */}
          {/* the forecast fan: two smooth washes of forecast blue that deepen as the range widens into the future,
              each edged with a fine line so the range reads exactly; 95% lighter and dashed, 68% deeper and solid */}
          <linearGradient id={`${wash}h95`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor={C.accent} stopOpacity={0.05} />
            <stop offset="100%" stopColor={C.accent} stopOpacity={0.14} />
          </linearGradient>
          <linearGradient id={`${wash}h68`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor={C.accent} stopOpacity={0.22} />
            <stop offset="100%" stopColor={C.accent} stopOpacity={0.38} />
          </linearGradient>
          <pattern id={`${wash}p`} width="6" height="3" patternUnits="userSpaceOnUse">
            <line x1="0" y1="0.5" x2="6" y2="0.5" stroke={C.accent} strokeOpacity={0.32} strokeWidth={0.8} />
          </pattern>
        </defs>
        <CartesianGrid vertical={false} stroke={C.grid} />
      </>
    );
    const tip = (mode) => <Tooltip content={<Tip mode={mode} />} cursor={{ stroke: C.line, strokeWidth: 1 }} />;
    // the price line wears the forecast blue: it is what the bands forecast; up and down live in the change figures
    const line = () => (
      <Area type="monotone" dataKey="close" stroke={C.accent} strokeWidth={2} fill={`url(#${wash}p)`} dot={false}
        activeDot={{ r: 4, fill: C.accent, stroke: C.surface, strokeWidth: 2 }}
        isAnimationActive={intro} animationDuration={1100} animationEasing="ease-out" />
    );
    const shade = (key) => {
      if (!hasSpan(sel)) return null;
      const c = spanColor(sel, key, C);
      return <ReferenceArea x1={sel.a[key]} x2={sel.b[key]} fill={c} fillOpacity={0.12} stroke={c} strokeOpacity={0.45} />;
    };

    if (range === "1D") {
      const rows = intradayRows(h, quote);
      const s = h.sessions[0];
      const [open, close] = [Date.parse(s.open), Date.parse(s.close)];
      const ticks = [];
      for (let t = Math.ceil(open / 3_600_000) * 3_600_000; t <= close; t += 3_600_000) ticks.push(t);
      // the 1-day band is the expected range for this session's close, when this session is the one it forecasts
      const todayBand = b && b.sessions[0] === s.date && show.d1 ? b["1d"] : null;
      const prev = quote?.session === s.date ? quote.prev_close : null;
      const domain = yDomain([
        ...rows.map((r) => r.close),
        prev,
        ...(todayBand ? (show.p95 ? todayBand["95"] : show.p68 ? todayBand["68"] : []) : []),
      ]);
      xKey = "x";
      label = (r) => timeET.format(r.x);
      chart = (
        <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} {...measure(rows)}>
          {grid}
          <XAxis dataKey="x" type="number" scale="time" domain={[open, close]} ticks={ticks}
            tickFormatter={(t) => timeET.format(t)} {...axis} />
          <YAxis domain={domain} width={64} tickFormatter={yTick} {...axis} allowDataOverflow />
          {todayBand && show.p95 && <ReferenceArea y1={todayBand["95"][0]} y2={todayBand["95"][1]} fill={C.accent} fillOpacity={0.08} stroke={C.accent} strokeOpacity={0.4} strokeDasharray="3 3" />}
          {todayBand && show.p68 && <ReferenceArea y1={todayBand["68"][0]} y2={todayBand["68"][1]} fill={C.accent} fillOpacity={0.2} stroke={C.accent} strokeOpacity={0.75} />}
          {prev != null && (
            <ReferenceLine y={prev} stroke={C.muted} strokeDasharray="4 4"
              label={<PrevCloseLabel text={`Prev close ${money(prev)}`} fill={C.muted} bg={C.surface} />} />
          )}
          {shade("x")}
          {tip("1D")}
          {line()}
        </ComposedChart>
      );
    } else if (range === "5D") {
      const rows = intradayRows(h, quote);
      const ticks = rows.filter((r, i) => i === 0 || dayET.format(r.x) !== dayET.format(rows[i - 1].x)).map((r) => r.i);
      xKey = "i";
      label = (r) => `${dayET.format(r.x)} ${timeET.format(r.x)}`;
      chart = (
        <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} {...measure(rows)}>
          {grid}
          <XAxis dataKey="i" type="number" domain={[0, Math.max(rows.length - 1, 1)]} ticks={ticks}
            tickFormatter={(i) => (rows[i] ? dayET.format(rows[i].x) : "")} {...axis} />
          <YAxis domain={yDomain(rows.map((r) => r.close))} width={64} tickFormatter={yTick} {...axis} />
          {shade("i")}
          {tip("5D")}
          {line()}
        </ComposedChart>
      );
    } else {
      const rows = dailyRows(h, quote, b, show);
      const hi = show.p95 ? "95" : "68";
      const domain = yDomain(rows.flatMap((r) => [r.close, r[`lo${hi}`], r[`lo${hi}`] != null ? r[`lo${hi}`] + r[`w${hi}`] : null]));
      // stacked: the transparent base area's top edge is the band's low end, the width area's top edge its high end
      const area = (key, stack, fill, edge) => (
        <Area type="monotone" className="fan" dataKey={key} stackId={stack} fill={fill} fillOpacity={1} connectNulls
          stroke={edge ? C.accent : "none"} strokeOpacity={edge === "95" ? 0.45 : 0.8} strokeWidth={1}
          strokeDasharray={edge === "95" ? "3 3" : undefined} isAnimationActive={false} activeDot={false} />
      );
      label = (r) => fmtDate(r.t, { month: "short", day: "numeric", year: "numeric" });
      chart = (
        <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} {...measure(rows)}>
          {grid}
          <XAxis dataKey="t" tickFormatter={range === "5Y" || range === "1Y" ? shortMonth : shortDay} minTickGap={48} {...axis} />
          <YAxis domain={domain} width={64} tickFormatter={yTick} {...axis} allowDataOverflow />
          {tip("daily")}
          {show.p95 && area("lo95", "a", "transparent", "95")}
          {show.p95 && area("w95", "a", `url(#${wash}h95)`, "95")}
          {show.p68 && area("lo68", "b", "transparent", "68")}
          {show.p68 && area("w68", "b", `url(#${wash}h68)`, "68")}
          {shade("t")}
          {line()}
        </ComposedChart>
      );
    }
  }

  const bandsOff = range === "5D";
  // after the close the model already forecasts the next session, so the 1D chart has no band to draw
  const noDayBand = range === "1D" && !!b && !!h?.sessions?.[0] && b.sessions[0] !== h.sessions[0].date;
  const bandControlsOff = bandsOff || noDayBand;
  return (
    <Card title="Price history" className="sheet">
      <div className="controls chart-controls">
        <Segmented options={RANGES} value={range} onChange={pickRange} label="Range" />
        <form className="compare-row" onSubmit={submitCompare}>
          <span className="muted small">Compare with</span>
          <Segmented
            label="Compare with"
            options={[["", "None"], ...BENCHMARKS, ...(cmp && !BENCHMARKS.some(([t]) => t === cmp) ? [[cmp, cmp]] : [])]}
            value={cmp ?? ""}
            onChange={(t) => setCmp(t || null)}
          />
          <input className="field compare-field" value={cmpText} onChange={(e) => setCmpText(e.target.value)} placeholder="Any ticker"
            aria-label="Compare with another ticker" />
        </form>
      </div>

      {cmp ? (
        <div className="chart-wrap" style={{ minHeight: HEIGHT }}>
          <CompareChart ticker={ticker} other={cmp} range={range} asOf={asOf} theme={theme} height={HEIGHT} />
        </div>
      ) : (
      <div className={`chart-wrap${intro ? " intro" : ""}`} style={{ height: HEIGHT }}>
        {chart && hasSpan(sel) && <MeasureLabel sel={sel} xKey={xKey} label={label} />}
        {chart ? (
          <ResponsiveContainer width="100%" height="100%">{chart}</ResponsiveContainer>
        ) : (
          <Placeholder height={HEIGHT}>
            {hist.error
              ? hist.error.message
              : h
                ? "No trades yet in this window"
                : asOf || !quote
                  ? "Loading prices…"
                  : "No price data"}
          </Placeholder>
        )}
      </div>
      )}

      {cmp ? (
        <p className="muted chart-note">
          Both lines start at 0% on the first day they share; the gap between them is how far {ticker} has run ahead of or
          behind {benchName(cmp)}. Expected-move bands are hidden while comparing.
        </p>
      ) : (
      <>
      {!bandControlsOff && !bands.error && (
        <div className="controls band-controls">
          <span className="muted small">Expected move</span>
          <Segmented
            label="Expected-move horizon"
            options={range === "1D" ? [["1", "Today"], ["off", "Off"]] : [["1", "Next session"], ["5", "Next 5 sessions"], ["off", "Off"]]}
            value={!show.d1 && !(show.d5 && range !== "1D") ? "off" : show.d5 && range !== "1D" ? "5" : "1"}
            onChange={(v) => setShow((s) => ({ ...s, d1: v !== "off", d5: range === "1D" ? s.d5 : v === "5" }))}
          />
          <Segmented
            label="Expected-move band"
            options={[
              ["68", <><span className="swatch" style={{ background: C.band68 }} />68%</>],
              ["95", <><span className="swatch" style={{ background: C.band95 }} />95%</>],
              ["both", "Both"],
            ]}
            value={show.p68 && show.p95 ? "both" : show.p95 ? "95" : "68"}
            onChange={(v) => setShow((s) => ({ ...s, p68: v !== "95", p95: v !== "68" }))}
          />
        </div>
      )}
      <p className="muted chart-note">
        {bands.error
          ? `No expected-move band: ${bands.error.message}.`
          : noDayBand
            ? `Click, hold and drag across the chart to measure the move between two points. No band on this chart: the session has closed and the model now forecasts ${fmtDate(b.sessions[0], { month: "short", day: "numeric" })}. Switch to a daily range to see it.`
            : range === "1D"
            ? "Click, hold and drag across the chart to measure the move between two points. Shaded: where today's close is expected to land. The price closes inside the 68% band about 2 days in 3, and inside the 95% band about 19 in 20."
            : bandsOff
              ? "Bands show on the 1D and daily ranges."
              : "Click, hold and drag across the chart to measure the move between two points. Shaded fan: expected range over the next session and the next 5 sessions. It shows how big a move is likely, not which direction."}
      </p>
      </>
      )}
    </Card>
  );
}
