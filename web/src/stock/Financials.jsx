import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { paths, useData } from "../api.js";
import { Card, Hatch, Icon, KV, Loading, Segmented } from "../components/ui.jsx";
import { compactMoney, compactNumber, fmtDate, money, pct, signedPct, companyName } from "../format.js";
import { PALETTE } from "../theme.js";
import { PUBLIC } from "../edition.js";

// Financial health and risk: the deep version of the Overview's key stats.
// Everything comes from /risk (SEC XBRL annual filings plus daily prices) and /short (FINRA).

const x = (v, d = 1) => (v == null ? null : `${v.toFixed(d)}×`);

// [key, label, format, explanation, flag(v) -> "good" | "watch" | "bad" | undefined]
const RATIOS = [
  ["Growth and margins", [
    ["revenue_growth", "Revenue growth", signedPct, "Change in revenue from the prior fiscal year."],
    ["gross_margin", "Gross margin", pct, "Revenue left after the direct cost of what was sold."],
    ["operating_margin", "Operating margin", pct, "Profit from the core business per dollar of revenue."],
    ["net_margin", "Net margin", pct, "Bottom-line profit per dollar of revenue."],
    ["fcf_margin", "Free cash flow margin", pct, "Operating cash flow minus capital spending, per dollar of revenue.",
      (v) => (v < 0 ? "watch" : undefined)],
    ["rnd_pct_revenue", "R&D % of revenue", pct, "Research and development spending relative to revenue."],
  ]],
  ["Returns", [
    ["roe", "Return on equity", pct, "Net income over average shareholders' equity. Inflated when equity is small from buybacks."],
    ["roa", "Return on assets", pct, "Net income over average total assets."],
    ["roic", "Return on invested capital", pct, "After-tax operating profit over debt plus equity minus cash.",
      (v) => (v < 0.06 ? "watch" : v > 0.15 ? "good" : undefined)],
  ]],
  ["Liquidity", [
    ["current_ratio", "Current ratio", (v) => x(v, 2), "Current assets over current liabilities. Below 1 means short-term bills exceed short-term assets.",
      (v) => (v < 1 ? "watch" : undefined)],
    ["quick_ratio", "Quick ratio", (v) => x(v, 2), "Cash, short-term investments and receivables over current liabilities (leaves out inventory).",
      (v) => (v < 0.7 ? "watch" : undefined)],
  ]],
  ["Leverage and solvency", [
    ["debt", "Total debt", compactMoney, "Long-term debt including the current portion, commercial paper and short-term borrowings."],
    ["net_debt", "Net debt", compactMoney, "Debt minus cash and short-term investments. Negative means more cash than debt."],
    ["debt_to_equity", "Debt to equity", (v) => x(v, 2), "Total debt over shareholders' equity.",
      (v) => (v > 2 ? "watch" : undefined)],
    ["net_debt_to_ebitda", "Net debt to EBITDA", (v) => x(v, 1), "Years of operating earnings needed to repay net debt.",
      (v) => (v > 4 ? "bad" : v > 2.5 ? "watch" : v < 1 ? "good" : undefined)],
    ["interest_coverage", "Interest coverage", (v) => x(v, 1), "Operating income over interest expense.",
      (v) => (v < 2 ? "bad" : v < 4 ? "watch" : v > 10 ? "good" : undefined)],
  ]],
  ["Earnings quality and dilution", [
    ["cash_conversion", "Cash conversion", (v) => x(v, 2), "Operating cash flow over net income. Persistently below 1 means profits aren't turning into cash.",
      (v) => (v < 0.8 ? "watch" : undefined)],
    ["accruals", "Accruals ratio", pct, "Net income minus operating cash flow, over assets. High values are an earnings-quality warning.",
      (v) => (v > 0.1 ? "watch" : undefined)],
    ["sbc_pct_revenue", "Stock pay % of revenue", pct, "Stock-based compensation relative to revenue.",
      (v) => (v > 0.1 ? "watch" : undefined)],
    ["share_change", "Share count change", signedPct, "Change in diluted shares from the prior year. Positive is dilution.",
      (v) => (v > 0.02 ? "watch" : v < -0.01 ? "good" : undefined)],
    ["goodwill_pct_assets", "Goodwill + intangibles % of assets", pct, "Acquired, non-physical assets that can be written down.",
      (v) => (v > 0.4 ? "watch" : undefined)],
  ]],
];

