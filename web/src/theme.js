import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  light: {
    ink: "#18181B", muted: "#5D5D66", line: "#E1E1DD", accent: "#2E5FD9", accent2: "#B45F06", surface: "#FFFFFF",
    band68: "#D6E0F7", band95: "#ECF0FA", grid: "#EBEBE7", up: "#087350", down: "#C8303A", bar: "#8A8A93",
  },
  dark: {
    ink: "#EDEDF0", muted: "#A0A0AB", line: "#2E2E33", accent: "#7AA2FF", accent2: "#E9A04B", surface: "#1A1A1D",
    band68: "#24345C", band95: "#1A2238", grid: "#202024", up: "#3CC48F", down: "#F2646C", bar: "#8A8A93",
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
