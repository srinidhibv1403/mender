// Shared project data: recovery modes, report scenarios, headline numbers (Table T3).

export const MODES = {
  plain: { label: "Plain UDP", short: "Plain", color: "var(--mode-plain)", hex: "#8E8E93", t3: "Plain UDP",
    line: "Does no recovery, so lost packets stay lost. It sets the lower bound." },
  fixed_fec: { label: "Fixed FEC RS(10,12)", short: "Fixed FEC", color: "var(--mode-fixed)", hex: "#FF9500", t3: "Fixed FEC RS(10,12)",
    line: "Sends two parity packets for every ten data packets (20% overhead) and never adapts." },
  arq: { label: "ARQ (naive NACK)", short: "ARQ", color: "var(--mode-arq)", hex: "#AF52DE", t3: "ARQ (naive NACK)",
    line: "Asks again for every lost packet, even when the resend cannot arrive in time." },
  bolot: { label: "Adaptive FEC (Bolot)", short: "Adaptive FEC", color: "var(--mode-bolot)", hex: "#34C759", t3: "Adaptive FEC (Bolot)",
    line: "Sizes FEC from the measured loss rate only. It ignores bursts and the RTT, and never resends." },
  hybrid: { label: "Hybrid (ours)", short: "Hybrid", color: "var(--mode-hybrid)", hex: "#0071E3", t3: "Hybrid (ours)",
    line: "Chooses FEC, a retransmission or a skip per packet, sized from a burst-loss model, RTT and deadline." },
  arq_dl: { label: "Deadline-aware ARQ", short: "ARQ + deadline", color: "#9a9a9a", hex: "#9A9A9A",
    line: "Ablation: only asks again when the resend can still arrive in time." },
  fec_arq: { label: "Fixed FEC + deadline ARQ", short: "FEC + ARQ", color: "#7a7a7a", hex: "#7A7A7A",
    line: "Ablation: fixed RS(10,12) plus deadline-aware ARQ." },
  hybrid_noburst: { label: "Hybrid, no burst model", short: "No burst model", color: "#5a8fa0", hex: "#5A8FA0",
    line: "Ablation: the hybrid with the channel modelled as independent loss." },
  hybrid_nointerleave: { label: "Hybrid, no interleaving", short: "No interleaving", color: "#8fc6d4", hex: "#8FC6D4",
    line: "Ablation: the hybrid with interleaving depth fixed to 1." },
};
export const MAIN_MODES = ["plain", "fixed_fec", "arq", "bolot", "hybrid"];
export const modeByT3 = Object.fromEntries(Object.entries(MODES).filter(([, m]) => m.t3).map(([k, m]) => [m.t3, k]));

// Scenarios from the report (Table T3). `config` is sent with `start` from the Live Demo.
export const SCENARIOS = [
  { id: "random5", title: "5% Random Loss", sub: "RTT 50 · D 150", t3: "5% random, RTT 50, D 150",
    config: { loss_pct: 5, burst: false, rtt_ms: 50, deadline_ms: 150, jitter_ms: 5 } },
  { id: "burst5", title: "5% Burst Loss", sub: "RTT 50 · D 150", t3: "5% burst, RTT 50, D 150",
    config: { loss_pct: 5, burst: true, burst_len: 4, rtt_ms: 50, deadline_ms: 150, jitter_ms: 5 } },
  { id: "burst10", title: "10% Burst Loss", sub: "RTT 50 · D 150", t3: "10% burst, RTT 50, D 150",
    config: { loss_pct: 10, burst: true, burst_len: 6, rtt_ms: 50, deadline_ms: 150, jitter_ms: 5 } },
  { id: "rtteqd", title: "RTT Equals Deadline", sub: "RTT 150 · D 150", t3: "5% burst, RTT 150, D 150",
    config: { loss_pct: 5, burst: true, burst_len: 4, rtt_ms: 150, deadline_ms: 150, jitter_ms: 5 } },
  { id: "tight", title: "Tight Deadline", sub: "RTT 50 · D 100", t3: "5% burst, RTT 50, D 100",
    config: { loss_pct: 5, burst: true, burst_len: 4, rtt_ms: 50, deadline_ms: 100, jitter_ms: 5 } },
  { id: "long", title: "Long Round Trip", sub: "RTT 150 · D 300", t3: "5% burst, RTT 150, D 300",
    config: { loss_pct: 5, burst: true, burst_len: 4, rtt_ms: 150, deadline_ms: 300, jitter_ms: 5 } },
];

