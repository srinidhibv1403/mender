import { Caption, Reveal, SplitHeading } from "../components/Reveal.jsx";
import { Tile, tileBg } from "../components/Chrome.jsx";
import { GUIDE, TEAM } from "../lib/data.js";

const REFS = [
  ["RFC 3550", "RTP: A Transport Protocol for Real-Time Applications (interarrival jitter)", "https://www.rfc-editor.org/rfc/rfc3550"],
  ["RFC 4585", "Extended RTP Profile for RTCP-Based Feedback (generic NACK)", "https://www.rfc-editor.org/rfc/rfc4585"],
  ["RFC 6298", "Computing TCP's Retransmission Timer (SRTT, RTTVAR)", "https://www.rfc-editor.org/rfc/rfc6298"],
  ["Gilbert, 1960", "Capacity of a burst-noise channel", null],
  ["Elliott, 1963", "Estimates of error rates for codes on burst-noise channels", null],
  ["Bolot et al., 1999", "Adaptive FEC-based error control for Internet telephony", null],
  ["Reed & Solomon, 1960", "Polynomial codes over certain finite fields", null],
];

export default function About() {
  return (
    <main>
      <section className="page-top container">
        <Caption>About.</Caption>
        <SplitHeading as="h1" className="h1">Made by four students</SplitHeading>
        <Reveal delay={200}><p className="h4" style={{ marginTop: "2.4rem" }}>Network Programming AAT (23CS7PCNWP), B.M.S. College of Engineering, 2026–27.</p></Reveal>
      </section>
      <section className="section container">
        <Caption>The team.</Caption>
        {TEAM.map((p, i) => (
          <Reveal key={p.name} delay={i * 80} className="person">
            <div className="h3" style={{ maxWidth: "none" }}>{p.name} <span className="mute">{p.role}</span></div>
            <div className="row" style={{ marginTop: "1.6rem", gap: "1rem" }}>
              <Tile bg={[tileBg.blue, tileBg.green, tileBg.pink, tileBg.yellow][i]} size="6.4rem" />
              <span className="mono" style={{ fontSize: "1.3rem", color: "var(--ink-50)" }}>USN {p.usn}</span>
            </div>
          </Reveal>
        ))}
        <Reveal className="person"><div className="h3" style={{ maxWidth: "none" }}>{GUIDE.name} <span className="mute">Guide, {GUIDE.title}</span></div></Reveal>
      </section>
      <section className="section container">
        <div className="grid" style={{ alignItems: "start" }}>
          <div style={{ gridColumn: "1 / span 5" }}>
            <Caption>References.</Caption>
            <SplitHeading as="h3" className="h3">Standing on the shoulders of RFCs.</SplitHeading>
          </div>
          <ul className="refs" style={{ gridColumn: "7 / span 6" }}>
            {REFS.map(([k, t, u], i) => (
              <Reveal as="li" key={k} delay={i * 50}>
                <span className="mono">{k}</span>
                {u ? <a className="textlink" href={u} target="_blank" rel="noreferrer">{t}</a> : <span>{t}</span>}
              </Reveal>
            ))}
          </ul>
        </div>
      </section>
      <section className="section container">
        <Reveal className="card-light row between" style={{ padding: "3.2rem" }}>
          <div><span className="caption">Read the full report.</span><div className="h4">Design, model, experiments and results in one document.</div></div>
          <a className="btn btn-primary" href="/report/NP_AAT_Report_Hybrid_FEC_ARQ.pdf" target="_blank" rel="noreferrer">Download PDF <span className="arrow">→</span></a>
        </Reveal>
      </section>
    </main>
  );
}
