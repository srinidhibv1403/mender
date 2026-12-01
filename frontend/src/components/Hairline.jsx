/* Hairline diagrams: 1px strokes in the label colour, one accent per diagram, small system type.
   Every diagram is plain SVG that follows the light/dark tokens through currentColor and CSS variables. */

const S = { fill: "none", stroke: "currentColor", strokeWidth: 1, vectorEffect: "non-scaling-stroke" };
const MUTED = { ...S, stroke: "var(--label-4)" };
const ACC = { ...S, stroke: "var(--accent)" };

function Defs({ id }) {
  return (
    <defs>
      {[["a", "currentColor"], ["acc", "var(--accent)"], ["red", "var(--red)"], ["pur", "var(--purple)"]].map(([k, c]) => (
        <marker key={k} id={`${id}-${k}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M1 1 L7 4 L1 7" fill="none" stroke={c} strokeWidth="1" />
        </marker>
      ))}
    </defs>
  );
}

function Node({ x, y, w, h, title, sub, accent, r = 10 }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={r} {...(accent ? ACC : S)} fill="var(--surface)" />
      <text x={x + w / 2} y={y + (sub ? h / 2 - 3 : h / 2 + 4)} textAnchor="middle" fontSize="13" fontWeight="600">{title}</text>
      {sub && <text x={x + w / 2} y={y + h / 2 + 14} textAnchor="middle" fontSize="11" className="muted" style={{ fill: "var(--label-3)" }}>{sub}</text>}
    </g>
  );
}

/** Sender → impairment proxy → receiver, with the feedback path drawn back underneath. */
export function ArchitectureDiagram() {
  const id = "arch";
  return (
    <svg className="hl" viewBox="0 0 960 330" width="100%" role="img" aria-labelledby={`${id}-t`}>
      <title id={`${id}-t`}>Architecture: the sender packetizes frames and adds FEC; an impairment proxy drops and delays packets; the receiver rebuilds, requests resends and plays out; feedback flows back to the sender's controller.</title>
      <Defs id={id} />
      {/* group frames */}
      {[[20, "Sender"], [360, "Impairment proxy"], [640, "Receiver"]].map(([x, t]) => (
        <text key={t} x={x} y="22" fontSize="12" fontWeight="600" style={{ fill: "var(--label-3)", letterSpacing: ".04em" }}>{t.toUpperCase()}</text>
      ))}
      <rect x="10" y="34" width="300" height="200" rx="16" {...MUTED} strokeDasharray="2 4" />
      <rect x="350" y="34" width="250" height="200" rx="16" {...MUTED} strokeDasharray="2 4" />
      <rect x="630" y="34" width="320" height="200" rx="16" {...MUTED} strokeDasharray="2 4" />

      <Node x={30} y={60} w={120} h={56} title="Source" sub="video · 30 fps" />
      <Node x={170} y={60} w={120} h={56} title="Packetizer" sub="36 B header" />
      <Node x={170} y={150} w={120} h={56} title="FEC encoder" sub="RS(k, n) · depth" accent />
      <Node x={30} y={150} w={120} h={56} title="Controller" sub="sizes k, n, depth" accent />

      <Node x={370} y={60} w={210} h={56} title="Loss" sub="Bernoulli or Gilbert–Elliott" />
      <Node x={370} y={150} w={210} h={56} title="Delay and jitter" sub="RTT / 2 each way" />

      <Node x={650} y={60} w={130} h={56} title="Recovery" sub="FEC · NACK · skip" accent />
      <Node x={800} y={60} w={130} h={56} title="Playout" sub="deadline D" />
      <Node x={650} y={150} w={130} h={56} title="Estimator" sub="loss, burst, RTT" />
      <Node x={800} y={150} w={130} h={56} title="Display" sub="frame or freeze" />

      {/* forward path */}
      <path d="M150 88 H170" {...S} markerEnd={`url(#${id}-a)`} />
      <path d="M230 116 V150" {...S} markerEnd={`url(#${id}-a)`} />
      <path d="M150 178 H170" {...ACC} markerEnd={`url(#${id}-acc)`} />
      <path d="M290 178 C330 178 330 88 370 88" {...S} className="flow" markerEnd={`url(#${id}-a)`} />
      <path d="M475 116 V150" {...S} markerEnd={`url(#${id}-a)`} />
      <path d="M580 178 C615 178 615 88 650 88" {...S} className="flow" markerEnd={`url(#${id}-a)`} />
      <path d="M780 88 H800" {...S} markerEnd={`url(#${id}-a)`} />
      <path d="M865 116 V150" {...S} markerEnd={`url(#${id}-a)`} />
      <path d="M715 116 V150" {...S} markerEnd={`url(#${id}-a)`} />

      {/* feedback path */}
      <path d="M715 206 V290 H90 V206" {...ACC} strokeDasharray="4 4" className="flow" markerEnd={`url(#${id}-acc)`} style={{ animationDirection: "reverse" }} />
      <rect x="350" y="276" width="260" height="28" rx="14" fill="var(--bg)" />
      <text x="480" y="294" textAnchor="middle" fontSize="12" style={{ fill: "var(--accent)" }}>feedback · NACKs, loss reports, RTT echo</text>
      <text x="480" y="322" textAnchor="middle" fontSize="11" style={{ fill: "var(--label-3)" }}>all three processes run on one machine, over UDP on loopback</text>
    </svg>
  );
}

/** One of the three ways a lost packet is handled, on a time axis that ends at the deadline. */
export function RecoveryDiagram({ kind }) {
  const id = `rec-${kind}`;
  const pk = (x, role, label) => {
    const fill = { data: "var(--pkt-data)", parity: "var(--accent)", lost: "none", arq: "var(--purple)" }[role];
    return (
      <g key={x}>
        <rect x={x} y="40" width="22" height="34" rx="4" fill={fill} {...(role === "lost" ? { ...S, stroke: "var(--red)", strokeDasharray: "3 3" } : {})} />
        {label && <text x={x + 11} y="90" textAnchor="middle" fontSize="12" style={{ fill: "var(--label-3)" }}>{label}</text>}
      </g>
    );
  };
  return (
    <svg className="hl" viewBox="0 -4 306 174" width="100%" role="img" aria-labelledby={`${id}-t`}>
      <title id={`${id}-t`}>{{ fec: "FEC: the lost packet is rebuilt from parity that already arrived.", arq: "ARQ: the receiver asks again and the resend arrives one round trip later, before the deadline.", skip: "Skip: neither parity nor a resend can arrive before the deadline, so the packet is given up and no bandwidth is wasted." }[kind]}</title>
      <Defs id={id} />
      {/* time axis */}
      <path d="M12 140 H300" {...MUTED} markerEnd={`url(#${id}-a)`} />
      <path d={`M${kind === "skip" ? 150 : 268} 24 V146`} {...S} stroke="var(--red)" strokeDasharray="2 3" />
      <text x={kind === "skip" ? 150 : 268} y="162" textAnchor="middle" fontSize="12" style={{ fill: "var(--red)" }}>deadline</text>
      <text x="12" y="162" fontSize="12" style={{ fill: "var(--label-3)" }}>capture</text>
      {kind === "fec" && <>
        {pk(16, "data")}{pk(42, "data")}{pk(68, "lost", "lost")}{pk(94, "data")}{pk(128, "parity", "parity")}
        <path d="M139 40 C139 10 79 10 79 36" {...ACC} markerEnd={`url(#${id}-acc)`} />
        <text x="109" y="7" textAnchor="middle" fontSize="13" style={{ fill: "var(--accent)" }}>rebuilt</text>
        <path d="M150 128 H190" {...ACC} />
        <text x="196" y="132" fontSize="12" style={{ fill: "var(--label-2)" }}>no round trip</text>
      </>}
      {kind === "arq" && <>
        {pk(16, "data")}{pk(42, "data")}{pk(68, "lost", "lost")}{pk(94, "data")}{pk(196, "arq", "resend")}
        <path d="M79 36 C110 14 170 14 205 36" {...S} stroke="var(--purple)" strokeDasharray="3 3" markerEnd={`url(#${id}-pur)`} />
        <text x="142" y="10" textAnchor="middle" fontSize="13" style={{ fill: "var(--purple)" }}>NACK → resend</text>
        <path d="M79 118 H207" {...S} stroke="var(--purple)" markerStart={`url(#${id}-pur)`} markerEnd={`url(#${id}-pur)`} />
        <text x="143" y="112" textAnchor="middle" fontSize="12" style={{ fill: "var(--label-2)" }}>1 RTT + margin</text>
      </>}
      {kind === "skip" && <>
        {pk(16, "data")}{pk(42, "data")}{pk(68, "lost", "lost")}{pk(94, "data")}
        <rect x="196" y="40" width="22" height="34" rx="4" {...MUTED} strokeDasharray="3 3" />
        <text x="207" y="90" textAnchor="middle" fontSize="12" style={{ fill: "var(--label-3)" }}>too late</text>
        <path d="M193 37 L221 77 M221 37 L193 77" {...S} stroke="var(--red)" />
        <path d="M150 118 H207" {...MUTED} strokeDasharray="2 3" />
        <text x="250" y="122" textAnchor="middle" fontSize="12" style={{ fill: "var(--label-2)" }}>not requested</text>
      </>}
    </svg>
  );
}

/** Two-state Gilbert–Elliott channel. */
export function GilbertElliottDiagram({ p = 0.013, r = 0.27 }) {
  const id = "ge";
  return (
    <svg className="hl" viewBox="0 0 420 200" width="100%" role="img" aria-labelledby={`${id}-t`}>
      <title id={`${id}-t`}>Gilbert–Elliott channel: a Good state that delivers packets and a Bad state that drops them. From Good the channel moves to Bad with probability p; from Bad it returns with probability r. Mean burst length is 1 / r.</title>
      <Defs id={id} />
      <circle cx="110" cy="105" r="48" {...S} fill="var(--surface)" />
      <circle cx="310" cy="105" r="48" {...S} stroke="var(--red)" fill="var(--surface)" />
      <text x="110" y="102" textAnchor="middle" fontSize="15" fontWeight="600">Good</text>
      <text x="110" y="120" textAnchor="middle" fontSize="11" style={{ fill: "var(--label-3)" }}>delivers</text>
      <text x="310" y="102" textAnchor="middle" fontSize="15" fontWeight="600" style={{ fill: "var(--red)" }}>Bad</text>
      <text x="310" y="120" textAnchor="middle" fontSize="11" style={{ fill: "var(--label-3)" }}>drops</text>
      <path d="M150 78 C190 50 230 50 270 78" {...S} markerEnd={`url(#${id}-a)`} />
      <path d="M270 132 C230 160 190 160 150 132" {...S} markerEnd={`url(#${id}-a)`} />
      <text x="210" y="48" textAnchor="middle" fontSize="13">p = {p}</text>
      <text x="210" y="172" textAnchor="middle" fontSize="13">r = {r}</text>
      <path d="M72 76 C30 40 30 170 72 134" {...MUTED} markerEnd={`url(#${id}-a)`} />
      <path d="M348 76 C390 40 390 170 348 134" {...MUTED} markerEnd={`url(#${id}-a)`} />
      <text x="22" y="108" textAnchor="middle" fontSize="11" style={{ fill: "var(--label-3)" }}>1−p</text>
      <text x="398" y="108" textAnchor="middle" fontSize="11" style={{ fill: "var(--label-3)" }}>1−r</text>
      <text x="210" y="196" textAnchor="middle" fontSize="11" style={{ fill: "var(--label-3)" }}>mean loss p / (p + r) · mean burst 1 / r packets</text>
    </svg>
  );
}

/** Per-packet decision on a time axis: is there still time for parity, or for one round trip? */
export function DeadlineDiagram({ rtt = 50, deadline = 150, fecEta = 30 }) {
  const id = "dl";
  const X = (ms) => 40 + (ms / deadline) * 520;
  return (
    <svg className="hl" viewBox="0 0 620 160" width="100%" role="img" aria-labelledby={`${id}-t`}>
      <title id={`${id}-t`}>{`Decision timeline: the loss is detected at about 10 ms; parity completes the block at ${fecEta} ms; a resend would arrive one RTT (${rtt} ms) after the NACK; everything must be usable by the ${deadline} ms deadline.`}</title>
      <Defs id={id} />
      <path d={`M${X(0)} 120 H${X(deadline) + 24}`} {...MUTED} markerEnd={`url(#${id}-a)`} />
      {[0, 50, 100, 150].filter((v) => v <= deadline).map((v) => (
        <g key={v}><path d={`M${X(v)} 116 V124`} {...MUTED} /><text x={X(v)} y="146" textAnchor="middle" fontSize="15" style={{ fill: "var(--label-3)" }}>{v} ms</text></g>
      ))}
      <path d={`M${X(deadline)} 20 V128`} {...S} stroke="var(--red)" />
      <text x={X(deadline)} y="14" textAnchor="middle" fontSize="16" style={{ fill: "var(--red)" }}>deadline D</text>
      {/* detection */}
      <circle cx={X(10)} cy="120" r="4" fill="var(--red)" />
      <text x={X(10)} y="104" textAnchor="middle" fontSize="15">gap seen</text>
      {/* FEC */}
      <path d={`M${X(10)} 70 H${X(fecEta)}`} {...ACC} markerEnd={`url(#${id}-acc)`} />
      <text x={X(fecEta) + 8} y="74" fontSize="16" style={{ fill: "var(--accent)" }}>parity completes the block</text>
      {/* ARQ */}
      <path d={`M${X(10)} 40 H${X(10 + rtt)}`} {...S} stroke="var(--purple)" markerEnd={`url(#${id}-pur)`} />
      <text x={X(10 + rtt) + 8} y="44" fontSize="16" style={{ fill: "var(--purple)" }}>resend arrives (1 RTT + margin)</text>
    </svg>
  );
}
