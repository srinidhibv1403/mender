import { useState } from "react";
import { Link } from "react-router-dom";
import { Caption, Reveal, SplitHeading } from "../components/Reveal.jsx";
import { ControllerExplorer, DarkSlider, DarkToggle, DecisionExplorer, FecPlayground, LossStrip } from "../components/Widgets.jsx";
import { MODES } from "../lib/data.js";

const PARTS = [
  ["Source", "Produces frames at a fixed rate: synthetic data or a video file. Each frame gets a capture timestamp; its deadline is capture + D."],
  ["Sender", "Splits frames into packets, groups them into Reed–Solomon blocks (k data + n−k parity, interleaved d deep), paces them onto the wire, keeps copies for retransmission and runs the controller on every feedback report."],
  ["Impairment proxy", "Sits between sender and receiver on loopback. Drops packets (independent or Gilbert–Elliott bursts), adds delay and jitter, can reorder, and reports exactly what it did (ground truth)."],
  ["Receiver", "Detects gaps from wire sequence numbers, decodes FEC, decides per missing packet whether to wait, NACK or skip, plays frames out at their deadline and sends FEEDBACK every 100 ms."],
  ["API server", "Starts the three processes, collects their telemetry every 200 ms and streams it to this site over a WebSocket."],
];

export const HEADER = [
  [0, 1, "version", "0xA1, protocol version"],
  [1, 1, "type", "1 DATA · 2 PARITY · 3 RETX"],
  [2, 1, "flags", "bit0 end of frame · bit1 keyframe · bit2 FEC-protected"],
  [3, 1, "depth", "interleaving depth d of the block"],
  [4, 4, "wire_seq", "transmission order; every datagram gets one (used to detect loss)"],
  [8, 4, "media_seq", "source packet number (0 for parity)"],
  [12, 4, "frame_id", "which frame the packet belongs to"],
  [16, 8, "capture_ts", "sender clock in µs; deadline = capture_ts + deadline_ms"],
  [24, 2, "deadline_ms", "playout budget D"],
  [26, 4, "block_id", "(group << 8) | offset — the d interleaved blocks form a group"],
  [30, 1, "block_idx", "0..k−1 source, k..n−1 parity"],
  [31, 1, "k", "source packets per block"],
  [32, 1, "n", "total packets per block"],
  [33, 1, "rtt_hint", "sender's RTT estimate in 2 ms units (0 = unknown)"],
  [34, 2, "payload_len", "bytes of payload that follow"],
];
const FIELD_COLORS = ["#3c3c3c", "#4a4a4a", "#5a5a5a", "#6a6a6a", "#4DC5E5", "#63AD45", "#E9D352", "#F9ABFF", "#ff6b6b", "#8fc6d4", "#b6b6b6", "#9a9a9a", "#7a7a7a", "#5a8fa0", "#d8d8d8"];

function HeaderExplorer() {
  const [sel, setSel] = useState(4);
  return (
    <div className="panel panel-inner" style={{ display: "grid", gap: "2rem" }}>
      <span className="tag">Media header · 36 bytes · big-endian</span>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(12, 1fr)", gap: 3 }}>
        {HEADER.flatMap(([off, size, name], fi) => Array.from({ length: size }, (_, b) => (
          <button key={`${fi}-${b}`} onClick={() => setSel(fi)} onMouseEnter={() => setSel(fi)} aria-label={name}
            style={{ height: 34, border: 0, borderRadius: 4, cursor: "pointer", background: FIELD_COLORS[fi], opacity: sel === fi ? 1 : 0.35, transition: "opacity .3s var(--ease-out)" }}>
            <span className="mono" style={{ fontSize: 9, color: "#0f0f0f" }}>{off + b}</span>
          </button>
        )))}
      </div>
      <div style={{ minHeight: "8rem" }}>
        <div className="row" style={{ gap: "1.2rem" }}>
          <span style={{ fontSize: "2.8rem" }} className="mono">{HEADER[sel][2]}</span>
          <span className="tag">offset {HEADER[sel][0]} · {HEADER[sel][1]} byte{HEADER[sel][1] > 1 ? "s" : ""}</span>
        </div>
        <p className="mono" style={{ fontSize: "1.4rem", color: "var(--paper-65)", margin: "1rem 0 0" }}>{HEADER[sel][3]}</p>
      </div>
      <p className="mono" style={{ fontSize: "1.2rem", color: "var(--paper-50)", margin: 0 }}>Also on the wire: FEEDBACK (48 bytes: loss-transition counts c00..c11, RTT echo, jitter) and NACK (RFC 4585 pid + bitmask entries).</p>
    </div>
  );
}

