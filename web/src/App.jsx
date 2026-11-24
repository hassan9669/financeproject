import { useEffect } from "react";
import AlertWatcher from "./components/AlertWatcher.jsx";
import NavBar from "./components/NavBar.jsx";
import Browse from "./pages/Browse.jsx";
import Home from "./pages/Home.jsx";
import { EarningsPage, TopPage } from "./pages/Top.jsx";
import SideRail from "./components/SideRail.jsx";
import { Link } from "./components/Link.jsx";
import { navigate, stockPath, typing, useLocation } from "./router.js";
import StockPage from "./stock/StockPage.jsx";
import { useTheme } from "./theme.js";
import { useWatchlist } from "./watchlist.js";

const STOCK = /^\/stock\/([^/]+)(?:\/(financials|ownership|sentiment))?\/?$/;

function NotFound() {
  return (
    <main className="wrap">
      <h1 className="page-h">Page not found</h1>
      <p className="quote-dek">
        Nothing lives at this address. Search for a ticker above, or <Link to="/">go to the home page</Link>.
      </p>
    </main>
  );
}

export default function App() {
  const [theme, toggleTheme] = useTheme();
  const watchlist = useWatchlist();
  const { path, query } = useLocation();

  // old links looked like /?t=AAPL, and the most-traded list used to live at /browse#top
  const legacy = path === "/" && query.get("t");
  useEffect(() => {
    if (legacy) navigate(stockPath(legacy.toUpperCase()));
    else if (path === "/browse" && window.location.hash === "#top") navigate("/top");
  }, [legacy, path]);

  useEffect(() => {
    const titles = { "/browse": "Browse stocks", "/top": "Most traded today", "/earnings": "Earnings, next 7 days" };
    const home = { "/": "Expected Move" };
    if (!path.startsWith("/stock/")) document.title = titles[path] ?? home[path] ?? "Page not found";
  }, [path]);

  // "/" jumps to search from anywhere, unless you are already typing somewhere
  useEffect(() => {
    function onKey(e) {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || typing(e.target)) return;
      const box = document.querySelector(".search input");
      if (!box) return;
      e.preventDefault();
      box.focus();
      box.select();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const m = path.match(STOCK);
  let page;
  if (m) {
    const ticker = decodeURIComponent(m[1]).toUpperCase();
    page = <StockPage key={ticker} ticker={ticker} tab={m[2] ?? "overview"} theme={theme} watchlist={watchlist} />;
  } else if (path === "/") page = <Home theme={theme} watchlist={watchlist} />;
  else if (path === "/browse") page = <Browse theme={theme} />;
  else if (path === "/top") page = <TopPage />;
  else if (path === "/earnings") page = <EarningsPage />;
  else page = <NotFound />;

  return (
    <>
      <NavBar theme={theme} onToggleTheme={toggleTheme} watchlist={watchlist} />
      <div className="layout">
        <SideRail watchlist={watchlist} />
        <div className="layout-main">{page}</div>
      </div>
      <AlertWatcher />
    </>
  );
}
