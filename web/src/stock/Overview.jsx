import { paths, useData } from "../api.js";
import EarningsHistory from "./EarningsHistory.jsx";
import KeyStats from "./KeyStats.jsx";
import { About, Direction, HowItWorks, NextEarnings } from "./OverviewSections.jsx";
import PriceHistory from "./PriceHistory.jsx";
import SummaryTiles from "./SummaryTiles.jsx";

// earnings and analyst come from StockPage, which shares them with the header's figures row
export default function Overview({ ticker, quote, bands, profile, theme, earnings, analyst }) {
  const financials = useData(paths.financials(ticker));
  const filings = useData(paths.filings(ticker));
  const implied = useData(paths.impliedMove(ticker));

  return (
    <>
      {/* the chart and the earnings move comparison are the page's evidence, so they open the section */}
      <div className="row ruled" style={{ marginTop: 0 }}>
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
        <div className="side">
          <NextEarnings earnings={earnings} analyst={analyst.data} implied={implied.data}
            analystLoading={analyst.loading} impliedLoading={implied.loading} />
        </div>
      </div>

      {/* right under the chart whose bands it explains; the headline's "How we know" lands here */}
      <HowItWorks />

      <div style={{ marginTop: 32 }}>
        <SummaryTiles ticker={ticker} />
      </div>

      <div className="row ruled">
        <div className="main">
          <EarningsHistory financials={financials} earnings={earnings} analyst={analyst.data} theme={theme} />
        </div>
        <div className="side"><KeyStats ticker={ticker} quote={quote} analyst={analyst.data} /></div>
      </div>

      <div className="row ruled">
        <div className="main"><About ticker={ticker} profile={profile} filings={filings} /></div>
        <div className="side"><Direction ticker={ticker} /></div>
      </div>

    </>
  );
}
