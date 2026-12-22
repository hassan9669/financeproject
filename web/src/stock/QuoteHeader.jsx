import { useState } from "react";
import { Change, Icon, Pending } from "../components/ui.jsx";
import { money, companyName } from "../format.js";
import { useRoll } from "../motion.js";
import { paths, useData } from "../api.js";
import AlertsPanel from "./AlertsPanel.jsx";
import { Link } from "../components/Link.jsx";
import Seal from "../components/Seal.jsx";
import { earningsForecast, forecast, weekday } from "./forecast.js";
import { fundIndex } from "./funds.js";
import { sectorOf } from "./industry.js";
import { verdict } from "./normality.js";

const timeET = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  hour: "numeric",
  minute: "2-digit",
  second: "2-digit",
});
const dayLabel = (d) =>
  new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", month: "short", day: "numeric" });

// The expected move counts up from zero when it lands, so the figure arrives rather than appears
function RollMove({ value }) {
  const shown = useRoll(value, { intro: 1200, start: 0 });
  return (
    <span aria-label={`plus or minus ${pct1(value)}%`}>
      <span aria-hidden="true">±{pct1(shown ?? value)}%</span>
    </span>
  );
}

// Rolls up to the price on first show, rolls to each new trade, and flashes a faint tint as it ticks
function TickingPrice({ value }) {
  const [prev, setPrev] = useState(value);
  const [dir, setDir] = useState("");
  const shown = useRoll(value);
  if (value !== prev) {
    setDir(value > prev ? "tick-up" : "tick-down");
    setPrev(value);
  }
  return (
    <span key={value} className={`num ${dir}`} aria-label={money(value)}>
      <span aria-hidden="true">{money(shown)}</span>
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

const pct1 = (x) => (x * 100).toFixed(1);
const fullDate = (d) =>
  new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric", year: "numeric" });
// "Apple Inc." reads better in a headline as "Apple"
const shortName = (n) => n.replace(/,?\s+(&\s+Co\.?|Inc\.?|Corp(oration)?\.?|Co\.?|Ltd\.?|plc|N\.V\.|S\.A\.|Holdings?|Group|Company)$/i, "");

// Where the price sits inside the 68% and 95% ranges, each band labelled at its own ends
function RangeStrip({ q, f }) {
  const lo = Math.min(f.lo95, q.price);
  const hi = Math.max(f.hi95, q.price);
  const at = (x) => ((x - lo) / (hi - lo)) * 100;
  const pos = (x) => `${at(x)}%`;
  return (
    <div className="range">
      <div className="range-labels num" aria-hidden="true">
        <span style={{ left: pos(f.lo68) }}>68% {money(f.lo68)}</span>
        <span style={{ left: pos(f.hi68) }}>{money(f.hi68)}</span>
      </div>
      <div className="range-track" role="img" aria-label={`68% range ${money(f.lo68)} to ${money(f.hi68)}, 95% range ${money(f.lo95)} to ${money(f.hi95)}, price ${money(q.price)}`}>
        <div className="range-95" style={{ left: pos(f.lo95), right: `calc(100% - ${pos(f.hi95)})` }} />
        <div className="range-68" style={{ left: pos(f.lo68), width: `calc(${pos(f.hi68)} - ${pos(f.lo68)})` }} />
        <div className="range-mark" style={{ left: pos(q.price) }} />
      </div>
      <div className="range-ends num" aria-hidden="true">
        <span>95% {money(f.lo95)}</span>
        <span>{money(f.hi95)}</span>
      </div>
    </div>
  );
}

// Next earnings for the figures row: the confirmed Finnhub date first, else an estimate from last year's dates
function nextEarnings(earnings, analyst) {
  const confirmed = analyst?.next?.date;
  const guess = earnings?.next?.date;
  return confirmed ? { date: confirmed, est: false } : guess ? { date: guess, est: true } : null;
}

// A split in the last 30 days changes the price scale overnight; say so, or the new price looks like an error
function SplitNote({ ticker, q }) {
  const { data } = useData(paths.splits(ticker));
  const s = data?.splits?.[0];
  if (!s || !q || (Date.parse(q.session) - Date.parse(s.date)) / 86_400_000 > 30) return null;
  const factor = s.new / s.old;
  const before = s.date === q.session && q.prev_close ? q.prev_close * factor : null;
  return (
    <p className="split-note">
      <strong>{s.ratio} {s.kind === "reverse" ? "reverse split" : "split"} on {dayLabel(s.date)}.</strong>{" "}
      Earlier prices are split-adjusted{before ? `; the stock traded near ${money(before)} before the split` : ""}.
    </p>
  );
}

export default function QuoteHeader({ ticker, quote, bands, bandsError, record, profile, indices, watchlist, earnings, analyst, fund = false }) {
  const q = quote.data;
  const p = profile.data;
  const saved = watchlist.has(ticker);
  const f = q && bands ? earningsForecast(forecast(q, bands), q, earnings?.data, analyst?.data, bands.sessions) : null;
  // a fund's legal name ("SPDR S&P 500 ETF Trust") reads badly in a headline; its ticker is how people say it
  const who = p && !fund ? shortName(companyName(p.name)) : ticker;
  const when = f ? (f.today ? "today" : `on ${weekday(f.session)}`) : "";
  const fell = q && q.change < 0;
  // the verdict on today's move; an earnings day is judged by its own band, so it gets none
  const size = verdict(q, bands, record, f?.earnings && f.today);
  const ne = nextEarnings(earnings?.data, analyst?.data);

  return (
    <section className={`quote${!f && !bandsError && !quote.error ? " waiting" : ""}`}>
      {/* the certificate face: the stock's seal, the headline, the expected move set as the denomination, the range */}
      <div className="cert">
      <div className="cert-under" aria-hidden="true" />
      <Seal ticker={ticker} move={f?.move} className="cert-seal" />
      <div className="cert-body">
      {/* keyed so the headline settles in again when the forecast sentence replaces the ticker */}
      <h1 className="quote-headline" key={f ? "story" : "plain"} aria-busy={!f && !bandsError}>
        {f ? (
          <>
            {who} is expected to move {when}
            {f.earnings ? " on earnings" : ""}
            <span className="sr-only">: {pct1(f.move)}%</span>
          </>
        ) : bandsError ? (
          p ? companyName(p.name) : ticker
        ) : (
          <>{who} is expected to move</>
        )}
      </h1>
      <div className="denom">
        {(f || !bandsError) && (
          <span className="denom-fig signal num" aria-hidden="true">
            {f ? <RollMove value={f.move} /> : <Pending w="2.6em" />}
          </span>
        )}

      {!f && bandsError && (
        <p className="quote-dek no-move">
          No expected move for {ticker}: {bandsError.status === 404 ? "too little price history yet" : bandsError.message}.
        </p>
      )}

      {q && f && (
        <p className="quote-dek">
          {f.earnings ? (
            <>
              {f.today ? "Today's" : `${weekday(f.session)}'s`} close should land between{" "}
              <strong>{money(f.lo68)} and {money(f.hi68)}</strong> about two times in three. An ordinary day is
              ±{pct1(f.ordinary)}%.
            </>
          ) : (
            <>
              {f.today ? "Today's" : `${weekday(f.session)}'s`} close should land between{" "}
              <strong>{money(f.lo68)} and {money(f.hi68)}</strong> about two days in three.
            </>
          )}{" "}
          The {fund ? "fund" : "stock"}{" "}
          {fell ? "fell" : "rose"} <strong>{Math.abs(q.change_pct).toFixed(2)}%</strong> to{" "}
          <strong>{money(q.price)}</strong> {q.status === "open" ? "so far today" : `on ${weekday(q.session)}`}.
        </p>
      )}

      </div>
      </div>
      {q && f && <RangeStrip q={q} f={f} />}
      {ne && (
        <span className={`stamp${ne.est ? " est" : ""}`}>
          Earnings {dayLabel(ne.date)} · {ne.est ? "estimated" : "confirmed"}
        </span>
      )}
      </div>

      <SplitNote ticker={ticker} q={q} />

      <div className="byline">
        <span className="tk">{ticker}</span>
        <span className="name">{p ? companyName(p.name) : profile.error ? null : <Pending w="7em" />}</span>
        {p?.exchange && (
          <Link className="chip" to={`/browse?family=${encodeURIComponent(p.exchange)}`}>{p.exchange}</Link>
        )}
        {indices?.map((name) => (
          <span key={name} className="chip">{name}</span>
        ))}
        {/* the industry sticker: broad sector, then the SEC's industry name; a fund says what it tracks instead */}
        {fund ? (
          <span className="sticker">
            <span className="sticker-sector">Index fund</span>
            {fundIndex(ticker) && <span className="sticker-industry">tracks {fundIndex(ticker).name.replace(/^the /, "")}</span>}
          </span>
        ) : p?.industry ? (
          <span className="sticker" title={`SEC industry code ${p.sic}`}>
            {sectorOf(p.sic) && <span className="sticker-sector">{sectorOf(p.sic)}</span>}
            <span className="sticker-industry">{p.industry}</span>
          </span>
        ) : null}
        <span className="byline-actions">
          <AlertsPanel ticker={ticker} price={q?.price} />
          <button type="button" className="ghost" aria-pressed={saved} onClick={() => watchlist.toggle(ticker)}>
            <Icon name={saved ? "check" : "plus"} /> {saved ? "On watchlist" : "Watchlist"}
          </button>
        </span>
      </div>

      <div className="quote-figs">
      {q ? (
        <div className="figures">
          <div>
            <div className="fig-label">Price</div>
            <span className="fig"><TickingPrice value={q.price} /></span>
            <span className="fig-sub"><Status q={q} /></span>
          </div>
          <div>
            <div className="fig-label">{q.status === "open" ? "Today" : `${dayLabel(q.session)} close`}</div>
            <span className="fig"><Change value={q.change} pct={q.change_pct} /></span>
            {size && <span className="fig-sub fig-verdict">{size}</span>}
            {q.extended && (
              <span className="fig-sub">
                {q.extended.label} <span className="num">{money(q.extended.price)}</span>
              </span>
            )}
          </div>
          <div>
            <div className="fig-label">{f?.earnings ? "Earnings-day move" : "Expected move"}{f && !f.today ? `, ${dayLabel(f.session)}` : ""}</div>
            <span className={`fig num${bandsError && !f ? " muted" : " signal"}`}>{f ? <RollMove value={f.move} /> : bandsError ? "n/a" : <Pending w="3.5em" />}</span>
            {f && <span className="fig-sub">68% range</span>}
          </div>
          {fund ? (
          <div>
            <div className="fig-label">Tracks</div>
            <span className="fig">{fundIndex(ticker)?.name.replace(/^the /, "") ?? "Index fund"}</span>
            <span className="fig-sub">No earnings of its own</span>
          </div>
          ) : (
          <div>
            <div className="fig-label">Next earnings</div>
            <span className="fig">{ne ? dayLabel(ne.date) : earnings?.data || earnings?.error ? "n/a" : <Pending w="3.5em" />}</span>
            {ne && (
              <span className="fig-sub">
                {fullDate(ne.date)} · {ne.est ? "estimated" : "confirmed"}
              </span>
            )}
          </div>
          )}
        </div>
      ) : quote.error ? (
        <div className="error" role="alert">
          {quote.error.status === 404 ? `No market data for ${ticker}. Check the ticker.` : quote.error.message}
        </div>
      ) : (
        // the row keeps its labels while the quote loads, so the reader knows what is coming and nothing shifts
        <div className="figures" aria-busy="true">
          {["Price", "Today", "Expected move", "Next earnings"].map((label) => (
            <div key={label}>
              <div className="fig-label">{label}</div>
              <span className="fig"><Pending w="3em" /></span>
            </div>
          ))}
        </div>
      )}

      {q && quote.error && <div className="error small">Update failed, retrying</div>}
      </div>
    </section>
  );
}
