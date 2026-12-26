import { useState } from "react";
import { paths, useData } from "../api.js";
import { Card, Loading, Segmented, SortTh, useSort } from "../components/ui.jsx";
import { fmtDate, money } from "../format.js";
import { navigate, useLocation } from "../router.js";
import { Company, plusMinus } from "./Market.jsx";

const INDEXES = ["S&P 500", "Nasdaq-100", "Dow 30"];
const FAMILIES = [...INDEXES, "NYSE", "Nasdaq"];

function Rows({ rows, sortBy, weights }) {
  const th = (col, text, props) => (sortBy ? <SortTh {...sortBy} col={col} {...props}>{text}</SortTh> : <th className={props?.className}>{text}</th>);
  return (
    <div className="scroll">
      <table className="tight long">
        <thead>
          <tr>
            {th("ticker", "Company", { text: true })}
            {weights && th("weight", "Weight", { className: "r hide-sm" })}
            {th("close", "Close", { className: "r" })}
            {th("move", "Usual day", { className: "r" })}
            {th("move5", "5 sessions", { className: "r hide-sm" })}
            {th("next", "Next earnings", { className: "r" })}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.ticker}>
              <td><Company {...r} /></td>
              {weights && <td className="r num hide-sm">{r.weight != null ? `${r.weight.toFixed(2)}%` : "n/a"}</td>}
              <td className="r num" title={r.as_of ? `Close of ${fmtDate(r.as_of)}` : undefined}>{r.close != null ? money(r.close) : <span className="muted">n/a</span>}</td>
              <td className="r num">{plusMinus(r.move)}</td>
              <td className="r num hide-sm">{plusMinus(r.move5)}</td>
              <td className="r num">{r.next_report ? <>{fmtDate(r.next_report, { month: "short", day: "numeric" })} <span className="muted">est.</span></> : <span className="muted">n/a</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const newest = (rows) => rows.reduce((d, r) => (r.as_of && r.as_of > d ? r.as_of : d), "");

function Members({ index }) {
  const { data, error } = useData(paths.members(index));
  const [q, setQ] = useState("");
  const wanted = q.trim().toUpperCase();
  const shown = (data?.rows ?? []).filter((r) => !wanted || r.ticker.includes(wanted) || (r.name ?? "").toUpperCase().includes(wanted));
  const [rows, sortBy] = useSort(
    shown,
    { ticker: (r) => r.ticker, weight: (r) => r.weight, close: (r) => r.close, move: (r) => r.move, move5: (r) => r.move5, next: (r) => r.next_report },
    { key: "weight", dir: "desc" },
  );
  if (!data) return <Card title={index} className="sheet sheet-gap"><Loading height={300} error={error} /></Card>;
  return (
    <Card title={index} className="sheet wide sheet-gap"
      action={data.fund && <span className="muted small">Holdings of {data.fund}, {fmtDate(data.as_of)}. Closes through {fmtDate(newest(data.rows))}, SEC</span>}>
      <input className="field" placeholder="Filter by ticker or name" value={q} onChange={(e) => setQ(e.target.value)} aria-label={`Filter ${index} companies`} />
      <Rows rows={rows} sortBy={sortBy} weights />
    </Card>
  );
}

function Listed({ exchange }) {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const { data, error } = useData(paths.family(exchange, q.trim(), page));
  const pages = data ? Math.ceil(data.count / 50) : 1;
  return (
    <Card title={`All ${exchange} companies`} className="sheet wide sheet-gap"
      action={data && <span className="muted small">{data.count.toLocaleString()} listed. Closes from the SEC</span>}>
      <input className="field" placeholder="Filter by ticker or name" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} aria-label={`Filter ${exchange} companies`} />
      {!data ? <Loading height={300} error={error} /> : (
        <>
          <Rows rows={data.companies} />
          {pages > 1 && (
            <div className="pager">
              <button type="button" className="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span className="muted small num">Page {page} of {pages}</span>
              <button type="button" className="ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          )}
        </>
      )}
    </Card>
  );
}

export default function Browse() {
  const { query } = useLocation();
  const asked = query.get("family");
  const family = FAMILIES.includes(asked) ? asked : FAMILIES[0];
  return (
    <main className="wrap">
      <h1 className="page-title">Browse stocks</h1>
      <Segmented options={FAMILIES} value={family} onChange={(f) => navigate(`/browse?family=${encodeURIComponent(f)}`)} label="Group of stocks" />
      {INDEXES.includes(family) ? <Members key={family} index={family} /> : <Listed key={family} exchange={family} />}
    </main>
  );
}