export const TEAM = [
  { name: "Shashank Ravindra Karanam", usn: "1BM23CS312", role: "Introduction & live demo" },
  { name: "Sohan R", usn: "1BM23CS336", role: "Protocol, proxy & FEC codec" },
  { name: "Srinidhi BV", usn: "1BM23CS339", role: "Burst model, estimator & controller" },
  { name: "Srujan KR", usn: "1BM23CS340", role: "Experiments & results" },
];
export const GUIDE = { name: "Bhavana Ramesh Haleritti", title: "Assistant Professor" };

export const FIGURES = [
  { f: "F1_architecture", t: "System architecture", topic: "design", take: "Sender, impairment proxy and receiver on loopback, with the feedback path back to the sender." },
  { f: "F2_header_layout", t: "Packet header", topic: "design", take: "The fixed 36-byte media header carried by every DATA, PARITY and RETX packet." },
  { f: "F3_sequence_diagram", t: "Frame journey", topic: "design", take: "A lost packet is rebuilt by FEC, retransmitted, or skipped, whichever meets the deadline." },
  { f: "F4_gilbert_elliott", t: "Gilbert–Elliott channel", topic: "design", take: "A two-state Markov chain that produces bursts of loss with the same mean rate." },
  { f: "F5_proxy_validation", t: "Proxy validation", topic: "validation", take: "The impairment proxy delivers the loss and delay it was configured for." },
  { f: "F6_estimator_tracking", t: "Estimator tracking", topic: "validation", take: "The online Gilbert–Elliott estimate follows the true loss rate and burst length within seconds." },
  { f: "F7_model_validation", t: "Model vs Monte Carlo", topic: "validation", take: "The analytical residual-loss model matches simulation across codes and channels." },
  { f: "F8_ontime_vs_loss", t: "On-time vs loss", topic: "performance", take: "Share of packets usable by their deadline as the loss rate grows, per mode." },
  { f: "F9_overhead_vs_loss", t: "Overhead vs loss", topic: "performance", take: "The bandwidth each mode spends on parity and retransmissions as loss grows." },
  { f: "F10_ontime_vs_rtt", t: "On-time vs RTT", topic: "performance", take: "As RTT approaches the deadline, ARQ collapses and the hybrid switches to FEC." },
  { f: "F11_latency_cdf", t: "Latency CDF", topic: "performance", take: "Distribution of capture-to-usable latency per mode, at 10% burst loss and RTT 50 ms." },
  { f: "F12_jitter_vs_loss", t: "Jitter vs loss", topic: "performance", take: "Interarrival jitter per mode as loss grows: it stays around 4 ms for all of them." },
  { f: "F13_goodput_vs_loss", t: "Goodput vs loss", topic: "performance", take: "Media delivered on time per mode, against the 2000 kb/s source rate." },
  { f: "F14_recovery_breakdown", t: "Recovery breakdown", topic: "performance", take: "How each mode recovers packets: FEC, ARQ, or not at all." },
  { f: "F15_adaptation_timeline", t: "Adaptation timeline", topic: "adaptation", take: "When the channel changes, the controller re-sizes its code within seconds." },
  { f: "F16_decision_map", t: "Controller decision map", topic: "adaptation", take: "Low RTT: ARQ alone. RTT near the deadline: FEC, deeper for longer bursts." },
  { f: "F17_efficiency_frontier", t: "Efficiency frontier", topic: "adaptation", take: "On-time delivery against overhead for every mode: the trade-off each one makes." },
];

/** Minimal CSV parser (quoted fields, no embedded newlines). */
export function parseCsv(text) {
  const rows = text.trim().split(/\r?\n/).map((line) => {
    const out = []; let cur = ""; let q = false;
    for (const ch of line) {
      if (ch === '"') q = !q;
      else if (ch === "," && !q) { out.push(cur); cur = ""; }
      else cur += ch;
    }
    out.push(cur);
    return out;
  });
  const [head, ...body] = rows;
  return body.map((r) => Object.fromEntries(head.map((h, i) => [h, r[i]])));
}

export const num = (s) => (s == null || s === "" ? NaN : parseFloat(String(s).split("±")[0]));
