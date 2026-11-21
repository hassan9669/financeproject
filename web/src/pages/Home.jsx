import { marketEvery, paths, useData, usePoll } from "../api.js";
import SearchBox from "../components/SearchBox.jsx";
import { Card, Loading, Move, SortTh, Spark, useSort } from "../components/ui.jsx";
import { compactMoney, fmtDate, money } from "../format.js";
import { stockPath } from "../router.js";
import { Link } from "../components/Link.jsx";
import { NewsList } from "../stock/Sentiment.jsx";

const HOUR = { "before open": "BMO", "after close": "AMC", "during market hours": "DMH" };

// The week's biggest reporters by expected revenue, from the Finnhub earnings calendar
export function EarningsWeek({ tall = false, action }) {
  const { data, error } = useData(paths.marketEarnings);
  return (
    <Card title="Earnings this week" action={action}>
      {!data ? (
        <Loading height={210} error={error} />
      ) : data.rows.length ? (
        <div className="scroll" style={{ maxHeight: tall ? "none" : 560, overflowY: "auto" }}>
          <table>
            <thead>
              <tr>
                <th>Day</th>
                <th>Company</th>
                <th className="r">Exp. EPS</th>
                <th className="r">Exp. revenue</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r) => (
                <tr key={`${r.ticker}-${r.date}`}>
                  <td className="small">
                    {fmtDate(r.date, { weekday: "short", month: "short", day: "numeric" })}
                    {r.hour && <span className="muted" title={r.hour}> {HOUR[r.hour]}</span>}
                  </td>
                  <td>
                    <Link to={stockPath(r.ticker)} className="co-link">
                      <strong>{r.ticker}</strong>
                      {r.name && <span className="muted small co-name">{r.name}</span>}
                    </Link>
                  </td>
                  <td className="r num">{r.eps_estimate != null ? money(r.eps_estimate) : "n/a"}</td>
                  <td className="r num">{compactMoney(r.revenue_estimate) ?? "n/a"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="muted">No reports scheduled in the next 7 days.</p>
      )}
    </Card>
  );
}

export function TopTable({ rows: ranked, extra }) {
  const withRank = ranked.map((r, i) => ({ ...r, rank: i + 1 }));
  const [rows, sortBy] = useSort(withRank, { rank: (r) => r.rank, ticker: (r) => r.ticker, price: (r) => r.price, change: (r) => r.change_pct });
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <SortTh {...sortBy} col="rank" text>#</SortTh>
            <SortTh {...sortBy} col="ticker" text>Company</SortTh>
            {extra?.head}
            <SortTh {...sortBy} col="price" className="r">Price</SortTh>
            <SortTh {...sortBy} col="change" className="r">Change</SortTh>
            <th>Why it's here</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.ticker}>
              <td className="muted num">{r.rank}</td>
              <td>
                <Link to={stockPath(r.ticker)} className="co-link">
                  <strong>{r.ticker}</strong>
                  <span className="muted small co-name">{r.name}</span>
                </Link>
              </td>
              {extra?.cell(r)}
              <td className="r num">{money(r.price)}</td>
              <td className="r"><Move percent={r.change_pct} /></td>
              <td className="small">{r.reason}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function IndexCards() {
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

export default function Home() {
  const top = usePoll(paths.marketTop, marketEvery);
  const news = useData(paths.marketNews);
  return (
    <>
      <section className="hero">
        <div className="hero-in">
          <h1>Look up a stock.</h1>
          <p>Price, expected move, earnings, insiders and filings on one page.</p>
          <SearchBox big placeholder="Search a ticker or company, e.g. AAPL" button="Look it up" />
          <div className="hero-chips">
            Or browse:
            <Link to="/browse?family=NYSE">NYSE</Link>
            <Link to="/browse?family=Nasdaq">Nasdaq</Link>
            <Link to="/browse?family=S%26P%20500">S&amp;P 500</Link>
            <Link to="/browse?family=Dow%2030">Dow 30</Link>
            <Link to="/top">Top 10</Link>
            <Link to="/earnings">Earnings this week</Link>
          </div>
        </div>
      </section>

      <main className="wrap" style={{ paddingTop: 0 }}>
        <h2 className="sec">Markets today</h2>
        <IndexCards />
        <p className="note">
          Tracked through their ETFs. Index levels for the NYSE and Nasdaq Composites are on{" "}
          <Link to="/browse">markets by family</Link>.
        </p>

        <div className="row" style={{ marginTop: 28 }}>
          <div className="half">
            <Card title="Top 10 stocks" action={<Link to="/top">See all 10 and how they're ranked</Link>}>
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
