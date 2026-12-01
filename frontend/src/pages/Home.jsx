import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CountUp, Rv } from "../components/Shell.jsx";
import { ArchitectureDiagram, DeadlineDiagram, GilbertElliottDiagram, RecoveryDiagram } from "../components/Hairline.jsx";
import { useCsv } from "../components/Widgets.jsx";
import { MAIN_MODES, MODES, modeByT3, num } from "../lib/data.js";
import "../styles/home.css";

const FrameStory = lazy(() => import("../components/FrameStory.jsx"));

/** Rows of Table T3 for one scenario, keyed by mode id. */
function useT3() {
  const rows = useCsv("/tables/T3_main_results.csv");
  return useMemo(() => {
    const out = {};
    (rows || []).forEach((r) => {
      const m = modeByT3[r.mode];
      if (!m) return;
      (out[r.scenario] ||= {})[m] = {
        frames: num(r["on-time frames (%)"]), pkts: num(r["on-time pkts (%)"]), overhead: num(r["overhead (%)"]),
        p95: num(r["p95 latency (ms)"]), useless: num(r["useless retx"]),
      };
    });
    return out;
  }, [rows]);
}

function Hero() {
  return (
    <section className="hero">
      <div className="wrap hero-in">
        <p className="t-eyebrow">Mender · Network Programming AAT · B.M.S. College of Engineering</p>
        <h1 className="t-hero">Every frame.<br /><span className="accent-text">On time.</span></h1>
        <p className="t-lead">
          A hybrid of forward error correction and retransmission for real-time video over UDP.
          It decides, <strong>packet by packet</strong>, what can still beat the deadline.
        </p>
        <div className="cta-row">
          <Link to="/demo" className="pbtn">Open the dashboard</Link>
          <a href="#story" className="chev" onClick={(e) => { e.preventDefault(); const y = document.getElementById("story").offsetTop; window.__lenis ? window.__lenis.scrollTo(y) : window.scrollTo({ top: y, behavior: "smooth" }); }}>See how a frame survives</a>
        </div>
      </div>
    </section>
  );
}

function Bars({ rows, field, max, fmt }) {
  return (
    <div className="bars">
      {MAIN_MODES.map((m, i) => rows?.[m] && (
        <div key={m} className={`bar-row${m === "hybrid" ? " me" : ""}`}>
          <span>{MODES[m].short}</span>
          <span className="track"><i style={{ "--w": `${(rows[m][field] / max) * 100}%`, "--d": `${i * 90}ms`, background: m === "hybrid" ? "var(--accent)" : "var(--label-4)" }} /></span>
          <span className="num" style={{ textAlign: "right" }}>{fmt(rows[m][field])}</span>
        </div>
      ))}
    </div>
  );
}

function Results() {
  const t3 = useT3();
  const b10 = t3["10% burst, RTT 50, D 150"], eq = t3["5% burst, RTT 150, D 150"], r5 = t3["5% random, RTT 50, D 150"];
  return (
    <section className="sec sec-alt">
      <div className="wrap">
        <Rv className="center stack">
          <p className="t-eyebrow">Results</p>
          <h2 className="t-headline">What we measured</h2>
          <p className="t-lead" style={{ maxWidth: 720, marginInline: "auto" }}>We ran 657 sessions over a calibrated lossy channel. Every strategy faced the same seeded losses and the same 150 ms deadline.</p>
        </Rv>
        <div className="bento">
          <Rv className="tile span-4">
            <p className="t-eyebrow">Frames on time at 10% burst loss</p>
            <div className="big-num">{b10 ? <CountUp value={b10.hybrid.frames} decimals={1} suffix="%" /> : "—"}</div>
            <p className="t-body">Plain UDP shows {b10 ? `${b10.plain.frames}%` : "…"} of frames. Fixed FEC sized for random loss manages {b10 ? `${b10.fixed_fec.frames}%` : "…"}: bursts overwhelm a small block.</p>
            <Bars rows={b10} field="frames" max={100} fmt={(v) => `${v.toFixed(1)}%`} />
          </Rv>
          <Rv className="tile span-2" delay={80}>
            <p className="t-eyebrow">Wasted resends when RTT equals the deadline</p>
            <div className="big-num">{eq ? <CountUp value={eq.hybrid.useless} /> : "—"}</div>
            <p className="t-body">Naive ARQ sends {eq ? Math.round(eq.arq.useless) : "…"} resends that arrive too late to play. The hybrid sees that no round trip fits and leans on parity.</p>
          </Rv>
          <Rv className="tile span-3">
            <p className="t-eyebrow">Overhead on 5% random loss</p>
            <div className="big-num">{r5 ? <CountUp value={r5.hybrid.overhead} decimals={1} suffix="%" /> : "—"}</div>
            <p className="t-body">When resends are cheap, it uses them and drops parity: a third of fixed FEC's {r5 ? `${r5.fixed_fec.overhead}%` : "…"}, with more packets on time.</p>
            <Bars rows={r5} field="overhead" max={25} fmt={(v) => `${v.toFixed(1)}%`} />
          </Rv>
          <Rv className="tile span-3" delay={80}>
            <p className="t-eyebrow">Total runs</p>
            <div className="big-num"><CountUp value={657} /></div>
            <p className="t-body">runs across loss rate, burst length, RTT and deadline, with 3 to 5 seeds per setting, plus checks of the model against Monte Carlo simulation.</p>
            <p style={{ marginTop: "auto" }}><Link to="/results" className="chev">Explore all results</Link></p>
          </Rv>
        </div>
      </div>
    </section>
  );
}

