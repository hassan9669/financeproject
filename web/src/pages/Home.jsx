import { marketEvery, paths, useData, usePoll } from "../api.js";
import SearchBox from "../components/SearchBox.jsx";
import { Card, Loading, Move, Spark } from "../components/ui.jsx";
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

export function TopTable({ rows, extra }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Company</th>
            {extra?.head}
            <th className="r">Price</th>
            <th className="r">Change</th>
            <th>Why it's here</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.ticker}>
              <td className="muted num">{i + 1}</td>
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

const FEATURES = [
  ["Price and the expected move", "Live prices, charts from one day to five years, and the range the price is likely to land in."],
  ["Earnings", "Reported EPS, revenue and margins back to 2009, release dates and how the stock moved after each."],
  ["Who is buying and selling", "Every insider trade from Form 4 filings, with planned sales flagged."],
  ["SEC filings in plain language", "Each filing labelled by what it is, linked to the document."],
  ["News", "The latest stories on each company, as they are published."],
  ["Coming next", "Analyst views, Congress trades, big holders, lawsuits, sentiment and regulatory pressure."],
];

export default function Home() {
  const top = usePoll(paths.marketTop, marketEvery);
  const news = useData(paths.marketNews);
  return (
    <>
      <section className="hero">
        <div className="hero-in">
          <h1>Everything about a stock, in one place.</h1>
          <p>Live prices, the expected move, earnings, insider trades, SEC filings and news, side by side, so you stop opening ten tabs.</p>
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
            <Card title="Market news">
              {news.data ? <NewsList items={news.data.items} limit={8} /> : <Loading error={news.error} />}
            </Card>
          </div>
          <div className="side">
            <Card title="What's on every stock page">
              <ul className="list">
                {FEATURES.map(([h, p]) => (
                  <li key={h} className="feature">
                    <h3>{h}</h3>
                    <p className="small">{p}</p>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </div>

        <footer className="foot">
          <p>
            Prices: Alpaca. Live trades come from the IEX exchange in real time; official consolidated prices, daily bars
            and closes are 15 minutes delayed. Company data, financials and insider trades: SEC EDGAR. News: Benzinga via
            Alpaca.
          </p>
          <p>Expected ranges come from a volatility model (HAR on Garman-Klass variance) calibrated out of sample.</p>
        </footer>
      </main>
    </>
  );
}
