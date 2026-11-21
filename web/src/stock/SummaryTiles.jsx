import { paths, useData } from "../api.js";
import { Icon } from "../components/ui.jsx";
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
        {data?.net_value < 0 && <Icon name="down" />}
        {data?.net_value > 0 && <Icon name="up" />}{" "}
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

// SEC and European Commission actions, plus bills and hearings, naming the company (same source as the Sentiment tab)
export function RegulatoryTile({ ticker }) {
  const { data, error } = useData(paths.regulatory(ticker));
  const c = data?.counts;
  return (
    <Link to={stockPath(ticker, "sentiment")} className="card tile" style={{ color: "inherit", textDecoration: "none" }}>
      <h2 className="h">Regulatory pressure, 5 years</h2>
      <strong className={c?.enforcement ? "down" : ""}>
        {error ? "Unavailable" : c ? `${c.enforcement} enforcement action${c.enforcement === 1 ? "" : "s"}` : "…"}
      </strong>
      <div className="muted small">
        {error ? error.message : c ? `${c.congress} bill${c.congress === 1 ? "" : "s"} or hearing${c.congress === 1 ? "" : "s"} in Congress` : "Reading SEC, EU and Congress sources"}
      </div>
    </Link>
  );
}

export default function SummaryTiles({ ticker }) {
  return (
    <div className="grid3">
      <InsiderTile ticker={ticker} />
      <CongressTile ticker={ticker} />
      <RegulatoryTile ticker={ticker} />
    </div>
  );
}
