// How unusual a move is, measured in the stock's own expected moves. `record` is /record/{ticker}: the last 250
// sessions, each with its move (r) and the 68% half-width forecast the evening before (h68), both log returns.

export const LOW = 0.02; // research/volatility/odds_calibration.py: below 2 in 100 the shares run a little low

const share = (days, u) => days.filter((d) => Math.abs(d.r) >= u * d.h68).length / days.length;

export const per100 = (p) => (p < LOW ? "fewer than 2 in 100" : `${Math.round(p * 100)} in 100`);

// Log half-width of a price range that is symmetric in logs
export const halfWidth = ([lo, hi]) => Math.log(hi / lo) / 2;

/** One plain sentence on the size of the session's move, or null when nothing fair can be said. */
export function verdict(q, bands, record, earningsDay) {
  if (!q?.prev_close || !record || earningsDay) return null;
  const live = bands?.sessions?.[0] === q.session;
  const own = record.days.find((d) => d.d === q.session);
  const h = live ? halfWidth(bands["1d"]["68"]) : own?.h68;
  const before = record.days.filter((d) => d.d < q.session);
  if (!h || before.length < 60) return null;
  const p = share(before, Math.abs(Math.log(q.price / q.prev_close)) / h);
  const far = q.status === "open" ? " so far" : "";
  if (p > 0.6) return `Quiet${far}: ${per100(p)} days move more`;
  if (p > 0.2) return `Ordinary${far}: ${per100(p)} days move more`;
  if (p > 0.05) return `Big for this stock${far}: only ${per100(p)} days move more`;
  return `Rare for this stock${far}: ${per100(p)} days move more`;
}

/** Chance of closing at or beyond `target`, from `base`, when the move to come has half-width h. */
export function oddsBeyond(days, base, target, h) {
  return share(days, Math.abs(Math.log(target / base)) / h) / 2;
}

// research/program/live_odds.py: minutes since the open, then a and b. The rest of the day holds a + b * z^2 of a whole
// day's variance, where z is the move so far in expected moves. Fitted on 2018-2021, checked on 2022 to June 2025.
const REST = [
  [5, 0.5804, 0.1512], [30, 0.4351, 0.1006], [60, 0.3525, 0.0784], [120, 0.2533, 0.0515], [180, 0.1893, 0.0321],
  [240, 0.1387, 0.0297], [300, 0.0885, 0.022], [360, 0.039, 0.0116], [380, 0.0183, 0.006], [390, 0, 0],
];

/** Half-width of the move still to come before today's close, or null when the session is not trading. */
export function restOfDay(q, h, now = Date.now()) {
  if (q?.status !== "open" || !q.prev_close || !q.opens) return null;
  const [open, close] = [Date.parse(q.opens), Date.parse(q.closes)];
  const m = Math.max(5, ((now - open) / (close - open)) * 390); // an early close runs the same day in less time
  if (!(m < 389)) return null;
  const i = REST.findIndex(([t]) => t > m);
  const [lo, hi] = [REST[i - 1], REST[i]];
  const mix = (k) => lo[k] + ((hi[k] - lo[k]) * (m - lo[0])) / (hi[0] - lo[0]);
  const z = Math.log(q.price / q.prev_close) / h;
  return h * Math.sqrt(mix(1) + mix(2) * Math.min(z * z, 9));
}

/** `n` equally likely closes, lowest first: the middle of each slice of the stock's own past moves, both ways. */
export function likelyCloses(days, base, h, n = 20) {
  const u = days.map((d) => Math.abs(d.r) / d.h68).sort((a, b) => a - b);
  return Array.from({ length: n }, (_, i) => {
    const q = 2 * ((i + 0.5) / n) - 1; // -1 to 1: far below, unchanged, far above
    const at = Math.abs(q) * (u.length - 1);
    const lo = Math.floor(at);
    const size = u[lo] + (u[Math.min(lo + 1, u.length - 1)] - u[lo]) * (at - lo);
    return base * Math.exp(Math.sign(q) * size * h);
  });
}
