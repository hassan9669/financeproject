import { paths, useData } from "../api.js";
import EarningsHistory from "./EarningsHistory.jsx";
import KeyStats from "./KeyStats.jsx";
import { About, Direction, NextEarnings } from "./OverviewSections.jsx";
import PriceHistory from "./PriceHistory.jsx";
import SummaryTiles from "./SummaryTiles.jsx";

export default function Overview({ ticker, quote, bands, profile, theme }) {
  const earnings = useData(paths.earnings(ticker));
  const financials = useData(paths.financials(ticker));
  const filings = useData(paths.filings(ticker));
  const analyst = useData(paths.analyst(ticker));
  const implied = useData(paths.impliedMove(ticker));

  return (
    <>
      <SummaryTiles ticker={ticker} />

      <div className="row">
        <div className="main">
          <PriceHistory
            ticker={ticker}
            quote={quote}
            live={quote?.status === "open"}
            asOf={quote?.as_of}
            bands={bands}
            theme={theme}
          />
        </div>
        {/* the earnings move comparison is what the site is for, so it sits in the first screen */}
        <div className="side">
          <NextEarnings earnings={earnings} analyst={analyst.data} implied={implied.data} />
        </div>
      </div>

      <div className="row">
        <div className="main">
          <EarningsHistory financials={financials} earnings={earnings} theme={theme} />
        </div>
        <div className="side"><KeyStats ticker={ticker} quote={quote} analyst={analyst.data} /></div>
      </div>

      <div className="row">
        <div className="main"><About ticker={ticker} profile={profile} filings={filings} /></div>
        <div className="side"><Direction ticker={ticker} /></div>
      </div>
    </>
  );
}
