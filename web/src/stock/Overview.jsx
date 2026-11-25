import { paths, useData } from "../api.js";
import EarningsHistory from "./EarningsHistory.jsx";
import KeyStats from "./KeyStats.jsx";
import { About, Direction, NextEarnings } from "./OverviewSections.jsx";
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
      <div className="stock-grid">
        <PriceHistory
          ticker={ticker}
          quote={quote}
          live={quote?.status === "open"}
          asOf={quote?.as_of}
          bands={bands}
          theme={theme}
        />
        <NextEarnings earnings={earnings} analyst={analyst.data} implied={implied.data}
          analystLoading={analyst.loading} impliedLoading={implied.loading} />
      </div>

      <SummaryTiles ticker={ticker} />

      <div className="stock-grid">
        <EarningsHistory financials={financials} earnings={earnings} analyst={analyst.data} theme={theme} />
        <KeyStats ticker={ticker} quote={quote} analyst={analyst.data} />
      </div>

      <div className="stock-grid">
        <About ticker={ticker} profile={profile} filings={filings} />
        <Direction ticker={ticker} />
      </div>
    </>
  );
}
