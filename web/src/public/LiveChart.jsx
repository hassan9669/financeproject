import { useEffect, useRef, useState } from "react";
import { Card } from "../components/ui.jsx";

const KEY = "live-charts";
const read = () => {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
};

// TradingView's own names for the exchanges the SEC lists
const EXCHANGE = { NYSE: "NYSE", Nasdaq: "NASDAQ", CBOE: "CBOE" };
export const liveSymbol = (ticker, exchange, fund) =>
  `${fund && exchange === "NYSE" ? "AMEX" : EXCHANGE[exchange] ?? "OTC"}:${ticker.replace("-", ".")}`;

function Widget({ symbols, theme }) {
  const box = useRef(null);
  const key = JSON.stringify(symbols);
  useEffect(() => {
    const root = box.current;
    root.replaceChildren();
    const inner = document.createElement("div");
    inner.className = "tradingview-widget-container__widget";
    const script = document.createElement("script");
    script.src = "https://s3.tradingview.com/external-embedding/embed-widget-symbol-overview.js";
    script.async = true;
    script.textContent = JSON.stringify({
      symbols: JSON.parse(key).map(([name, symbol]) => [name, `${symbol}|1D`]),
      chartOnly: false, width: "100%", height: 420, locale: "en", colorTheme: theme, isTransparent: true, autosize: false,
      showVolume: false, hideDateRanges: false, scalePosition: "right", scaleMode: "Normal", chartType: "area",
      dateRanges: ["1d|1", "1m|30", "3m|60", "12m|1D", "60m|1W"],
    });
    root.append(inner, script);
    return () => root.replaceChildren();
  }, [key, theme]);
  return <div className="tradingview-widget-container live-box" ref={box} />;
}

// Live prices come from TradingView, in its own frame and only once asked for: until then nothing is sent to it
export default function LiveChart({ title = "Live price", symbols, theme }) {
  const [on, setOn] = useState(read);
  const set = (v) => {
    setOn(v);
    try {
      localStorage.setItem(KEY, v ? "1" : "0");
    } catch {
      // kept for this visit only
    }
  };
  return (
    <Card title={title} className="sheet sheet-gap"
      action={on && <button type="button" className="ghost" onClick={() => set(false)}>Hide</button>}>
      {on ? (
        <>
          <Widget symbols={symbols} theme={theme} />
          <p className="live-credit muted">
            <a href="https://www.tradingview.com/" rel="noopener nofollow noreferrer" target="_blank">Track all markets on TradingView</a>
          </p>
        </>
      ) : (
        <div className="live-ask">
          <button type="button" className="ghost" aria-pressed="true" onClick={() => set(true)}>Show live chart</button>
          <p className="muted small">From TradingView, which can see your visit once the chart loads.</p>
        </div>
      )}
    </Card>
  );
}
