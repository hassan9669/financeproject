import { paths, useData } from "../api.js";
import EarningsHistory from "./EarningsHistory.jsx";
import KeyStats from "./KeyStats.jsx";
import { About, Direction, NextEarnings } from "./OverviewSections.jsx";
import PriceHistory from "./PriceHistory.jsx";
import ForecastRecord from "./ForecastRecord.jsx";
import Odds from "./Odds.jsx";
import { earningsSession } from "./earnings.js";
import SummaryTiles from "./SummaryTiles.jsx";

// earnings and analyst come from StockPage, which shares them with the header's figures row
export default function Overview({ ticker, quote, bands, profile, theme, earnings, analyst, record }) {
  const financials = useData(paths.financials(ticker));
  const filings = useData(paths.filings(ticker));
  const implied = useData(paths.impliedMove(ticker));

  const first = bands.data?.sessions[0];
  const earningsDay = !!first && earningsSession(earnings.data, analyst.data, bands.data.sessions) === first;

  return (
    <>
      {/* masonry (pack.js): the wide column holds the evidence, the narrow one the facts beside it */}
      <div className="stock-grid pack">
        <div className="col-main">
          <PriceHistory ticker={ticker} quote={quote} live={quote?.status === "open"} asOf={quote?.as_of} bands={bands} theme={theme} />
        </div>
        <div className="col-side">
          <NextEarnings earnings={earnings} analyst={analyst.data} implied={implied.data}
            analystLoading={analyst.loading} impliedLoading={implied.loading} />
        </div>
        {!earningsDay && <div className="col-side"><Odds bands={bands} record={record} quote={quote} /></div>}
        {!(record.error?.status === 404) && (
          <div className="col-main"><ForecastRecord record={record} earnings={earnings.data} theme={theme} /></div>
        )}
        <div className="col-main"><SummaryTiles ticker={ticker} /></div>
        <div className="col-side"><KeyStats ticker={ticker} quote={quote} analyst={analyst.data} /></div>
        <div className="col-side"><Direction ticker={ticker} /></div>
      </div>
      {/* full width once the narrow column has run out of panels, so no empty strip runs beside them */}
      <div className="stock-stack">
        <EarningsHistory financials={financials} earnings={earnings} analyst={analyst.data} theme={theme} />
        <About ticker={ticker} profile={profile} filings={filings} />
      </div>
    </>
  );
}
