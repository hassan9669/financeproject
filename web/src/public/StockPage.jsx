import { useEffect } from "react";
import { paths, useData } from "../api.js";
import { Link } from "../components/Link.jsx";
import Seal from "../components/Seal.jsx";
import { Card, Icon, KV, Loading, Move, Pending } from "../components/ui.jsx";
import { compactMoney, companyName, fmtDate, money, pct } from "../format.js";
import { remember } from "../recent.js";
import { navigate, stockPath, typing } from "../router.js";
import EarningsHistory from "../stock/EarningsHistory.jsx";
import Financials from "../stock/Financials.jsx";
import ForecastRecord from "../stock/ForecastRecord.jsx";
import { fundIndex } from "../stock/funds.js";
import { sectorOf } from "../stock/industry.js";
import { About, Direction } from "../stock/OverviewSections.jsx";
import Ownership from "../stock/Ownership.jsx";
import { Guidance, PoliticalRisk, RegulatoryPressure } from "../stock/Regulatory.jsx";
import { NewsList } from "../stock/Sentiment.jsx";
import SummaryTiles from "../stock/SummaryTiles.jsx";
import UnknownTicker from "../stock/UnknownTicker.jsx";
import LiveChart, { liveSymbol } from "./LiveChart.jsx";
import PriceChart from "./PriceChart.jsx";

const TABS = [
  ["overview", "Overview", ""],
  ["financials", "Financials & risk", "financials"],
  ["ownership", "Ownership & filings", "ownership"],
  ["news", "News & regulation", "news"],
];
const short = (d) => fmtDate(d, { month: "short", day: "numeric" });
const round = (x) => (x >= 100 ? `$${Math.round(x).toLocaleString()}` : money(x));
const pct1 = (x) => (x * 100).toFixed(1);
const shortName = (n) => n.replace(/,?\s+(&\s+Co\.?|Inc\.?|Corp(oration)?\.?|Co\.?|Ltd\.?|plc|N\.V\.|S\.A\.|Holdings?|Group|Company)$/i, "");

function Fig({ label, children, sub, signal = false }) {
  return (
    <div>
      <div className="fig-label">{label}</div>
      <span className={`fig num${signal ? " signal" : ""}`}>{children}</span>
      {sub && <span className="fig-sub">{sub}</span>}
    </div>
  );
}