function Ways() {
  const items = [
    ["fec", "var(--accent)", "Rebuild", "The receiver rebuilds the lost packet from parity that has already arrived, without contacting the sender."],
    ["arq", "var(--purple)", "Resend", "The receiver asks the sender to send the packet again when one round trip, plus a safety margin, fits before the deadline."],
    ["skip", "var(--red)", "Let go", "When neither repair can arrive in time, the packet is skipped and no bandwidth is spent on it."],
  ];
  return (
    <section className="sec">
      <div className="wrap">
        <Rv className="center stack">
          <p className="t-eyebrow">The decision</p>
          <h2 className="t-headline">Three ways to handle a lost packet</h2>
          <p className="t-lead" style={{ maxWidth: 680, marginInline: "auto" }}>Every time a gap appears, the receiver checks the clock and picks the cheapest option that still lands in time.</p>
        </Rv>
        <div className="ways">
          {items.map(([k, c, t, b], i) => (
            <Rv key={k} className="tile" delay={i * 90}>
              <span className="way-k" style={{ color: c }}>{k === "fec" ? "FEC" : k === "arq" ? "ARQ" : "Skip"}</span>
              <h3 className="t-title-2">{t}</h3>
              <RecoveryDiagram kind={k} />
              <p className="t-body">{b}</p>
            </Rv>
          ))}
        </div>
        <div className="split2">
          <Rv className="tile">
            <p className="t-eyebrow">The deadline check</p>
            <h3 className="t-title-2">When parity is used and when a resend is requested</h3>
            <DeadlineDiagram />
            <p className="t-body">The RTT is tracked like TCP's timer (SRTT + 4·RTTVAR), so the check is conservative when the network gets jittery.</p>
          </Rv>
          <Rv className="tile" delay={90}>
            <p className="t-eyebrow">Losses come in bursts</p>
            <h3 className="t-title-2">Modelling burst loss</h3>
            <GilbertElliottDiagram />
            <p className="t-body">Five percent loss in runs of four is a different network from five percent at random. The estimator learns p and r online from receiver reports.</p>
          </Rv>
        </div>
        <Rv className="center" style={{ marginTop: 40 }}><Link to="/how-it-works" className="chev">Go deeper into how it works</Link></Rv>
      </div>
    </section>
  );
}

function Architecture() {
  return (
    <section className="sec sec-alt">
      <div className="wrap">
        <Rv className="center stack">
          <p className="t-eyebrow">Architecture</p>
          <h2 className="t-headline">Three processes over UDP</h2>
          <p className="t-lead" style={{ maxWidth: 720, marginInline: "auto" }}>A sender, an impairment proxy and a receiver, talking over loopback sockets. The proxy drops and delays packets exactly as configured, so every run is repeatable.</p>
        </Rv>
        <Rv className="tile" style={{ marginTop: 56 }}><ArchitectureDiagram /></Rv>
      </div>
    </section>
  );
}

function Compare() {
  const t3 = useT3();
  const b10 = t3["10% burst, RTT 50, D 150"];
  const feats = {
    plain: [0, 0, 0, 0, 0], fixed_fec: [1, 0, 0, 0, 0], arq: [0, 1, 0, 0, 0], bolot: [1, 0, 1, 0, 0], hybrid: [1, 1, 1, 1, 1],
  };
  const names = ["Parity (FEC)", "Resends (ARQ)", "Adapts to loss rate", "Models bursts", "Checks the deadline"];
  return (
    <section className="sec">
      <div className="wrap">
        <Rv className="center stack">
          <p className="t-eyebrow">Compare</p>
          <h2 className="t-headline">Comparing the five strategies</h2>
          <p className="t-lead" style={{ maxWidth: 640, marginInline: "auto" }}>Four baseline strategies and Mender. The numbers are for 10% burst loss, an RTT of 50 ms and a 150 ms deadline.</p>
        </Rv>
        <Rv className="compare">
          {MAIN_MODES.map((m) => (
            <div key={m} className={`cmp-col${m === "hybrid" ? " me" : ""}`}>
              <div className="sw" style={{ background: MODES[m].hex }} />
              <h3>{MODES[m].short}</h3>
              <p className="t-small">{MODES[m].line}</p>
              {names.map((n, i) => (
                <div key={n} className="cmp-row">
                  {feats[m][i]
                    ? <svg width="18" height="18" viewBox="0 0 18 18" role="img" aria-label="Yes"><path d="M4 9.5l3.2 3.2L14 5.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
                    : <span className="no" role="img" aria-label="No">—</span>}
                  {n}
                </div>
              ))}
              <div className="cmp-row"><b className="num">{b10?.[m] ? `${b10[m].frames.toFixed(1)}%` : "—"}</b>frames on time</div>
              <div className="cmp-row"><b className="num">{b10?.[m] ? `${b10[m].overhead.toFixed(0)}%` : "—"}</b>overhead</div>
            </div>
          ))}
        </Rv>
      </div>
    </section>
  );
}

