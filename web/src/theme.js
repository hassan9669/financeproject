import { useEffect, useState } from "react";

// Mirrors theme.css for recharts, which takes colours as SVG attributes
export const PALETTE = {
  // accent is the forecast's steel blue (price line, bands); up/down are the market's green and red; s1-s3 are the
  // greys for factual series; bad is amber
  light: {
    ink: "#1C2128", muted: "#545C68", line: "#D8DCE2", accent: "#2F5D8C", surface: "#FFFFFF", grid: "#E4E7EB",
    band68: "#BFD1E6", band95: "#DCE6F1", up: "#0E7A4F", down: "#C0392B",
    s1: "#1C2128", s2: "#7B828C", s3: "#B9BFC7", bad: "#9A5B00", bar: "#7B828C",
  },
  dark: {
    ink: "#E6E8EB", muted: "#AAB1BB", line: "#363C46", accent: "#8DB4E2", surface: "#1F2329", grid: "#252A31",
    band68: "#34557A", band95: "#243A54", up: "#45C98F", down: "#F27B70",
    s1: "#E6E8EB", s2: "#959CA6", s3: "#555D68", bad: "#E8A94A", bar: "#959CA6",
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
