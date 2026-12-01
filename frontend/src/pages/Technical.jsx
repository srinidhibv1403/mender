import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { Caption, Reveal, SplitHeading } from "../components/Reveal.jsx";
import { HEADER } from "./HowItWorks.jsx";

const TOC = [["protocol", "Protocol"], ["model", "Analytical model"], ["controller", "Controller"], ["decision", "Decision rules"], ["estimators", "Estimators"], ["metrics", "Metrics"], ["timing", "Timing"], ["code", "Code map"], ["api", "API"], ["run", "Run it"]];

function Block({ id, caption, title, children }) {
  return (
    <section id={id} className="tech-block">
      <Caption>{caption}</Caption>
      <SplitHeading as="h2" className="h3">{title}</SplitHeading>
      <Reveal className="body stack tech-body" style={{ marginTop: "2.4rem", maxWidth: "70ch" }}>{children}</Reveal>
    </section>
  );
}
const Code = ({ children }) => <pre className="panel code">{children}</pre>;
const F = ({ children, note }) => (
  <div className="formula"><div className="mono">{children}</div>{note && <div className="small" style={{ color: "var(--ink-50)" }}>{note}</div>}</div>
);

export default function Technical() {
  const { hash } = useLocation();
  useEffect(() => { if (hash) setTimeout(() => document.querySelector(hash)?.scrollIntoView({ behavior: "smooth" }), 100); }, [hash]);
  return (
    <main>
      <section className="page-top container">
        <Caption>Technical details.</Caption>
        <SplitHeading as="h1" className="h1">Under the hood</SplitHeading>
      </section>
      <div className="container tech">
        <nav className="toc" aria-label="On this page">
          {TOC.map(([id, l]) => <a key={id} href={`#${id}`} onClick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: "smooth" }); }}>{l}</a>)}
        </nav>
        <div>
          <Block id="protocol" caption="Protocol." title="Five packet types over UDP.">
            <p>All multi-byte fields are big-endian. Every datagram starts with version (0xA1) and type. DATA, PARITY and RETX share a fixed 36-byte header; the media payload starts with frame_pkt_idx and frame_pkt_cnt (u16 each), which FEC protects too.</p>
            <div style={{ overflowX: "auto" }}>
              <table className="data">
                <thead><tr><th>Offset</th><th>Size</th><th>Field</th><th>Meaning</th></tr></thead>
                <tbody>{HEADER.map(([o, s, n, d]) => <tr key={n}><td>{o}</td><td>{s}</td><td className="mono">{n}</td><td style={{ whiteSpace: "normal" }}>{d}</td></tr>)}</tbody>
              </table>
            </div>
            <p><span className="mono" style={{ color: "var(--c-true-black)" }}>FEEDBACK</span> (type 4, receiver → sender, every 100 ms): report_seq, highest_wire_seq, expected, received, loss-transition counts c00 c01 c10 c11, echo_wire_seq + hold_us for RTT, and the RFC 3550 jitter estimate.</p>
            <p><span className="mono" style={{ color: "var(--c-true-black)" }}>NACK</span> (type 5): count, nack_seq, then count × (pid u32, blp u16) in RFC 4585 generic-NACK style: pid is a lost media_seq, bit i of blp marks pid + i + 1 lost too.</p>
          </Block>

          <Block id="model" caption="Analytical model." title="FEC + ARQ under burst loss.">
            <F note="Gilbert–Elliott: P(G→B) = p, P(B→G) = r. Bad-state share, mean loss and mean burst length.">π_B = p / (p + r) &nbsp;·&nbsp; ε = π_G h_G + π_B h_B &nbsp;·&nbsp; burst = 1 / r</F>
            <F note="d-step transition matrix, for block members d wire slots apart (λ = 1 − p − r).">P^d = Π + λ^d (I − Π)</F>
            <F note="Residual loss per source packet after a systematic MDS code: a block fails when more than n − k members are lost.">q_fec = (1/n) Σ_(j &gt; n−k) j · P_n(j)</F>
            <F note="With m retransmission attempts that fit the deadline; ρ = P(loss one RTT later | loss now).">q = q_fec · ρ · ε^(m−1) &nbsp;·&nbsp; O = (n−k)/k + q_fec (1 + ρ + ρε + …)</F>
            <F note="FEC delay of a group, and ARQ attempts left after waiting τ_w for FEC (μ = 5 ms processing margin).">τ_fec = n·d / R &nbsp;·&nbsp; m = ⌊(D − OWD − τ_w − μ) / (RTT^ + μ)⌋</F>
            <p>P_n(j), the probability that j of n block members are lost, comes from a forward recursion over the chain's states. The model is checked against Monte Carlo simulation (figure F7, model_vs_montecarlo.csv).</p>
          </Block>

          <Block id="controller" caption="Controller." title="Cheapest code that meets the target.">
            <F note="Searched on every feedback report, over k ∈ {4, 6, 8, 10, 12, 16}, n − k ∈ {0…8}, d ∈ {1, 2, 4, 8}, plus “no FEC”.">minimise O(k, n, d) &nbsp;s.t.&nbsp; q ≤ q* · OWD + τ_fec + μ ≤ D · O ≤ O_max</F>
            <p>If no candidate meets q*, the one with the lowest residual is used. A 10% hysteresis keeps the current code while it still meets the target and the alternative is not clearly cheaper. No RTT threshold is hard-coded: when RTT ≪ D many ARQ attempts fit and FEC switches off; as RTT approaches D, attempts vanish and FEC takes over, deeper for longer bursts. The Bolot baseline is the same optimiser fed a loss-rate-only channel, with d = 1 and no ARQ.</p>
          </Block>

          <Block id="decision" caption="Decision rules." title="Per missing packet, cheapest first.">
            <Code>{`fec_ok        = t_fec known and t_fec + μ ≤ T
nack_now_ok   = t + RTT^ + μ < T
nack_later_ok = t_fec + 2μ + RTT^ < T

1. fec_ok and (nack_later_ok or not nack_now_ok)
     → WAIT for FEC, re-check at t_fec + μ
2. fec_ok and nack_now_ok
     → WAIT if p_fec ≥ min(p_arq, p_need), else NACK
3. nack_now_ok
     → NACK, re-check at t + RTT^ + μ
4. otherwise
     → SKIP (conceal; never request late data)`}</Code>
            <p>Naive ARQ (the baseline) always NACKs. The sender adds a deadline guard: a NACK for a packet that can no longer arrive in time is dropped instead of answered.</p>
          </Block>

          <Block id="estimators" caption="Estimators." title="RTT and channel, online.">
            <F note="Jacobson/Karels with RFC 6298 gains α = 1/8, β = 1/4. The conservative value RTT^ is used for every deadline check.">RTT^ = SRTT + 4 · RTTVAR</F>
            <F note="Maximum-likelihood Gilbert estimate from the transition counts, with a Beta(1, 1) prior and exponential forgetting.">p̂ = (c01 + 1) / (c00 + c01 + 2) &nbsp;·&nbsp; r̂ = (c10 + 1) / (c10 + c11 + 2)</F>
          </Block>

          <Block id="metrics" caption="Metrics." title="Defined once, used everywhere.">
            <table className="data"><tbody>
              {[["On-time packet ratio", "source packets usable by their deadline / source packets sent"],
                ["On-time frame ratio", "frames whose every packet was usable by the frame deadline / frames sent"],
                ["Raw PDR", "original source packets that arrived (before recovery) / sent"],
                ["Latency", "time a packet became usable (arrival, FEC or ARQ) − capture time"],
                ["Jitter", "RFC 3550 interarrival jitter over original DATA packets"],
                ["Goodput", "media bytes of on-time source packets / stream duration"],
                ["Overhead", "(parity + retransmission bytes) / original data bytes"],
                ["Useless retransmissions", "arrived after the deadline, or for a packet already usable"]].map(([a, b]) => (
                <tr key={a}><td>{a}</td><td style={{ whiteSpace: "normal", color: "var(--ink-65)" }}>{b}</td></tr>))}
            </tbody></table>
          </Block>

          <Block id="timing" caption="Timing." title="Millisecond deadlines on Windows.">
            <p>asyncio's default clock on Windows ticks every 15.6 ms, so a 2 ms sleep takes ~16 ms. All processes run on a custom loop (perf_counter + timeBeginPeriod(1)) that brings sleep error down to ~0.5 ms (p50) and 1.2 ms (p95). On battery, Windows coalesces timers and the proxy releases delayed packets ~12 ms late (p95), so experiments run on mains power and a checker flags disturbed runs.</p>
          </Block>

          <Block id="code" caption="Code map." title="Where everything lives.">
            <table className="data"><tbody>
              {[["hfec/protocol.py", "wire format: pack/unpack all five packet types"], ["hfec/sender.py · receiver.py", "the two endpoints"], ["hfec/proxy.py · channel.py", "impairment proxy and loss models"],
                ["hfec/fec/", "GF(256) arithmetic, XOR and Cauchy Reed–Solomon codecs, interleaved blocks"], ["hfec/recovery.py", "per-packet wait / NACK / skip decision"],
                ["hfec/estimator.py", "RTT, loss transitions, Gilbert estimator"], ["hfec/model.py · controller.py", "analytical model and FEC/ARQ optimiser"],
                ["hfec/policy.py", "one policy per mode"], ["hfec/metrics.py · telemetry.py", "measurement and live telemetry"],
                ["experiments/", "single runs, YAML sweeps, run checks, plots"], ["api/server.py", "WebSocket + HTTP control/metrics server"], ["tests/", "pytest suite: unit, loopback, pipeline, API"],
                ["frontend/", "this site"]].map(([a, b]) => (
                <tr key={a}><td className="mono">{a}</td><td style={{ whiteSpace: "normal", color: "var(--ink-65)" }}>{b}</td></tr>))}
            </tbody></table>
          </Block>

          <Block id="api" caption="API v1.0." title="How this site talks to the system.">
            <p>WebSocket at <span className="mono">ws://127.0.0.1:8765/ws</span> for live push and commands; HTTP at <span className="mono">/api/…</span> with CORS open. Metrics arrive every 200 ms with a 1-second window and session totals.</p>
            <Code>{`→ { "cmd": "start", "id": 1, "config": { "mode": "hybrid", "deadline_ms": 150,
                                         "loss_pct": 5, "burst": true, "rtt_ms": 50 } }
→ { "cmd": "set", "id": 2, "params": { "loss_pct": 10, "burst_len": 6 } }   // live, no restart
→ { "cmd": "stop", "id": 3 }

← { "type": "ack", "id": 2, "ok": true, "error": null }
← { "type": "state", "running": true, "session_id": "…", "config": { … }, "modes": [ … ] }
← { "type": "metrics", "t": 12.4, "window": { "ontime_pkt_ratio": 0.996, … },
    "total": { … }, "controller": { "k": 8, "n": 10, "depth": 2, … }, "channel": { … } }
← { "type": "event", "event": "finished", "result": { … } }`}</Code>
            <table className="data"><tbody>
              {[["GET /api/state", "the state message"], ["POST /api/control", "any command; returns its ack"], ["GET /api/metrics", "latest metrics (null when idle)"],
                ["GET /api/results/latest", "final result of the last session"], ["GET /video.mjpg", "MJPEG stream of received frames"]].map(([a, b]) => (
                <tr key={a}><td className="mono">{a}</td><td style={{ color: "var(--ink-65)" }}>{b}</td></tr>))}
            </tbody></table>
            <p>Live settings: loss_pct, burst, burst_len, rtt_ms, jitter_ms, reorder. Everything else restarts the session. Full reference: API.md.</p>
          </Block>

          <Block id="run" caption="Run it." title="From clone to live demo.">
            <Code>{`python -m venv .venv && .venv\\Scripts\\activate
pip install -r requirements.txt
python -m pytest                       # tests
python -m api.server                   # backend on :8765

cd frontend
npm install
npm run dev                            # this site on :5173`}</Code>
          </Block>
        </div>
      </div>
    </main>
  );
}
