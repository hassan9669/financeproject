import { Card, KV, Placeholder, Slot } from "../components/ui.jsx";
import { compactMoney, fmtDate, money, pct } from "../format.js";

export function About({ profile, filings }) {
  const annual = filings.data?.filings.find((f) => f.form === "10-K");
  return (
    <Card title="What the company does">
      {profile ? (
        <p style={{ margin: "0 0 14px", maxWidth: "70ch" }}>
          {profile.name} is classified by the SEC as <strong>{profile.industry ?? "unclassified"}</strong>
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
      <Placeholder height={64} needs="a summary model over the 10-K, and XBRL segment data">
        Plain-language summary and revenue by segment
      </Placeholder>
    </Card>
  );
}

export function Direction() {
  return (
    <Card title="Company direction">
      <Placeholder height={150} needs="guidance and strategy extracted from filings and calls">
        Short term (0 to 12 months) and medium term (1 to 3 years) direction
      </Placeholder>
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

export function NextEarnings({ earnings, analyst, implied }) {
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
      <KV label="Expected EPS" hint="Consensus estimate, Finnhub">{a?.eps_estimate != null ? money(a.eps_estimate) : null}</KV>
      <KV label="Expected revenue" hint="Consensus estimate, Finnhub">{compactMoney(a?.revenue_estimate)}</KV>
      <KV
        label={`Beat rate, last ${beat?.total || 4} qtrs`}
        hint="EPS above the consensus estimate. Finnhub's free tier only covers the last 4 quarters."
      >
        {beat?.total ? `${beat.beats} of ${beat.total}` : null}
      </KV>
      <KV label="Options-implied move" hint={impliedHint(implied)}>
        {implied?.event_move != null ? `±${pct(implied.event_move)}` : implied?.raw_move != null ? `±${pct(implied.raw_move)} to ${fmtDate(implied.expiry, { month: "short", day: "numeric" })}` : null}
      </KV>
      <KV label="Average earnings-day move, last 8" hint="Absolute close-to-close move on the first session after each release">
        {e?.avg_abs_move_8 != null ? `±${pct(e.avg_abs_move_8)}` : null}
      </KV>
      <KV label="Model expected move"><Slot>[pre-earnings model, not built yet]</Slot></KV>
    </Card>
  );
}
