import { useEffect, useRef, useState } from "react";

// Motion is kept to a few moments that carry meaning: the stock header settling in once, numbers rolling to a new
// value, the forecast fan unfolding, and a crossfade between pages. Nothing animates on keyboard actions, sorting
// or toggles, and everything here steps straight to the end state for people who ask for reduced motion.

export const reducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const easeOutQuart = (k) => 1 - (1 - k) ** 4;

// A number that rolls to its new value instead of jumping: a longer roll up from just below on first show, a short
// one on each live update. Returns the value to display.
export function useRoll(value, { intro = 650, step = 320, start = 0.985 } = {}) {
  const [shown, setShown] = useState(() => (value == null || reducedMotion() ? value : value * start));
  const from = useRef(shown);
  const first = useRef(true);
  useEffect(() => {
    if (value == null) return undefined;
    if (reducedMotion() || from.current == null) {
      from.current = value;
      setShown(value);
      return undefined;
    }
    const a = from.current;
    const dur = first.current ? intro : step;
    first.current = false;
    const t0 = performance.now();
    let raf = 0;
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / dur);
      const v = a + (value - a) * easeOutQuart(k);
      from.current = v;
      setShown(v);
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, intro, step]);
  return shown;
}

// Wraps a DOM update in a View Transition where the browser has one, so pages crossfade instead of cutting.
export function withTransition(update) {
  if (typeof document === "undefined" || !document.startViewTransition || reducedMotion()) {
    update();
    return;
  }
  document.startViewTransition(update);
}

// True for the first `ms` after mount: lets a one-time entrance play on first show and never again.
export function useIntro(ms = 1500) {
  const [on, setOn] = useState(() => !reducedMotion());
  useEffect(() => {
    if (!on) return undefined;
    const t = setTimeout(() => setOn(false), ms);
    return () => clearTimeout(t);
  }, [on, ms]);
  return on;
}
