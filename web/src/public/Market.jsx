import { paths, useData } from "../api.js";
import { Link } from "../components/Link.jsx";
import { Card, Icon, Loading, Spark } from "../components/ui.jsx";
import { compactMoney, companyName, fmtDate, money, timeAgo } from "../format.js";
import { stockPath } from "../router.js";

export const plusMinus = (x) => (x != null ? <span className="signal">±{(x * 100).toFixed(1)}%</span> : <span className="muted">n/a</span>);

export function Company({ ticker, name }) {
  return (
    <Link to={stockPath(ticker)} className="co-link">
      <strong>{ticker}</strong>
      {name && <span className="muted small co-name" title={companyName(name)}>{companyName(name)}</span>}
    </Link>
  );
}

const TIMING = { "before open": "Before open", "after close": "After close" };

// Index companies expected to report, dated from the same report a year ago
export function Reports({ limit = 0, action, title = "Earnings, next 14 days" }) {
  const { data, error } = useData(paths.reports);
  const picked = limit && data ? [...data.rows].sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0)).slice(0, limit) : data?.rows ?? [];
  const rows = [...picked].sort((a, b) => a.date.localeCompare(b.date) || (b.weight ?? 0) - (a.weight ?? 0));
  const days = [];
  for (const r of rows) {
    if (days.at(-1)?.date !== r.date) days.push({ date: r.date, rows: [] });
    days.at(-1).rows.push(r);
  }
  return (
    <Card title={title} className="sheet" action={action ?? <span className="muted small">Dates estimated from last year&apos;s</span>}>
      {!data ? <Loading height={210} error={error} /> : rows.length ? (
        <div className="scroll">
          <table className="tight">
            <thead><tr><th>Company</th><th>When</th><th className="r">Usual day</th></tr></thead>
            {days.map((d) => (
              <tbody key={d.date}>
                <tr className="day-row"><th colSpan={3} scope="colgroup">{fmtDate(d.date, { weekday: "long", month: "short", day: "numeric" })}, estimated</th></tr>
                {d.rows.map((r) => (
                  <tr key={r.ticker}>
                    <td><Company {...r} /></td>
                    <td className="small">{TIMING[r.timing] ?? <span className="muted">Not known</span>}</td>
                    <td className="r num">{plusMinus(r.move)}</td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
        </div>
      ) : <p className="muted">No index company is expected to report in the next 14 days.</p>}
    </Card>
  );
}

export function Filings({ limit = 40, action }) {
  const { data, error } = useData(paths.latestFilings);
  return (
    <Card title="Latest company announcements" className="sheet" action={action ?? <span className="muted small">SEC 8-K filings</span>}>
      {!data ? <Loading height={210} error={error} /> : (
        <div className="scroll">
          <table className="tight">
            <thead><tr><th>Company</th><th>What was filed</th><th className="r">Filed</th></tr></thead>
            <tbody>
              {data.rows.slice(0, limit).map((r) => (
                <tr key={r.url}>
                  <td><Company {...r} /></td>
                  <td style={{ whiteSpace: "normal" }}><a href={r.url} target="_blank" rel="noreferrer">{r.topic}</a></td>
                  <td className="r small muted nowrap">{timeAgo(r.time)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export function InsiderBuys({ limit = 40, action }) {
  const { data, error } = useData(paths.insiderBuys);
  return (
    <Card title="Largest insider buys, last 14 days" className="sheet" action={action ?? <span className="muted small">SEC Form 4, open-market purchases</span>}>
      {!data ? <Loading height={210} error={error} /> : data.rows.length ? (
        <div className="scroll">
          <table className="tight">
            <thead><tr><th>Company</th><th>Insider</th><th className="r">Bought</th></tr></thead>
            <tbody>
              {data.rows.slice(0, limit).map((r) => {
                const owners = r.insider.split(" / ");
                return (
                <tr key={`${r.ticker}-${r.insider}`}>
                  <td><Company {...r} /></td>
                  <td style={{ whiteSpace: "normal" }}>
                    <a href={r.url} target="_blank" rel="noreferrer">{companyName(owners[0])}</a>{owners.length > 1 && ` and ${owners.length - 1} more`}
                    <div className="muted small">{[r.role?.split(", ")[0], fmtDate(r.filed, { month: "short", day: "numeric" })].filter(Boolean).join(", ")}</div>
                  </td>
                  <td className="r num nowrap">
                    <strong>{compactMoney(r.value)}</strong>
                    <div className="muted small">at {money(r.price)}</div>
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">No open-market purchases reported in the last 14 days.</p>}
    </Card>
  );
}

const TRADE = { buy: ["up", "Buy"], sell: ["down", "Sell"], sell_partial: ["down", "Partial sale"] };

export function CongressTrades({ limit = 40, action }) {
  const { data, error } = useData(paths.latestCongress);
  return (
    <Card title="Congress, latest reported trades" className="sheet" action={action ?? <span className="muted small">House members</span>}>
      {!data ? <Loading height={210} error={error} /> : (
        <div className="scroll">
          <table className="tight">
            <thead><tr><th>Stock</th><th>Member</th><th>Trade</th><th className="r">Amount</th></tr></thead>
            <tbody>
              {data.rows.slice(0, limit).map((r, i) => {
                const [dir, label] = TRADE[r.tx_type] ?? ["", "Exchange"];
                return (
                  <tr key={i}>
                    <td><Company {...r} /></td>
                    <td style={{ whiteSpace: "normal" }}>
                      {r.member}
                      <div className="muted small">{[r.party, r.district?.slice(0, 2)].filter(Boolean).join(", ")}</div>
                    </td>
                    <td className="nowrap">
                      <span className={dir}>{dir && <Icon name={dir} />} {label}</span>
                      <div className="muted small">{r.tx_date ? fmtDate(r.tx_date, { month: "short", day: "numeric" }) : ""}</div>
                    </td>
                    <td className="r num amount">{r.amount_high ? `${compactMoney(r.amount_low)} to ${compactMoney(r.amount_high)}` : `Over ${compactMoney(r.amount_low)}`}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export function Yields() {
  const { data, error } = useData(paths.yields);
  const last = data?.rows.at(-1);
  const prev = data?.rows.at(-2);
  return (
    <Card title="US Treasury yields" className="sheet sheet-gap" action={last && <span className="muted small">{fmtDate(last.date)}, US Treasury</span>}>
      {!data ? <Loading height={110} error={error} /> : (
        <div className="index-grid">
          {data.terms.map((t) => {
            const step = last[t] != null && prev?.[t] != null ? Math.round((last[t] - prev[t]) * 100) : null;
            return (
              <div key={t} className="index-card">
                <span className="index-name">{t}</span>
                <span className="yield-value">{last[t]?.toFixed(2) ?? "n/a"}%</span>
                <span className="small num muted">
                  {step == null ? "" : step === 0 ? "Unchanged" : `${step > 0 ? "Up" : "Down"} ${(Math.abs(step) / 100).toFixed(2)} points on the day`}
                </span>
                <Spark values={data.rows.map((r) => r[t]).filter((v) => v != null)} width={240} height={36} color="var(--s2)" smooth />
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

export function EarningsPage() {
  return (
    <main className="wrap">
      <h1 className="page-title">Earnings, next 14 days</h1>
      <Reports title="S&P 500, Nasdaq-100 and Dow 30 companies" />
    </main>
  );
}

export function ActivityPage() {
  return (
    <main className="wrap">
      <h1 className="page-title">Insider buys and Congress trades</h1>
      <div className="sheet-grid two pack">
        <InsiderBuys />
        <CongressTrades />
      </div>
    </main>
  );
}
