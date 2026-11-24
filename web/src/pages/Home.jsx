import { marketEvery, paths, useData, usePoll, useStockRows } from "../api.js";
import SearchBox from "../components/SearchBox.jsx";
import { Card, Loading, Move, SortTh, Spark, useSort } from "../components/ui.jsx";
import { compactMoney, fmtDate, money, companyName } from "../format.js";
import { stockPath } from "../router.js";
import { Link } from "../components/Link.jsx";
import { NewsList } from "../stock/Sentiment.jsx";

const HOUR = { "before open": "Before open", "after close": "After close", "during market hours": "During trading" };
const plusMinus = (x) => (x != null ? `±${(x * 100).toFixed(1)}%` : null);

// A figure from the per-stock rows: "…" while its call is out, "n/a" once it answered without one
function Fig({ value, loading, signal = false }) {
  if (value != null) return <span className={signal ? "signal" : undefined}>{value}</span>;
  return <span className="muted">{loading ? "…" : "n/a"}</span>;
}

// The next 7 days' biggest reporters by expected revenue (Finnhub calendar), grouped by day, each with the move our
// earnings band expects on the first session after the release and the stock's average past earnings-day move
export function EarningsWeek({ tall = false, action, title = "Earnings, next 7 days" }) {
  const { data, error } = useData(paths.marketEarnings);
  const moves = useStockRows(data ? data.rows.map((r) => r.ticker.toUpperCase()) : []);
  const days = [];
  for (const r of data?.rows ?? []) {
    if (days.at(-1)?.date !== r.date) days.push({ date: r.date, rows: [] });
    days.at(-1).rows.push(r);
  }
  const cols = tall ? 6 : 4;
  return (
    <Card title={title} action={action}>
      {!data ? (
        <Loading height={210} error={error} />
      ) : data.rows.length ? (
        <>
          <div className="scroll" style={{ maxHeight: tall ? "none" : 560, overflowY: "auto" }}>
            <table className="tight">
              <thead>
                <tr>
                  <th>Company</th>
                  <th>When</th>
                  <th className="r">Earnings-day move</th>
                  <th className="r">Past average</th>
                  {tall && <th className="r hide-sm">Exp. EPS</th>}
                  {tall && <th className="r hide-sm">Exp. revenue</th>}
                </tr>
              </thead>
              {days.map((d) => (
                <tbody key={d.date}>
                  <tr className="day-row">
                    <th colSpan={cols} scope="colgroup">{fmtDate(d.date, { weekday: "long", month: "short", day: "numeric" })}</th>
                  </tr>
                  {d.rows.map((r) => {
                    const m = moves.rows.get(r.ticker.toUpperCase());
                    return (
                      <tr key={r.ticker}>
                        <td>
                          <Link to={stockPath(r.ticker)} className="co-link">
                            <strong>{r.ticker}</strong>
                            {r.name && <span className="muted small co-name">{companyName(r.name)}</span>}
                          </Link>
                        </td>
                        <td className="small">{r.hour ? HOUR[r.hour] : <span className="muted">Not set</span>}</td>
                        <td className="r num"><Fig value={plusMinus(m?.earnings_band?.["68"])} loading={moves.loading} signal /></td>
                        <td className="r num"><Fig value={plusMinus(m?.avg_earnings_move)} loading={moves.loading} /></td>
                        {tall && <td className="r num hide-sm">{r.eps_estimate != null ? money(r.eps_estimate) : <span className="muted">n/a</span>}</td>}
                        {tall && <td className="r num hide-sm">{compactMoney(r.revenue_estimate) ?? <span className="muted">n/a</span>}</td>}
                      </tr>
                    );
                  })}
                </tbody>
              ))}
            </table>
          </div>
          <p className="note">
            Earnings-day move: the range the first session after the release lands inside about two times in three,
            built from the stock&apos;s own last 8 earnings-day moves. Past average: the plain average of those 8. n/a: foreign companies file
            20-F and 6-K reports rather than 10-Qs and 8-Ks, so they have no release history here yet.
          </p>
        </>
      ) : (
        <p className="muted">No reports scheduled in the next 7 days.</p>
      )}
    </Card>
  );
}

