import { useState } from "react";
import { paths, useData } from "../api.js";
import { Card, KV } from "../components/ui.jsx";
import { compactMoney, fmtDate, money, pct, companyName } from "../format.js";
import { Guidance, Segments } from "./Regulatory.jsx";

// The company's own words: the opening of Item 1 (Business) in its latest 10-K
function BusinessText({ ticker }) {
  const { data } = useData(paths.business(ticker));
  const [more, setMore] = useState(false);
  const paras = data?.paragraphs ?? [];
  if (!paras.length) return null;
  return (
    <div style={{ marginBottom: 14, maxWidth: "75ch" }}>
      {(more ? paras : paras.slice(0, 1)).map((p, i) => (
        <p key={i} style={{ margin: "0 0 10px" }}>{p}</p>
      ))}
      <div className="muted small">
        {paras.length > 1 && (
          <button className="link-btn" onClick={() => setMore(!more)}>{more ? "Show less" : "Read more"}</button>
        )}{" "}
        From Item 1 of the{" "}
        <a href={data.source} target="_blank" rel="noreferrer">10-K filed {fmtDate(data.filed)}</a>, in the company's words.
      </div>
    </div>
  );
}

export function About({ ticker, profile, filings }) {
  const annual = filings.data?.filings.find((f) => f.form === "10-K");
  return (
    <Card title="What the company does">
      <BusinessText ticker={ticker} />
      {profile ? (
        <p style={{ margin: "0 0 14px" }}>
          {companyName(profile.name)} is classified by the SEC as <strong>{profile.industry ?? "unclassified"}</strong>
          {profile.state ? `, incorporated in ${profile.state}` : ""}
          {profile.fiscal_year_end ? `, with a fiscal year ending ${profile.fiscal_year_end}` : ""}.{" "}
          {annual && (
            <>
              The business is described in Item 1 of its{" "}
              <a href={annual.url} target="_blank" rel="noreferrer">latest annual report (10-K, filed {fmtDate(annual.filed)})</a>.
            </>
          )}
        </p>
      ) : (
        <p className="muted">…</p>
      )}
      <Segments ticker={ticker} />
    </Card>
  );
}

export function Direction({ ticker }) {
  return (
    <Card title="Company guidance">
      <Guidance ticker={ticker} compact />
    </Card>
  );
}

// Explains where the implied move came from; the raw straddle includes ordinary days up to expiry
function impliedHint(m) {
  if (!m?.expiry) return "From the at-the-money straddle on Alpaca's option chain (indicative feed)";
  const raw = `${fmtDate(m.expiry)} at-the-money straddle prices ±${pct(m.raw_move)} to expiry`;
  if (m.event_move == null) return `${raw}. No pre-earnings expiry to separate out ordinary days, so this is the full move to expiry.`;
  return `Earnings day alone, after removing ordinary volatility (IV ${pct(m.iv_pre, 0)} before vs ${pct(m.iv_post, 0)} after). The ${raw}. Indicative feed, delayed.`;
}

export function NextEarnings({ earnings, analyst, implied, analystLoading = false, impliedLoading = false }) {
  const e = earnings.data;
  const next = e?.next;
  const a = analyst?.next;
  const beat = analyst?.beat;
  return (
    <Card title="Next earnings">
      {a ? (
        <>
          <div className="big" style={{ fontSize: 26 }}>{fmtDate(a.date)}</div>
          <div className="muted" style={{ marginBottom: 10 }}>
            {a.hour ? `${a.hour[0].toUpperCase()}${a.hour.slice(1)}` : "Timing not announced"}, from the Finnhub earnings calendar
          </div>
        </>
      ) : next ? (
        <>
          <div className="big" style={{ fontSize: 26 }}>{fmtDate(next.date)}</div>
          <div className="muted" style={{ marginBottom: 10 }}>
            {next.timing === "during market hours" ? "Timing unknown" : `Likely ${next.timing}`}, estimated from last year's
            calendar
          </div>
        </>
      ) : (
        <div className="muted" style={{ marginBottom: 10 }}>
          {earnings.loading ? "…" : earnings.error ? earnings.error.message : "No recent earnings releases to estimate from"}
        </div>
      )}
      <KV loading={analystLoading} label="Expected EPS" hint="Consensus estimate, Finnhub">{a?.eps_estimate != null ? money(a.eps_estimate) : null}</KV>
      <KV loading={analystLoading} label="Expected revenue" hint="Consensus estimate, Finnhub">{compactMoney(a?.revenue_estimate)}</KV>
      <KV
        loading={analystLoading}
        label={`Beat rate, last ${beat?.total || 4} qtrs`}
        hint="EPS above the consensus estimate. Finnhub's free tier only covers the last 4 quarters."
      >
        {beat?.total ? `${beat.beats} of ${beat.total}` : null}
      </KV>
      <KV loading={impliedLoading} label="Options-implied move" hint={impliedHint(implied)}>
        {implied?.event_move != null ? `±${pct(implied.event_move)}` : implied?.raw_move != null ? `±${pct(implied.raw_move)} to ${fmtDate(implied.expiry, { month: "short", day: "numeric" })}` : null}
      </KV>
      <KV loading={earnings.loading} label="Average earnings-day move, last 8" hint="Absolute close-to-close move on the first session after each release">
        {e?.avg_abs_move_8 != null ? `±${pct(e.avg_abs_move_8)}` : null}
      </KV>
      <KV
        loading={earnings.loading}
        label="Earnings-day range"
        hint="From the stock's own last 8 earnings-day moves: 68% of reactions land inside the first figure, 95% inside the second. In this project's tests this band held 97% of earnings days, where the ordinary daily band held about half."
      >
        {e?.earnings_band ? `68%: ±${pct(e.earnings_band["68"])}, 95%: ±${pct(e.earnings_band["95"])}` : null}
      </KV>    </Card>
  );
}

// What the headline's range is and how often it held, so "68% of closes land inside it" is checkable, not asserted
export function HowItWorks() {
  return (
    <Card title="How the expected move is made" id="how-it-works" className="ruled-top" style={{ scrollMarginTop: 16 }}>
      <div className="prose">
        <p>
          The range comes from a volatility model fitted to the stock&apos;s own daily highs, lows, opens and closes (a HAR
          model on Garman-Klass variance). It says how far the price is likely to travel, not which way.
        </p>
        <p>
          It was tested on 20 large companies over years it had not seen. The 68% range held{" "}
          <strong className="num">69.1%</strong> of closes and the 95% range held <strong className="num">95.7%</strong>,
          close to what they promise.
        </p>
        <p>
          Earnings days are the exception: the ordinary range held only about half of them. So when the next session is
          the first after an earnings release, the headline switches to an earnings-day range built from the stock&apos;s
          own last 8 earnings-day moves, which held 97% of earnings days in the same tests.
        </p>
      </div>
    </Card>
  );
}
