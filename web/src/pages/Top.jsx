import { marketEvery, paths, usePoll } from "../api.js";
import { Link } from "../components/Link.jsx";
import { Card, Loading, Pending } from "../components/ui.jsx";
import { fmtDate } from "../format.js";
import { EarningsWeek, TopTable } from "./Home.jsx";

const day = (d) => fmtDate(d, { month: "short", day: "numeric" });

export function TopPage() {
  const { data, error } = usePoll(paths.marketTop, marketEvery);
  return (
    <main className="wrap">
      <h1 className="page-title">Most traded today</h1>
      <Card className="sheet wide sheet-gap" title="The 10 busiest stocks" action={<span className="muted small">By share volume; funds and stocks under $5 left out</span>}>
        {data ? (
          <TopTable
            rows={data.rows}
            extra={{
              head: [<th key="f" className="hide-sm">Family</th>, <th key="e" className="r hide-sm">Next earnings</th>],
              cell: (r) => [
                <td key="f" className="hide-sm">
                  <Link to={`/browse?family=${encodeURIComponent(r.exchange)}`} className="chip">{r.exchange}</Link>
                </td>,
                <td key="e" className="r small num hide-sm" style={{ whiteSpace: "nowrap" }}>
                  {r.move?.next_earnings
                    ? `${day(r.move.next_earnings)}${r.move.earnings_estimated ? " (est.)" : ""}`
                    : (r.move ? <span className="muted">n/a</span> : <Pending w="5em" />)}
                </td>,
              ],
            }}
          />
        ) : (
          <Loading error={error} />
        )}
      </Card>
      <p className="page-foot">
        Every company in a family is on <Link to="/browse">markets by family</Link>.
      </p>
    </main>
  );
}

export function EarningsPage() {
  return (
    <main className="wrap">
      <h1 className="page-title">Earnings, next 7 days</h1>
      <EarningsWeek
        tall
        className="sheet wide sheet-gap"
        title="By report day"
        action={(n, d) => <span className="muted small">The {n} largest by expected revenue, over {d} {d === 1 ? "day" : "days"}</span>}
      />
    </main>
  );
}
