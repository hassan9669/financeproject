import { useCallback, useEffect, useState } from "react";
import { Link } from "../components/Link.jsx";
import NavBar from "../components/NavBar.jsx";
import SideNav, { useCollapsed } from "../components/SideNav.jsx";
import { useScrollReveal } from "../motion.js";
import { typing, useLocation } from "../router.js";
import { useTheme } from "../theme.js";
import { useWatchlist } from "../watchlist.js";
import About from "./About.jsx";
import { ActivityPage, EarningsPage } from "./Market.jsx";
import Browse from "./Browse.jsx";
import Home from "./Home.jsx";
import StockPage from "./StockPage.jsx";

const STOCK = /^\/stock\/([^/]+)(?:\/(financials|ownership|news))?\/?$/;
const TITLES = {
  "/": "Expected Move",
  "/browse": "Browse stocks",
  "/earnings": "Earnings, next 14 days",
  "/activity": "Insider buys and Congress trades",
  "/about": "About, sources and privacy",
};

function NotFound() {
  return (
    <main className="wrap lost">
      <h1 className="page-title">Page not found</h1>
      <p className="quote-dek">
        Nothing lives at this address. Search for a ticker above, or <Link to="/">go to the home page</Link>.
      </p>
    </main>
  );
}

function Footer() {
  return (
    <footer className="foot-in">
      <div className="foot">
        <span>Data: SEC EDGAR, US Treasury, House Clerk, GDELT Project</span>
        <Link to="/about">About, sources and privacy</Link>
      </div>
    </footer>
  );
}

export default function App() {
  const [theme, toggleTheme] = useTheme();
  const watchlist = useWatchlist();
  const { path } = useLocation();
  const [collapsed, setCollapsed] = useCollapsed();
  useScrollReveal();
  const [drawer, setDrawer] = useState(false);
  const closeDrawer = useCallback(() => setDrawer(false), []);

  useEffect(() => {
    if (!path.startsWith("/stock/")) document.title = TITLES[path] ?? "Page not found";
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
  } else if (path === "/") page = <Home watchlist={watchlist} theme={theme} />;
  else if (path === "/browse") page = <Browse />;
  else if (path === "/earnings") page = <EarningsPage />;
  else if (path === "/activity") page = <ActivityPage />;
  else if (path === "/about") page = <About />;
  else page = <NotFound />;

  return (
    <>
      <NavBar theme={theme} onToggleTheme={toggleTheme} menuOpen={!collapsed}
        onMenu={() => (window.matchMedia("(min-width: 900px)").matches ? setCollapsed(!collapsed) : setDrawer(true))} />
      <div className={`shell${collapsed ? " rail-collapsed" : ""}`}>
        <SideNav watchlist={watchlist} collapsed={collapsed} onCollapse={setCollapsed} open={drawer} onClose={closeDrawer} />
        <div className="layout-main">
          {page}
          <Footer />
        </div>
      </div>
    </>
  );
}
