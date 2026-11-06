import { paths, useData } from "../api.js";
import { Slot } from "../components/ui.jsx";
import { compactMoney } from "../format.js";
import { stockPath } from "../router.js";
import { Link } from "../components/Link.jsx";

function InsiderTile({ ticker }) {
  const { data, error } = useData(paths.insiders(ticker, "90d"));
  let main = "…";
  let sub = "Reading Form 4 filings";
  if (error) {
    main = "Unavailable";
    sub = error.message;
  } else if (data) {
    const net = data.net_value;
    main = net > 0 ? `Net buying, ${compactMoney(net)}` : net < 0 ? `Net selling, ${compactMoney(-net)}` : "No open-market trades";
    sub = `${data.filings} Form 4 filing${data.filings === 1 ? "" : "s"}`;
  }
  return (
    <Link to={stockPath(ticker, "ownership")} className="card tile" style={{ color: "inherit", textDecoration: "none" }}>
      <h2 className="h">Insiders, last 90 days</h2>
      <strong className={data?.net_value < 0 ? "down" : data?.net_value > 0 ? "up" : ""}>
        {data?.net_value < 0 ? "▼ " : data?.net_value > 0 ? "▲ " : ""}
        {main}
      </strong>
      <div className="muted small">{sub}</div>
    </Link>
  );
}

function CongressTile({ ticker }) {
  const { data, error } = useData(paths.congress(ticker));
  const n = data?.trades.length;
  return (
    <Link to={stockPath(ticker, "ownership")} className="card tile" style={{ color: "inherit", textDecoration: "none" }}>
      <h2 className="h">Congress trades, last 12 months</h2>
      <strong>{error ? "Unavailable" : data ? `${n} trade${n === 1 ? "" : "s"}` : "…"}</strong>
      <div className="muted small">
        {error ? error.message : data ? (n ? `${data.buys} buys, ${data.sells} sales, House members` : "No House member trades reported") : "Reading House disclosures"}
      </div>
    </Link>
  );
}

export default function SummaryTiles({ ticker }) {
  return (
    <div className="grid3">
      <InsiderTile ticker={ticker} />
      <CongressTile ticker={ticker} />
      <section className="card tile">
        <h2 className="h">Active investigations</h2>
        <strong><Slot>[n] open, [n] EU</Slot></strong>
        <div className="muted small">Needs a regulatory and legal source</div>
      </section>
    </div>
  );
}
