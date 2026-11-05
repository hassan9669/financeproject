import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  light: {
    ink: "#0F1B2D", muted: "#52607A", line: "#D5DBE5", accent: "#1F5FD1", accent2: "#B9CDF2",
    band68: "#B9CDF2", band95: "#E6EEFC", grid: "#EDF1F6", up: "#0B7A5B", down: "#B93A0B",
  },
  dark: {
    ink: "#E7ECF4", muted: "#94A2BA", line: "#24324A", accent: "#5B8DEF", accent2: "#2A4370",
    band68: "#2A4370", band95: "#18263F", grid: "#172235", up: "#34C08F", down: "#F07A45",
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
