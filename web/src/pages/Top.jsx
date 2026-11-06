import { marketEvery, paths, useData, usePoll } from "../api.js";
import { Link } from "../components/Link.jsx";
import { Card, Loading } from "../components/ui.jsx";
import { fmtDate } from "../format.js";
import { EarningsWeek, TopTable } from "./Home.jsx";

function NextEarningsCell({ ticker }) {
  const { data, error } = useData(paths.earnings(ticker));
  const next = data?.next;
  return (
    <td className="small num" style={{ whiteSpace: "nowrap" }}>
      {next ? `${fmtDate(next.date, { month: "short", day: "numeric" })} (est.)` : error || data ? <span className="muted">n/a</span> : "…"}
    </td>
  );
}

export function TopPage() {
  const { data, error } = usePoll(paths.marketTop, marketEvery);
  return (
    <main className="wrap">
      <h1 className="page-h">Top 10 stocks</h1>
      <Card title="Today's top 10" action={data && <span className="muted small">Ranked by: {data.ranking.toLowerCase()}</span>}>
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
      <EarningsWeek tall />
    </main>
  );
}
