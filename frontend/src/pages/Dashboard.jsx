import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, useSearchParams } from "react-router-dom";
import { HTTP, useHfec } from "../lib/hfec.jsx";
import { useReceivedAudio } from "../lib/audio.js";
import { MAIN_MODES, MODES, SCENARIOS } from "../lib/data.js";
import { Logo, REPORT_PDF } from "../components/Shell.jsx";
import { Icon, PopUp, Segmented, Slider, Switch } from "../components/Controls.jsx";
import { Sparkline, TimeChart } from "../components/TimeChart.jsx";
import "../styles/dash.css";

const DEFAULTS = { mode: "hybrid", source: "video", video_path: null, fps: 30, bitrate_kbps: 2000, deadline_ms: 150,
  target_loss: 0.005, seed: 1, loss_pct: 5, burst: true, burst_len: 4, rtt_ms: 50, jitter_ms: 5, reorder: false };
const LIVE = ["loss_pct", "burst", "burst_len", "rtt_ms", "jitter_ms", "reorder"];
const ABLATIONS = ["arq_dl", "fec_arq", "hybrid_noburst", "hybrid_nointerleave"];

const pct = (v, d = 1) => (v == null ? "—" : `${(v * 100).toFixed(d)}%`);
const fx = (v, d = 1, u = "") => (v == null ? "—" : `${Number(v).toFixed(d)}${u}`);

function Info({ children }) {
  const [open, setOpen] = useState(false);
  return (
    <button className="info" aria-label="About this panel" aria-expanded={open} onClick={() => setOpen((o) => !o)} onBlur={() => setOpen(false)}>
      <Icon name="info" size={15} />
      {open && <span className="pop" role="tooltip">{children}</span>}
    </button>
  );
}

function Panel({ title, sub, info, right, children, className = "" }) {
  return (
    <section className={`panel2 ${className}`}>
      {title && (
        <header className="panel2-h">
          <h2>{title}</h2>{info && <Info>{info}</Info>}{sub && <span className="sub">{sub}</span>}
          <span className="grow" />{right}
        </header>
      )}
      {children}
    </section>
  );
}

function Rail() {
  const items = [["/demo", "grid", "Live"], ["/", "home", "Home"], ["/how-it-works", "flow", "How it works"], ["/results", "chart", "Results"], ["/technical", "doc", "Technical"]];
  return (
    <nav className="rail" aria-label="Site">
      <Link to="/" className="rail-logo" aria-label="Mender home"><Logo size={26} /></Link>
      {items.map(([to, icon, label]) => (
        <NavLink key={to} to={to} end className={({ isActive }) => (isActive ? "active" : "")}><Icon name={icon} size={20} />{label}</NavLink>
      ))}
      <span className="grow" />
      <a href={REPORT_PDF} target="_blank" rel="noreferrer"><Icon name="download" size={20} />Report</a>
    </nav>
  );
}

/* ------------------------------------------------------------------ video stage */
function useFreezeFlash(concealed) {
  const [on, setOn] = useState(false);
  const last = useRef(concealed);
  useEffect(() => {
    if (concealed != null && last.current != null && concealed > last.current) {
      setOn(true);
      const t = setTimeout(() => setOn(false), 450);
      last.current = concealed;
      return () => clearTimeout(t);
    }
    last.current = concealed;
  }, [concealed]);
  return on;
}

/* Browsers allow only 6 HTTP connections per server, and every MJPEG stream holds one for as long as it is
   shown. A tab in the background therefore drops its streams, so the visible tab can always open its own. */
function usePageVisible() {
  const [visible, setVisible] = useState(!document.hidden);
  useEffect(() => {
    const on = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", on);
    return () => document.removeEventListener("visibilitychange", on);
  }, []);
  return visible;
}

