import { marketEvery, paths, usePoll } from "../api.js";
import { Link } from "../components/Link.jsx";
import { Card, Loading } from "../components/ui.jsx";
import { fmtDate } from "../format.js";
import { EarningsWeek, TopTable } from "./Home.jsx";

const day = (d) => fmtDate(d, { month: "short", day: "numeric" });

export function TopPage() {
  const { data, error } = usePoll(paths.marketTop, marketEvery);
  return (
    <main className="wrap">
      <h1 className="page-h">Most traded today</h1>
      <Card title="The 10 busiest stocks" action={<span className="muted small">By share volume; funds and stocks under $5 left out</span>}>
        {data ? (
          <TopTable
            rows={data.rows}
            extra={{
              head: [<th key="f" className="hide-sm">Family</th>, <th key="e" className="r">Next earnings</th>],
              cell: (r) => [
                <td key="f" className="hide-sm">
                  <Link to={`/browse?family=${encodeURIComponent(r.exchange)}`} className="chip">{r.exchange}</Link>
                </td>,
                <td key="e" className="r small num" style={{ whiteSpace: "nowrap" }}>
                  {r.move?.next_earnings
                    ? `${day(r.move.next_earnings)}${r.move.earnings_estimated ? " (est.)" : ""}`
                    : <span className="muted">{r.move ? "n/a" : "…"}</span>}
                </td>,
              ],
            }}
          />
        ) : (
          <Loading error={error} />
        )}
      </Card>
      <p className="note">
        Expected move: the volatility model&apos;s range the next close lands inside about two days in three. Every
        company in a family is on <Link to="/browse">markets by family</Link>.
      </p>
    </main>
  );
}

export function EarningsPage() {
  return (
    <main className="wrap">
      <h1 className="page-h">Earnings, next 7 days</h1>
      <EarningsWeek tall title={null} />
    </main>
  );
}
