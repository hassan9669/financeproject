// The stock's seal: a guilloche rosette like the one engraved on a share certificate, drawn from the stock itself.
// The ticker picks the petal count and phase, so every stock has its own seal; the expected move sets how deep the
// petals swing, so a calm stock prints a tight, round seal and a volatile one a deep, spiky one. It is decoration
// with a meaning, so it is hidden from screen readers (the move is stated in words beside it).

function hash(s) {
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return h >>> 0;
}

function ring(r0, amp, k, phase, steps = 540) {
  let d = "";
  for (let i = 0; i <= steps; i++) {
    const t = (i / steps) * Math.PI * 2;
    const r = r0 + amp * Math.sin(k * t + phase);
    d += `${i ? "L" : "M"}${(r * Math.cos(t)).toFixed(2)} ${(r * Math.sin(t)).toFixed(2)}`;
  }
  return d + "Z";
}

// `mini`: the wordmark's seal, a few heavier rings and no ticker, so it still reads as a seal at 24px
export default function Seal({ ticker, move, size = 260, className = "", mini = false }) {
  const h = hash(ticker);
  const k = 7 + (h % 6); // 7 to 12 petals
  const phase = ((h >> 8) % 360) * (Math.PI / 180);
  // a 1% daily move swings the petals 11 units, 4% or more swings them 26
  const depth = move == null ? 12 : 6 + Math.min(20, Math.max(0, move * 100 * 5));
  const outer = Array.from({ length: mini ? 2 : 9 }, (_, i) => ring(100 + i * (mini ? 8 : 1.6), depth * 0.55, k * 2, phase + i * 0.11, mini ? 180 : 540));
  const inner = Array.from({ length: mini ? 2 : 7 }, (_, i) => ring(58 + i * (mini ? 12 : 2.2), depth, k, phase + i * 0.2, mini ? 180 : 540));
  if (mini) {
    return (
      <svg className={`seal mini ${className}`} width={size} height={size} viewBox="-130 -130 260 260" aria-hidden="true">
        <circle r="124" className="seal-line" />
        {outer.map((d, i) => <path key={`o${i}`} d={d} className="seal-line" />)}
        {inner.map((d, i) => <path key={`i${i}`} d={d} className="seal-line signal-line" />)}
        <circle r="30" className="seal-dot" />
      </svg>
    );
  }
  return (
    <svg className={`seal ${className}`} width={size} height={size} viewBox="-130 -130 260 260" aria-hidden="true">
      <circle r="126" className="seal-line" />
      <circle r="121" className="seal-line" />
      {outer.map((d, i) => <path key={`o${i}`} d={d} pathLength="1" className="seal-line" />)}
      {inner.map((d, i) => <path key={`i${i}`} d={d} pathLength="1" className="seal-line signal-line" />)}
      <circle r="40" className="seal-line" />
      <circle r="37" className="seal-fill" />
      <text className="seal-text" textAnchor="middle" dominantBaseline="central" fontSize={ticker.length > 4 ? 15 : 19}>
        {ticker}
      </text>
    </svg>
  );
}
