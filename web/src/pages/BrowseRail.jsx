import { marketEvery, paths, useData, usePoll, useStockRows } from "../api.js";
import { Link } from "../components/Link.jsx";
import { Card, Loading, Move, Pending } from "../components/ui.jsx";
import { companyName, fmtDate, money } from "../format.js";
import { stockPath } from "../router.js";

const plusMinus = (x) => (x != null ? `±${(x * 100).toFixed(1)}%` : null);

// Today's biggest moves across every family: the all-market screener plus the S&P 500 and Dow 30 members
function Movers() {
  const all = usePoll(paths.allMovers, marketEvery);
  const sp = usePoll(paths.indexMovers("S&P 500"), marketEvery);
  const dow = usePoll(paths.indexMovers("Dow 30"), marketEvery);
  const seen = new Map();
  for (const d of [all.data, sp.data, dow.data]) {
    for (const r of [...(d?.gainers ?? []), ...(d?.losers ?? [])]) seen.set(r.ticker, r);
  }
  const rows = [...seen.values()];
  const gainers = rows.filter((r) => r.change_pct > 0).sort((a, b) => b.change_pct - a.change_pct).slice(0, 5);
  const losers = rows.filter((r) => r.change_pct < 0).sort((a, b) => a.change_pct - b.change_pct).slice(0, 5);
  // wait for every source, so the lists never reshuffle as the slower ones land
  const waiting = [all, sp, dow].some((s) => !s.data && !s.error);
  const error = all.error && sp.error && dow.error ? all.error : null;

  const group = (title, list) => (
    <div className="rail-group">
      <h3 className="rail-sub">{title}</h3>
      {list.length ? (
        <ul className="rail-list">
          {list.map((r) => (
            <li key={r.ticker}>
              <Link to={stockPath(r.ticker)} className="rail-row">
                <strong>{r.ticker}</strong>
                <span className="muted">{companyName(r.name)}</span>
                <Move percent={r.change_pct} />
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted small rail-empty">None yet today.</p>
      )}
    </div>
  );

  return (
    <Card className="sheet" title="Top movers today" action={<span className="muted small">All families</span>}>
      {waiting || error ? (
        <Loading height={200} error={error} />
      ) : (
        <>
          {group("Gainers", gainers)}
          {group("Losers", losers)}
        </>
      )}
    </Card>
  );
}

// The week's reporters, first 8 by date, each with the move our earnings band expects on its first session after
const EARNINGS_SHOWN = 8;
function Earnings() {
  const { data, error } = useData(paths.marketEarnings);
  const shown = (data?.rows ?? []).slice(0, EARNINGS_SHOWN);
  const moves = useStockRows(shown.map((r) => r.ticker.toUpperCase()));
  const days = [];
  for (const r of shown) {
    if (days.at(-1)?.date !== r.date) days.push({ date: r.date, rows: [] });
    days.at(-1).rows.push(r);
  }
  return (
    <Card className="sheet" title="Earnings, next 7 days" action={<Link to="/earnings" className="small">Full week</Link>}>
      {!data ? (
        <Loading height={200} error={error} />
      ) : !shown.length ? (
        <p className="muted small rail-empty">No reports scheduled in the next 7 days.</p>
      ) : (
        <>
          {days.map((d) => (
            <div key={d.date} className="rail-group">
              <h3 className="rail-sub">{fmtDate(d.date, { weekday: "long", month: "short", day: "numeric" })}</h3>
              <ul className="rail-list">
                {d.rows.map((r) => {
                  const m = plusMinus(moves.rows.get(r.ticker.toUpperCase())?.earnings_band?.["68"]);
                  return (
                    <li key={r.ticker}>
                      <Link to={stockPath(r.ticker)} className="rail-row">
                        <strong>{r.ticker}</strong>
                        <span className="muted">{r.name ? companyName(r.name) : ""}</span>
                        <span className={`num${m ? " signal" : " muted"}`}>{m ?? (moves.loading ? <Pending w="3em" /> : "n/a")}</span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </>
      )}
    </Card>
  );
}

function Watchlist({ watchlist }) {
  const { data, error } = usePoll(paths.watchlist(watchlist.list), marketEvery);
  if (!watchlist.list.length) {
    return (
      <Card className="sheet" title="Your watchlist">
        <p className="muted small rail-empty">Save stocks with the Watchlist button on any stock page to keep them here.</p>
      </Card>
    );
  }
  return (
    <Card className="sheet" title="Your watchlist" action={<Link to="/" className="small">Home</Link>}>
      {!data ? (
        <Loading height={40 + watchlist.list.length * 34} error={error} />
      ) : (
        <ul className="rail-list">
          <li className="rail-row four rail-head" aria-hidden="true">
            <span>Stock</span><span>Price</span><span>Today</span><span>Exp. move</span>
          </li>
          {data.rows.map((r) => (
            <li key={r.ticker}>
              <Link to={stockPath(r.ticker)} className="rail-row four">
                <strong>{r.ticker}</strong>
                {r.error ? (
                  <span className="muted rail-span">{r.error}</span>
                ) : (
                  <>
                    <span className="num">{money(r.price)}</span>
                    <Move percent={r.change_pct} />
                    <span className={`num${r.expected_move != null ? " signal" : " muted"}`}>{plusMinus(r.expected_move) ?? "n/a"}</span>
                  </>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

// Only mounted on screens 1600px and wider, so narrower screens never pay for its requests
export default function BrowseRail({ watchlist }) {
  return (
    <aside className="rail" aria-label="Today across the market">
      <Movers />
      <Earnings />
      <Watchlist watchlist={watchlist} />
    </aside>
  );
}
