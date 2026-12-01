import { useEffect, useMemo, useState } from "react";
import { Caption, Reveal, SplitHeading } from "../components/Reveal.jsx";
import { useCsv } from "../components/Widgets.jsx";
import { FIGURES, MODES, modeByT3, num } from "../lib/data.js";

const EXPERIMENTS = [
  ["A", "Loss sweep", "300 runs", "How does each mode cope as loss grows, random vs bursty?", "loss 0–20% · random and burst (L 4) · RTT 50 · D 150 · 5 modes · 5 seeds · 20 s", "F8, F9, F11–F14, F17"],
  ["B", "RTT × deadline", "225 runs", "How does the FEC/ARQ balance move as RTT approaches the deadline?", "RTT 10/50/150 × D 100/150/300 · 5% burst loss · 5 modes · 5 seeds", "F10, F17"],
  ["C", "Adaptation", "12 runs", "How fast do the estimator and controller follow a changing channel?", "0% → 5% random → 10% burst (L 6) → 2% random, 10 s each · 4 modes · 3 seeds", "F6, F15"],
  ["E", "Ablation", "120 runs", "Which parts of the hybrid matter?", "no burst model · no interleaving · fixed FEC + deadline ARQ · deadline ARQ alone · 3 seeds", "Table T4"],
];
const COLS = ["on-time pkts (%)", "on-time frames (%)", "overhead (%)", "p95 latency (ms)", "jitter (ms)", "goodput (kb/s)", "useless retx"];
const HIGHER = { "on-time pkts (%)": true, "on-time frames (%)": true, "goodput (kb/s)": true };
const T4_LABEL = { "Hybrid (ours)": "hybrid", "Hybrid, no burst model": "hybrid_noburst", "Hybrid, no interleaving": "hybrid_nointerleave", "Fixed FEC + deadline ARQ": "fec_arq", "Deadline-aware ARQ": "arq_dl" };

function ResultTable({ rows, labelMap }) {
  const scenarios = useMemo(() => [...new Set((rows || []).map((r) => r.scenario))], [rows]);
  const [sc, setSc] = useState(null);
  const [sort, setSort] = useState(null);
  useEffect(() => { if (scenarios.length && !sc) setSc(scenarios[0]); }, [scenarios, sc]);
  if (!rows) return <p className="caption">loading…</p>;
  let view = rows.filter((r) => r.scenario === sc);
  if (sort) view = [...view].sort((a, b) => (num(b[sort]) - num(a[sort])) * (HIGHER[sort] ? 1 : -1));
  const best = Object.fromEntries(COLS.map((c) => {
    const vals = view.map((r) => num(r[c])).filter((v) => !isNaN(v));
    return [c, HIGHER[c] ? Math.max(...vals) : Math.min(...vals)];
  }));
  return (
    <div>
      <div className="seg" style={{ marginBottom: "2rem" }}>
        {scenarios.map((s) => <button key={s} className={s === sc ? "on" : ""} onClick={() => setSc(s)}>{s}</button>)}
      </div>
      <div style={{ overflowX: "auto" }}>
        <table className="data">
          <thead><tr><th>Mode</th>{COLS.map((c) => <th key={c}><button className="th-btn" onClick={() => setSort(sort === c ? null : c)}>{c}{sort === c ? " ↓" : ""}</button></th>)}</tr></thead>
          <tbody>{view.map((r) => {
            const m = labelMap[r.mode];
            return (
              <tr key={r.mode}>
                <td><span className="chip"><i style={{ background: MODES[m]?.hex }} />{r.mode}</span></td>
                {COLS.map((c) => <td key={c} style={{ color: num(r[c]) === best[c] && c !== "jitter (ms)" ? "var(--c-true-black)" : "var(--ink-50)" }}>{r[c]}</td>)}
              </tr>);
          })}</tbody>
        </table>
      </div>
      <p className="caption" style={{ marginTop: "1.2rem" }}>Mean ± 95% confidence interval over seeds. Best value per column in black. Click a column to sort.</p>
    </div>
  );
}

