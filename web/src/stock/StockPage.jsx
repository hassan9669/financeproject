import { useEffect } from "react";
import { paths, quoteEvery, useData, usePoll } from "../api.js";
import { navigate, stockPath, typing } from "../router.js";
import { Link } from "../components/Link.jsx";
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
  // bands change once per session: re-request when the last finished session (as_of) moves
  const bands = useData(q ? `${paths.bands(ticker)}?as_of=${q.as_of}` : null);

  useEffect(() => {
    const name = profile.data?.name;
    document.title = `${ticker}${q ? ` ${q.price.toFixed(2)}` : ""}${name ? ` · ${name}` : ""}`;
  }, [ticker, q, profile.data]);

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

  const ctx = { ticker, quote: q, bands, profile: profile.data, theme, earnings, analyst };

  return (
    <main className="wrap">
      <QuoteHeader ticker={ticker} quote={quote} bands={bands.data} profile={profile} indices={indices.data} watchlist={watchlist}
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
