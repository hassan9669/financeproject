import { paths, useData } from "../api.js";
import { Link } from "../components/Link.jsx";
import SearchBox from "../components/SearchBox.jsx";
import { Card, Loading } from "../components/ui.jsx";
import { fmtDate, money } from "../format.js";
import { NewsList } from "../stock/Sentiment.jsx";
import LiveChart from "./LiveChart.jsx";
import { Company, CongressTrades, Filings, InsiderBuys, Reports, Yields, plusMinus } from "./Market.jsx";

const MARKETS = [["S&P 500 (SPY)", "AMEX:SPY"], ["Nasdaq-100 (QQQ)", "NASDAQ:QQQ"], ["Dow 30 (DIA)", "AMEX:DIA"], ["Small caps (IWM)", "AMEX:IWM"]];

function Watchlist({ list }) {
  const { data, error } = useData(paths.watchlist(list));
  if (!list.length) return null;
  return (
    <Card title="Your watchlist" className="sheet sheet-gap">
      {!data ? <Loading height={80} error={error} /> : (
        <div className="scroll">
          <table className="tight">
            <thead><tr><th>Company</th><th className="r">Newest SEC close</th><th className="r">Usual day</th><th className="r hide-sm">5 sessions</th><th className="r">Next earnings</th></tr></thead>
            <tbody>
              {data.rows.map((r) => (
                <tr key={r.ticker}>
                  <td><Company {...r} /></td>
                  <td className="r num">
                    {r.close != null ? money(r.close) : <span className="muted">n/a</span>}
                    {r.as_of && <div className="muted small">{fmtDate(r.as_of, { month: "short", day: "numeric" })}</div>}
                  </td>
                  <td className="r num">{plusMinus(r.move)}</td>
                  <td className="r num hide-sm">{plusMinus(r.move5)}</td>
                  <td className="r num">{r.next_report ? <>{fmtDate(r.next_report, { month: "short", day: "numeric" })} <span className="muted">est.</span></> : <span className="muted">n/a</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export default function Home({ watchlist, theme }) {
  const news = useData(paths.marketNews);
  return (
    <>
      <section className="hero">
        <div className="hero-in">
          <h1>Look up a stock.</h1>
          <p>How far it usually moves, what it earns, and who is buying it, from public filings.</p>
          <SearchBox big placeholder="Ticker or company, e.g. AAPL" button="Look it up" />
          <div className="hero-chips">
            <span>Or browse</span>
            <Link to="/browse?family=S%26P%20500">S&amp;P 500</Link>
            <Link to="/browse?family=Nasdaq-100">Nasdaq-100</Link>
            <Link to="/browse?family=Dow%2030">Dow 30</Link>
            <Link to="/browse?family=NYSE">NYSE</Link>
            <Link to="/browse?family=Nasdaq">Nasdaq</Link>
            <Link to="/earnings">Earnings</Link>
            <Link to="/activity">Insiders and Congress</Link>
          </div>
        </div>
      </section>
      <main className="wrap home">
        <Watchlist list={watchlist.list.slice(0, 50)} />
        <Yields />
        <div className="sheet-grid two pack">
          <Filings limit={8} />
          <Reports limit={8} action={<Link to="/earnings">Full list</Link>} />
          <InsiderBuys limit={8} action={<Link to="/activity">Full list</Link>} />
          <CongressTrades limit={8} action={<Link to="/activity">Full list</Link>} />
        </div>
        <Card title="Company news" className="sheet sheet-gap news-wide"
          action={<a className="small" href="https://www.gdeltproject.org/" target="_blank" rel="noreferrer">Found by the GDELT Project</a>}>
          {news.data ? <NewsList items={news.data.items} limit={10} /> : <Loading error={news.error} />}
        </Card>
        <LiveChart title="Markets, live" symbols={MARKETS} theme={theme} />
      </main>
    </>
  );
}
