import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  // accent is the forecast red (price line, bands); s1-s3 are the greys for factual series; bad is amber
  light: {
    ink: "#111111", muted: "#5B5B57", line: "#D9D9D4", accent: "#C8102E", surface: "#FFFFFF", grid: "#E6E6E2",
    band68: "#EFB3BC", band95: "#F8DDE1", s1: "#111111", s2: "#7A7A75", s3: "#BDBDB7", bad: "#9A4F00", bar: "#7A7A75",
  },
  dark: {
    ink: "#EDEDEA", muted: "#A3A39E", line: "#2C2C2B", accent: "#FF4D5E", surface: "#161616", grid: "#1E1E1D",
    band68: "#5C1A24", band95: "#2E1015", s1: "#EDEDEA", s2: "#8F8F8A", s3: "#4A4A47", bad: "#F2A84B", bar: "#8F8F8A",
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