function ChannelToy() {
  const [loss, setLoss] = useState(10);
  const [len, setLen] = useState(5);
  return (
    <div className="panel panel-inner" style={{ display: "grid", gap: "2rem" }}>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem" }}>
        <DarkSlider label="Mean loss" value={loss} min={1} max={30} unit="%" onChange={setLoss} />
        <DarkSlider label="Mean burst length" value={len} min={1} max={12} onChange={setLen} />
      </div>
      <div>
        <div className="tag" style={{ marginBottom: "1.2rem" }}>Random (Bernoulli)</div>
        <LossStrip lossPct={loss} burst={false} burstLen={1} n={200} seed={5} />
      </div>
      <div>
        <div className="tag" style={{ marginBottom: "1.2rem" }}>Bursty (Gilbert–Elliott)</div>
        <LossStrip lossPct={loss} burst burstLen={len} n={200} seed={5} />
      </div>
    </div>
  );
}

function Step({ caption, title, body, children, flip, id }) {
  return (
    <section className="section container" id={id}>
      <div className="grid" style={{ alignItems: "center" }}>
        <div style={{ gridColumn: flip ? "8 / span 5" : "1 / span 5", gridRow: 1 }}>
          <Caption>{caption}</Caption>
          <SplitHeading as="h3" className="h3">{title}</SplitHeading>
          <Reveal delay={150}><div className="body stack" style={{ marginTop: "2.4rem" }}>{body}</div></Reveal>
        </div>
        <Reveal style={{ gridColumn: flip ? "1 / span 6" : "7 / span 6", gridRow: 1 }}>{children}</Reveal>
      </div>
    </section>
  );
}

