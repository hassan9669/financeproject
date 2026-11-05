import { useState } from "react";
import { ComposedChart, Line, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";

const API = "http://127.0.0.1:8000";

function Row({ label, range }) {
  if (!range) return null;
  return (
    <tr>
      <td>{label}</td>
      <td>${range[0].toFixed(2)}</td>
      <td>${range[1].toFixed(2)}</td>
    </tr>
  );
}

// The next n weekdays after a date like "2026-11-04" (holidays are ignored)
function nextWeekdays(dateStr, n) {
  const d = new Date(dateStr + "T00:00:00Z");
  const out = [];
  while (out.length < n) {
    d.setUTCDate(d.getUTCDate() + 1);
    if (d.getUTCDay() !== 0 && d.getUTCDay() !== 6) out.push(d.toISOString().slice(0, 10));
  }
  return out;
}

// A shaded band is drawn as two stacked areas: an invisible one up to the low, then a coloured one for the width
function band(b) {
  return {
    base95: b["95"][0], band95: b["95"][1] - b["95"][0],
    base68: b["68"][0], band68: b["68"][1] - b["68"][0],
  };
}

const EMPTY = { base95: null, band95: null, base68: null, band68: null };

function buildRows(history, bands) {
  const rows = history.points.map((p) => ({ date: p.date, close: p.close }));
  const last = rows[rows.length - 1];
  // today: the band starts as a single point at the last close
  Object.assign(last, { base95: last.close, band95: 0, base68: last.close, band68: 0 });
  nextWeekdays(last.date, 5).forEach((date, i) => {
    if (i === 0) rows.push({ date, ...band(bands["1d"]) });          // the 1-day range
    else if (i === 4) rows.push({ date, ...band(bands["5d"]) });     // the 5-day range
    else rows.push({ date, ...EMPTY });                              // days in between: drawn as a straight line
  });
  return rows;
}

function PriceChart({ rows }) {
  const lows = rows.flatMap((r) => [r.close, r.base95]).filter((v) => v != null);
  const highs = rows.flatMap((r) => [r.close, r.base95 != null ? r.base95 + r.band95 : null]).filter((v) => v != null);
  const domain = [Math.floor(Math.min(...lows) * 0.99), Math.ceil(Math.max(...highs) * 1.01)];
  return (
    <ResponsiveContainer width="100%" height={320}>
      <ComposedChart data={rows}>
        <XAxis dataKey="date" tickFormatter={(d) => d.slice(5)} minTickGap={40} />
        <YAxis domain={domain} width={50} allowDataOverflow />
        <Tooltip
          content={({ active, payload, label }) => {
            if (!active || !payload?.length) return null;
            const row = payload[0].payload;
            return (
              <div style={{ background: "#fff", border: "1px solid #ccc", padding: 6 }}>
                {label}
                {row.close != null && <div>${row.close}</div>}
              </div>
            );
          }}
        />
        <Area dataKey="base95" stackId="a" stroke="none" fill="transparent" connectNulls isAnimationActive={false} />
        <Area dataKey="band95" stackId="a" stroke="none" fill="#cfe0ff" connectNulls isAnimationActive={false} />
        <Area dataKey="base68" stackId="b" stroke="none" fill="transparent" connectNulls isAnimationActive={false} />
        <Area dataKey="band68" stackId="b" stroke="none" fill="#8fb4ff" connectNulls isAnimationActive={false} />
        <Line dataKey="close" stroke="#111" dot={false} strokeWidth={2} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export default function App() {
  const [ticker, setTicker] = useState("AAPL");
  const [bands, setBands] = useState(null);
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function lookup() {
    setLoading(true);
    setError("");
    setBands(null);
    setRows(null);
    const t = ticker.trim().toUpperCase();
    try {
      // ask both endpoints at the same time instead of one after the other
      const [bRes, hRes] = await Promise.all([fetch(`${API}/bands/${t}`), fetch(`${API}/history/${t}`)]);
      for (const res of [bRes, hRes]) {
        if (!res.ok) {
          const body = await res.json();
          throw new Error(body.detail || "Something went wrong");
        }
      }
      const b = await bRes.json();
      const h = await hRes.json();
      setBands(b);
      setRows(buildRows(h, b));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ maxWidth: 720, margin: "40px auto", fontFamily: "sans-serif" }}>
      <h1>Expected move</h1>
      <input
        value={ticker}
        onChange={(e) => setTicker(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && lookup()}
      />
      <button onClick={lookup} disabled={loading}>
        {loading ? "Loading..." : "Look up"}
      </button>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      {bands && rows && (
        <>
          <h2>
            {bands.ticker} ${bands.price} <small>as of {bands.as_of}</small>
          </h2>
          <PriceChart rows={rows} />
          <p style={{ fontSize: 13, color: "#555" }}>
            Dark band: 68% range. Light band: 95% range. The ranges are computed for 1 day and 5 days ahead;
            the days in between are drawn as a straight line.
          </p>
          <table>
            <thead>
              <tr><th></th><th>Low</th><th>High</th></tr>
            </thead>
            <tbody>
              <Row label="Tomorrow, 68%" range={bands["1d"]["68"]} />
              <Row label="Tomorrow, 95%" range={bands["1d"]["95"]} />
              <Row label="Next 5 days, 68%" range={bands["5d"]["68"]} />
              <Row label="Next 5 days, 95%" range={bands["5d"]["95"]} />
            </tbody>
          </table>
          <p>
            Based on past behavior, the price lands inside the 68% range about 2 days out of 3, and inside
            the 95% range about 19 days out of 20. This shows how big a move is likely, not which direction.
          </p>
        </>
      )}
    </div>
  );
}