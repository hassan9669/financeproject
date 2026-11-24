import { useEffect, useState } from "react";
import { paths, quoteEvery, useData, usePoll } from "../api.js";
import { navigate, stockPath, typing } from "../router.js";
import { Link } from "../components/Link.jsx";
import { remember } from "../components/SideRail.jsx";
import UnknownTicker from "./UnknownTicker.jsx";
import Financials from "./Financials.jsx";
import Ownership from "./Ownership.jsx";
import Overview from "./Overview.jsx";
import QuoteHeader from "./QuoteHeader.jsx";
import Sentiment from "./Sentiment.jsx";

const TABS = [
  ["overview", "Overview", ""],
  ["financials", "Financials & risk", "financials"],
  ["ownership", "Ownership & filings", "ownership"],
  ["sentiment", "Sentiment & news", "sentiment"],
];

// Shared shell for the three stock tabs: live quote, company profile and expected-move bands
export default function StockPage({ ticker, tab, theme, watchlist }) {
  const quote = usePoll(paths.quote(ticker), quoteEvery);
  const profile = useData(paths.profile(ticker));
  const indices = useData(paths.indices(ticker));
  // shared by the header's figures row and the Overview's earnings sections
  const earnings = useData(paths.earnings(ticker));
  const analyst = useData(paths.analyst(ticker));
  const q = quote.data;
  // Bands load alongside the quote, not after it: the headline is the page's answer and must not wait in line.
  // They change once per session, so re-request only when the quote shows a newer finished session than theirs.
  const [asOf, setAsOf] = useState(null);
  const bands = useData(`${paths.bands(ticker)}${asOf ? `?as_of=${asOf}` : ""}`);
  useEffect(() => {
    if (q?.as_of && bands.data?.as_of && q.as_of > bands.data.as_of) setAsOf(q.as_of);
  }, [q?.as_of, bands.data?.as_of]);

  // A ticker with neither a company record nor prices is a typo, not a stock: one clear page instead of a shell
  const unknown = quote.error?.status === 404 && profile.error?.status === 404;
  useEffect(() => {
    if (profile.data) remember(ticker); // only real companies go into Recently viewed
  }, [ticker, profile.data]);

  useEffect(() => {
    if (unknown) {
      document.title = `${ticker} not found`;
      return;
    }
    const name = profile.data?.name;
    document.title = `${ticker}${q ? ` ${q.price.toFixed(2)}` : ""}${name ? ` · ${name}` : ""}`;
  }, [ticker, q, profile.data, unknown]);

  // 1 to 4 switch between the stock's sections
  useEffect(() => {
    function onKey(e) {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target)) return;
      const t = TABS[Number(e.key) - 1];
      if (t) navigate(stockPath(ticker, t[2]));
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [ticker]);

  if (unknown) return <UnknownTicker ticker={ticker} />;

  const ctx = { ticker, quote: q, bands, profile: profile.data, theme, earnings, analyst };

  return (
    <main className="wrap">
      <QuoteHeader ticker={ticker} quote={quote} bands={bands.data} bandsError={bands.error} profile={profile} indices={indices.data} watchlist={watchlist}
        earnings={earnings} analyst={analyst} />

      <nav className="tabs page-tabs" aria-label="Stock sections">
        {TABS.map(([key, label, sub]) => (
          <Link key={key} to={stockPath(ticker, sub)} className="tab" aria-current={tab === key ? "page" : undefined}
            aria-keyshortcuts={String(TABS.findIndex((t) => t[0] === key) + 1)}>
            {label}
          </Link>
        ))}
      </nav>

      {tab === "overview" && <Overview {...ctx} />}
      {tab === "financials" && <Financials {...ctx} />}
      {tab === "ownership" && <Ownership {...ctx} />}
      {tab === "sentiment" && <Sentiment {...ctx} />}
    </main>
  );
}
