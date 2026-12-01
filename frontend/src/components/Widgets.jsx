import { useEffect, useMemo, useRef, useState } from "react";
import { parseCsv } from "../lib/data.js";

/* ------------------------------------------------------------------ helpers */
export function rng(seed = 1) {
  let s = seed >>> 0 || 1;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** Loss pattern from a (simplified) Gilbert-Elliott channel: p = P(G->B), r = 1/burst. */
export function geLoss(n, lossPct, burst, burstLen, seed = 7) {
  const eps = Math.min(0.95, lossPct / 100);
  const r = burst ? 1 / Math.max(1, burstLen) : 1 - eps;
  const p = burst ? (eps * r) / (1 - eps) : eps;
  const rand = rng(seed);
  const out = [];
  let bad = rand() < eps;
  for (let i = 0; i < n; i++) {
    out.push(bad);
    bad = bad ? rand() >= r : rand() < p;
  }
  return out;
}

/** Port of hfec/recovery.py decide(). Times in ms. */
export function decide({ now, deadline, rtt, margin = 5, fecEta, arq = true, deadlineAware = true }) {
  if (arq && !deadlineAware) return { action: "nack", reason: "naive ARQ: always ask" };
  const fecOk = fecEta != null && fecEta + margin <= deadline;
  const nackNowOk = arq && now + rtt + margin < deadline;
  const nackLaterOk = fecOk && arq && fecEta + 2 * margin + rtt < deadline;
  if (fecOk && (nackLaterOk || !nackNowOk))
    return { action: "wait_fec", reason: nackLaterOk ? "FEC arrives in time, and a NACK is still possible afterwards" : "FEC arrives in time; a NACK would be too late" };
  if (fecOk && nackNowOk) return { action: "wait_fec", reason: "FEC arrives in time and is reliable enough (it is free)" };
  if (nackNowOk) return { action: "nack", reason: "no FEC in time, but one round trip still fits" };
  return { action: "skip", reason: "neither FEC nor a retransmission can meet the deadline" };
}

function useCsv(url) {
  const [rows, setRows] = useState(null);
  useEffect(() => {
    let live = true;
    fetch(url).then((r) => r.text()).then((t) => live && setRows(parseCsv(t))).catch(() => live && setRows([]));
    return () => { live = false; };
  }, [url]);
  return rows;
}
export { useCsv };

/* ------------------------------------------------------------------ dark controls */
export function DarkSlider({ label, value, min, max, step = 1, unit = "", onChange, fmt }) {
  return (
    <label className="ctrl" style={{ display: "block" }}>
      <div className="row between" style={{ marginBottom: "0.8rem" }}>
        <span className="tag" style={{ background: "transparent", border: 0, padding: 0 }}>{label.toUpperCase()}</span>
        <span className="mono tabular" style={{ fontSize: "1.3rem" }}>{fmt ? fmt(value) : value}{unit}</span>
      </div>
      <input type="range" className="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))} aria-label={label} />
    </label>
  );
}

export function DarkToggle({ label, value, onChange, options }) {
  return (
    <div className="ctrl">
      <div className="tag" style={{ background: "transparent", border: 0, padding: 0, marginBottom: "0.8rem" }}>{label.toUpperCase()}</div>
      <div className="dseg">
        {options.map(([v, l]) => (
          <button key={String(v)} className={value === v ? "on" : ""} onClick={() => onChange(v)}>{l}</button>
        ))}
      </div>
    </div>
  );
}

/** Rotary dial (SVG). Drag vertically or use arrow keys. */
export function Dial({ label, value, min, max, step = 1, unit = "", onChange, color = "#4DC5E5" }) {
  const frac = (value - min) / (max - min);
  const a0 = -135, a1 = 135, ang = a0 + frac * (a1 - a0);
  const drag = useRef(null);
  const clamp = (v) => Math.min(max, Math.max(min, Math.round(v / step) * step));
  const arc = (a) => {
    const r = 42, rad = ((a - 90) * Math.PI) / 180;
    return [50 + r * Math.cos(rad), 50 + r * Math.sin(rad)];
  };
  const [sx, sy] = arc(a0), [ex, ey] = arc(ang);
  return (
    <div className="ctrl" style={{ textAlign: "center" }}>
      <div className="tag" style={{ background: "transparent", border: 0, padding: 0 }}>{label.toUpperCase()}</div>
      <svg viewBox="0 0 100 100" width="100%" style={{ maxWidth: 150, margin: "0.4rem auto", touchAction: "none", cursor: "ns-resize" }}
        role="slider" tabIndex={0} aria-label={label} aria-valuemin={min} aria-valuemax={max} aria-valuenow={value}
        onKeyDown={(e) => { if (e.key === "ArrowUp" || e.key === "ArrowRight") onChange(clamp(value + step)); if (e.key === "ArrowDown" || e.key === "ArrowLeft") onChange(clamp(value - step)); }}
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); drag.current = { y: e.clientY, v: value }; }}
        onPointerMove={(e) => { if (!drag.current) return; onChange(clamp(drag.current.v + ((drag.current.y - e.clientY) / 160) * (max - min))); }}
        onPointerUp={() => (drag.current = null)}>
        <defs>
          <radialGradient id="knob" cx="35%" cy="30%" r="80%"><stop offset="0" stopColor="#5a5a5a" /><stop offset="1" stopColor="#151515" /></radialGradient>
        </defs>
        <path d={`M ${sx} ${sy} A 42 42 0 1 1 ${arc(a1)[0]} ${arc(a1)[1]}`} fill="none" stroke="#2c2c2c" strokeWidth="5" strokeLinecap="round" />
        <path d={`M ${sx} ${sy} A 42 42 0 ${ang - a0 > 180 ? 1 : 0} 1 ${ex} ${ey}`} fill="none" stroke={color} strokeWidth="5" strokeLinecap="round" />
        <circle cx="50" cy="50" r="30" fill="url(#knob)" stroke="#3c3c3c" />
        <line x1="50" y1="50" x2={50 + 22 * Math.cos(((ang - 90) * Math.PI) / 180)} y2={50 + 22 * Math.sin(((ang - 90) * Math.PI) / 180)} stroke="#ebebeb" strokeWidth="3" strokeLinecap="round" />
      </svg>
      <div className="mono tabular" style={{ fontSize: "1.4rem" }}>{value}{unit}</div>
    </div>
  );
}

