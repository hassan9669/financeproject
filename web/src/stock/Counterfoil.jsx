import Seal from "../components/Seal.jsx";
import { fmtDate, money } from "../format.js";
import { earningsForecast, forecast, weekday } from "./forecast.js";

const SOURCES = [
  ["Filings, financials, insider and 13F holdings", "SEC EDGAR"],
  ["Congress trades", "House Clerk"],
  ["Short interest", "FINRA"],
  ["Calendar and news", "Finnhub"],
];

// The certificate's counterfoil: the tear-off stub that closes every stock page with the forecast, its record and
// where the numbers come from
export default function Counterfoil({ ticker, quote: q, bands, record, earnings, analyst, fund }) {
  const f = q && bands ? earningsForecast(forecast(q, bands), q, earnings?.data, analyst?.data, bands.sessions) : null;
  if (!f) return null;
  const when = f.today ? "today" : weekday(f.session);
  const held = record?.sessions ? record.inside68 / record.sessions : null;
  const priced = q.status === "open" ? "live, consolidated 15 minutes delayed" : `${fmtDate(q.session)} close`;

  return (
    <footer className="stub">
      <Seal ticker={ticker} move={f.move} size={96} className="stub-seal" />
      <div className="stub-body">
        <p className="stub-title">
          {ticker} <span className="stub-sep" aria-hidden="true">·</span> <span className="signal">±{(f.move * 100).toFixed(1)}%</span>{" "}
          {when}
          {f.earnings ? " on earnings" : ""}
        </p>
        <p className="stub-line">
          Close between <strong>{money(f.lo68)}</strong> and <strong>{money(f.hi68)}</strong> two {f.earnings ? "times" : "days"} in
          three
          {held != null && (
            <>
              ; over the last {record.sessions} sessions the close landed inside the 68% range{" "}
              {Math.round(held * 100)}% of the time
            </>
          )}
          .
        </p>
        <dl className="stub-src">
          <div>
            <dt>Prices and options</dt>
            <dd>Alpaca, {priced}</dd>
          </div>
          {(fund ? [["News", "Finnhub"]] : SOURCES).map(([what, who]) => (
            <div key={what}>
              <dt>{what}</dt>
              <dd>{who}</dd>
            </div>
          ))}
        </dl>
      </div>
    </footer>
  );
}
