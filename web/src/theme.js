import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  // Certificate inks: accent is forecast blue (price line, bands); up/down are the market's green and red; s1-s3 are
  // the factual series (engraving blue, certificate violet, light violet); bad is amber. Mirrors theme.css.
  light: {
    ink: "#14224F", muted: "#535D7E", line: "#D2D6DE", accent: "#2456E8", surface: "#FBFBF8", grid: "#E2E5EC",
    band68: "#9DB6FA", band95: "#D5DFFA", up: "#047048", down: "#C40F2C",
    s1: "#14224F", s2: "#6B3FD1", s3: "#B9A6F0", bad: "#A65800", bar: "#6B3FD1",
  },
  dark: {
    ink: "#F1F3F6", muted: "#A3AAB6", line: "#2C323C", accent: "#5C9BFF", surface: "#191D23", grid: "#232830",
    band68: "#2A55B8", band95: "#1A2C55", up: "#2FD98A", down: "#FF5C70",
    s1: "#F1F3F6", s2: "#A98BFF", s3: "#5A4A9C", bad: "#FFB020", bar: "#A98BFF",
  },
};

function read() {
  try {
    const t = localStorage.getItem("theme");
    if (t === "light" || t === "dark") return t;
  } catch {
    // storage blocked: fall through to the system setting
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function useTheme() {
  const [theme, setTheme] = useState(read);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  function toggle() {
    const next = theme === "dark" ? "light" : "dark";
    try {
      localStorage.setItem("theme", next);
    } catch {
      // not persisted, still applies for this visit
    }
    setTheme(next);
  }
  return [theme, toggle];
}
