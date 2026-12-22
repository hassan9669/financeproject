import { useState } from "react";
import { paths, useData } from "../api.js";
import { Card, KV, Pending } from "../components/ui.jsx";
import { compactMoney, fmtDate, money, pct, companyName } from "../format.js";
import { Guidance, Segments } from "./Regulatory.jsx";

// The company's own words: the opening of Item 1 (Business) in its latest 10-K
function BusinessText({ ticker }) {
  const { data } = useData(paths.business(ticker));
  const [more, setMore] = useState(false);
  const paras = data?.paragraphs ?? [];
  if (!paras.length) return null;
  return (
    <div style={{ marginBottom: 16, maxWidth: "36em" }}>
      {(more ? paras : paras.slice(0, 1)).map((p, i) => (
        <p key={i} style={{ margin: "0 0 10px" }}>{p}</p>
      ))}
      <div className="muted small">
        {paras.length > 1 && (
          <button className="link-btn" onClick={() => setMore(!more)}>{more ? "Show less" : "Read more"}</button>
        )}
      </div>
    </div>
  );
}

export function About({ ticker, profile, filings }) {
  const annual = filings.data?.filings.find((f) => f.form === "10-K");
  return (
    <Card title="What the company does" className="sheet">
      <div className="about-split">
        <div>
          <BusinessText ticker={ticker} />
          {profile ? (
            <p style={{ margin: "0 0 24px", maxWidth: "36em" }}>
              {companyName(profile.name)} is in <strong>{profile.industry ?? "an unclassified industry"}</strong>
              {profile.state ? `, incorporated in ${profile.state}` : ""}
              {profile.fiscal_year_end ? `, with a fiscal year ending ${profile.fiscal_year_end}` : ""}.{" "}
              {annual && <a href={annual.url} target="_blank" rel="noreferrer">Latest annual report</a>}
            </p>
          ) : (
            <p className="muted">…</p>
          )}
        </div>
        <div><Segments ticker={ticker} /></div>
      </div>
    </Card>
  );
}

export function Direction({ ticker }) {
  return (
    <Card title="Company guidance" className="sheet">
      <Guidance ticker={ticker} compact />
    </Card>
  );
}

// What the options market prices in; the raw figure runs to expiry and includes ordinary days
function impliedHint(m) {
  if (m?.expiry && m.event_move == null) return `The move options price in through ${fmtDate(m.expiry)}, ordinary days included.`;
  return "The earnings-day move options traders are pricing in.";
}

export function NextEarnings({ earnings, analyst, implied, analystLoading = false, impliedLoading = false }) {
  const e = earnings.data;
  const next = e?.next;
  const a = analyst?.next;
  const beat = analyst?.beat;
  return (
    <Card title="Next earnings" className="sheet">
      {a ? (
        <>
          <div className="figure">{fmtDate(a.date)}</div>
          <div className="muted small fig-under">
            {a.hour ? `${a.hour[0].toUpperCase()}${a.hour.slice(1)}` : "Timing not announced"}{" "}
            <span className={`stamp inline${a.hour ? "" : " est"}`}>Date confirmed</span>
          </div>
        </>
      ) : next ? (
        <>
          <div className="figure">{fmtDate(next.date)}</div>
          <div className="muted small fig-under">
            {next.timing === "during market hours" ? "Timing unknown" : `Likely ${next.timing}`}, estimated
          </div>
        </>
      ) : (
        <div className="muted small fig-under">
          {earnings.loading ? <Pending w="10em" /> : earnings.error ? earnings.error.message : "No recent earnings releases to estimate from"}
        </div>
      )}
      <KV loading={analystLoading} label="Expected EPS" hint="Analysts' consensus">{a?.eps_estimate != null ? money(a.eps_estimate) : null}</KV>
      <KV loading={analystLoading} label="Expected revenue" hint="Analysts' consensus">{compactMoney(a?.revenue_estimate)}</KV>
      <KV
        loading={analystLoading}
        label={`Beat rate, last ${beat?.total || 4} qtrs`}
        hint="Quarters where EPS beat the consensus estimate."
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
        hint="68% of earnings-day reactions land inside the first figure, 95% inside the second."
      >
        {e?.earnings_band ? `68%: ±${pct(e.earnings_band["68"])}, 95%: ±${pct(e.earnings_band["95"])}` : null}
      </KV>
    </Card>
  );
}
