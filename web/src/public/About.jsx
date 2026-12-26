import { Card } from "../components/ui.jsx";

const CONTACT = import.meta.env.VITE_CONTACT_EMAIL;
const A = ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}</a>;

const SOURCES = [
  ["Closing prices", <>SEC <A href="https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data">fails-to-deliver data</A>, which lists closing prices two to six weeks late and not for every stock every day. Splits and the largest spin-offs are adjusted for here; dividends and smaller spin-offs are not.</>],
  ["Financials, filings, insider trades", <>SEC <A href="https://www.sec.gov/edgar">EDGAR</A></>],
  ["Big holders", <>SEC <A href="https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets">Form 13F data sets</A>, reported once a quarter</>],
  ["Index companies", "Holdings that iShares Core S&P 500 ETF, Invesco QQQ Trust and SPDR Dow Jones Industrial Average ETF report to the SEC"],
  ["Treasury yields", <A key="t" href="https://home.treasury.gov/resource-center/data-chart-center/interest-rates">US Treasury</A>],
  ["Congress trades", <><A href="https://disclosures-clerk.house.gov/">Office of the Clerk, US House</A>. Senate trades are not included.</>],
  ["Bills, hearings, enforcement", "govinfo, congress.gov, the SEC and the European Commission"],
  ["News headlines", <><A href="https://www.gdeltproject.org/">The GDELT Project</A>. Each headline belongs to its outlet and links to it.</>],
  ["Live charts", <A key="l" href="https://www.tradingview.com/">TradingView</A>],
];

const RESULTS = [
  ["Usual move, 1 session", "The 68% range held 67.0% of the time and the 95% range 95.6%, across 1,500 stocks picked at random."],
  ["5 sessions", "66.9% and 95.5%."],
  ["21 sessions", "66.5% and 95.6%."],
  ["Next quarter's net income", "Typical miss 4.0% of a quarter's revenue. Repeating last year's figure or its growth missed by 5.4%."],
  ["Which way a stock will go", "Nothing in this data predicted it, so there is no such forecast here."],
];

const List = ({ rows }) => <dl>{rows.map(([k, v]) => [<dt key={`${k}t`}>{k}</dt>, <dd key={`${k}d`}>{v}</dd>])}</dl>;

export default function About() {
  return (
    <main className="wrap about">
      <h1 className="page-title">About, sources and privacy</h1>
      <Card title="Sources" className="sheet wide"><List rows={SOURCES} /></Card>
      <Card title="How the forecasts did, January 2022 to June 2025" className="sheet wide sheet-gap"><List rows={RESULTS} /></Card>
      <Card title="Privacy" className="sheet wide sheet-gap">
        <p>There are no accounts, no advertising and no tracking, and the site sets no cookies.</p>
        <p>The watchlist, recently viewed stocks and display settings are kept in this browser and never sent anywhere, except that the tickers on a watchlist are sent to load their figures.</p>
        <p>An address is held in memory for a short time to limit how many requests one visitor can make. The company hosting the site may keep standard server logs.</p>
        <p>Live charts load from TradingView only after &quot;Show live chart&quot; is pressed. From then on TradingView can see the visit under <A href="https://www.tradingview.com/privacy-policy/">its own privacy policy</A>.</p>
      </Card>
      {CONTACT && (
        <Card title="Contact" className="sheet wide sheet-gap">
          <p>Corrections and questions: <a href={`mailto:${CONTACT}`}>{CONTACT}</a></p>
        </Card>
      )}
    </main>
  );
}