/** True when frames reach the server but the received-video image has still not drawn a picture. */
function useStalled(imgRef, active, framesShown) {
  const [stalled, setStalled] = useState(false);
  useEffect(() => {
    if (!active) { setStalled(false); return; }
    const t = setInterval(() => {
      const img = imgRef.current;
      setStalled(!!img && img.naturalWidth === 0 && (framesShown.current || 0) > 60);
    }, 2000);
    return () => clearInterval(t);
  }, [active, imgRef, framesShown]);
  return stalled;
}

function VideoStage({ live, running, serverCfg, sessionId, cfg, sourceKind, upload, metrics, theatre, setTheatre, onStart, onFile, soundOn, onSound }) {
  const [pip, setPip] = useState(true);
  const [drag, setDrag] = useState(false);
  const fileRef = useRef(null);
  const visible = usePageVisible();
  const streaming = running && serverCfg?.source === "video";
  const imgRef = useRef(null);
  const shown = useRef(0);
  shown.current = metrics?.video?.frames_shown;
  const stalled = useStalled(imgRef, streaming && visible, shown);
  // previews are decoded by the server (OpenCV), so any codec the sender can read also shows here
  const preview = (path) => `${HTTP}/api/video/source.mjpg?${path ? `path=${encodeURIComponent(path)}` : "default=1"}`;
  const idleSrc = preview(sourceKind === "upload" ? upload?.path : null);
  const pipSrc = preview(serverCfg?.video_path);
  const frozen = useFreezeFlash(metrics?.video?.frames_concealed);
  const ctl = metrics?.controller;
  const mode = serverCfg?.mode || cfg.mode;

  return (
    <div className="video"
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f) onFile(f); }}>
      {sourceKind === "synthetic" ? (
        <div className="vcenter">
          <div><Icon name="wave" size={36} /><p>The synthetic source sends packets of the right size and rate, but no picture. Choose the demo clip or upload a video to watch it.</p></div>
        </div>
      ) : streaming ? (
        <>
          {visible && <img ref={imgRef} key={sessionId} src={`${HTTP}/video.mjpg?s=${sessionId}`} alt="Received video: frames as the receiver plays them" />}
          {stalled && (
            <div className="vcenter"><div><p>Frames are arriving, but the browser has not opened the video stream yet. Close other Mender dashboard tabs, then refresh this page.</p></div></div>
          )}
          {pip && visible && <><img key={pipSrc} className="pip" src={pipSrc} alt="Original video, before the network" onError={() => setPip(false)} /><span className="vbadge pip-label" style={{ fontSize: 11, padding: "3px 8px" }}>Original</span></>}
          <span className="vbadge tl"><i className="dot on" />Received</span>
          <span className="vbadge bl"><i className="dot" style={{ background: MODES[mode]?.hex }} />{MODES[mode]?.short || mode}{ctl?.k != null && ctl.n > ctl.k ? ` · RS(${ctl.k},${ctl.n})${ctl.depth > 1 ? ` ×${ctl.depth}` : ""}` : ""}</span>
          <span className="vbadge br num">{metrics?.video ? `${metrics.video.frames_shown} shown · ${metrics.video.frames_concealed} frozen${metrics.video.audio === false ? " · no sound track" : ""}` : "connecting…"}</span>
          <span className={`vbadge freeze-badge${frozen ? " on" : ""}`}>Frame lost · picture froze</span>
          <div className={`freeze${frozen ? " on" : ""}`} />
        </>
      ) : (
        <>
          {live && visible && <img key={idleSrc} className="main dim" src={idleSrc} alt="Source video preview" />}
          <div className="vcenter">
            <div>
              <button className="vplay" onClick={onStart} disabled={!live} aria-label="Start streaming"><Icon name="play" size={26} /></button>
              <p>{live ? "Stream this video through the lossy channel." : "The Mender server is offline."}</p>
            </div>
          </div>
          <span className="vbadge tl">{sourceKind === "upload" ? "Your video" : "Demo clip"} · preview</span>
        </>
      )}
      <div className="vbtns">
        {streaming && (
          <button className={`vbtn${soundOn ? " on" : ""}`} onClick={onSound} aria-pressed={soundOn} disabled={metrics?.video?.audio === false}
            title={metrics?.video?.audio === false ? "This video has no sound track" : soundOn ? "Mute the received sound" : "Play the received sound"}>
            <Icon name={soundOn ? "speaker" : "mute"} size={16} />
          </button>
        )}
        {streaming && <button className={`vbtn${pip ? " on" : ""}`} onClick={() => setPip((p) => !p)} aria-pressed={pip} title="Show the original"><Icon name="pip" size={16} /></button>}
        <button className="vbtn" onClick={() => fileRef.current?.click()} title="Upload a video"><Icon name="upload" size={16} /></button>
        <button className="vbtn" onClick={() => setTheatre((t) => !t)} aria-pressed={theatre} title={theatre ? "Smaller video" : "Larger video"}><Icon name={theatre ? "collapse" : "expand"} size={16} /></button>
      </div>
      <input ref={fileRef} type="file" accept="video/*,.mkv" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }} />
      {drag && <div className="drop">Drop a video to stream it</div>}
    </div>
  );
}

