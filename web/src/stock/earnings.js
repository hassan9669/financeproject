// The session that first trades on the next earnings release: the release day itself before the open, the session
// after it after the close. Finnhub writes the time as bmo/amc/dmh; the site's estimate writes it out in words.
export function earningsSession(earnings, analyst, sessions) {
  const cal = analyst?.next;
  const est = earnings?.next;
  const date = cal?.date ?? est?.date;
  if (!date) return null;
  const hour = cal?.date ? cal.hour : est?.timing === "after close" ? "amc" : est?.timing === "before open" ? "bmo" : null;
  const i = sessions.findIndex((s) => s >= date);
  if (i < 0) return null;
  return hour === "amc" ? (sessions[i] === date ? sessions[i + 1] ?? null : sessions[i]) : sessions[i];
}
