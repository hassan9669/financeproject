import { useSyncExternalStore } from "react";
import { flushSync } from "react-dom";
import { withTransition } from "./motion.js";

// A tiny client-side router: the URL is the state, history.pushState changes it, popstate brings it back.

const listeners = new Set();
const notify = () => listeners.forEach((l) => l());
window.addEventListener("popstate", notify);

function subscribe(l) {
  listeners.add(l);
  return () => listeners.delete(l);
}

export function navigate(to) {
  if (to === window.location.pathname + window.location.search + window.location.hash) return;
  // the new page renders inside the transition callback, so the browser can crossfade old and new
  withTransition(() => {
    window.history.pushState(null, "", to);
    window.scrollTo({ top: 0 });
    flushSync(notify);
  });
}

export function useLocation() {
  const href = useSyncExternalStore(subscribe, () => window.location.pathname + window.location.search);
  const url = new URL(href, window.location.origin);
  return { path: url.pathname, query: url.searchParams };
}

export const stockPath = (ticker, tab = "") => `/stock/${encodeURIComponent(ticker)}${tab ? `/${tab}` : ""}`;

// True when a key press belongs to a text field, so page-level shortcuts stay out of the way
export const typing = (el) =>
  el instanceof HTMLElement && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
