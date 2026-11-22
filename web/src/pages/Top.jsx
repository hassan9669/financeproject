import { marketEvery, paths, useData, usePoll } from "../api.js";
import { Link } from "../components/Link.jsx";
import { Card, Loading } from "../components/ui.jsx";
import { fmtDate } from "../format.js";
import { EarningsWeek, TopTable } from "./Home.jsx";

// Same rule as the stock page: the confirmed date from Finnhub's calendar, else our estimate from last year's dates
function NextEarningsCell({ ticker }) {
  const est = useData(paths.earnings(ticker));
  const cal = useData(paths.analyst(ticker));
  const confirmed = cal.data?.next?.date;
  const guess = est.data?.next?.date;
  const done = (est.data || est.error) && (cal.data || cal.error);
  const day = (d) => fmtDate(d, { month: "short", day: "numeric" });
  return (
    <td className="small num" style={{ whiteSpace: "nowrap" }}>
      {confirmed ? day(confirmed) : guess && done ? `${day(guess)} (est.)` : done ? <span className="muted">n/a</span> : "…"}
    </td>
  );
}

export function TopPage() {
  const { data, error } = usePoll(paths.marketTop, marketEvery);
  return (
    <main className="wrap">
      <h1 className="page-h">Top 10 stocks</h1>
      <Card title="Most traded today" action={data && <span className="muted small">Ranked by: {data.ranking.toLowerCase()}</span>}>
        {data ? (
          <TopTable
            rows={data.rows}
            extra={{
              head: [<th key="f">Family</th>, <th key="e">Next earnings</th>],
              cell: (r) => [
                <td key="f">
                  <Link to={`/browse?family=${encodeURIComponent(r.exchange)}`} className="chip">{r.exchange}</Link>
                </td>,
                <NextEarningsCell key="e" ticker={r.ticker} />,
              ],
            }}
          />
        ) : (
          <Loading error={error} />
        )}
      </Card>
      <p className="note">
        Click a family to see every company listed there, or go to <Link to="/browse">markets by family</Link>.
      </p>
    </main>
  );
}

export function EarningsPage() {
  return (
    <main className="wrap">
      <h1 className="page-h">Earnings this week</h1>
      <EarningsWeek tall title={null} />
    </main>
  );
}