function FecBlk({ k, n, depth }) {
  return (
    <div className="fecblk" aria-label={`${depth} interleaved blocks of ${k} data and ${n - k} parity packets`}>
      {Array.from({ length: Math.min(depth, 4) }, (_, r) => (
        <div key={r}>{Array.from({ length: n }, (_, i) => <i key={i} className={i >= k ? "p" : ""} />)}</div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ page */
export default function Dashboard() {
  const h = useHfec();
  const { status, state, metrics, history, marks, events, results, lastAck } = h;
  const [params] = useSearchParams();
  const [cfg, setCfg] = useState(DEFAULTS);
  const [scenario, setScenario] = useState("");
  const [span, setSpan] = useState(60);
  const [hoverT, setHoverT] = useState(null);
  const [theatre, setTheatre] = useState(false);
  const [upload, setUpload] = useState(null); // { name, path, progress, error, info }
  const debounce = useRef({});
  const running = !!state?.running;
  const live = status === "open";
  const serverCfg = state?.config;
  const [sound, setSound] = useState(true);
  const audio = useReceivedAudio(running && serverCfg?.source === "video" && sound);
  const soundOn = sound && audio.unlocked;
  const toggleSound = () => { if (!audio.unlocked) { audio.unlock(); setSound(true); } else setSound((v) => !v); };
  const startSession = () => { if (sound) audio.unlock(); h.start(cfg); };   // the click also unlocks sound

  // follow a session that is already running
  const adopted = useRef(false);
  useEffect(() => {
    if (state?.config && !adopted.current) {
      adopted.current = true;
      if (state.running) setCfg((c) => ({ ...c, ...state.config }));
    }
  }, [state]);
  // keep the controls in step when the session is changed elsewhere (another tab, another laptop),
  // except for a control this page touched in the last second, so a drag never jumps back
  const touched = useRef({});
  useEffect(() => {
    if (!state?.running || !state.config) return;
    const now = Date.now();
    setCfg((c) => {
      const patch = {};
      for (const k of [...LIVE, "mode", "source", "video_path"]) {
        if (k in state.config && c[k] !== state.config[k] && now - (touched.current[k] || 0) > 1000) patch[k] = state.config[k];
      }
      return Object.keys(patch).length ? { ...c, ...patch } : c;
    });
  }, [state]);
  useEffect(() => {
    const s = SCENARIOS.find((x) => x.id === params.get("scenario"));
    if (s) { setCfg((c) => ({ ...c, ...s.config })); setScenario(s.id); }
  }, [params]);

  const sourceKind = cfg.source === "synthetic" ? "synthetic" : cfg.video_path ? "upload" : "demo";

  const liveSet = (k, v) => {
    touched.current[k] = Date.now();
    setCfg((c) => ({ ...c, [k]: v }));
    setScenario("");
    if (running && LIVE.includes(k)) {
      clearTimeout(debounce.current[k]);
      debounce.current[k] = setTimeout(() => h.set({ [k]: v }), 120);
    }
  };
  const restartSet = (patch) => { setCfg((c) => ({ ...c, ...patch })); if (running) h.set(patch); };
  // stream at the file's own frame rate, so each frame's slice of sound lines up with its picture
  const fileFps = (fps) => (fps >= 10 && fps <= 60 ? Math.round(fps) : cfg.fps);
  const chooseSource = (kind, path, info = upload?.info) => {
    if (kind === "upload" && !path) return;
    restartSet(kind === "synthetic" ? { source: "synthetic" }
      : { source: "video", video_path: kind === "upload" ? path : null, fps: kind === "upload" ? fileFps(info?.fps) : 30 });
  };
  const applyScenario = (id) => {
    const s = SCENARIOS.find((x) => x.id === id);
    setScenario(id);
    if (!s) return;
    setCfg((c) => ({ ...c, ...s.config }));
    if (!running) return;
    const diff = Object.fromEntries(Object.entries(s.config).filter(([k, v]) => serverCfg[k] !== v));
    if (Object.keys(diff).length) h.set(diff);
  };

  const uploadFile = (file) => {
    if (!live) { setUpload({ name: file.name, error: "Start the Mender server first: python -m api.server" }); return; }
    setUpload({ name: file.name, progress: 0 });
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${HTTP}/api/video/upload`);
    xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
    xhr.upload.onprogress = (e) => e.lengthComputable && setUpload((u) => ({ ...u, progress: e.loaded / e.total }));
    xhr.onload = () => {
      let r;
      try { r = JSON.parse(xhr.responseText); } catch { r = { ok: false, error: `upload failed (HTTP ${xhr.status})` }; }
      if (r.ok) { setUpload((u) => ({ ...u, progress: null, path: r.video_path, info: r })); chooseSource("upload", r.video_path, r); }
      else setUpload((u) => ({ ...u, progress: null, error: r.error }));
    };
    xhr.onerror = () => setUpload((u) => ({ ...u, progress: null, error: "Upload failed: the server is unreachable." }));
    xhr.send(file);
  };

  const m = metrics;
  const w = m?.window, tot = m?.total, ctl = m?.controller, ch = m?.channel;
  const samples = history.current;
  const recent = samples.slice(-150);
  const mode = serverCfg?.mode || cfg.mode;
  const mcolor = MODES[mode]?.hex || "#0071E3";
  const deadline = serverCfg?.deadline_ms ?? cfg.deadline_ms;
  const lastResult = results.at(-1);

  const breakdown = useMemo(() => {
    if (!tot) return null;
    const fec = tot.recovered_fec || 0, arq = tot.recovered_arq || 0, bad = tot.not_ontime || 0;
    const orig = Math.max(0, (tot.src_pkts || 0) - fec - arq - bad);
    return [["Arrived as sent", orig, "var(--pkt-data)"], ["Rebuilt by FEC", fec, "var(--accent)"], ["Resent by ARQ", arq, "var(--purple)"], ["Not on time", bad, "var(--red)"]];
  }, [tot]);

  const exportCsv = () => {
    const cols = ["session_id", "mode", "source", "loss_pct", "burst", "burst_len", "rtt_ms", "deadline_ms", "ontime_pkt_ratio", "ontime_frame_ratio", "overhead_pct", "p95_ms", "useless_retx"];
    const lines = [cols.join(",")].concat(results.map((r) => [r.session_id, r.config.mode, r.config.source, r.config.loss_pct, r.config.burst, r.config.burst_len, r.config.rtt_ms, r.config.deadline_ms,
      r.ontime_pkt_ratio, r.ontime_frame_ratio, r.overhead_pct, r.latency_ms?.p95, r.useless_retx].join(",")));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
    a.download = "hfec_sessions.csv";
    a.click();
  };

  const modeOptions = [
    ...(state?.modes || MAIN_MODES).map((x) => [x, MODES[x]?.label || x]),
    { label: "Ablations", options: (state?.ablation_modes || ABLATIONS).map((x) => [x, MODES[x]?.label || x]) },
  ];
  const chartProps = { samples, span, hoverT, onHover: setHoverT, marks: marks.current, height: 210 };

  return (
    <div className="dash">
      <Rail />
      <div className="dash-body">
        {/* ---------------------------------------------------------- top bar */}
        <header className="topbar">
          <PopUp className="strong" label="Recovery mode" value={cfg.mode} options={modeOptions} onChange={(v) => restartSet({ mode: v })} />
          <span className="status-pill" role="status">
            <i className={`dot${live ? (running ? " on" : "") : " warn"}`} />
            {!live ? "Server offline" : running ? <><b>Streaming</b><span className="num">t = {fx(m?.t, 1, " s")}</span></> : "Ready"}
          </span>
          <span className="spacer" />
          <PopUp label="Scenario" value={scenario} options={[["", "Scenario…"], ...SCENARIOS.map((s) => [s.id, `${s.title} · ${s.sub}`])]} onChange={applyScenario} />
          <Segmented size="sm" label="Chart window" value={span} onChange={setSpan} options={[[30, "30 s"], [60, "60 s"], [120, "2 min"]]} />
          {running
            ? <button className="pbtn sm danger" onClick={h.stop}><Icon name="stop" size={14} />Stop</button>
            : <button className="pbtn sm" disabled={!live} onClick={startSession}><Icon name="play" size={14} />Start</button>}
        </header>

        <div className={`dash-grid${theatre ? " theatre" : ""}`}>
          {/* -------------------------------------------------------- stage: video + controls stay in view */}
          <aside className="stage-col" aria-label="Video and network controls">
            <section className="panel2 video-card">
              <VideoStage live={live} running={running} serverCfg={serverCfg} sessionId={state?.session_id} cfg={cfg} sourceKind={sourceKind}
                upload={upload} metrics={m} theatre={theatre} setTheatre={setTheatre} onStart={startSession} onFile={uploadFile} soundOn={soundOn} onSound={toggleSound} />
              <div className="source">
                <Segmented label="Video source" value={sourceKind} onChange={(k) => (k === "upload" && !upload?.path ? document.querySelector(".video input[type=file]")?.click() : chooseSource(k, upload?.path))}
                  options={[["demo", "Demo clip"], ["upload", upload?.path ? "Your video" : "Upload…"], ["synthetic", "Synthetic"]]} />
                {upload && (
                  <div className="stack-s">
                    <div className="source-file"><Icon name="film" size={15} /><b>{upload.name}</b>
                      {upload.info && <span className="num">· {upload.info.width}×{upload.info.height} · {upload.info.fps} fps</span>}</div>
                    {upload.progress != null && <div className="progress"><i style={{ width: `${upload.progress * 100}%` }} /></div>}
                    {upload.error && <div className="err">{upload.error}</div>}
                  </div>
                )}
                {running && sourceKind !== (serverCfg?.source === "synthetic" ? "synthetic" : serverCfg?.video_path ? "upload" : "demo") && <span className="t-caption">Switching source restarts the session.</span>}
              </div>
            </section>

            <Panel title="Network" sub="live, no restart" info="These change the impairment proxy instantly. Loss can be independent or arrive in Gilbert–Elliott bursts; RTT is split evenly between the two directions.">
              <div className="controls">
                <Slider label="Packet loss" value={cfg.loss_pct} min={0} max={30} step={0.5} unit="%" onChange={(v) => liveSet("loss_pct", v)} />
                <Segmented label="Loss pattern" value={cfg.burst} onChange={(v) => liveSet("burst", v)} options={[[false, "Random"], [true, "Bursty"]]} />
                <Slider label="Mean burst length" value={cfg.burst_len} min={1} max={12} step={0.5} unit=" pkts" disabled={!cfg.burst} onChange={(v) => liveSet("burst_len", v)} />
                <Slider label="Round-trip time" value={cfg.rtt_ms} min={0} max={300} step={5} unit=" ms" onChange={(v) => liveSet("rtt_ms", v)}
                  hint={cfg.rtt_ms >= deadline ? "A resend can no longer arrive before the deadline." : null} />
                <Slider label="Jitter" value={cfg.jitter_ms} min={0} max={30} step={1} unit=" ms" onChange={(v) => liveSet("jitter_ms", v)} />
                <Switch label="Allow reordering" checked={cfg.reorder} onChange={(v) => liveSet("reorder", v)} />
              </div>
            </Panel>

            <Panel title="Stream" sub={running ? "changes restart the session" : null} info="Deadline D is the playout budget: a packet only counts if it is usable within D ms of capture. The target residual loss steers the adaptive controller.">
              <div className="controls">
                <Slider label="Deadline" value={cfg.deadline_ms} min={50} max={500} step={10} unit=" ms" onChange={(v) => setCfg((c) => ({ ...c, deadline_ms: v }))} />
                <details className="more">
                  <summary>More stream settings</summary>
                  <div className="controls">
                    <Slider label="Target residual loss" value={+(cfg.target_loss * 100).toFixed(1)} min={0.1} max={5} step={0.1} unit="%" onChange={(v) => setCfg((c) => ({ ...c, target_loss: +(v / 100).toFixed(4) }))} />
                    <Slider label="Frame rate" value={cfg.fps} min={10} max={60} step={5} unit=" fps" onChange={(v) => setCfg((c) => ({ ...c, fps: v }))} />
                    {cfg.source === "synthetic" && <Slider label="Bitrate" value={cfg.bitrate_kbps} min={250} max={8000} step={250} unit=" kb/s" onChange={(v) => setCfg((c) => ({ ...c, bitrate_kbps: v }))} />}
                  </div>
                </details>
                {running && <button className="pbtn sm gray" onClick={() => h.set({ deadline_ms: cfg.deadline_ms, target_loss: cfg.target_loss, fps: cfg.fps, bitrate_kbps: cfg.bitrate_kbps })}>Apply and restart</button>}
              </div>
            </Panel>
          </aside>

          {/* -------------------------------------------------------- telemetry */}
          <section className="main-col" aria-label="Live telemetry">
            <div className="dhead">
              <div>
                <h1><i style={{ background: mcolor }} />{MODES[mode]?.label || mode}</h1>
                <p>{fx(ch?.loss_pct ?? cfg.loss_pct, 1)}% {(ch?.burst ?? cfg.burst) ? `burst loss (mean ${fx(ch?.burst_len ?? cfg.burst_len, 1)} packets)` : "random loss"} · RTT {ch?.rtt_ms ?? cfg.rtt_ms} ms · deadline {deadline} ms</p>
              </div>
              {lastAck && !lastAck.ok && <span className="err">{lastAck.error}</span>}
            </div>
            {!live && (
              <div className="banner" role="alert"><Icon name="info" size={18} />
                <span>The dashboard needs the Mender server. In the repository folder run <code>python -m api.server</code>, then this page connects by itself.</span></div>
            )}

            <div className="kpis2">
              {[
                ["On-time packets", pct(w?.ontime_pkt_ratio), `session ${pct(tot?.ontime_pkt_ratio, 2)}`, (x) => x.window.ontime_pkt_ratio, mcolor],
                ["On-time frames", pct(w?.ontime_frame_ratio), `session ${pct(tot?.ontime_frame_ratio, 2)}`, (x) => x.window.ontime_frame_ratio, "var(--label-3)"],
                ["Overhead", fx(w?.overhead_pct, 1, "%"), `session ${fx(tot?.overhead_pct, 1, "%")}`, (x) => x.window.overhead_pct, "var(--orange)"],
                ["p95 latency", fx(w?.latency_ms?.p95, 0, " ms"), `deadline ${deadline} ms`, (x) => x.window.latency_ms?.p95, "var(--teal)"],
                ["Goodput", fx(w?.goodput_kbps, 0, " kb/s"), "media on time", (x) => x.window.goodput_kbps, "var(--green)"],
                ["Wire loss", pct(w?.wire_loss), `jitter ${fx(w?.jitter_ms, 1, " ms")}`, (x) => x.window.wire_loss, "var(--red)"],
              ].map(([k, v, s, get, c]) => (
                <div key={k} className="kpi2">
                  <div className="k">{k}</div>
                  <div className="v num">{v}</div>
                  <Sparkline values={recent.map(get)} color={c} />
                  <div className="s num">{s}</div>
                </div>
              ))}
            </div>

            <div className="charts2">
              <Panel title="On-time delivery" info="Share of packets, and of complete frames, usable by their deadline over the last second. Counted at each frame's playout time, so it lags real time by D. Orange lines mark your channel changes.">
                <TimeChart {...chartProps} yMax={1} fmt={(v) => `${(v * 100).toFixed(v > 0.995 ? 1 : 0)}%`}
                  series={[{ label: "Packets", color: mcolor, get: (x) => x.window.ontime_pkt_ratio }, { label: "Frames", color: "var(--label-3)", dash: [5, 4], get: (x) => x.window.ontime_frame_ratio }]} />
              </Panel>
              <Panel title="Latency" info="Time from capture until the packet is usable. Anything above the red deadline line is too late to play.">
                <TimeChart {...chartProps} yMin={0} hline={{ value: deadline, label: `deadline ${deadline} ms` }} fmt={(v) => `${Math.round(v)} ms`}
                  series={[{ label: "p50", color: "var(--label-4)", get: (x) => x.window.latency_ms?.p50 }, { label: "p95", color: "var(--teal)", get: (x) => x.window.latency_ms?.p95 }, { label: "p99", color: "var(--purple)", get: (x) => x.window.latency_ms?.p99 }]} />
              </Panel>
              <Panel title="Loss" info="What the network did (red area, measured at the proxy), what the receiver's Gilbert–Elliott estimator believes (green, adaptive modes only), and what was still missing at playout (orange).">
                <TimeChart {...chartProps} yMin={0} fmt={(v) => `${(v * 100).toFixed(v < 0.1 ? 1 : 0)}%`}
                  series={[{ label: "Wire loss", color: "var(--red)", area: true, get: (x) => x.window.wire_loss }, { label: "Estimated", color: "var(--green)", get: (x) => x.controller?.loss_est }, { label: "Missed deadline", color: "var(--orange)", get: (x) => (x.window.ontime_pkt_ratio == null ? null : 1 - x.window.ontime_pkt_ratio) }]} />
              </Panel>
              <Panel title="Protection cost" info="Parity and retransmission bytes as a share of media bytes: what the protection costs in bandwidth.">
                <TimeChart {...chartProps} yMin={0} fmt={(v) => `${Math.round(v)}%`}
                  series={[{ label: "Overhead", color: "var(--accent)", area: true, get: (x) => x.window.overhead_pct }]} />
              </Panel>
            </div>

            <div className="cards3">
              <Panel title="Controller" info="The FEC code in use: k data packets plus n − k parity per block, interleaved over depth blocks. Adaptive modes also show the estimated channel and the residual loss the model predicts.">
                {ctl?.k != null && ctl.n > ctl.k ? (
                  <><div className="code-big num">RS({ctl.k}, {ctl.n}) <span className="t-small">× depth {ctl.depth}</span></div><FecBlk k={ctl.k} n={ctl.n} depth={ctl.depth} /></>
                ) : <div className="code-big">{m ? "No parity" : "—"}</div>}
                <dl className="kv">
                  <dt>Resend attempts that fit</dt><dd>{ctl?.arq_attempts ?? "—"}</dd>
                  <dt>RTT used for decisions</dt><dd>{fx(ctl?.rtt_ms, 1, " ms")}</dd>
                  <dt>Estimated loss · burst</dt><dd>{ctl?.loss_est != null ? `${pct(ctl.loss_est)} · ${fx(ctl.burst_est, 1)}` : "—"}</dd>
                  <dt>Predicted residual</dt><dd>{ctl?.predicted_residual != null ? `${pct(ctl.predicted_residual, 2)} / ${pct(serverCfg?.target_loss, 1)}` : "—"}</dd>
                </dl>
              </Panel>
              <Panel title="Recovery" sub="this session" info="How the session's source packets became usable: arrived as sent, rebuilt from parity, resent, or not on time.">
                {breakdown ? (
                  <>
                    <div className="stackbar">{breakdown.map(([l, v, c]) => <span key={l} title={`${l}: ${v}`} style={{ width: `${(v / Math.max(1, tot.src_pkts)) * 100}%`, background: c }} />)}</div>
                    <dl className="kv">
                      {breakdown.map(([l, v, c]) => <Fragment key={l}><dt><i className="sw" style={{ background: c }} />{l}</dt><dd>{v}</dd></Fragment>)}
                      <dt>Decisions: wait · ask · skip</dt><dd>{tot.decisions ? `${tot.decisions.wait_fec} · ${tot.decisions.nack} · ${tot.decisions.skip}` : "—"}</dd>
                    </dl>
                  </>
                ) : <p className="empty">Start a session to see how packets are recovered.</p>}
              </Panel>
              <Panel title="Resends" sub="this session" info="A useless resend arrived too late, or was for a packet that was already usable: bandwidth the deadline check is meant to save.">
                <dl className="kv" style={{ marginTop: 0 }}>
                  <dt>Requests (NACK)</dt><dd>{tot?.nack_requests ?? "—"}</dd>
                  <dt>Resent</dt><dd>{tot?.retx_sent ?? "—"}</dd>
                  <dt>Refused, too late</dt><dd>{tot?.retx_dropped_late ?? "—"}</dd>
                  <dt>Arrived late</dt><dd>{tot?.late_retx ?? "—"}</dd>
                  <dt>Useless</dt><dd style={{ color: tot?.useless_retx ? "var(--red)" : undefined }}>{tot?.useless_retx ?? "—"}</dd>
                </dl>
              </Panel>
            </div>

            <Panel title="Compare sessions" info="Each session you stop is recorded here, so you can run several modes on the same channel and compare them side by side."
              right={results.length > 0 && <button className="pbtn sm gray" onClick={exportCsv}><Icon name="download" size={14} />CSV</button>}>
              {results.length === 0 ? <p className="empty">Stop a session to record its final result here.</p> : (
                <div style={{ overflowX: "auto" }}>
                  <table className="tbl">
                    <thead><tr><th>Mode</th><th>Channel</th><th>Deadline</th><th>Packets on time</th><th>Frames on time</th><th>Overhead</th><th>p95</th><th>Useless resends</th></tr></thead>
                    <tbody>{results.map((r) => (
                      <tr key={r.session_id}>
                        <td><span className="chip2"><i style={{ background: MODES[r.config.mode]?.hex }} />{MODES[r.config.mode]?.short || r.config.mode}</span></td>
                        <td>{r.config.loss_pct}% {r.config.burst ? `burst ${r.config.burst_len}` : "random"} · RTT {r.config.rtt_ms}</td>
                        <td>{r.config.deadline_ms} ms</td>
                        <td>{pct(r.ontime_pkt_ratio, 2)}</td><td>{pct(r.ontime_frame_ratio, 1)}</td>
                        <td>{fx(r.overhead_pct, 1, "%")}</td><td>{fx(r.latency_ms?.p95, 0, " ms")}</td><td>{r.useless_retx}</td>
                      </tr>))}</tbody>
                  </table>
                </div>)}
              {lastResult && <p className="t-caption" style={{ marginTop: 10 }}>Latest saved to {lastResult.result_dir}</p>}
            </Panel>

            <Panel title="Event log">
              <div className="log2" aria-live="polite">
                {events.length === 0 ? <span>No events yet.</span> : events.slice().reverse().map((e, i) => (
                  <div key={i} className={e.kind}>{e.at.toLocaleTimeString()}  {e.text}</div>
                ))}
              </div>
            </Panel>
          </section>
        </div>
      </div>
    </div>
  );
}