// Most traded today, each with the model's expected move for its next close
export function TopTable({ rows: ranked, extra }) {
  const moves = useStockRows(ranked.map((r) => r.ticker));
  const withRank = ranked.map((r, i) => {
    const move = moves.rows.get(r.ticker);
    return { ...r, rank: i + 1, move, expected: move?.expected_move };
  });
  const [rows, sortBy] = useSort(withRank, {
    rank: (r) => r.rank,
    ticker: (r) => r.ticker,
    price: (r) => r.price,
    change: (r) => r.change_pct,
    expected: (r) => r.expected ?? -1,
  });
  return (
    <div className="scroll">
      <table className="tight">
        <thead>
          <tr>
            <SortTh {...sortBy} col="rank" text>#</SortTh>
            <SortTh {...sortBy} col="ticker" text>Company</SortTh>
            {extra?.head}
            <SortTh {...sortBy} col="price" className="r">Price</SortTh>
            <SortTh {...sortBy} col="change" className="r">Today</SortTh>
            <SortTh {...sortBy} col="expected" className="r">Expected move</SortTh>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.ticker}>
              <td className="muted num">{r.rank}</td>
              <td>
                <Link to={stockPath(r.ticker)} className="co-link">
                  <strong>{r.ticker}</strong>
                  <span className="muted small co-name">{companyName(r.name)}</span>
                </Link>
              </td>
              {extra?.cell(r)}
              <td className="r num">{money(r.price)}</td>
              <td className="r"><Move percent={r.change_pct} /></td>
              <td className="r num" style={{ fontWeight: 700 }}><Fig value={plusMinus(r.expected)} loading={moves.loading} signal /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function IndexCards() {
  const { data, error } = usePoll(paths.marketSummary, marketEvery);
  if (!data) return <Loading height={110} error={error} />;
  return (
    <div className="grid4">
      {data.rows.map((r) => (
        <Link key={r.ticker} to={stockPath(r.ticker)} className="card index-card" style={{ color: "inherit", textDecoration: "none" }}>
          <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
            <strong>{r.label}</strong>
            <span className="muted small">{r.ticker}</span>
          </div>
          <div className="num big">{money(r.price)}</div>
          <Move percent={r.change_pct} digits={2} />
          <Spark values={r.spark} width={220} height={36} color={r.change_pct >= 0 ? "var(--up)" : "var(--down)"} />
        </Link>
      ))}
    </div>
  );
}

const DAY = 86_400_000;
const daysUntil = (d) => Math.round((Date.parse(`${d}T00:00:00Z`) - Date.parse(new Date().toISOString().slice(0, 10))) / DAY);

// Your saved stocks with what the site is for: today's move, the model's expected move and the next earnings
function WatchlistTable({ watchlist }) {
  const { data, error } = usePoll(paths.watchlist(watchlist.list), marketEvery);
  const rows = (data?.rows ?? []).map((r) => ({ ...r, days: r.next_earnings ? daysUntil(r.next_earnings) : null }));
  const [sorted, sortBy] = useSort(rows, {
    ticker: (r) => r.ticker,
    price: (r) => r.price,
    change: (r) => r.change_pct,
    move: (r) => r.expected_move,
    earnings: (r) => (r.days != null && r.days >= 0 ? -r.days : null), // first click: soonest first
    avg: (r) => r.avg_earnings_move,
  });
  if (!watchlist.list.length) {
    return (
      <Card title="Your watchlist">
        <p className="muted" style={{ margin: 0 }}>
          Save stocks with the Watchlist button on any stock page. They show up here with today&apos;s expected move
          and their next earnings date.
        </p>
      </Card>
    );
  }
  return (
    <Card title="Your watchlist" action={<span className="muted small">Expected move: the model&apos;s 68% range for the next close</span>}>
      {!data ? (
        <Loading height={60 + watchlist.list.length * 40} error={error} />
      ) : (
        <div className="scroll">
          <table className="tight">
            <thead>
              <tr>
                <SortTh {...sortBy} col="ticker" text>Stock</SortTh>
                <SortTh {...sortBy} col="price" className="r">Price</SortTh>
                <SortTh {...sortBy} col="change" className="r">Today</SortTh>
                <SortTh {...sortBy} col="move" className="r">Expected move</SortTh>
                <SortTh {...sortBy} col="earnings" className="r">Next earnings</SortTh>
                <SortTh {...sortBy} col="avg" className="r hide-sm">Avg earnings move</SortTh>
              </tr>
            </thead>
            <tbody>
              {sorted.map((r) => (
                <tr key={r.ticker}>
                  <td><Link to={stockPath(r.ticker)} className="co-link"><strong>{r.ticker}</strong></Link></td>
                  {r.error ? (
                    <td colSpan={5} className="muted small">{r.error}</td>
                  ) : (
                    <>
                      <td className="r num">{money(r.price)}</td>
                      <td className="r"><Move percent={r.change_pct} digits={2} /></td>
                      <td className="r num" style={{ fontWeight: 700 }}>{r.expected_move != null ? `±${(r.expected_move * 100).toFixed(1)}%` : "n/a"}</td>
                      <td className="r num">
                        {r.next_earnings ? (
                          <>
                            {fmtDate(r.next_earnings, { month: "short", day: "numeric" })}
                            {r.earnings_estimated && <span className="muted"> est.</span>}
                            {r.days != null && r.days >= 0 && r.days <= 7 && (
                              <span className="tag" style={{ marginLeft: 6 }}>{r.days === 0 ? "today" : `in ${r.days}d`}</span>
                            )}
                          </>
                        ) : <span className="muted">n/a</span>}
                      </td>
                      <td className="r num hide-sm">{r.avg_earnings_move != null ? `±${(r.avg_earnings_move * 100).toFixed(1)}%` : "n/a"}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export default function Home({ watchlist }) {
  const top = usePoll(paths.marketTop, marketEvery);
  const news = useData(paths.marketNews);
  return (
    <>
      <section className="hero">
        <div className="hero-in">
          <h1>Look up a stock.</h1>
          <p>Price, expected move, earnings, insiders and filings on one page.</p>
          <SearchBox big placeholder="Ticker or company, e.g. AAPL" button="Look it up" />
          <div className="hero-chips">
            Or browse:
            <Link to="/browse?family=NYSE">NYSE</Link>
            <Link to="/browse?family=Nasdaq">Nasdaq</Link>
            <Link to="/browse?family=S%26P%20500">S&amp;P 500</Link>
            <Link to="/browse?family=Dow%2030">Dow 30</Link>
            <Link to="/top">Most traded</Link>
            <Link to="/earnings">Earnings, next 7 days</Link>
          </div>
        </div>
      </section>

      <main className="wrap" style={{ paddingTop: 0 }}>
        <div style={{ marginTop: 28 }}>
          <WatchlistTable watchlist={watchlist} />
        </div>

        <h2 className="sec">Markets today</h2>
        <IndexCards />
        <p className="note">
          Tracked through their ETFs. Index levels for the NYSE and Nasdaq Composites are on{" "}
          <Link to="/browse">markets by family</Link>.
        </p>

        <div className="row" style={{ marginTop: 28 }}>
          <div className="half">
            <Card title="Most traded today" action={<Link to="/top">Full list</Link>}>
              {top.data ? <TopTable rows={top.data.rows} /> : <Loading error={top.error} />}
            </Card>
          </div>
          <div className="half">
            <EarningsWeek action={<Link to="/earnings">Full week</Link>} />
          </div>
        </div>

        <div className="row">
          <div className="main">
            <Card title="Market news" action={<span className="muted small">Reuters, CNBC, Benzinga and others</span>}>
              {news.data ? <NewsList items={news.data.items} limit={12} /> : <Loading error={news.error} />}
            </Card>
          </div>
        </div>

        <footer className="foot">
          <p>
            Prices: Alpaca. Live trades come from the IEX exchange in real time; official consolidated prices, daily bars
            and closes are 15 minutes delayed. Company data, financials and insider trades: SEC EDGAR. News: Benzinga via
            Alpaca, plus Reuters, CNBC, Yahoo Finance, Seeking Alpha and others via Finnhub.
          </p>
          <p>Expected ranges come from a volatility model (HAR on Garman-Klass variance) calibrated out of sample.</p>
        </footer>
      </main>
    </>
  );
}
