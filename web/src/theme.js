import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  // accent is the forecast's electric blue (price line, bands); up/down are the market's green and red; s1-s3 are
  // the factual series (ink, violet, light violet); bad is amber
  light: {
    ink: "#0E1424", muted: "#4F5870", line: "#D9DFEB", accent: "#0B4FFF", surface: "#FFFFFF", grid: "#E4E9F2",
    band68: "#A9C3FF", band95: "#D6E3FF", up: "#007A4B", down: "#D9102B",
    s1: "#0E1424", s2: "#7A3CFF", s3: "#BBA5FF", bad: "#A65800", bar: "#7A3CFF",
  },
  dark: {
    ink: "#EEF2FA", muted: "#A9B3C7", line: "#2A3550", accent: "#5C9BFF", surface: "#141B2E", grid: "#1A2238",
    band68: "#1E46A8", band95: "#142A63", up: "#1FE08F", down: "#FF4D63",
    s1: "#EEF2FA", s2: "#A57CFF", s3: "#5B4A9C", bad: "#FFB020", bar: "#A57CFF",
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
