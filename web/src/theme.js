import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  light: {
    ink: "#041421", muted: "#4E6366", line: "#D0D6D6", accent: "#4C7273", accent2: "#BCD8D3",
    band68: "#BCD8D3", band95: "#E2EEEC", grid: "#E8EEEE", up: "#0B7A5B", down: "#B93A0B",
  },
  dark: {
    ink: "#E8EDED", muted: "#A4B8B8", line: "#12404A", accent: "#86B9B0", accent2: "#2B5257",
    band68: "#2B5257", band95: "#0B3540", grid: "#0A3440", up: "#34C08F", down: "#F07A45",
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
