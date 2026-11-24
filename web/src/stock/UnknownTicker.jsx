import { paths, useData } from "../api.js";
import { Link } from "../components/Link.jsx";
import { companyName } from "../format.js";
import { stockPath } from "../router.js";

// A ticker with no SEC company record and no prices: say so once, offer the nearest real tickers, and stop there
export default function UnknownTicker({ ticker }) {
  const { data } = useData(paths.search(ticker));
  const near = (data?.results ?? []).slice(0, 5);
  return (
    <main className="wrap">
      <h1 className="page-h">No stock trades as {ticker}</h1>
      <p className="quote-dek" style={{ marginBottom: 28 }}>
        {ticker} is not in the SEC&apos;s list of US-listed companies and has no price history, so there is nothing to
        forecast. Check the spelling, or search by company name above.
      </p>
      {near.length > 0 && (
        <section className="card" style={{ maxWidth: 640 }}>
          <div className="card-head"><h2 className="h">Did you mean</h2></div>
          <ul className="list">
            {near.map((r) => (
              <li key={r.ticker} className="kv">
                <Link to={stockPath(r.ticker)}><strong>{r.ticker}</strong></Link>
                <span className="muted">{companyName(r.name)}{r.exchange ? `, ${r.exchange}` : ""}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="note"><Link to="/">Back to the home page</Link></p>
    </main>
  );
}