const STATEMENTS = {
  income: ["Income statement", [
    ["revenue", "Revenue"], ["gross_profit", "Gross profit"], ["rnd", "R&D"], ["operating_income", "Operating income"],
    ["interest", "Interest expense"], ["pretax", "Pre-tax income"], ["tax", "Income tax"], ["net_income", "Net income"],
    ["eps", "Diluted EPS", money], ["shares_diluted", "Diluted shares", compactNumber],
  ]],
  balance: ["Balance sheet", [
    ["cash", "Cash"], ["short_investments", "Short-term investments"], ["receivables", "Receivables"], ["inventory", "Inventory"],
    ["current_assets", "Current assets"], ["goodwill", "Goodwill"], ["intangibles", "Intangibles"], ["assets", "Total assets"],
    ["current_liabilities", "Current liabilities"], ["debt", "Total debt"], ["liabilities", "Total liabilities"],
    ["retained_earnings", "Retained earnings"], ["equity", "Shareholders' equity"],
  ]],
  cash: ["Cash flow", [
    ["ocf", "Operating cash flow"], ["capex", "Capital spending"], ["fcf", "Free cash flow"], ["dna", "Depreciation & amortization"],
    ["sbc", "Stock-based compensation"], ["buybacks", "Buybacks"], ["dividends", "Dividends paid"], ["shareholder_return", "Total returned"],
  ]],
};

function Flag({ level }) {
  if (!level) return null;
  const text = { good: "Strong", watch: "Watch", bad: "Risk" }[level];
  return <span className={`flag flag-${level}`}>{text}</span>;
}

// ---- scores ------------------------------------------------------------------------------------------

function AltmanCard({ z, classified }) {
  return (
    <Card className="sheet" title="Altman Z-score">
      {!z ? (
        <p className="muted small">
          {classified ? "Not enough balance sheet data to compute." : "Not meaningful for banks and insurers."}
        </p>
      ) : (
        <>
          <div className="score-row">
            <span className="figure">{z.score.toFixed(2)}</span>
            <span className={`flag flag-${z.zone === "safe" ? "good" : z.zone === "grey" ? "watch" : "bad"}`}>
              {z.zone === "safe" ? "Safe zone" : z.zone === "grey" ? "Grey zone" : "Distress zone"}
            </span>
          </div>
          <div className="zone-bar" aria-hidden="true">
            <span className="zone zone-bad" /><span className="zone zone-watch" /><span className="zone zone-good" />
            <span className="zone-mark" style={{ left: `${Math.min(Math.max(z.score / 6, 0), 1) * 100}%` }} />
          </div>
          <div className="zone-ends num" aria-hidden="true">
            <span style={{ left: 0 }}>0</span>
            <span style={{ left: `${(1.81 / 6) * 100}%` }}>1.81</span>
            <span style={{ left: `${(2.99 / 6) * 100}%` }}>2.99</span>
            <span style={{ right: 0 }}>6+</span>
          </div>
        </>
      )}
    </Card>
  );
}

