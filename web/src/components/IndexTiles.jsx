import { marketEvery, paths, usePoll } from "../api.js";
import { Link } from "./Link.jsx";
import { Change, Loading, Spark } from "./ui.jsx";

// Index levels are points, not dollars
export const points = (v, digits = 2) =>
  v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

const FAMILY_LINK = {
  "S&P 500": "/browse?family=S%26P%20500",
  "Dow 30": "/browse?family=Dow%2030",
  Nasdaq: "/browse?family=Nasdaq",
  NYSE: "/browse?family=NYSE",
};

// The four headline indices from Yahoo (^GSPC, ^DJI, ^IXIC, ^NYA): level in points, today's change with its arrow and
// today's intraday line. `sheets`: each tile is its own sheet (Browse); otherwise soft cards inside the caller's sheet.
export default function IndexTiles({ sheets = false }) {
  const { data, error } = usePoll(paths.marketIndices, marketEvery);
  if (!data) return <Loading height={sheets ? 134 : 132} error={error} />;
  return (
    <div className={sheets ? "index-tiles" : "index-grid"}>
      {data.rows.map((r) => (
        <Link key={r.key} to={FAMILY_LINK[r.key]} className={sheets ? "sheet tile-link index-tile" : "index-card"}>
          <span className="index-name">{r.label}</span>
          <span className="index-value num">{points(r.level)}</span>
          <span className="index-move"><Change value={r.change} pct={r.change_pct} /></span>
          <Spark values={r.spark} width={220} height={36} smooth color={r.change >= 0 ? "var(--up)" : "var(--down)"} />
        </Link>
      ))}
    </div>
  );
}
