import { useEffect } from "react";
import NavBar from "./components/NavBar.jsx";
import Browse from "./pages/Browse.jsx";
import Home from "./pages/Home.jsx";
import { navigate, stockPath, useLocation } from "./router.js";
import StockPage from "./stock/StockPage.jsx";
import { useTheme } from "./theme.js";
import { useWatchlist } from "./watchlist.js";

const STOCK = /^\/stock\/([^/]+)(?:\/(ownership|sentiment))?\/?$/;

function NotFound() {
  return (
    <main className="wrap">
      <h1>Page not found</h1>
      <p className="muted">Search for a ticker above, or go back to the home page.</p>
    </main>
  );
}

export default function App() {
  const [theme, toggleTheme] = useTheme();
  const watchlist = useWatchlist();
  const { path, query } = useLocation();

  // old links looked like /?t=AAPL
  const legacy = path === "/" && query.get("t");
  useEffect(() => {
    if (legacy) navigate(stockPath(legacy.toUpperCase()));
  }, [legacy]);

  useEffect(() => {
    if (!path.startsWith("/stock/")) document.title = path === "/browse" ? "Browse stocks" : "Stock overview";
  }, [path]);

  const m = path.match(STOCK);
  let page;
  if (m) {
    const ticker = decodeURIComponent(m[1]).toUpperCase();
    page = <StockPage key={ticker} ticker={ticker} tab={m[2] ?? "overview"} theme={theme} watchlist={watchlist} />;
  } else if (path === "/") page = <Home theme={theme} />;
  else if (path === "/browse") page = <Browse theme={theme} />;
  else page = <NotFound />;

  return (
    <>
      <NavBar theme={theme} onToggleTheme={toggleTheme} watchlist={watchlist} />
      {page}
    </>
  );
}
