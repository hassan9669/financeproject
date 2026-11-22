import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { paths, useData } from "../api.js";
import { Card, Icon, Loading, Tabs, Toggle } from "../components/ui.jsx";
import { LegalIssues } from "./Regulatory.jsx";
import { compactMoney, compactNumber, fmtDate, money } from "../format.js";
import { PALETTE } from "../theme.js";

const OPEN_MARKET = new Set(["P", "S"]);

function monthly(rows) {
  const by = new Map();
  for (const r of rows) {
    if (!OPEN_MARKET.has(r.code) || !r.value || !r.date) continue;
    const m = r.date.slice(0, 7);
    const e = by.get(m) ?? { month: m, buys: 0, sells: 0 };
    if (r.code === "P") e.buys += r.value;
    else e.sells -= r.value;
    by.set(m, e);
  }
  return [...by.values()].sort((a, b) => a.month.localeCompare(b.month));
}

function MonthTip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <div className="chart-tip">
      <div className="muted">{fmtDate(`${r.month}-01`, { month: "long", year: "numeric" })}</div>
      <div className="num">Bought {compactMoney(r.buys) ?? "$0"}</div>
      <div className="num">Sold {compactMoney(-r.sells) ?? "$0"}</div>
    </div>
  );
}

function Insiders({ ticker, theme }) {
  const [window, setWindow] = useState("90d");
  const [openOnly, setOpenOnly] = useState(false);
  const [limit, setLimit] = useState(25);
  const { data, error, loading } = useData(paths.insiders(ticker, window));
  const C = PALETTE[theme];

  let body;
  if (!data) {
    body = <Loading height={240} error={error}>{loading && window !== "90d" ? "Reading Form 4 filings, the first load of a long window takes up to 30 seconds…" : "Loading…"}</Loading>;
  } else {
    const rows = openOnly ? data.transactions.filter((r) => OPEN_MARKET.has(r.code)) : data.transactions;
    const months = monthly(data.transactions);
    const net = data.net_value;
    body = (
      <>
        {months.length > 0 ? (
          <div style={{ height: 200 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={months} stackOffset="sign" margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid vertical={false} stroke={C.grid} />
                <XAxis dataKey="month" tickFormatter={(m) => fmtDate(`${m}-01`, { month: "short", year: "2-digit" })}
                  tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={{ stroke: C.line }} />
                <YAxis tickFormatter={(v) => compactMoney(Math.abs(v))} width={56} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} />
                <ReferenceLine y={0} stroke={C.line} />
                <Tooltip content={<MonthTip />} cursor={{ fill: C.grid }} />
                <Bar dataKey="buys" stackId="x" fill={C.up} isAnimationActive={false} />
                <Bar dataKey="sells" stackId="x" fill={C.down} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <Loading height={80}>No open-market buys or sells in this window</Loading>
        )}
        <p className="note">
          Open-market trades by month: buys above the line, sells below. Net:{" "}
          <strong className={net > 0 ? "up" : net < 0 ? "down" : ""}>
            {net > 0 ? <><Icon name="up" /> buying, {compactMoney(net)}</> : net < 0 ? <><Icon name="down" /> selling, {compactMoney(-net)}</> : "no open-market trades"}
          </strong>{" "}
          across {data.filings} filing{data.filings === 1 ? "" : "s"}.
          {data.truncated && " Showing the most recent 250 filings."}
        </p>
        <div className="tabs" style={{ marginTop: 12 }}>
          <Toggle on={openOnly} onClick={() => setOpenOnly(!openOnly)}>Open-market buys and sells only</Toggle>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Insider</th>
                <th>Role</th>
                <th>Type</th>
                <th className="r">Shares</th>
                <th className="r">Price</th>
                <th className="r">Value</th>
              </tr>
            </thead>
            <tbody>
              {rows.slice(0, limit).map((r, i) => (
                <tr key={`${r.url}-${i}`}>
                  <td className="num">{r.date ? fmtDate(r.date) : "n/a"}</td>
                  <td><a href={r.url} target="_blank" rel="noreferrer">{r.insider}</a></td>
                  <td className="muted">{r.role ?? "n/a"}</td>
                  <td>
                    <span className={r.code === "P" ? "up" : r.code === "S" ? "down" : ""}>{r.type}</span>
                    {r.planned && <span className="tag" style={{ marginLeft: 6 }} title="Pre-scheduled under a Rule 10b5-1 trading plan">10b5-1 plan</span>}
                  </td>
                  <td className="r num">{compactNumber(r.shares)}</td>
                  <td className="r num">{r.price ? money(r.price) : "n/a"}</td>
                  <td className="r num">{compactMoney(r.value) ?? "n/a"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {rows.length === 0 && <p className="muted">No transactions in this window.</p>}
        {rows.length > limit && (
          <button className="btn" style={{ marginTop: 12 }} onClick={() => setLimit(limit + 50)}>
            Show more ({rows.length - limit} left)
          </button>
        )}
      </>
    );
  }

  return (
    <Card title="Insider trading (Form 4)" action={<Tabs options={[["90d", "90 days"], ["1y", "1 year"], ["5y", "5 years"]]} value={window} onChange={setWindow} label="Window" />}>
      {body}
    </Card>
  );
}

const FILING_TABS = [
  ["all", "All"],
  ["periodic", "10-K / 10-Q"],
  ["8-K", "8-K"],
  ["ownership", "Ownership"],
  ["other", "Other"],
];

function Filings({ ticker }) {
  const [cat, setCat] = useState("all");
  const [limit, setLimit] = useState(15);
  const { data, error } = useData(paths.filings(ticker));
  if (!data) return <Card title="SEC filings"><Loading error={error} /></Card>;
  const rows = data.filings.filter((f) => cat === "all" || f.category === cat);
  return (
    <Card title="SEC filings">
      <Tabs options={FILING_TABS} value={cat} onChange={(c) => { setCat(c); setLimit(15); }} label="Filing type" />
      <div className="scroll">
        <table style={{ minWidth: 420 }}>
          <thead>
            <tr><th>Filed</th><th>Form</th><th>What it is</th></tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((f) => (
              <tr key={f.url}>
                <td className="num" style={{ whiteSpace: "nowrap" }}>{fmtDate(f.filed)}</td>
                <td><span className="tag">{f.form}</span></td>
                <td><a href={f.url} target="_blank" rel="noreferrer">{f.summary}</a></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > limit && (
        <button className="btn" style={{ marginTop: 12 }} onClick={() => setLimit(limit + 30)}>
          Show more ({rows.length - limit} left)
        </button>
      )}
    </Card>
  );
}

const TX_LABEL = {
  buy: <><Icon name="up" /> Buy</>,
  sell: <><Icon name="down" /> Sell</>,
  sell_partial: <><Icon name="down" /> Partial sale</>,
  exchange: "Exchange",
};
const PARTY = { Democrat: "D", Republican: "R", Independent: "I" };

function amount(t) {
  if (t.amount_high == null) return `Over ${compactMoney(t.amount_low)}`;
  return `${compactMoney(t.amount_low)} to ${compactMoney(t.amount_high)}`;
}

// House members' trades from their Periodic Transaction Reports
function Congress({ ticker }) {
  const { data, error } = useData(paths.congress(ticker));
  const [limit, setLimit] = useState(10);
  if (!data) return <Card title="Congress trades"><Loading height={220} error={error} /></Card>;
  const cov = data.coverage;
  return (
    <Card title="Congress trades, last 12 months">
      {data.trades.length ? (
        <>
          <p className="muted small" style={{ marginTop: 0 }}>
            {data.buys} buy{data.buys === 1 ? "" : "s"}, {data.sells} sale{data.sells === 1 ? "" : "s"} of {ticker}
          </p>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Member</th>
                  <th>Trade</th>
                  <th>Date</th>
                  <th className="r">Amount</th>
                  <th className="r" title="Days between the trade and the member reporting it">Reported after</th>
                </tr>
              </thead>
              <tbody>
                {data.trades.slice(0, limit).map((t, i) => (
                  <tr key={`${t.doc_id}-${i}`}>
                    <td>
                      {t.member}
                      <div className="muted small">
                        {[t.party && PARTY[t.party] ? PARTY[t.party] : t.party, t.district].filter(Boolean).join(", ")}
                      </div>
                    </td>
                    <td className={t.tx_type === "buy" ? "up" : t.tx_type.startsWith("sell") ? "down" : ""}>
                      {TX_LABEL[t.tx_type] ?? t.tx_type}
                      {t.kind === "option" && <span className="muted small"> (option)</span>}
                    </td>
                    <td className="small">{t.tx_date ? fmtDate(t.tx_date) : "n/a"}</td>
                    <td className="r num small">{amount(t)}</td>
                    <td className="r num small">{t.delay_days != null ? `${t.delay_days} d` : "n/a"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.trades.length > limit && (
            <button className="btn btn-small" style={{ marginTop: 12 }} onClick={() => setLimit(limit + 20)}>
              Show more ({data.trades.length - limit} left)
            </button>
          )}
        </>
      ) : (
        <p className="muted">No House member reported trading {ticker} in the last 12 months.</p>
      )}
      <p className="note">
        House only, from {cov.filings_read} electronically filed reports
        {cov.latest_filing ? ` (latest filed ${fmtDate(cov.latest_filing)})` : ""}. {cov.paper_skipped} paper filings are
        scanned images and are not read. Senate reports are not included yet.
      </p>
    </Card>
  );
}

// Largest institutional holders from 13F filings, with the change since the quarter before
function Holders({ ticker }) {
  const { data, error } = useData(paths.holders(ticker));
  if (!data) return <Card title="Big holders (13F)"><Loading height={200} error={error} /></Card>;
  if (!data.covered) {
    return (
      <Card title="Big holders (13F)">
        <p className="muted">
          {data.period
            ? `${ticker} is outside the S&P 1500, which is what 13F holdings are mapped for so far.`
            : "13F holdings have not been loaded yet."}
        </p>
      </Card>
    );
  }
  const change = (now, before) => {
    if (before == null) return <span className="muted">new</span>;
    const d = now - before;
    if (d === 0) return <span className="muted">no change</span>;
    return (
      <span className={d > 0 ? "up" : "down"}>
        <Icon name={d > 0 ? "up" : "down"} /> {d > 0 ? "+" : "−"}
        {compactNumber(Math.abs(d))}
      </span>
    );
  };
  return (
    <Card title={`Big holders (13F), ${fmtDate(data.period)}`}>
      <p className="muted small" style={{ marginTop: 0 }}>
        {data.holders.toLocaleString("en-US")} institutions hold {compactNumber(data.shares)} shares ({compactMoney(data.value)})
        {data.holders_prev != null && (
          <>
            , {data.holders >= data.holders_prev ? "up" : "down"} from {data.holders_prev.toLocaleString("en-US")} holders
            and {compactNumber(data.shares_prev)} shares on {fmtDate(data.prev_period)}
          </>
        )}
        .
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Holder</th>
              <th className="r">Shares</th>
              <th className="r">Value</th>
              <th className="r">Change in shares</th>
            </tr>
          </thead>
          <tbody>
            {data.top.map((h) => (
              <tr key={h.cik}>
                <td className="small">{h.filer}</td>
                <td className="r num">{compactNumber(h.shares)}</td>
                <td className="r num">{compactMoney(h.value)}</td>
                <td className="r num small">{data.prev_period ? change(h.shares, h.prev_shares) : "n/a"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        From SEC Form 13F, filed up to 45 days after each quarter ends. Funds over $100M report long stock positions
        only (no shorts), so this lags and is not the full picture.
      </p>
    </Card>
  );
}

export default function Ownership({ ticker, theme }) {
  return (
    <>
      <Insiders ticker={ticker} theme={theme} />
      <div className="row">
        <div className="half">
          <Congress ticker={ticker} />
        </div>
        <div className="half"><Filings ticker={ticker} /></div>
      </div>
      <div className="row">
        <div className="half">
          <Holders ticker={ticker} />
        </div>
        <div className="half">
          <LegalIssues ticker={ticker} />
        </div>
      </div>
    </>
  );
}
