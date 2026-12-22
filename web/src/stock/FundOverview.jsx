import { paths, useData } from "../api.js";
import { Card, Loading } from "../components/ui.jsx";
import { companyName } from "../format.js";
import { STRUCTURE_NEWS, fundIndex } from "./funds.js";
import ForecastRecord from "./ForecastRecord.jsx";
import Odds from "./Odds.jsx";
import PriceHistory from "./PriceHistory.jsx";
import { NewsList } from "./Sentiment.jsx";

// A fund's page: no earnings, insiders or Congress trades (it has none of its own). Instead: what it tracks, how that
// index began, market-structure changes that affect it, and its news.
export default function FundOverview({ ticker, quote, bands, profile, theme, record }) {
  const idx = fundIndex(ticker);
  const own = useData(paths.news(ticker));
  const market = useData(paths.marketNews);
  const name = profile ? companyName(profile.name) : ticker;

  // trading-hours, index-membership and rebalancing stories from the fund's own feed and the market feed
  const seen = new Set();
  const structure = [...(own.data?.items ?? []), ...(market.data?.items ?? [])]
    .filter((n) => STRUCTURE_NEWS.test(`${n.headline} ${n.summary ?? ""}`))
    .filter((n) => (seen.has(n.headline) ? false : seen.add(n.headline)))
    .sort((a, b) => Date.parse(b.time) - Date.parse(a.time));

  return (
    <>
      <div className="stock-grid pack">
        <div className="col-main">
        <PriceHistory ticker={ticker} quote={quote} live={quote?.status === "open"} asOf={quote?.as_of} bands={bands} theme={theme} />
        </div>
        <div className="col-side"><Odds bands={bands} record={record} quote={quote} /></div>
        {!(record.error?.status === 404) && (
          <div className="col-main"><ForecastRecord record={record} theme={theme} /></div>
        )}
        <div className="col-side">
        <Card title="What it is" className="sheet">
          <p className="fund-lead">
            {name} is an exchange-traded fund{idx ? <> that tracks <strong>{idx.name}</strong></> : ""}.
          </p>
          {idx && <p className="muted">{idx.what}</p>}
        </Card>
        </div>
        {idx?.history.length ? (
          <div className="col-side">
          <Card title="A brief history" className="sheet">
            <ol className="timeline">
              {idx.history.map(([year, text]) => (
                <li key={year}>
                  <span className="timeline-year">{year}</span>
                  <span>{text}</span>
                </li>
              ))}
            </ol>
          </Card>
          </div>
        ) : null}
        <div className="col-side">
        <Card title="Market structure changes" className="sheet"
          action={<span className="muted small">Trading hours, index membership, rebalancing</span>}>
          {own.loading || market.loading ? (
            <Loading height={120} />
          ) : structure.length ? (
            <NewsList items={structure} limit={8} />
          ) : (
            <p className="muted">
              <span className="stamp inline est">None lately</span> No stories about trading hours, index changes or
              rebalancing in the latest news.
            </p>
          )}
        </Card>
        </div>
        <div className="col-main">
        <Card title="News" className="sheet">
          {own.data ? <NewsList items={own.data.items} limit={12} /> : <Loading height={160} error={own.error} />}
        </Card>
        </div>
      </div>
    </>
  );
}