export default function HowItWorks() {
  const [part, setPart] = useState(1);
  return (
    <main>
      <section className="page-top container center" style={{ textAlign: "center" }}>
        <Caption>How it works.</Caption>
        <SplitHeading as="h1" className="h1">One packet at a time</SplitHeading>
        <Reveal delay={200}><p className="h4 center" style={{ marginTop: "2.4rem" }}>UDP drops packets and never says sorry. Live media cannot wait for TCP. Here is how Mender decides, for every lost packet, the cheapest fix that still arrives in time.</p></Reveal>
      </section>

      <Step caption="The problem." title="Late data is useless data." body={<>
        <p>A live frame has a playout deadline D: if a packet is not usable within D ms of capture, the frame glitches. Two classic fixes exist.</p>
        <p><span style={{ color: "var(--c-true-black)" }}>Forward error correction</span> sends extra parity up front: no delay, but it costs bandwidth all the time. <span style={{ color: "var(--c-true-black)" }}>Retransmission (ARQ)</span> costs almost no bandwidth, but each attempt takes a full round trip.</p>
        <p>When the round trip is short, ARQ wins. When it approaches the deadline, only FEC can help. Mender chooses between them continuously.</p></>}>
        <div className="grid" style={{ gridTemplateColumns: "1fr 1fr", rowGap: 0 }}>
          <div className="card-light" style={{ padding: "2.4rem" }}><div className="caption">FEC.</div><div className="h4">+ No added delay</div><div className="h4 mute">− Constant bandwidth cost</div></div>
          <div className="card-light" style={{ padding: "2.4rem" }}><div className="caption">ARQ.</div><div className="h4">+ Pays only for losses</div><div className="h4 mute">− One RTT per attempt</div></div>
        </div>
      </Step>

      <Step id="architecture" flip caption="The system." title="Three processes and a feedback loop." body={<>
        <p>Everything runs on one machine over loopback, so every millisecond can be measured. Click a part to see its job.</p>
        <div style={{ display: "grid", gap: "0.4rem" }}>
          {PARTS.map(([n], i) => (
            <button key={n} onClick={() => setPart(i)} className="h4" style={{ background: "none", border: 0, textAlign: "left", padding: "0.2rem 0", cursor: "pointer", color: part === i ? "var(--c-true-black)" : "var(--c-mute)", transition: "color .4s var(--ease-in-out)" }}>{n}</button>
          ))}
        </div>
        <p style={{ color: "var(--c-true-black)", minHeight: "7em" }}>{PARTS[part][1]}</p></>}>
        <div className="card-light" style={{ padding: "2.4rem" }}><img src="/figures/F1_architecture.png" alt="Architecture: source and sender, impairment proxy, receiver, with feedback and NACK paths" style={{ mixBlendMode: "multiply" }} /></div>
      </Step>

      <Step caption="The journey." title="What happens to one lost packet." body={<>
        <p>The receiver notices a gap in the wire sequence numbers, works out the missing packet's deadline T and when its block's parity should arrive, then chooses one of three outcomes.</p>
        <p>The sender has a final guard: it refuses NACKs for packets whose deadline has already passed.</p></>}>
        <div className="card-light" style={{ padding: "2.4rem" }}><img src="/figures/F3_sequence_diagram.png" alt="Sequence diagram of one frame: sent, packet lost, recovered by FEC, NACK, or skipped" style={{ mixBlendMode: "multiply" }} /></div>
      </Step>

      <Step id="packet" flip caption="The wire format." title="A 36-byte header built for deadlines." body={<>
        <p>Every packet carries its capture time and deadline, so any node can tell whether it is still worth anything.</p>
        <p>The block fields let the receiver place a missing packet inside its FEC block, even when the packet itself never arrived.</p></>}>
        <HeaderExplorer />
      </Step>

      <Step id="fec" caption="Forward error correction." title="Any k of n packets rebuild the block." body={<>
        <p>Reed–Solomon over GF(256) is an MDS code: from any k of the n packets in a block, all k data packets can be recovered.</p>
        <p>Bursts are the enemy: four losses in a row kill a block with two parity packets. Interleaving sends d blocks woven together, so a burst is spread across them, at the cost of waiting for n × d packets.</p>
        <p>Try a burst of 4 at depth 1, then at depth 2.</p></>}>
        <FecPlayground />
      </Step>

      <Step id="channel" flip caption="The channel." title="Same loss rate, very different networks." body={<>
        <p>The Gilbert–Elliott model has a Good and a Bad state. It enters Bad with probability p and leaves with probability r, so losses come in runs with mean length 1/r and mean rate p/(p+r).</p>
        <p>A controller that only measures the loss rate (Bolot-style) sees these two strips as identical. Ours does not.</p></>}>
        <ChannelToy />
      </Step>

      <Step id="estimation" caption="Estimation." title="Learning the channel from feedback." body={<>
        <p>Every 100 ms the receiver reports how often a received packet was followed by a lost one, and vice versa (counts c00, c01, c10, c11).</p>
        <p className="mono" style={{ fontSize: "1.5rem", color: "var(--c-true-black)" }}>p̂ = (c01 + 1) / (c00 + c01 + 2)<br />r̂ = (c10 + 1) / (c10 + c11 + 2)</p>
        <p>Round-trip time follows RFC 6298: RTT^ = SRTT + 4·RTTVAR, the conservative value used for every deadline check.</p></>}>
        <div className="card-light" style={{ padding: "2.4rem" }}><img src="/figures/F6_estimator_tracking.png" alt="Estimated loss and burst length tracking the true channel over time" style={{ mixBlendMode: "multiply" }} /></div>
      </Step>

      <Step id="decision" flip caption="The decision." title="Wait, ask, or skip, before the deadline." body={<>
        <p>For each missing packet the receiver runs four rules, cheapest first:</p>
        <p className="mono" style={{ fontSize: "1.35rem", color: "var(--c-true-black)", lineHeight: 1.7 }}>1. FEC in time → wait (free)<br />2. FEC and NACK both fit → wait if FEC is reliable enough<br />3. one round trip fits → NACK<br />4. otherwise → skip, never request late data</p>
        <p>This is the same function the receiver runs (hfec/recovery.py). Move the sliders.</p></>}>
        <DecisionExplorer />
      </Step>

      <Step id="controller" caption="The controller." title="Choosing the cheapest code that meets the target." body={<>
        <p>On every feedback report the sender searches k ∈ {"{4…16}"}, n−k ∈ {"{0…8}"}, d ∈ {"{1, 2, 4, 8}"} and picks the lowest overhead whose predicted residual loss is under the target q*, and whose FEC delay still fits the deadline.</p>
        <p>The predictions come from an analytical model of FEC + ARQ under burst loss, checked against Monte Carlo simulation.</p></>}>
        <ControllerExplorer />
      </Step>

      <section className="section container" id="modes">
        <Caption>The contenders.</Caption>
        <SplitHeading as="h3" className="h3">Five strategies, one channel.</SplitHeading>
        <Reveal style={{ marginTop: "4rem", overflowX: "auto" }}>
          <table className="data">
            <thead><tr><th>Mode</th><th>FEC</th><th>Adapts</th><th>Burst model</th><th>Interleaving</th><th>ARQ</th><th>Deadline check</th></tr></thead>
            <tbody>
              {[["plain", "—", "—", "—", "—", "—", "—"], ["fixed_fec", "RS(10,12)", "—", "—", "—", "—", "—"], ["arq", "—", "—", "—", "—", "✓", "—"],
                ["bolot", "✓", "loss rate", "—", "—", "—", "—"], ["hybrid", "✓", "loss, bursts, RTT, D", "✓", "✓", "✓", "✓"]].map(([m, ...c]) => (
                <tr key={m}><td><span className="chip"><i style={{ background: MODES[m].hex }} />{MODES[m].label}</span></td>{c.map((x, i) => <td key={i}>{x}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </Reveal>
        <Reveal style={{ marginTop: "4rem" }}><Link to="/results" className="btn btn-primary">See how they compare <span className="arrow">→</span></Link></Reveal>
      </section>
    </main>
  );
}
