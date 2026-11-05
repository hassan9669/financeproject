import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { paths, useData } from "../api.js";
import { Card, Loading, Placeholder, Tabs, Toggle } from "../components/ui.jsx";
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
            {net > 0 ? `▲ buying, ${compactMoney(net)}` : net < 0 ? `▼ selling, ${compactMoney(-net)}` : "no open-market trades"}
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

export default function Ownership({ ticker, theme }) {
  return (
    <>
      <Insiders ticker={ticker} theme={theme} />
      <div className="row">
        <div className="half">
          <Card title="Congress trades">
            <Placeholder height={220} needs="House and Senate periodic transaction reports">
              Trades by members of Congress, with party, chamber, size range and reporting delay
            </Placeholder>
          </Card>
        </div>
        <div className="half"><Filings ticker={ticker} /></div>
      </div>
      <div className="row">
        <div className="half">
          <Card title="Big holders (13F)">
            <Placeholder height={200} needs="13F holdings aggregated across all filers">
              Largest institutional holders, their stakes and quarterly changes, and the insider, institutional and retail split
            </Placeholder>
          </Card>
        </div>
        <div className="half">
          <Card title="Legal issues and investigations">
            <Placeholder height={200} needs="court dockets and agency enforcement sources (SEC, DOJ, FTC, European Commission)">
              Active and resolved cases, open investigations, each linked to its source document
            </Placeholder>
          </Card>
        </div>
      </div>
    </>
  );
}