/** A small animated preview of the dashboard: a picture that freezes on loss, and two sliders. */
function TeaserVideo() {
  const ref = useRef(null);
  useEffect(() => {
    const cv = ref.current;
    const g = cv.getContext("2d");
    let raf, frozen = 0, t = 0, last = performance.now(), visible = false;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(cv);
    const draw = (now) => {
      raf = requestAnimationFrame(draw);
      const dt = Math.min(0.1, (now - last) / 1000); last = now;
      if (!visible) return;
      if (frozen > 0) { frozen -= dt; return; }
      if (!reduce) t += dt;
      if (!reduce && Math.random() < 0.006) frozen = 0.35;
      const w = (cv.width = cv.clientWidth * 2), h = (cv.height = cv.clientHeight * 2);
      const sky = g.createLinearGradient(0, 0, 0, h);
      sky.addColorStop(0, "#14234b"); sky.addColorStop(0.55, "#7a4f9e"); sky.addColorStop(1, "#ffb37a");
      g.fillStyle = sky; g.fillRect(0, 0, w, h);
      g.fillStyle = "rgba(255,230,190,.9)"; g.beginPath(); g.arc(w * 0.66, h * (0.62 - 0.04 * Math.sin(t / 3)), h * 0.12, 0, 7); g.fill();
      [[0.72, 0.12, "#4b3a72", 0.3], [0.8, 0.08, "#2c2250", 0.6], [0.9, 0.06, "#17122b", 1]].forEach(([b, a, c, sp]) => {
        g.fillStyle = c; g.beginPath(); g.moveTo(0, h);
        for (let x = 0; x <= w; x += 8) g.lineTo(x, h * b - h * a * Math.sin(x / (w * 0.12) + t * sp));
        g.lineTo(w, h); g.fill();
      });
    };
    raf = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(raf); io.disconnect(); };
  }, []);
  return <canvas ref={ref} aria-hidden="true" />;
}

function Teaser() {
  return (
    <section className="sec sec-alt">
      <div className="wrap">
        <Rv className="center stack">
          <p className="t-eyebrow">Live dashboard</p>
          <h2 className="t-headline">Change the network while a video plays</h2>
          <p className="t-lead" style={{ maxWidth: 680, marginInline: "auto" }}>Stream the demo clip or your own video through the lossy channel. Drag loss, burst length and RTT, and see the picture and the numbers react together.</p>
          <div className="cta-row"><Link to="/demo" className="pbtn">Open the dashboard</Link></div>
        </Rv>
        <Rv className="teaser" delay={120}>
          <div className="teaser-grid">
            <div className="teaser-video"><TeaserVideo /><span className="teaser-badge"><i className="dot on" />Received · Hybrid</span></div>
            <div className="teaser-side">
              <div className="teaser-card">
                <span className="t-caption">NETWORK · LIVE</span>
                {[["Loss", 40, "10%"], ["Burst", 50, "6 pkts"], ["RTT", 33, "50 ms"]].map(([l, p, v]) => (
                  <div key={l} className="teaser-slider"><span>{l}</span><span className="tr"><i style={{ width: `${p}%` }} /><b style={{ left: `${p}%` }} /></span><span className="num">{v}</span></div>
                ))}
              </div>
              <div className="teaser-card" style={{ display: "flex", flexDirection: "column" }}>
                <span className="t-caption">FRAMES ON TIME</span>
                <svg viewBox="0 0 300 90" width="100%" style={{ marginTop: "auto" }} aria-hidden="true">
                  <path d="M0 20 L40 18 L70 22 L95 19 L120 40 L140 24 L170 21 L200 20 L230 26 L260 19 L300 21" fill="none" stroke="var(--accent)" strokeWidth="2" />
                  <path d="M0 30 L40 34 L70 52 L95 70 L120 80 L140 60 L170 66 L200 74 L230 58 L260 64 L300 70" fill="none" stroke="var(--label-4)" strokeWidth="1.5" strokeDasharray="4 4" />
                </svg>
              </div>
            </div>
          </div>
        </Rv>
      </div>
    </section>
  );
}

export default function Home() {
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  return (
    <main>
      <Hero />
      {ready && <Suspense fallback={<div style={{ height: "100vh" }} />}><FrameStory /></Suspense>}
      <Results />
      <Ways />
      <Architecture />
      <Compare />
      <Teaser />
    </main>
  );
}
