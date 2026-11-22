import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  light: {
    ink: "#33302E", muted: "#66605B", line: "#DCCBBB", accent: "#0D7680", accent2: "#C4762B", surface: "#FFF8F1",
    band68: "#EFC7AA", band95: "#F8DFCB", grid: "#EDDCCB", up: "#0D7680", down: "#990F3D", bar: "#8C7E72",
  },
  dark: {
    ink: "#F3E9DF", muted: "#BCAE9F", line: "#433A33", accent: "#4DB6BC", accent2: "#E3A35F", surface: "#26221F",
    band68: "#7D5B43", band95: "#45362B", grid: "#2E2723", up: "#4DB6BC", down: "#DB5874", bar: "#9A8C7F",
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
