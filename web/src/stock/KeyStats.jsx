import { paths, useData } from "../api.js";
import { Card, KV, Loading, Slot } from "../components/ui.jsx";
import { compactMoney, money, pct } from "../format.js";

// Fundamentals come from SEC filings; anything priced (market cap, P/E, yield) uses the live price
export default function KeyStats({ ticker, quote }) {
  const { data: s, error } = useData(paths.stats(ticker));
  const price = quote?.price;

  if (!s) {
    return (
      <Card title="Key stats">
        <Loading height={360} error={error} />
      </Card>
    );
  }
  const pe = price && s.eps_ttm > 0 ? price / s.eps_ttm : null;
  return (
    <Card title="Key stats">
      <KV label="Market cap" hint="Shares outstanding from the latest filing, times the live price">
        {price && s.shares ? compactMoney(price * s.shares) : null}
      </KV>
      <KV label="P/E (trailing 12 mo)">{pe ? pe.toFixed(1) : s.eps_ttm != null && s.eps_ttm <= 0 ? "n/m (loss)" : null}</KV>
      <KV label="P/E (forward)"><Slot>[needs estimates]</Slot></KV>
      <KV label="EPS (TTM, diluted)">{s.eps_ttm != null ? money(s.eps_ttm) : null}</KV>
      <KV label="Revenue (TTM)">{compactMoney(s.revenue_ttm)}</KV>
      <KV label="Profit margin">{pct(s.profit_margin)}</KV>
      <KV label="Dividend yield">{price && s.dps_ttm ? pct(s.dps_ttm / price, 2) : s.dps_ttm === null ? "None" : null}</KV>
      <KV label="52-week range">{s.low_52w != null ? `${money(s.low_52w)} to ${money(s.high_52w)}` : null}</KV>
      <KV label="Beta (5y monthly vs SPY)">{s.beta?.toFixed(2)}</KV>
      <KV label="Short interest"><Slot>[needs short-interest data]</Slot></KV>
      <KV label="Debt / equity">{s.debt_to_equity?.toFixed(2)}</KV>
    </Card>
  );
}
