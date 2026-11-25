import { useEffect, useState } from "react";

const API = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

export const TICKER = /^[A-Z][A-Z0-9.-]{0,9}$/;

export async function getJSON(path, signal) {
  const res = await fetch(`${API}${path}`, { signal });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return body;
}

const enc = encodeURIComponent;
export const paths = {
  quote: (t) => `/quote/${enc(t)}`,
  history: (t, range) => `/history/${enc(t)}?range=${range}`,
  bands: (t) => `/bands/${enc(t)}`,
  profile: (t) => `/profile/${enc(t)}`,
  business: (t) => `/business/${enc(t)}`,
  segments: (t) => `/segments/${enc(t)}`,
  guidance: (t) => `/guidance/${enc(t)}`,
  regulatory: (t) => `/regulatory/${enc(t)}`,
  filingTone: (t) => `/filing-tone/${enc(t)}`,
  indices: (t) => `/indices/${enc(t)}`,
  stats: (t) => `/stats/${enc(t)}`,
  short: (t) => `/short/${enc(t)}`,
  analyst: (t) => `/analyst/${enc(t)}`,
  impliedMove: (t) => `/implied-move/${enc(t)}`,
  congress: (t) => `/congress/${enc(t)}`,
  holders: (t) => `/holders/${enc(t)}`,
  financials: (t) => `/financials/${enc(t)}`,
  risk: (t) => `/risk/${enc(t)}`,
  riskFactors: (t) => `/risk-factors/${enc(t)}`,
  earnings: (t) => `/earnings/${enc(t)}`,
  filings: (t) => `/filings/${enc(t)}`,
  insiders: (t, window) => `/insiders/${enc(t)}?window=${window}`,
  news: (t) => `/news/${enc(t)}`,
  search: (q) => `/search?q=${enc(q)}`,
  marketTop: "/market/top",
  splits: (t) => `/splits/${enc(t)}`,
  watchlist: (tickers) => (tickers.length ? `/watchlist?tickers=${tickers.map(enc).join(",")}` : null),
  marketEarnings: "/market/earnings",
  marketNews: "/market/news",
  movers: (exchange) => `/market/movers?exchange=${enc(exchange)}`,
  allMovers: "/market/movers",
  marketIndices: "/market/indices",
  indexMovers: (index) => `/market/movers?index=${enc(index)}`,
  members: (index) => `/market/members?index=${enc(index)}`,
  composite: (range, index = "Nasdaq") => `/market/composite?range=${range}&index=${enc(index)}`,
  family: (exchange, q, page) => `/market/family/${enc(exchange)}?q=${enc(q)}&page=${page}`,
};

/**
 * Fetch `path`, then refetch after `every` ms. `every` is a number (0 = fetch once) or a module-level function
 * of the latest data, so the poll can speed up while the market is open. Pauses while the tab is hidden.
 * The last good result stays on screen if a refresh fails; a new path starts blank.
 */
export function usePoll(path, every = 0) {
  const [state, setState] = useState({ path: null, data: null, error: null });

  useEffect(() => {
    if (!path) return undefined;
    let ctrl = null;
    let timer = null;
    let last = null;
    const delay = () => (typeof every === "function" ? every(last) : every);
    const schedule = () => {
      clearTimeout(timer);
      const ms = delay();
      if (ms > 0 && !document.hidden) timer = setTimeout(load, ms);
    };
    const load = () => {
      ctrl?.abort();
      ctrl = new AbortController();
      getJSON(path, ctrl.signal)
        .then((data) => {
          last = data;
          setState({ path, data, error: null });
          schedule();
        })
        .catch((error) => {
          if (error.name === "AbortError") return;
          setState((s) => (s.path === path && s.data ? { ...s, error } : { path, data: null, error }));
          schedule();
        });
    };
    const onVisible = () => {
      if (document.hidden) clearTimeout(timer);
      else if (delay() > 0) load(); // catch up on return
    };
    load();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      ctrl?.abort();
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [path, every]);

  const current = state.path === path;
  return {
    data: current ? state.data : null,
    error: current ? state.error : null,
    loading: !!path && !current,
  };
}

// Data that changes rarely: fetch once per path
export const useData = (path) => usePoll(path, 0);

// While the market is open, refresh every 5s (the backend caches each ticker for 2s, so viewers share calls);
// otherwise every 30s, which still catches after-hours and pre-market trades
export const quoteEvery = (q) => (q?.status === "open" ? 5_000 : 30_000);
export const marketEvery = () => 30_000;

/**
 * Per-stock rows (price, expected move, next earnings, earnings-day band) for a list page, from the same endpoint as
 * the watchlist: up to 50 tickers in two calls of 25. Returns a Map by ticker, filled in as the calls land.
 */
export function useStockRows(tickers) {
  const a = useData(paths.watchlist(tickers.slice(0, 25)));
  const b = useData(paths.watchlist(tickers.slice(25, 50)));
  const rows = new Map();
  for (const r of [...(a.data?.rows ?? []), ...(b.data?.rows ?? [])]) rows.set(r.ticker, r);
  return { rows, loading: a.loading || b.loading };
}
