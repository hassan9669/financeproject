import { useId, useState } from "react";
import { Card, Loading } from "../components/ui.jsx";
import { fmtDate, money } from "../format.js";
import { halfWidth, likelyCloses, oddsBeyond, per100, restOfDay } from "./normality.js";

const STEP = 9; // width of one column of dots, percent of the plot
const signed = (x) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x * 100).toFixed(1)}%`;

// Dots stack in columns centred on the last close
function stack(prices, at) {
  const piles = new Map();
  for (const price of prices) {
    const x = 50 + Math.round((at(price) - 50) / STEP) * STEP;
    if (!piles.has(x)) piles.set(x, { x, dots: [] });
    piles.get(x).dots.push(price);
  }
  return [...piles.values()];
}

// Pick a price, read the chance of the close reaching it. The 20 dots are 20 equally likely closes: people judge a count
// of dots far better than the edges of a range. While the market trades, the odds start from the live price.
export default function Odds({ bands, record, quote }) {
  const [picked, setPicked] = useState(null);
  const id = useId();
  const b = bands.data;
  if (record.error || bands.error) return null;
  if (!b || !record.data || !quote) return <Card title="Odds at the close" className="sheet"><Loading height={260} /></Card>;

  const session = b.sessions[0];
  const day = halfWidth(b["1d"]["68"]);
  const rest = quote.session === session ? restOfDay(quote, day) : null;
  const base = rest ? quote.price : b.price;
  const h = rest ?? day;
  const target = picked ?? (rest ? quote.prev_close : b["1d"]["68"][1]);
  const reach = Math.max(h * 2.8, Math.abs(Math.log(target / base)) * 1.1);
  const lo = base * Math.exp(-reach);
  const hi = base * Math.exp(reach);
  const at = (p) => (Math.log(p / lo) / (2 * reach)) * 100;
  const up = target >= base;
  const p = oddsBeyond(record.data.days, base, target, h);
  const when = rest ? "today" : `on ${fmtDate(session, { weekday: "long", month: "short", day: "numeric" })}`;
  const hit = (x) => (up ? x >= target : x <= target);
  const piles = stack(likelyCloses(record.data.days, base, h).map((x) => Math.min(hi, Math.max(lo, x))), at);

  return (
    <Card title={rest ? "Odds at today's close" : "Odds at the next close"} className="sheet odds">
      <p className="odds-line">
        <strong className="odds-fig signal">{per100(p)}</strong>
        <span>chance of closing {up ? "at or above" : "at or below"} <strong>{money(target)}</strong> {when}</span>
      </p>
      <div className="odds-plot" aria-hidden="true" style={{ "--tall": Math.max(...piles.map((s) => s.dots.length)) }}>
        {piles.map((s) => (
          <div className="odds-pile" key={s.x} style={{ left: `${s.x}%` }}>
            {s.dots.map((x, i) => <span key={i} className={hit(x) ? "odds-dot on" : "odds-dot"} />)}
          </div>
        ))}
        <span className="odds-now" style={{ left: `${at(base)}%` }} />
        <span className="odds-target" style={{ left: `${at(target)}%` }} />
      </div>
      <label className="sr-only" htmlFor={id}>Price to test</label>
      <input id={id} className="odds-slider" type="range" min={-100} max={100} step={1}
        value={Math.round((Math.log(target / base) / reach) * 100)}
        onChange={(e) => setPicked(base * Math.exp((Number(e.target.value) / 100) * reach))}
        aria-valuetext={`${money(target)}, ${per100(p)}`} />
      <div className="odds-ends num muted small" aria-hidden="true">
        <span>{money(lo)}</span>
        <span>{signed(target / base - 1)} from {rest ? "now" : "the close"}</span>
        <span>{money(hi)}</span>
      </div>
    </Card>
  );
}
