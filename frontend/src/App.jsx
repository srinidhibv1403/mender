import { lazy, Suspense, useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import Lenis from "lenis";
import { Footer, GlobalNav } from "./components/Shell.jsx";
import { HfecProvider } from "./lib/hfec.jsx";
import Home from "./pages/Home.jsx";
import legacyGlobal from "./styles/legacy/global.css?url";
import legacyPages from "./styles/legacy/pages.css?url";

const Dashboard = lazy(() => import("./pages/Dashboard.jsx"));
const HowItWorks = lazy(() => import("./pages/HowItWorks.jsx"));
const Results = lazy(() => import("./pages/Results.jsx"));
const Technical = lazy(() => import("./pages/Technical.jsx"));
const About = lazy(() => import("./pages/About.jsx"));

/* Pages not yet moved to the new design keep their old stylesheet, loaded only while they are shown. */
function Legacy({ children }) {
  useEffect(() => {
    const links = [legacyGlobal, legacyPages].map((href) => {
      const l = document.createElement("link");
      l.rel = "stylesheet"; l.href = href;
      document.head.appendChild(l);
      return l;
    });
    return () => links.forEach((l) => l.remove());
  }, []);
  return children;
}

function useSmoothScroll(enabled) {
  useEffect(() => {
    if (!enabled || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const lenis = new Lenis({ lerp: 0.1, smoothWheel: true });
    let raf;
    const loop = (t) => { lenis.raf(t); raf = requestAnimationFrame(loop); };
    raf = requestAnimationFrame(loop);
    window.__lenis = lenis;
    return () => { cancelAnimationFrame(raf); lenis.destroy(); window.__lenis = null; };
  }, [enabled]);
}

const TITLES = {
  "/": "Mender · Every frame, on time", "/demo": "Dashboard · Mender", "/how-it-works": "How it works · Mender",
  "/results": "Results · Mender", "/technical": "Technical · Mender", "/about": "About · Mender",
};

export default function App() {
  const { pathname, hash } = useLocation();
  const app = pathname === "/demo";
  useSmoothScroll(!app);
  useEffect(() => {
    if (!hash) { window.__lenis ? window.__lenis.scrollTo(0, { immediate: true }) : window.scrollTo(0, 0); }
    document.title = TITLES[pathname] || "Mender";
  }, [pathname, hash]);
  return (
    <HfecProvider>
      <a href="#content" className="visually-hidden">Skip to content</a>
      {!app && <GlobalNav />}
      <div id="content">
        <Suspense fallback={<div style={{ minHeight: "100vh" }} />}>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/demo" element={<Dashboard />} />
            <Route path="/how-it-works" element={<Legacy><HowItWorks /></Legacy>} />
            <Route path="/results" element={<Legacy><Results /></Legacy>} />
            <Route path="/technical" element={<Legacy><Technical /></Legacy>} />
            <Route path="/about" element={<Legacy><About /></Legacy>} />
            <Route path="*" element={<Home />} />
          </Routes>
        </Suspense>
      </div>
      {!app && <Footer />}
    </HfecProvider>
  );
}
