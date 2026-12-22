import { earningsSession } from "./earnings.js";

export const weekday = (d) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", weekday: "long" });

// The model's one-day forecast for the session it covers: the 68% half-width as a share of the range's middle
export function forecast(q, bands) {
  const b = bands["1d"];
  const [lo68, hi68] = b["68"];
  const [lo95, hi95] = b["95"];
  const session = bands.sessions[0];
  return { lo68, hi68, lo95, hi95, session, today: session === q.session, move: (hi68 - lo68) / 2 / ((hi68 + lo68) / 2) };
}

// On an earnings reaction day the ordinary band covers about half of moves; the band from the stock's own last 8
// earnings moves (multipliers calibrated in research/earnings/band_calibration.py) is the forecast shown instead
export function earningsForecast(f, q, earnings, analyst, sessions) {
  const band = earnings?.earnings_band;
  if (!f || !band || earningsSession(earnings, analyst, sessions) !== f.session) return f;
  const mid = (f.lo68 + f.hi68) / 2;
  return {
    ...f,
    earnings: true,
    events: band.events,
    move: band["68"],
    lo68: mid * (1 - band["68"]), hi68: mid * (1 + band["68"]),
    lo95: mid * (1 - band["95"]), hi95: mid * (1 + band["95"]),
    ordinary: f.move,
  };
}
