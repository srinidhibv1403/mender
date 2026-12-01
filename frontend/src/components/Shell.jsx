import { createElement, useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { useHfec } from "../lib/hfec.jsx";

export const REPORT_PDF = "/report/NP_AAT_Report_Hybrid_FEC_ARQ.pdf";

const LINKS = [
  ["/how-it-works", "How it works"],
  ["/results", "Results"],
  ["/technical", "Technical"],
  ["/about", "About"],
];

export function Logo({ size = 20 }) {
  // three packets, the last one parity
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" aria-hidden="true">
      <rect x="1.5" y="4" width="4.5" height="12" rx="1.4" fill="currentColor" opacity=".35" />
      <rect x="7.75" y="4" width="4.5" height="12" rx="1.4" fill="currentColor" opacity=".6" />
      <rect x="14" y="4" width="4.5" height="12" rx="1.4" fill="var(--accent)" />
    </svg>
  );
}

export function GlobalNav() {
  const { status, state } = useHfec();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [pathname]);
  const live = status === "open";
  return (
    <header className="gnav">
      <nav className="gnav-in" aria-label="Main">
        <Link to="/" className="gnav-mark" aria-label="Mender home"><Logo />Mender</Link>
        <div className={`gnav-links${open ? " open" : ""}`}>
          {LINKS.map(([to, label]) => (
            <NavLink key={to} to={to} className={({ isActive }) => `gl${isActive ? " active" : ""}`}>{label}</NavLink>
          ))}
          <a className="gl" href={REPORT_PDF} target="_blank" rel="noreferrer">Report</a>
        </div>
        <div className="gnav-right">
          <span className="gnav-status" title={live ? "Connected to the Mender server" : "Mender server offline"}>
            <i className={`dot${live ? " on" : ""}`} />
            <span>{live ? (state?.running ? "Streaming" : "Server ready") : "Offline"}</span>
          </span>
          <Link to="/demo" className="pbtn sm">Dashboard</Link>
          <button className="gnav-menu" aria-label="Menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d={open ? "M4 4l10 10M14 4L4 14" : "M2 6h14M2 12h14"} stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /></svg>
          </button>
        </div>
      </nav>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="gfoot">
      <div className="wrap">
        <p className="gfoot-note">
          All results come from 657 runs on one laptop over loopback, with a calibrated impairment proxy. Each setting
          was repeated with 3 to 5 seeds; values are means ± 95% confidence intervals. The live dashboard runs the same code as the experiments.
        </p>
        <div className="gfoot-cols">
          <div><h3>Explore</h3><ul>
            <li><Link to="/how-it-works">How it works</Link></li>
            <li><Link to="/demo">Live dashboard</Link></li>
            <li><Link to="/results">Results</Link></li>
          </ul></div>
          <div><h3>Project</h3><ul>
            <li><a href={REPORT_PDF} target="_blank" rel="noreferrer">Report (PDF)</a></li>
            <li><Link to="/technical#api">API reference</Link></li>
            <li><Link to="/technical#code">Code map</Link></li>
          </ul></div>
          <div><h3>Standards</h3><ul>
            <li><a href="https://www.rfc-editor.org/rfc/rfc3550" target="_blank" rel="noreferrer">RFC 3550 · RTP</a></li>
            <li><a href="https://www.rfc-editor.org/rfc/rfc4585" target="_blank" rel="noreferrer">RFC 4585 · NACK feedback</a></li>
            <li><a href="https://www.rfc-editor.org/rfc/rfc6298" target="_blank" rel="noreferrer">RFC 6298 · RTO</a></li>
          </ul></div>
          <div><h3>Course</h3><ul>
            <li>Network Programming · 23CS7PCNWP</li>
            <li>B.M.S. College of Engineering</li>
            <li><Link to="/about">Team</Link></li>
          </ul></div>
        </div>
        <div className="gfoot-legal">
          <span>© 2026 Team Mender. Network Programming AAT.</span>
          <span>Loss-adaptive, deadline-aware hybrid FEC/ARQ over UDP.</span>
        </div>
      </div>
    </footer>
  );
}

/* ------------------------------------------------------------------ scroll reveal helpers */
export function useInView(rootMargin = "0px 0px -10% 0px") {
  const ref = useRef(null);
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || inView) return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setInView(true); io.disconnect(); } }, { rootMargin, threshold: 0.05 });
    io.observe(el);
    return () => io.disconnect();
  }, [inView, rootMargin]);
  return [ref, inView];
}

/** Fades and lifts its children in once, when they scroll into view. */
export function Rv({ as = "div", delay = 0, className = "", style, children, ...rest }) {
  const [ref, inView] = useInView();
  return createElement(as, { ref, className: `rv${inView ? " in" : ""} ${className}`, style: { "--d": `${delay}ms`, ...style }, ...rest }, children);
}

/** Counts up to `value` when it scrolls into view. */
export function CountUp({ value, decimals = 0, suffix = "", duration = 1400 }) {
  const [ref, inView] = useInView();
  const [v, setV] = useState(0);
  useEffect(() => {
    if (!inView) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { setV(value); return; }
    let raf; const t0 = performance.now();
    const step = (t) => {
      const k = Math.min(1, (t - t0) / duration);
      setV(value * (1 - Math.pow(1 - k, 4)));
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [inView, value, duration]);
  return <span ref={ref} className="num">{v.toFixed(decimals)}{suffix}</span>;
}
