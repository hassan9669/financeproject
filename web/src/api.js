import { useEffect, useState } from "react";
import { PUBLIC } from "./edition.js";

const API = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

export const TICKER = /^[A-Z][A-Z0-9.-]{0,9}$/;

// The hero's numbers go first; slow evidence panels must not hold a connection the hero is waiting for
const HIGH = /^\/(quote|bands|indices|profile)\//;
const LOW = /^\/(implied-move|analyst|stats|financials|segments|business|congress|holders|insiders|news|risk|risk-factors|regulatory|filing-tone|guidance|short|splits)\//;
const priority = (path) => (HIGH.test(path) ? "high" : LOW.test(path) ? "low" : "auto");

export async function getJSON(path, signal) {
  const res = await fetch(`${API}${path}`, { signal, priority: priority(path) });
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
  record: (t) => `/record/${enc(t)}`,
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
  // public edition only
  price: (t) => `/price/${enc(t)}`,
  outlook: (t) => `/outlook/${enc(t)}`,
  reports: "/market/reports",
  latestFilings: "/market/filings",
  insiderBuys: "/market/insiders",
  latestCongress: "/market/congress",
  yields: "/market/yields",
  family: (exchange, q, page) => `/market/family/${enc(exchange)}?q=${enc(q)}&page=${page}`,
};

// Responses kept in memory: a page seen before (or a link hovered) paints at once while a refresh runs behind it,
// and panels asking for the same path at the same moment share one request
const cache = new Map(); // path -> { data, at }
const inflight = new Map(); // path -> promise
const FRESH = 5 * 60_000;
const KEEP = 400;

function remember(path, data) {
  cache.delete(path);
  cache.set(path, { data, at: Date.now() });
  if (cache.size > KEEP) cache.delete(cache.keys().next().value);
}

function shared(path) {
  if (!inflight.has(path)) {
    const p = getJSON(path)
      .then((data) => (remember(path, data), data))
      .finally(() => inflight.delete(path));
    inflight.set(path, p);
  }
  return inflight.get(path);
}

const fresh = (path) => {
  const hit = cache.get(path);
  return hit && Date.now() - hit.at < FRESH ? hit : null;
};

/** Warm the cache for a path (no-op when it is fresh or already on its way). */
export function prefetch(path) {
  if (path && !fresh(path) && !inflight.has(path)) shared(path).catch(() => {});
}

// What a stock page asks for before anything is scrolled or clicked
const FIRST = PUBLIC ? ["price", "profile", "indices", "earnings"] : ["quote", "bands", "record", "indices", "profile", "earnings", "analyst"];
export function prefetchStock(ticker) {
  for (const k of FIRST) prefetch(paths[k](ticker));
}

/** Hovering or focusing any link to a stock page for 60ms starts loading that page. */
export function startPrefetch() {
  let timer = null;
  const on = (e) => {
    const a = e.target instanceof Element && e.target.closest('a[href^="/stock/"]');
    clearTimeout(timer);
    if (!a) return;
    const t = decodeURIComponent(a.getAttribute("href").split("/")[2] ?? "").toUpperCase();
    if (TICKER.test(t)) timer = setTimeout(() => prefetchStock(t), 60);
  };
  document.addEventListener("pointerover", on, { passive: true });
  document.addEventListener("focusin", on);
  document.addEventListener("touchstart", on, { passive: true });
}

/**
 * Fetch `path`, then refetch after `every` ms. `every` is a number (0 = fetch once) or a module-level function
 * of the latest data, so the poll can speed up while the market is open. Pauses while the tab is hidden.
 * The last good result stays on screen if a refresh fails; a new path starts from the cache, or blank.
 */
export function usePoll(path, every = 0) {
  const [state, setState] = useState(() => ({ path, data: cache.get(path)?.data ?? null, error: null }));
  // a new path paints from the cache in the same render instead of flashing blank
  if (state.path !== path && cache.has(path)) setState({ path, data: cache.get(path).data, error: null });

  useEffect(() => {
    if (!path) return undefined;
    let live = true;
    let timer = null;
    let last = cache.get(path)?.data ?? null;
    const delay = () => (typeof every === "function" ? every(last) : every);
    const schedule = () => {
      clearTimeout(timer);
      const ms = delay();
      if (ms > 0 && !document.hidden) timer = setTimeout(load, ms);
    };
    const load = () => {
      shared(path)
        .then((data) => {
          if (!live) return;
          last = data;
          setState({ path, data, error: null });
          schedule();
        })
        .catch((error) => {
          if (!live) return;
          setState((s) => (s.path === path && s.data ? { ...s, error } : { path, data: null, error }));
          schedule();
        });
    };
    const onVisible = () => {
      if (document.hidden) clearTimeout(timer);
      else if (delay() > 0) load(); // catch up on return
    };
    if (!(delay() === 0 && fresh(path))) load(); // fresh data is already on screen from the cache
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      live = false;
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