function Header({ ticker, price, profile, earnings, indices, watchlist, fund }) {
  const p = profile.data;
  const d = price.data;
  const day = d?.moves?.["1"]?.[0];
  const name = p ? companyName(p.name) : ticker;
  const who = p && !fund ? shortName(name) : ticker;
  const saved = watchlist.has(ticker);
  const next = earnings.data?.next;
  const none = price.error || (d && !d.moves);
  return (
    <section className="quote">
      <div className="cert">
        <div className="cert-under" aria-hidden="true" />
        <Seal ticker={ticker} move={day} className="cert-seal" />
        <div className="cert-body">
          <h1 className="quote-headline">{none ? name : <>{who} usually moves</>}</h1>
          <div className="denom">
            {!none && (
              <span className="denom-fig signal num">{day ? `±${pct1(day)}%` : <Pending w="2.6em" />}</span>
            )}
            {none && (
              <p className="quote-dek no-move">
                {price.error && price.error.status !== 404
                  ? price.error.message
                  : `The SEC has too few recent closing prices for ${ticker} to say how far it usually moves.`}
              </p>
            )}
            {day && (
              <p className="quote-dek">
                a day, or less, two days in three. Nineteen days in twenty it stays within <strong>±{pct1(d.moves["1"][1])}%</strong>.
                Over 21 sessions the usual move is <strong>±{pct1(d.moves["21"][0])}%</strong>.
              </p>
            )}
          </div>
          {d && <p className="as-of">From SEC closing prices through {fmtDate(d.as_of)}. Newer closes are not public yet.</p>}
        </div>
        {!fund && next && <span className="stamp est">Earnings {short(next.date)} · estimated</span>}
      </div>

      <div className="byline">
        <span className="tk">{ticker}</span>
        <span className="name">{p ? name : profile.error ? null : <Pending w="7em" />}</span>
        {p?.exchange && <Link className="chip" to={`/browse?family=${encodeURIComponent(p.exchange)}`}>{p.exchange}</Link>}
        {indices.data?.map((i) => <Link key={i} className="chip" to={`/browse?family=${encodeURIComponent(i)}`}>{i}</Link>)}
        {fund ? (
          <span className="sticker">
            <span className="sticker-sector">Index fund</span>
            {fundIndex(ticker) && <span className="sticker-industry">tracks {fundIndex(ticker).name.replace(/^the /, "")}</span>}
          </span>
        ) : p?.industry ? (
          <span className="sticker" title={`SEC industry code ${p.sic}`}>
            {sectorOf(p.sic) && <span className="sticker-sector">{sectorOf(p.sic)}</span>}
            <span className="sticker-industry">{p.industry}</span>
          </span>
        ) : null}
        <span className="byline-actions">
          <button type="button" className="ghost" aria-pressed={saved} onClick={() => watchlist.toggle(ticker)}>
            <Icon name={saved ? "check" : "plus"} /> {saved ? "On watchlist" : "Watchlist"}
          </button>
        </span>
      </div>

      {(d || !price.error) && (
        <div className="quote-figs">
          <div className="figures">
            <Fig label="Newest SEC close" sub={d && fmtDate(d.as_of)}>{d ? money(d.close) : <Pending w="3em" />}</Fig>
            <Fig label="52-week closing range" sub={d && `${pct1(d.close / d.high52 - 1).replace("-", "−")}% from the high`}>
              {d ? `${round(d.low52)} to ${round(d.high52)}` : <Pending w="5em" />}
            </Fig>
            <Fig label="Usual move, 5 sessions" sub="68% range" signal={!!d?.moves}>
              {d?.moves ? `±${pct1(d.moves["5"][0])}%` : d ? "n/a" : <Pending w="3em" />}
            </Fig>
            {fund ? (
              <Fig label="Tracks" sub="No earnings of its own">{fundIndex(ticker)?.name.replace(/^the /, "") ?? "Index fund"}</Fig>
            ) : (
              <Fig label="Next earnings" sub={next && `${next.timing === "during market hours" ? "time unknown" : next.timing}, estimated`}>
                {next ? short(next.date) : earnings.data || earnings.error ? "n/a" : <Pending w="3em" />}
              </Fig>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

// The next quarter's net income from the site's own model, and how its earlier forecasts turned out
function Outlook({ ticker }) {
  const { data, error } = useData(paths.outlook(ticker));
  if (!data) return error ? null : <Card title="Next quarter" className="sheet"><Loading height={220} /></Card>;
  const n = data.next;
  const track = [...data.track].reverse();
  if (!n && !track.length) return null;
  const closer = track.filter((t) => Math.abs(t.actual - t.forecast) < Math.abs(t.actual - t.year_ago)).length;
  const change = (now, ago) => (ago > 0 && now > 0 ? <Move frac={now / ago - 1} /> : null);
  return (
    <Card title={n ? `Quarter to ${fmtDate(n.end)}` : "Income forecasts"} className="sheet" action={<span className="muted small">Forecast</span>}>
      {n && (
        <div className="outlook-figs">
          <div>
            <div className="fig-label">Net income</div>
            <div className="figure signal">{compactMoney(n.net_income)}</div>
            <div className="muted small">{change(n.net_income, n.net_income_ago)} from {compactMoney(n.net_income_ago)}</div>
          </div>
          {n.revenue != null && (
            <div>
              <div className="fig-label">Revenue, at its latest growth rate</div>
              <div className="figure">{compactMoney(n.revenue)}</div>
              <div className="muted small">{change(n.revenue, n.revenue_ago)} from {compactMoney(n.revenue_ago)}</div>
            </div>
          )}
        </div>
      )}
      {track.length > 0 && (
        <>
          <p className="record-score">
            The net income forecast was closer than the year-ago figure in <strong>{closer} of the last {track.length} quarters</strong>.
          </p>
          <div className="scroll">
            <table className="tight">
              <thead><tr><th>Quarter to</th><th className="r">Forecast</th><th className="r">Reported</th><th className="r">Year ago</th></tr></thead>
              <tbody>
                {track.map((t) => (
                  <tr key={t.end}>
                    <td className="nowrap">{fmtDate(t.end, { month: "short", year: "numeric" })}</td>
                    <td className="r num">{compactMoney(t.forecast)}</td>
                    <td className="r num"><strong>{compactMoney(t.actual)}</strong></td>
                    <td className="r num muted">{compactMoney(t.year_ago)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  );
}

function KeyStats({ ticker }) {
  const { data: s, error } = useData(paths.stats(ticker));
  if (!s) return <Card title="Key stats" className="sheet"><Loading height={360} error={error} /></Card>;
  const { close, shares, eps_ttm: eps } = s;
  return (
    <Card title="Key stats" className="sheet" action={s.as_of && <span className="muted small">{fmtDate(s.as_of)} close</span>}>
      <KV label="Market cap">{close && shares ? compactMoney(close * shares) : null}</KV>
      <KV label="P/E (trailing 12 mo)">{close && eps > 0 ? (close / eps).toFixed(1) : eps != null && eps <= 0 ? "n/m (loss)" : null}</KV>
      <KV label="EPS (TTM, diluted)">{eps != null ? money(eps) : null}</KV>
      <KV label="Revenue (TTM)">{compactMoney(s.revenue_ttm)}</KV>
      <KV label="Profit margin">{pct(s.profit_margin)}</KV>
      <KV label="Dividend yield">{close && s.dps_ttm ? pct(s.dps_ttm / close, 2) : s.dps_ttm === null ? "None" : null}</KV>
      <KV label="Beta (5y monthly vs SPY)">{s.beta?.toFixed(2)}</KV>
      <KV label="Debt / equity">{s.debt_to_equity?.toFixed(2)}</KV>
    </Card>
  );
}

function PastMoves({ earnings }) {
  const e = earnings.data;
  if (!e || e.avg_abs_move_8 == null) return null;
  return (
    <Card title="On earnings days" className="sheet">
      <div className="figure signal">±{pct1(e.avg_abs_move_8)}%</div>
      <div className="muted small fig-under">
        Average next-session move, over the {e.moves_known} of the last 12 reports with an SEC close on both sides
      </div>
    </Card>
  );
}

function Overview({ ticker, price, profile, earnings, theme }) {
  const financials = useData(paths.financials(ticker));
  const filings = useData(paths.filings(ticker));
  const record = price.data ? { data: price.data.record, error: price.data.record ? null : { status: 404 } } : null;
  return (
    <>
      <div className="stock-grid pack">
        <div className="col-main"><PriceChart price={price} theme={theme} /></div>
        <div className="col-side"><KeyStats ticker={ticker} /></div>
        {record?.data && <div className="col-main"><ForecastRecord record={record} earnings={earnings.data} theme={theme} /></div>}
        <div className="col-side"><Outlook ticker={ticker} /></div>
        <div className="col-main"><SummaryTiles ticker={ticker} /></div>
        {earnings.data?.avg_abs_move_8 != null && <div className="col-side"><PastMoves earnings={earnings} /></div>}
      </div>
      <div className="stock-stack">
        <Direction ticker={ticker} />
        <EarningsHistory financials={financials} earnings={earnings} theme={theme} />
        <About ticker={ticker} profile={profile} filings={filings} />
      </div>
    </>
  );
}

function News({ ticker, limit = 30 }) {
  const { data, error } = useData(paths.news(ticker));
  return (
    <Card title="News coverage" className="sheet"
      action={<a className="small" href="https://www.gdeltproject.org/" target="_blank" rel="noreferrer">Found by the GDELT Project</a>}>
      {!data ? <Loading error={error} /> : data.items.length ? <NewsList items={data.items} limit={limit} /> : (
        <p className="muted">No recent headlines name {ticker}.</p>
      )}
    </Card>
  );
}

function NewsTab({ ticker, profile }) {
  return (
    <>
      <div className="sheet-grid two pack">
        <News ticker={ticker} />
        <Card title="Company guidance" className="sheet"><Guidance ticker={ticker} /></Card>
        <RegulatoryPressure ticker={ticker} />
      </div>
      <PoliticalRisk ticker={ticker} profile={profile} />
    </>
  );
}

function FundOverview({ ticker, price, profile, theme }) {
  const idx = fundIndex(ticker);
  const record = price.data ? { data: price.data.record, error: price.data.record ? null : { status: 404 } } : null;
  return (
    <div className="stock-grid pack">
      <div className="col-main"><PriceChart price={price} theme={theme} /></div>
      <div className="col-side">
        <Card title="What it is" className="sheet">
          <p className="fund-lead">
            {companyName(profile.name)} is an exchange-traded fund{idx ? <> that tracks <strong>{idx.name}</strong></> : ""}.
          </p>
          {idx && <p className="muted">{idx.what}</p>}
        </Card>
      </div>
      {record?.data && <div className="col-main"><ForecastRecord record={record} theme={theme} /></div>}
      {idx?.history.length ? (
        <div className="col-side">
          <Card title="A brief history" className="sheet">
            <ol className="timeline">
              {idx.history.map(([year, text]) => <li key={year}><span className="timeline-year">{year}</span><span>{text}</span></li>)}
            </ol>
          </Card>
        </div>
      ) : null}
    </div>
  );
}

export default function StockPage({ ticker, tab, theme, watchlist }) {
  const profile = useData(paths.profile(ticker));
  const price = useData(paths.price(ticker));
  const indices = useData(paths.indices(ticker));
  const fund = profile.data?.kind === "fund";
  const earnings = useData(!profile.data || fund ? null : paths.earnings(ticker));
  const unknown = profile.error?.status === 404;

  useEffect(() => {
    if (profile.data) remember(ticker);
    const name = profile.data?.name;
    document.title = unknown ? `${ticker} not found` : `${ticker}${name ? `: ${companyName(name)}` : ""}`;
  }, [ticker, profile.data, unknown]);

  // 1 to 4 switch between the stock's sections
  useEffect(() => {
    function onKey(e) {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target)) return;
      const t = TABS[Number(e.key) - 1];
      if (t) navigate(stockPath(ticker, t[2]));
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [ticker]);

  if (unknown) return <UnknownTicker ticker={ticker} />;
  const live = profile.data && (
    <LiveChart symbols={[[ticker, liveSymbol(ticker, profile.data.exchange, fund)]]} theme={theme} />
  );
  return (
    <main className="wrap">
      <Header ticker={ticker} price={price} profile={profile} earnings={earnings} indices={indices} watchlist={watchlist} fund={fund} />
      {fund ? (
        <>
          {live}
          <div style={{ height: 24 }} />
          <FundOverview ticker={ticker} price={price} profile={profile.data} theme={theme} />
        </>
      ) : (
        <>
          <nav className="tabs page-tabs" aria-label="Stock sections">
            {TABS.map(([key, label, sub], i) => (
              <Link key={key} to={stockPath(ticker, sub)} className="tab" aria-current={tab === key ? "page" : undefined} aria-keyshortcuts={String(i + 1)}>
                {label}
              </Link>
            ))}
          </nav>
          {tab === "overview" && (
            <>
              <Overview ticker={ticker} price={price} profile={profile.data} earnings={earnings} theme={theme} />
              {live}
            </>
          )}
          {tab === "financials" && <Financials ticker={ticker} theme={theme} />}
          {tab === "ownership" && <Ownership ticker={ticker} theme={theme} />}
          {tab === "news" && <NewsTab ticker={ticker} profile={profile.data} />}
        </>
      )}
    </main>
  );
}
