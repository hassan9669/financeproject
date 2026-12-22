import { useEffect, useRef, useState } from "react";

// Motion is kept to a few moments that carry meaning: the stock header settling in once, numbers rolling to a new
// value, the forecast fan unfolding, and a crossfade between pages. Nothing animates on keyboard actions, sorting
// or toggles, and everything here steps straight to the end state for people who ask for reduced motion.

const reducedMotion = () =>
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

// Panels rise into place as they enter the window: each one fades up 16px, a short stagger between those arriving
// together. Content is visible by default; this only hides what is still below the fold or about to be revealed,
// and a safety timer reveals anything the observer missed.
const REVEAL = ".sheet, .tile-row, .index-tile, .quote-figs .figures > div, .page-tabs, .hero-in > *";

export function useScrollReveal() {
  useEffect(() => {
    if (reducedMotion() || !("IntersectionObserver" in window)) return undefined;
    const seen = new WeakSet();
    const io = new IntersectionObserver(
      (entries) => {
        let i = 0;
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          const el = e.target;
          el.style.transitionDelay = `${Math.min(i++, 6) * 70}ms`;
          el.classList.add("revealed");
          io.unobserve(el);
          setTimeout(() => (el.style.transitionDelay = ""), 1400);
        }
      },
      { rootMargin: "0px 0px -6% 0px", threshold: 0.06 },
    );
    const scan = () => {
      for (const el of document.querySelectorAll(REVEAL)) {
        if (seen.has(el)) continue;
        seen.add(el);
        // already on screen: hiding it now would blink it off and on
        if (el.getBoundingClientRect().top < window.innerHeight) continue;
        el.classList.add("reveal");
        io.observe(el);
        setTimeout(() => el.classList.add("revealed"), 2600);
      }
    };
    scan();
    const mo = new MutationObserver(scan);
    mo.observe(document.body, { childList: true, subtree: true });
    return () => {
      io.disconnect();
      mo.disconnect();
    };
  }, []);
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