/* ------------------------------------------------------------------ loss strip */
export function LossStrip({ lossPct, burst, burstLen, n = 160, seed = 7, light = false }) {
  const pattern = useMemo(() => geLoss(n, lossPct, burst, burstLen, seed), [n, lossPct, burst, burstLen, seed]);
  const lost = pattern.filter(Boolean).length;
  return (
    <div>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${Math.min(n, 40)}, 1fr)`, gap: 3 }}>
        {pattern.map((l, i) => (
          <div key={i} style={{ aspectRatio: "1", borderRadius: 3, background: l ? "var(--c-red)" : light ? "#d9d9d9" : "#2e2e2e", transition: "background .3s" }} />
        ))}
      </div>
      <div className="mono" style={{ fontSize: "1.2rem", marginTop: "1rem", color: light ? "var(--ink-50)" : "var(--paper-50)" }}>
        {lost} of {n} packets lost ({((lost / n) * 100).toFixed(1)}%) · {burst ? `bursty, mean run ${burstLen}` : "independent"}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ timeline (canvas) */
/** A live-looking editor timeline: packets flow past a playhead; lost ones get rebuilt by FEC, resent by ARQ, or skipped. */
export function TimelinePanel({ height = 300 }) {
  const ref = useRef(null);
  const [clock, setClock] = useState("00:00.00");
  useEffect(() => {
    const cv = ref.current, ctx = cv.getContext("2d");
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    let w = 0, h = 0, raf, last = performance.now(), t = 0, tick = 0;
    const resize = () => { w = cv.clientWidth; h = cv.clientHeight; cv.width = w * dpr; cv.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); };
    resize();
    const ro = new ResizeObserver(resize); ro.observe(cv);
    const loss = geLoss(4000, 12, true, 3, 5);
    const K = 8, N = 10, SPEED = 70; // px per second, one packet every 0.2 s
    const rows = { data: 56, parity: 112, retx: 168, play: 224 };
    const rr = (x, y, ww, hh, r, fill) => { ctx.beginPath(); ctx.roundRect(x, y, ww, hh, r); ctx.fillStyle = fill; ctx.fill(); };
    const fate = (i) => {
      // per lost packet: count losses in its block; <= N-K -> FEC, else ARQ if (i % 3) else skip
      const b = Math.floor(i / K) * K;
      let c = 0; for (let j = b; j < b + K; j++) c += loss[j] ? 1 : 0;
      if (c <= N - K) return "fec";
      return i % 3 ? "arq" : "skip";
    };
    const draw = (now) => {
      raf = requestAnimationFrame(draw);
      const dt = Math.min(0.05, (now - last) / 1000); last = now; t += dt;
      ctx.clearRect(0, 0, w, h);
      const play = Math.round(w * 0.32);
      // ruler
      ctx.fillStyle = "rgba(250,250,250,.35)"; ctx.font = "11px 'JetBrains Mono', monospace";
      const off = (t * SPEED) % SPEED;
      for (let x = -off, s = Math.floor(t); x < w; x += SPEED, s++) {
        const label = `${Math.max(0, s - Math.floor(play / SPEED))}s`;
        ctx.fillText(label, x + 2, 22);
        for (let m = 1; m < 5; m++) ctx.fillRect(x + (m * SPEED) / 5, 30, 1, 5);
        ctx.fillRect(x, 28, 1, 9);
      }
      // track labels
      ctx.fillStyle = "rgba(250,250,250,.45)";
      [["DATA", rows.data], ["PARITY", rows.parity], ["RETX", rows.retx], ["PLAYOUT", rows.play]].forEach(([l, y]) => ctx.fillText(l, 12, y + 22));
      const first = Math.floor((t * SPEED - play) / 14) - 2, lastI = Math.ceil((t * SPEED - play + w) / 14);
      for (let i = Math.max(0, first); i < lastI; i++) {
        const x = 90 + i * 14 - t * SPEED + play;
        if (x < 84 || x > w) continue;
        const lost = loss[i];
        rr(x, rows.data + 6, 11, 26, 3, lost ? "rgba(255,51,51,.9)" : "#d8d8d8");
        if (i % K === K - 1) { rr(x + 4, rows.parity + 6, 11, 26, 3, "#4DC5E5"); rr(x + 18, rows.parity + 6, 11, 26, 3, "#4DC5E5"); }
        if (lost) {
          const f = fate(i);
          if (f === "arq") rr(x + 30, rows.retx + 6, 11, 26, 3, "#F9ABFF");
          if (x + 40 < play) rr(x, rows.play + 6, 11, 26, 3, f === "fec" ? "#4DC5E5" : f === "arq" ? "#F9ABFF" : "#3c3c3c");
        } else if (x < play) rr(x, rows.play + 6, 11, 26, 3, "#8a8a8a");
      }
      // fade edge + playhead
      const g = ctx.createLinearGradient(84, 0, 140, 0); g.addColorStop(0, "#0f0f0f"); g.addColorStop(1, "rgba(15,15,15,0)");
      ctx.fillStyle = g; ctx.fillRect(84, 40, 56, h);
      ctx.fillStyle = "#fafafa"; ctx.fillRect(play, 30, 2, h - 30);
      ctx.beginPath(); ctx.moveTo(play - 5, 30); ctx.lineTo(play + 7, 30); ctx.lineTo(play + 1, 38); ctx.fill();
      if (++tick % 6 === 0) {
        const s = t % 60;
        setClock(`00:${String(Math.floor(s)).padStart(2, "0")}.${String(Math.floor((s % 1) * 100)).padStart(2, "0")}`);
      }
    };
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { t = 8; draw(performance.now()); cancelAnimationFrame(raf); }
    else raf = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(raf); ro.disconnect(); };
  }, []);
  return (
    <div className="panel">
      <div className="panel-inner row" style={{ gap: "1rem", borderBottom: "1px solid #222" }}>
        <span className="tag">❚❚</span>
        <span className="mono tabular" style={{ fontSize: "1.3rem" }}>{clock} <span style={{ opacity: 0.4 }}>/ 01:00.00</span></span>
        <span className="tag">Hybrid · RS(8,10) · d 1</span>
        <span style={{ flex: 1 }} />
        <span className="chip mono" style={{ fontSize: "1.2rem", color: "var(--paper-65)" }}><i style={{ background: "#4DC5E5" }} />FEC</span>
        <span className="chip mono" style={{ fontSize: "1.2rem", color: "var(--paper-65)" }}><i style={{ background: "#F9ABFF" }} />ARQ</span>
        <span className="chip mono" style={{ fontSize: "1.2rem", color: "var(--paper-65)" }}><i style={{ background: "#FF3333" }} />Lost</span>
      </div>
      <canvas ref={ref} style={{ width: "100%", height }} aria-label="Animated timeline: packets flow past a playhead; lost packets are rebuilt by FEC, retransmitted, or skipped" />
    </div>
  );
}

/* ------------------------------------------------------------------ FEC block */
export function FecBlock({ k, n, depth = 1, cell = 18, lost = [] }) {
  const rows = Array.from({ length: depth });
  return (
    <div style={{ display: "grid", gap: 6 }}>
      {rows.map((_, r) => (
        <div key={r} style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
          {Array.from({ length: n }).map((_, i) => (
            <div key={i} style={{ width: cell, height: cell * 1.6, borderRadius: 4,
              background: lost.includes(r * n + i) ? "var(--c-red)" : i < k ? "#d8d8d8" : "#4DC5E5",
              transition: "background .3s, transform .4s var(--ease-expo)" }} />
          ))}
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ controller explorer (real decision maps) */
const MAPS = [
  ["random5", "5% random", "/tables/decision_map_random5.csv"],
  ["burst5_L4", "5% burst · L 4", "/tables/decision_map_burst5_L4.csv"],
  ["burst10_L8", "10% burst · L 8", "/tables/decision_map_burst10_L8.csv"],
];
export function ControllerExplorer() {
  const [mapId, setMapId] = useState("burst5_L4");
  const [rtt, setRtt] = useState(130);
  const [deadline, setDeadline] = useState(150);
  const r1 = useCsv(MAPS[0][2]), r2 = useCsv(MAPS[1][2]), r3 = useCsv(MAPS[2][2]);
  const rows = { random5: r1, burst5_L4: r2, burst10_L8: r3 }[mapId];
  const row = rows?.find((r) => +r.rtt_ms === rtt && +r.deadline_ms === deadline);
  const k = row ? +row.k : 0, n = row ? +row.n : 0, d = row ? +row.depth : 1;
  const noFec = row && n === k;
  return (
    <div className="panel ctl-explorer">
      <aside>
        <div className="wordmark-dark">Mender</div>
        <div className="mono" style={{ fontSize: "1.1rem", color: "var(--paper-50)", margin: "2.4rem 0 1rem 0.8rem" }}>Channel</div>
        {MAPS.map(([id, label]) => (
          <button key={id} className={`side-item${mapId === id ? " on" : ""}`} onClick={() => setMapId(id)}>{label}</button>
        ))}
        <div className="mono" style={{ fontSize: "1.1rem", color: "var(--paper-50)", margin: "2.4rem 0 1rem 0.8rem" }}>Source</div>
        <div className="mono" style={{ fontSize: "1.1rem", color: "var(--paper-50)", padding: "0 0.8rem", lineHeight: 1.6 }}>decision_map_{mapId}.csv<br />from the analytical model</div>
      </aside>
      <div style={{ padding: "2rem", display: "grid", gap: "1.6rem", alignContent: "start" }}>
        <div className="row between"><span style={{ fontSize: "1.8rem" }}>Controller</span><span className="tag">target q* = 0.5%</span></div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem" }}>
          <DarkSlider label="Round-trip time" value={rtt} min={10} max={290} step={20} unit=" ms" onChange={setRtt} />
          <DarkSlider label="Deadline" value={deadline} min={100} max={400} step={25} unit=" ms" onChange={setDeadline} />
        </div>
        <div className="ctrl" style={{ minHeight: 150 }}>
          <div className="tag" style={{ background: "transparent", border: 0, padding: 0, marginBottom: "1.2rem" }}>CHOSEN CODE</div>
          {!row ? <span className="mono" style={{ color: "var(--paper-50)" }}>loading…</span> : noFec ? (
            <div style={{ fontSize: "2.4rem" }}>FEC off <span style={{ color: "var(--paper-50)", fontSize: "1.6rem" }}>— retransmissions alone meet the target</span></div>
          ) : (
            <div className="row" style={{ alignItems: "flex-start", gap: "2.4rem" }}>
              <div style={{ fontSize: "3.2rem", lineHeight: 1 }} className="tabular">RS({k},{n})<span style={{ color: "var(--paper-50)", fontSize: "1.8rem" }}> · depth {d}</span></div>
              <FecBlock k={k} n={n} depth={Math.min(d, 4)} cell={12} />
            </div>
          )}
        </div>
        {row && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "1rem" }}>
            <Stat label="ARQ attempts" v={row.arq_attempts} />
            <Stat label="Overhead" v={`${(+row.total_overhead_pct).toFixed(1)}%`} />
            <Stat label="Pred. residual" v={`${(+row.predicted_residual * 100).toFixed(2)}%`} warn={+row.predicted_residual > 0.005} />
          </div>
        )}
      </div>
    </div>
  );
}
function Stat({ label, v, warn }) {
  return (
    <div className="ctrl">
      <div className="mono" style={{ fontSize: "1.1rem", color: "var(--paper-50)" }}>{label.toUpperCase()}</div>
      <div className="tabular" style={{ fontSize: "2.4rem", color: warn ? "var(--c-red)" : undefined }}>{v}</div>
    </div>
  );
}

/* ------------------------------------------------------------------ interactive FEC grid */
export function FecPlayground() {
  const [k, setK] = useState(8);
  const [m, setM] = useState(2);
  const [depth, setDepth] = useState(1);
  const [lost, setLost] = useState(new Set([2]));
  const n = k + m;
  // wire order: interleaved, packet j of block b is sent at slot j*depth + b
  const toggle = (slot) => setLost((s) => { const c = new Set(s); c.has(slot) ? c.delete(slot) : c.add(slot); return c; });
  const burst = () => { const start = Math.floor(Math.random() * (n * depth - 4)); setLost(new Set([0, 1, 2, 3].map((i) => start + i))); };
  const blocks = Array.from({ length: depth }, (_, b) => Array.from({ length: n }, (_, j) => j * depth + b));
  const ok = blocks.map((bl) => bl.filter((s) => lost.has(s)).length <= m);
  return (
    <div className="panel panel-inner" style={{ display: "grid", gap: "2rem" }}>
      <div className="row between">
        <span className="tag">Reed–Solomon block · click packets to lose them</span>
        <div className="row" style={{ gap: "0.8rem" }}>
          <button className="btn btn-dark" onClick={burst}>Burst of 4</button>
          <button className="btn btn-dark" onClick={() => setLost(new Set())}>Reset</button>
        </div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "1rem" }}>
        <DarkSlider label="Data packets k" value={k} min={4} max={12} onChange={(v) => { setK(v); setLost(new Set()); }} />
        <DarkSlider label="Parity packets n−k" value={m} min={0} max={4} onChange={(v) => { setM(v); setLost(new Set()); }} />
        <DarkSlider label="Interleaving depth" value={depth} min={1} max={4} onChange={(v) => { setDepth(v); setLost(new Set()); }} />
      </div>
      <div>
        <div className="mono" style={{ fontSize: "1.1rem", color: "var(--paper-50)", marginBottom: "0.8rem" }}>ON THE WIRE (send order)</div>
        <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
          {Array.from({ length: n * depth }, (_, s) => {
            const b = s % depth, j = Math.floor(s / depth);
            return (
              <button key={s} onClick={() => toggle(s)} aria-label={`block ${b + 1} packet ${j + 1}${lost.has(s) ? " lost" : ""}`}
                style={{ width: 26, height: 40, borderRadius: 5, border: 0, cursor: "pointer", position: "relative",
                  background: lost.has(s) ? "var(--c-red)" : j < k ? "#d8d8d8" : "#4DC5E5",
                  outline: depth > 1 ? `2px solid ${["#3c3c3c", "#63AD45", "#E9D352", "#F9ABFF"][b]}` : 0, outlineOffset: -2 }} />
            );
          })}
        </div>
      </div>
      <div style={{ display: "grid", gap: "0.8rem" }}>
        {blocks.map((bl, b) => (
          <div key={b} className="row" style={{ gap: "1.2rem" }}>
            <span className="mono" style={{ fontSize: "1.2rem", width: 70, color: ["#bdbdbd", "#63AD45", "#E9D352", "#F9ABFF"][b] }}>BLOCK {b + 1}</span>
            <span className="mono" style={{ fontSize: "1.3rem" }}>{bl.filter((s) => lost.has(s)).length} lost / {m} parity</span>
            <span className="tag" style={{ color: ok[b] ? "#63AD45" : "#ff6b6b" }}>{ok[b] ? "decodable" : "unrecoverable"}</span>
          </div>
        ))}
      </div>
      <p className="mono" style={{ fontSize: "1.3rem", color: "var(--paper-50)", margin: 0 }}>
        Overhead {((m / k) * 100).toFixed(0)}% · any {k} of {n} packets rebuild a block · extra delay ≈ {n * depth} packet times
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ decision explorer */
export function DecisionExplorer() {
  const [deadline, setDeadline] = useState(150);
  const [rtt, setRtt] = useState(60);
  const [eta, setEta] = useState(40);
  const [hasFec, setHasFec] = useState(true);
  const now = 20; // loss detected 20 ms after capture
  const d = decide({ now, deadline, rtt, fecEta: hasFec ? eta : null });
  const scale = (ms) => `${Math.min(100, (ms / 400) * 100)}%`;
  const color = { wait_fec: "#4DC5E5", nack: "#F9ABFF", skip: "#ff6b6b" }[d.action];
  return (
    <div className="panel panel-inner" style={{ display: "grid", gap: "2rem" }}>
      <span className="tag">Receiver · one missing packet, detected 20 ms after capture</span>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "1rem" }}>
        <DarkSlider label="Deadline D" value={deadline} min={60} max={400} step={10} unit=" ms" onChange={setDeadline} />
        <DarkSlider label="RTT estimate" value={rtt} min={10} max={300} step={10} unit=" ms" onChange={setRtt} />
        <DarkSlider label="Parity arrives at" value={eta} min={25} max={380} step={5} unit=" ms" onChange={setEta} />
        <DarkToggle label="FEC on this block" value={hasFec} onChange={setHasFec} options={[[true, "Yes"], [false, "No"]]} />
      </div>
      <div style={{ position: "relative", height: 100, borderTop: "1px solid #2a2a2a", marginTop: "1rem" }}>
        {[["capture", 0, "#8a8a8a", 4], ["lost", now, "#ff6b6b", 18], ["deadline", deadline, "#fafafa", 4]].map(([l, t, c, top]) => (
          <div key={l} style={{ position: "absolute", left: scale(t), top: 0, height: "100%", borderLeft: `2px solid ${c}`, transition: "left .4s var(--ease-expo)" }}>
            <span className="mono" style={{ fontSize: "1.1rem", color: c, position: "absolute", top, left: 6, whiteSpace: "nowrap" }}>{l} {t} ms</span>
          </div>
        ))}
        {hasFec && <div style={{ position: "absolute", left: scale(eta), top: 38, width: 12, height: 18, borderRadius: 3, background: "#4DC5E5", transition: "left .4s var(--ease-expo)" }} title="parity" />}
        <div style={{ position: "absolute", left: scale(now), width: `calc(${scale(rtt)})`, top: 70, height: 8, borderRadius: 4, background: "#F9ABFF", opacity: 0.8, transition: "all .4s var(--ease-expo)" }} title="one round trip" />
        <span className="mono" style={{ position: "absolute", left: scale(now + rtt), top: 66, marginLeft: 8, fontSize: "1.1rem", color: "#F9ABFF" }}>NACK answer</span>
      </div>
      <div className="row" style={{ gap: "1.6rem" }}>
        <span style={{ fontSize: "3.6rem", color }}>{{ wait_fec: "Wait for FEC", nack: "Send NACK", skip: "Skip" }[d.action]}</span>
        <span className="mono" style={{ fontSize: "1.3rem", color: "var(--paper-65)" }}>{d.reason}</span>
      </div>
    </div>
  );
}
