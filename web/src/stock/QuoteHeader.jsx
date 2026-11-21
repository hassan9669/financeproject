import { useState } from "react";
import { Change, Slot } from "../components/ui.jsx";
import { money } from "../format.js";
import { Link } from "../components/Link.jsx";

const timeET = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  hour: "numeric",
  minute: "2-digit",
  second: "2-digit",
});
const dayLabel = (d) =>
  new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", month: "short", day: "numeric" });

// Flashes green or red for a moment when the price ticks up or down
function TickingPrice({ value }) {
  const [prev, setPrev] = useState(value);
  const [dir, setDir] = useState("");
  if (value !== prev) {
    setDir(value > prev ? "tick-up" : "tick-down");
    setPrev(value);
  }
  return (
    <span key={value} className={`num ${dir}`}>
      {money(value)}
    </span>
  );
}

function Status({ q }) {
  if (q.status === "open") {
    return (
      <span className="status">
        <span className="dot live" /> Live{q.trade_time && `, ${timeET.format(new Date(q.trade_time))} ET`}
      </span>
    );
  }
  return (
    <span className="status">
      <span className="dot" /> Market closed, {dayLabel(q.session)} close
    </span>
  );
}

// Where the price sits inside the volatility model's 68% and 95% ranges for the session being forecast
function ExpectedRange({ q, bands }) {
  const b = bands["1d"];
  const today = bands.sessions[0] === q.session;
  const [lo95, hi95] = b["95"];
  const [lo68, hi68] = b["68"];
  const lo = Math.min(lo95, q.price);
  const hi = Math.max(hi95, q.price);
  const pos = (x) => `${((x - lo) / (hi - lo)) * 100}%`;
  const where =
    q.price >= lo68 && q.price <= hi68 ? "inside the 68% range" : q.price >= lo95 && q.price <= hi95
      ? "inside the 95% range" : "outside the 95% range";
  // the 68% half-width as a share of the reference price: the one-day move the model expects
  const move = (hi68 - lo68) / 2 / ((hi68 + lo68) / 2);
  return (
    <div className="range" title="From the volatility model: the close lands inside the 68% range about 2 days in 3, and inside the 95% range about 19 in 20">
      <div className="range-head">
        <span className="range-move num">±{(move * 100).toFixed(1)}%</span>
        <span className="muted small">
          expected move {today ? "today" : dayLabel(bands.sessions[0])}, 68% range
        </span>
      </div>
      <div className="range-label">
        <span className="num">{money(lo68)} to {money(hi68)}</span>
        {today && <span className="muted">Price {where}</span>}
      </div>
      <div className="range-track" role="img" aria-label={`68% range ${money(lo68)} to ${money(hi68)}, 95% range ${money(lo95)} to ${money(hi95)}, price ${money(q.price)}`}>
        <div className="range-95" style={{ left: pos(lo95), right: `calc(100% - ${pos(hi95)})` }} />
        <div className="range-68" style={{ left: pos(lo68), width: `calc(${pos(hi68)} - ${pos(lo68)})` }} />
        <div className="range-mark" style={{ left: pos(q.price) }} />
      </div>
      <div className="range-ends num">
        <span>{money(lo95)}</span>
        <span>95% range</span>
        <span>{money(hi95)}</span>
      </div>
    </div>
  );
}

export default function QuoteHeader({ ticker, quote, bands, profile, indices, watchlist }) {
  const q = quote.data;
  const p = profile.data;
  const saved = watchlist.has(ticker);

  return (
    <section className="card quote">
      <div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "baseline" }}>
          <h1 className="big" style={{ margin: 0 }}>{ticker}</h1>
          <span style={{ fontSize: 18 }}>{p ? p.name : profile.error ? <Slot>[Company name]</Slot> : "…"}</span>
        </div>
        <div style={{ marginTop: 8 }}>
          {p?.exchange && (
            <Link className="chip" to={`/browse?family=${encodeURIComponent(p.exchange)}`}>{p.exchange}</Link>
          )}
          {indices?.map((name) => (
            <span key={name} className="chip">{name}</span>
          ))}
          {p?.industry && <span className="muted small">{p.industry}</span>}
        </div>
      </div>

      {q && bands && <ExpectedRange q={q} bands={bands} />}

      <div className="quote-price">
        {q ? (
          <>
            <div className="big"><TickingPrice value={q.price} /></div>
            <div>
              <Change value={q.change} pct={q.change_pct} /> <span className="muted">today</span>
            </div>
            {q.extended && (
              <div className="muted small">
                {q.extended.label} <span className="num">{money(q.extended.price)}</span>{" "}
                <Change value={q.extended.change} pct={q.extended.change_pct} />
              </div>
            )}
            <Status q={q} />
          </>
        ) : quote.error ? (
          <div className="error" role="alert">
            {quote.error.status === 404 ? `No market data for ${ticker}. Check the ticker.` : quote.error.message}
          </div>
        ) : (
          <div className="big muted">…</div>
        )}
        {q && quote.error && <div className="error small">Update failed, retrying</div>}
      </div>

      <button className="btn" aria-pressed={saved} onClick={() => watchlist.toggle(ticker)}>
        {saved ? "✓ On watchlist" : "+ Watchlist"}
      </button>
    </section>
  );
}
