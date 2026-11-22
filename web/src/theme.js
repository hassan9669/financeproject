import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  light: {
    ink: "#0F1B2D", muted: "#4E5A70", line: "#D9DFEA", accent: "#5B3DF0", accent2: "#A85A00", surface: "#FFFFFF",
    band68: "#D4CCFF", band95: "#EAE6FF", grid: "#E3E8F0", up: "#08704D", down: "#C42B45", bar: "#7D889C",
  },
  dark: {
    ink: "#E8EDF7", muted: "#9AA6BD", line: "#253049", accent: "#A594FF", accent2: "#F2A84B", surface: "#131B2E",
    band68: "#3A2F7A", band95: "#211C49", grid: "#18213A", up: "#3DD39C", down: "#FF6B7F", bar: "#7D889C",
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