function PiotroskiCard({ f, classified }) {
  return (
    <Card className="sheet" title="Piotroski F-score">
      {!f ? (
        <p className="muted small">{classified ? "Needs two years of comparable data." : "Not meaningful for banks and insurers."}</p>
      ) : (
        <>
          <div className="score-row">
            <span className="figure">{f.score}<span className="muted out-of"> / {f.out_of}</span></span>
            <span className={`flag flag-${f.score >= 7 ? "good" : f.score >= 4 ? "watch" : "bad"}`}>
              {f.score >= 7 ? "Strong" : f.score >= 4 ? "Middling" : "Weak"}
            </span>
          </div>
          <ul className="checks">
            {f.tests.map((t) => (
              <li key={t.test} className={t.pass == null ? "muted" : ""}>
                <span aria-hidden="true" className={t.pass ? "up" : t.pass === false ? "bad" : ""}>
                  <Icon name={t.pass ? "check" : t.pass === false ? "cross" : "dash"} />
                </span>{" "}
                {t.test}
                {t.pass == null && " (no data)"}
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

// ---- price risk and valuation ------------------------------------------------------------------------

function PriceRisk({ risk, beta, short, shares }) {
  const r = risk ?? {};
  const dd = (d) => (d ? <>{signedPct(d.max)} <span className="muted small">({fmtDate(d.peak, { month: "short", year: "numeric" })} to {fmtDate(d.trough, { month: "short", year: "numeric" })})</span></> : null);
  const day = (d) => (d ? <>{signedPct(d.move)} <span className="muted small">{fmtDate(d.date)}</span></> : null);
  return (
    <Card className="sheet" title="Price risk" action={PUBLIC ? <span className="muted small">SEC closing prices</span> : undefined}>
      <KV label="Volatility, 1 year" hint="Annualized standard deviation of daily returns.">{pct(r.volatility_1y)}</KV>
      <KV label="Downside volatility, 1 year" hint="Volatility of the down days only.">{pct(r.downside_volatility_1y)}</KV>
      <KV label="1-day value at risk (95%)" hint="On 1 day in 20 over the past year, the stock fell at least this much.">{r.var95_1d != null ? `−${pct(r.var95_1d)}` : null}</KV>
      {!PUBLIC && (
        <>
          <KV label="Worst day, 1 year">{day(r.worst_day_1y)}</KV>
          <KV label="Best day, 1 year">{day(r.best_day_1y)}</KV>
        </>
      )}
      <KV label="Max drawdown, 1 year" hint="Largest peak-to-trough fall.">{dd(r.drawdown_1y)}</KV>
      <KV label="Max drawdown, 5 years">{dd(r.drawdown_5y)}</KV>
      <KV label="From 52-week high">{signedPct(r.from_52w_high)}</KV>
      <KV label="Beta vs S&P 500" hint="5 years of monthly returns against SPY. Above 1 moves more than the market.">{beta?.toFixed(2)}</KV>
      {!PUBLIC && (
        <KV label="Short interest" hint={short?.settlement_date ? `Settled ${fmtDate(short.settlement_date)}` : undefined}>
          {short?.shares_short ? `${shares ? `${pct(short.shares_short / shares)} of shares, ` : ""}${short.days_to_cover} days to cover` : null}
        </KV>
      )}
    </Card>
  );
}

function Valuation({ v, cap, label, asOf }) {
  return (
    <Card className="sheet" title="Valuation" action={<span className="muted small">{PUBLIC ? (asOf ? `${fmtDate(asOf)} close` : "No price") : "Today's price"} on {label} results</span>}>
      <KV label="Market cap">{compactMoney(cap)}</KV>
      <KV label="Enterprise value" hint="Market cap plus net debt.">{compactMoney(v?.ev)}</KV>
      <KV label="Price to earnings">{x(v?.pe, 1)}</KV>
      <KV label="Price to sales">{x(v?.ps, 1)}</KV>
      <KV label="EV to EBITDA">{x(v?.ev_to_ebitda, 1)}</KV>
      <KV label="Free cash flow yield">{pct(v?.fcf_yield)}</KV>
      <KV label="Shareholder yield" hint="Buybacks plus dividends over market cap.">{pct(v?.shareholder_yield)}</KV>
    </Card>
  );
}

// ---- charts and tables -------------------------------------------------------------------------------

function TrendChart({ years, keys, theme, height = 220 }) {
  const C = PALETTE[theme];
  const colors = [C.s1, C.s2, C.s3, C.muted];
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={years} margin={{ top: 6, right: 6, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={C.grid} />
          <XAxis dataKey="label" tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} tickMargin={8} />
          <YAxis width={60} tick={{ fill: C.muted, fontSize: 12 }} tickLine={false} axisLine={false} tickFormatter={compactMoney} />
          <Tooltip cursor={{ fill: C.grid, fillOpacity: 0.6 }} content={({ active, payload, label }) => active && payload?.length ? (
            <div className="chart-tip num">
              <div className="muted">{label}</div>
              {payload.map((p) => <div key={p.dataKey}>{p.name}: {compactMoney(p.value)}</div>)}
            </div>
          ) : null} />
          <Legend wrapperStyle={{ fontSize: 12, color: C.muted }} iconSize={10} formatter={(v) => <span style={{ color: C.muted }}>{v}</span>} itemSorter={(item) => keys.findIndex(([k]) => k === item.dataKey)} />
          <defs>{keys.map(([k], i) => <Hatch key={k} id={`hatch-fin-${i}`} color={colors[i]} />)}</defs>
          {keys.map(([k, name], i) => (
            <Bar key={k} dataKey={k} name={name} fill={`url(#hatch-fin-${i})`} stroke={colors[i]} strokeWidth={1} radius={[1, 1, 0, 0]} maxBarSize={28} animationDuration={700} animationEasing="ease-out" />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function RatioCard({ years, classified }) {
  const [explain, setExplain] = useState(false);
  return (
    <Card className="sheet wide sheet-gap" title="Ratios over time" action={
      <button type="button" className="ghost" aria-pressed={explain} onClick={() => setExplain(!explain)}>
        {explain ? "Hide definitions" : "Definitions"}
      </button>
    }>
      <RatioTable years={years} classified={classified} explain={explain} />
    </Card>
  );
}

function RatioTable({ years, classified, explain }) {
  const last = years.at(-1);
  return (
    <div className="scroll">
      <table className="fin-table long">
        <thead>
          <tr>
            <th>Ratio</th>
            {years.map((y) => <th key={y.label} className="r">{y.label}</th>)}
            <th>Latest</th>
          </tr>
        </thead>
        <tbody>
          {RATIOS.map(([group, rows]) => [
            <tr key={group} className="group-row"><td colSpan={years.length + 2}><span className="group-label">{group}</span></td></tr>,
            ...rows.map(([k, label, fmt, hint, flag]) => (
              <tr key={k}>
                <td>
                  {label}
                  {explain && hint && <div className="muted small" style={{ maxWidth: "36em", whiteSpace: "normal" }}>{hint}</div>}
                </td>
                {years.map((y) => <td key={y.label} className="r num">{y[k] != null ? fmt(y[k]) : <span className="muted">n/a</span>}</td>)}
                <td>{flag && last[k] != null && (classified || !CASH_RATIOS.has(k)) && <Flag level={flag(last[k])} />}</td>
              </tr>
            )),
          ])}
        </tbody>
      </table>
    </div>
  );
}

function Statements({ years }) {
  const [which, setWhich] = useState("income");
  const [title, rows] = STATEMENTS[which];
  return (
    <Card className="sheet wide sheet-gap" title="Financial statements" action={<span className="muted small">Fiscal years, as filed with the SEC</span>}>
      <div className="seg-row">
        <Segmented options={Object.entries(STATEMENTS).map(([k, [t]]) => [k, t])} value={which} onChange={setWhich} label="Statement" />
      </div>
      <div className="scroll">
        <table className={`fin-table${rows.length > 12 ? " long" : ""}`} aria-label={title}>
          <thead>
            <tr><th>Line item</th>{years.map((y) => <th key={y.label} className="r">{y.label}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map(([k, label, fmt = compactMoney]) => (
              <tr key={k}>
                <td>{label}</td>
                {years.map((y) => <td key={y.label} className="r num">{y[k] != null ? fmt(y[k]) : <span className="muted">n/a</span>}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

// The company's own list of what could hurt it, from Item 1A of its latest 10-K
function RiskFactors({ ticker }) {
  const { data, error } = useData(paths.riskFactors(ticker));
  const [open, setOpen] = useState(false);
  if (!data) return <Card className="sheet wide sheet-gap" title="Risk factors, in the company's words"><Loading error={error} /></Card>;
  const shown = open ? data.groups : data.groups.slice(0, 2);
  return (
    <Card
      className="sheet wide sheet-gap"
      title="Risk factors, in the company's words"
      action={data.source && (
        <a href={data.source} target="_blank" rel="noreferrer" className="small">
          {data.count} risks, read the filing
        </a>
      )}
    >
      {!data.groups.length ? (
        <p className="muted small">
          Couldn't read the risk factor headings from this company's latest 10-K
          {data.source && <> (<a href={data.source} target="_blank" rel="noreferrer">read Item 1A in the filing</a>)</>}.
        </p>
      ) : (
        <>
          <div className="rf-groups">
            {shown.map((g, i) => (
              <div key={`${g.group}-${i}`} className="rf-group">
                {g.group && <h3 className="rf-h">{g.group} <span className="muted">({g.risks.length})</span></h3>}
                <ul className="rf-list">
                  {g.risks.map((r) => <li key={r}>{r}</li>)}
                </ul>
              </div>
            ))}
          </div>
          {data.groups.length > 2 && (
            <button type="button" className="ghost more" onClick={() => setOpen(!open)}>
              {open ? "Show fewer" : `Show all ${data.groups.length} groups`}
            </button>
          )}
        </>
      )}
    </Card>
  );
}

// Lending and deposits run through a bank's operating cash flow, so good/bad marks on these ratios mislead there
const CASH_RATIOS = new Set(["fcf_margin", "cash_conversion"]);

// Plain-language list of what stands out in the latest year
function Highlights({ years, z, f, classified }) {
  const y = years.at(-1);
  const out = [];
  for (const [, rows] of RATIOS) {
    for (const [k, label, fmt, , flag] of rows) {
      const level = flag && y[k] != null && (classified || !CASH_RATIOS.has(k)) ? flag(y[k]) : undefined;
      if (level) out.push([level, `${label} ${fmt(y[k])}`]);
    }
  }
  if (z) out.unshift([z.zone === "safe" ? "good" : z.zone === "grey" ? "watch" : "bad", `Altman Z ${z.score.toFixed(2)} (${z.zone} zone)`]);
  if (f) out.unshift([f.score >= 7 ? "good" : f.score >= 4 ? "watch" : "bad", `Piotroski ${f.score} of ${f.out_of}`]);
  const order = { bad: 0, watch: 1, good: 2 };
  out.sort((a, b) => order[a[0]] - order[b[0]]);
  return (
    <Card className="sheet" title={`What stands out in ${y.label}`}>
      {out.length ? (
        <ul className="highlights">
          {out.map(([level, text]) => (
            <li key={text}><Flag level={level} /> {text}</li>
          ))}
        </ul>
      ) : (
        <p className="muted small">Nothing unusual in the latest fiscal year.</p>
      )}
    </Card>
  );
}

export default function Financials({ ticker, theme }) {
  const { data, error } = useData(paths.risk(ticker));
  const short = useData(PUBLIC ? null : paths.short(ticker));
  const stats = useData(PUBLIC ? null : paths.stats(ticker));
  if (!data) return <Card className="sheet" title="Financials & risk"><Loading height={300} error={error} /></Card>;
  const years = data.years;
  if (!years.length) {
    return (
      <Card className="sheet" title="Financials & risk">
        <p className="muted">No annual financials on file for {ticker}.</p>
      </Card>
    );
  }
  const last = years.at(-1);
  return (
    <>
      {!data.classified && (
        <p className="split-note lead-note">
          {companyName(data.name)} reports no current assets or liabilities, so liquidity ratios, the Altman Z and
          Piotroski scores don't apply.
        </p>
      )}
      <div className="sheet-grid three pack">
        <Highlights years={years} classified={data.classified} z={data.altman_z} f={data.piotroski} />
        <AltmanCard z={data.altman_z} classified={data.classified} />
        <PiotroskiCard f={data.piotroski} classified={data.classified} />
      </div>

      <div className="sheet-grid two pack">
        <PriceRisk risk={data.price_risk} beta={data.beta} short={short.data} shares={stats.data?.shares} />
        <Valuation v={data.valuation} cap={data.market_cap} label={last.label} asOf={data.as_of} />
        <Card className="sheet" title="Revenue, profit and free cash flow">
          <TrendChart years={years} theme={theme} keys={[["revenue", "Revenue"], ["net_income", "Net income"], ["fcf", "Free cash flow"]]} />
        </Card>
        <Card className="sheet" title="Debt against cash">
          <TrendChart years={years} theme={theme} keys={[["debt", "Total debt"], ["cash_and_investments", "Cash and short-term investments"]]} />
        </Card>
      </div>

      <RatioCard years={years} classified={data.classified} />
      <Statements years={years} />
      <RiskFactors ticker={ticker} />
    </>
  );
}
