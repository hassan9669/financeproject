import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  light: {
    ink: "#001B2E", muted: "#47667F", line: "#CFCAD1", accent: "#5E4D9B", accent2: "#4E86B4", surface: "#FFFFFF",
    band68: "#B3CDE4", band95: "#E4EDF7", grid: "#E6ECF3", up: "#0B7A5B", down: "#C0392B",
  },
  dark: {
    ink: "#EEF3F9", muted: "#A9C2DA", line: "#1D3F58", accent: "#9389BD", accent2: "#5E97C6", surface: "#0D2A40",
    band68: "#2F5B7C", band95: "#112F46", grid: "#143550", up: "#34C08F", down: "#F0605A",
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