function Gallery() {
  const [topic, setTopic] = useState("all");
  const [open, setOpen] = useState(null);
  const figs = FIGURES.filter((f) => f.f.match(/F([5-9]|1\d)_/) && (topic === "all" || f.topic === topic));
  useEffect(() => {
    const k = (e) => e.key === "Escape" && setOpen(null);
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);
  return (
    <>
      <div className="seg" style={{ marginBottom: "3rem" }}>
        {[["all", "All"], ["validation", "Validation"], ["performance", "Performance"], ["adaptation", "Adaptation"]].map(([v, l]) => (
          <button key={v} className={topic === v ? "on" : ""} onClick={() => setTopic(v)}>{l}</button>
        ))}
      </div>
      <div className="grid">
        {figs.map((f, i) => (
          <Reveal key={f.f} delay={(i % 3) * 80} style={{ gridColumn: "span 4" }} className="fig">
            <button onClick={() => setOpen(f)} className="card-light" style={{ border: 0, padding: "1.6rem", width: "100%", cursor: "zoom-in", display: "block" }}>
              <img src={`/figures/${f.f}.png`} alt={f.t} loading="lazy" style={{ mixBlendMode: "multiply", aspectRatio: "4 / 3", objectFit: "contain", width: "100%" }} />
            </button>
            <div style={{ marginTop: "1.2rem", fontSize: "1.8rem" }}>{f.f.split("_")[0]} · {f.t}</div>
            <p className="small" style={{ color: "var(--ink-50)", margin: "0.4rem 0 0" }}>{f.take}</p>
          </Reveal>
        ))}
      </div>
      {open && (
        <div className="lightbox" onClick={() => setOpen(null)} role="dialog" aria-label={open.t}>
          <img src={`/figures/${open.f}.png`} alt={open.t} />
          <p className="small" style={{ color: "var(--c-light)" }}>{open.f.split("_")[0]} · {open.t}: {open.take} <span style={{ opacity: 0.5 }}>(Esc to close)</span></p>
        </div>
      )}
    </>
  );
}

export default function Results() {
  const t3 = useCsv("/tables/T3_main_results.csv");
  const t4 = useCsv("/tables/T4_ablation.csv");
  const speed = useCsv("/tables/fec_speed.csv");
  return (
    <main>
      <section className="page-top container center" style={{ textAlign: "center" }}>
        <Caption>Results.</Caption>
        <SplitHeading as="h1" className="h1">657 runs, one answer</SplitHeading>
        <Reveal delay={200}><p className="h4 center" style={{ marginTop: "2.4rem" }}>Four experiments on one laptop, over loopback, through the impairment proxy. Every number below comes from the run summaries in results/ and the report's tables.</p></Reveal>
      </section>

      <section className="section container">
        <div className="grid">
          {EXPERIMENTS.map(([id, t, n, q, grid, figs], i) => (
            <Reveal key={id} delay={i * 80} className="card-light" style={{ gridColumn: "span 3", padding: "2.4rem", display: "flex", flexDirection: "column", gap: "1.2rem", minHeight: "36rem" }}>
              <div className="row between"><span className="mono" style={{ fontSize: "1.3rem", color: "var(--ink-50)" }}>EXPERIMENT {id}</span><span className="mono" style={{ fontSize: "1.3rem", color: "var(--ink-50)" }}>{n}</span></div>
              <div className="h4">{t}</div>
              <p className="small" style={{ margin: 0 }}>{q}</p>
              <p className="small" style={{ color: "var(--ink-50)", margin: "auto 0 0" }}>{grid}</p>
              <span className="mono" style={{ fontSize: "1.2rem", color: "var(--ink-50)" }}>→ {figs}</span>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="section container">
        <div className="grid" style={{ alignItems: "start" }}>
          <div style={{ gridColumn: "1 / span 5" }}>
            <Caption>Key findings.</Caption>
            <SplitHeading as="h3" className="h3">What the numbers say.</SplitHeading>
          </div>
          <ol className="findings" style={{ gridColumn: "7 / span 6" }}>
            {[
              "With 5% burst loss at RTT 50 and D 150, the hybrid delivers 99.33% of packets on time, against 95.55% for fixed RS(10,12) and 94.20% for plain UDP.",
              "Under burst loss, loss-rate-only adaptive FEC (Bolot) barely beats fixed FEC: 95.84% vs 95.55%. Modelling bursts is what makes the difference.",
              "When RTT equals the deadline (150 ms), naive ARQ is no better than plain UDP (94.25% vs 94.20%) and sends 244 useless retransmissions; the hybrid switches to FEC, sends none, and reaches 97.81%.",
              "When there is time for a round trip (RTT 150, D 300), the hybrid leans on ARQ: overhead falls to 11.4% while staying at 99.15% on time.",
              "The price is bandwidth when the deadline is tight: 81–82% overhead at RTT 150 / D 150 and RTT 50 / D 100.",
              "Ablation: at RTT 120 / D 150, removing the burst model drops on-time packets from 98.24% to 95.63%; removing interleaving changes little in these scenarios.",
            ].map((t, i) => <Reveal as="li" key={i} delay={i * 60}><span className="mono">{String(i + 1).padStart(2, "0")}</span><span>{t}</span></Reveal>)}
          </ol>
        </div>
      </section>

      <section className="section container" id="main">
        <Caption>Table T3.</Caption>
        <SplitHeading as="h3" className="h3">Main results by scenario.</SplitHeading>
        <Reveal style={{ marginTop: "4rem" }}><ResultTable rows={t3} labelMap={modeByT3} /></Reveal>
      </section>

      <section className="section container" id="figures">
        <Caption>Figures.</Caption>
        <SplitHeading as="h3" className="h3">Every chart from the report.</SplitHeading>
        <div style={{ marginTop: "4rem" }}><Gallery /></div>
      </section>

      <section className="section container" id="ablation">
        <Caption>Table T4.</Caption>
        <SplitHeading as="h3" className="h3">Taking the hybrid apart.</SplitHeading>
        <Reveal><p className="body" style={{ margin: "2.4rem 0 4rem" }}>Each variant removes one ingredient: the burst model, interleaving, adaptation (fixed FEC + deadline-aware ARQ), or FEC entirely (deadline-aware ARQ alone). Burst length 6.</p></Reveal>
        <Reveal><ResultTable rows={t4} labelMap={T4_LABEL} /></Reveal>
      </section>

      <section className="section container">
        <div className="grid" style={{ alignItems: "start" }}>
          <div style={{ gridColumn: "1 / span 5" }}>
            <Caption>Codec speed.</Caption>
            <SplitHeading as="h3" className="h3">Fast enough for real time.</SplitHeading>
            <Reveal><p className="body" style={{ marginTop: "2.4rem" }}>Encode and decode cost per block, Python + NumPy over GF(256), on the same laptop. XOR parity is cheapest; Reed–Solomon cost grows with block size, from about 0.4 ms to decode RS(10,12) to about 2.6 ms for RS(16,24).</p></Reveal>
          </div>
          <Reveal style={{ gridColumn: "7 / span 6", overflowX: "auto" }}>
            <table className="data">
              <thead><tr><th>Code</th><th>Codec</th><th>Overhead</th><th>Encode µs</th><th>Decode µs</th><th>Decode MB/s</th></tr></thead>
              <tbody>{(speed || []).map((r) => (
                <tr key={r.code}><td>{r.code}</td><td>{r.codec.replace("Codec", "")}</td><td>{r.overhead_pct}%</td><td>{r.encode_us_per_block}</td><td>{r.decode_us_per_block}</td><td>{r.decode_MBps}</td></tr>
              ))}</tbody>
            </table>
          </Reveal>
        </div>
      </section>

      <section className="section container">
        <div className="grid">
          <Reveal className="card-light" style={{ gridColumn: "span 6", padding: "3.2rem" }}>
            <span className="caption">Method.</span>
            <p className="small" style={{ margin: 0 }}>All processes on one Windows laptop, over loopback. A high-resolution clock (perf_counter + timeBeginPeriod(1)) cuts sleep error from ~16 ms to ~0.5 ms. Runs were made on mains power with sleep disabled; a validity check flags runs with timer stalls, and flagged runs were deleted and re-run.</p>
          </Reveal>
          <Reveal className="card-light" delay={100} style={{ gridColumn: "span 6", padding: "3.2rem" }}>
            <span className="caption">Limitations.</span>
            <p className="small" style={{ margin: 0 }}>The network is emulated, not real: loss follows a model, and all processes share one CPU. The source is constant-bitrate. Python timing limits how small a deadline we can test. Results show trends between modes, not absolute performance on the internet.</p>
          </Reveal>
        </div>
      </section>
    </main>
  );
}
