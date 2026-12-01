import { useEffect, useRef } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

/* A pinned, scroll-scrubbed 3D story: one video frame opens up into packets, gains parity, loses a
   burst in the network, is rebuilt (FEC) and resent (ARQ), beats the deadline and closes again.
   The whole scene is a pure function of the scroll position, so it scrubs both ways. */

export const CHAPTERS = [
  { title: "A video frame", body: "Thirty times a second the source hands over a picture. It has to be on screen within 150 ms of capture, or it is useless." },
  { title: "Splitting the frame into packets", body: "Each frame becomes a row of UDP packets. A 36-byte header carries the sequence number, frame ID and capture time." },
  { title: "Adding parity", body: "Reed–Solomon parity lets the receiver rebuild lost packets without asking. The controller sizes it from the loss rate it measures." },
  { title: "A burst of loss", body: "Real losses come in runs. A Gilbert–Elliott model learns how long the runs are, and interleaving spreads them across blocks." },
  { title: "Rebuilding and resending", body: "Two packets are rebuilt from parity right away. The third is requested again, because one round trip still fits before the deadline." },
  { title: "Meeting the deadline", body: "Every packet is usable before playout. When no repair can arrive in time, Mender skips the packet and sends nothing for it." },
  { title: "The frame is complete", body: "For each packet, Mender chooses parity, a resend or a skip, based on the measured channel, the RTT and the deadline." },
];
const NCH = CHAPTERS.length;

const K = 8, N = 10, LOST = [3, 4, 5], FEC_FIX = [3, 4], ARQ_FIX = 5;
const W = 4.8, H = 2.7, SW = W / K;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const sm = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const lerp = (a, b, t) => a + (b - a) * t;
const frameX = (i) => (i < K ? -W / 2 + SW * (i + 0.5) : W / 2 + SW * (i - K + 0.5) + 0.25);
const rowX = (i) => (i - (N - 1) / 2) * 0.82;

const CAM = [ // [chapter position, camera position, look-at target]
  [0.2, [0, 0, 8.4], [0, 0, 0]],
  [1.3, [3.4, 1.9, 9.8], [0, -0.1, 0]],
  [2.6, [2.4, 2.3, 10.6], [0.5, -0.2, 0]],
  [3.5, [-1.4, 1.5, 10.8], [0, -0.45, 0]],
  [4.6, [1.0, 2.7, 10.4], [0, -0.2, 0]],
  [5.5, [0, 1.0, 11.4], [0, 0.1, 0]],
  [6.7, [0, 0, 8.4], [0, 0, 0]],
];

function camAt(c) {
  if (c <= CAM[0][0]) return CAM[0];
  for (let i = 0; i < CAM.length - 1; i++) {
    const [c0, p0, t0] = CAM[i], [c1, p1, t1] = CAM[i + 1];
    if (c <= c1) {
      const k = sm(c0, c1, c);
      return [c, p0.map((v, j) => lerp(v, p1[j], k)), t0.map((v, j) => lerp(v, t1[j], k))];
    }
  }
  return CAM[CAM.length - 1];
}

/** State of packet i at chapter position c. */
function packetState(i, c) {
  const split = sm(0.55, 1.45, c) * (1 - sm(6.0, 6.7, c));
  let x = lerp(frameX(i), rowX(i), split);
  let y = 0, op = 1, red = 0, blue = 0, purple = 0, scale = 1;
  const z = Math.sin(split * Math.PI) * (i % 2 ? 0.35 : -0.35);
  const rotY = split * 0.18;
  if (i >= K) {
    const pv = sm(1.7, 2.5, c) * (1 - sm(5.9, 6.4, c));
    scale = Math.max(0.001, pv); op = pv; y = lerp(1.6, 0, pv);
    blue = sm(4.0, 4.3, c) * (1 - sm(4.6, 4.9, c));            // parity "fires" while rebuilding
  }
  if (LOST.includes(i)) {
    const gx = lerp(6.5, -6.5, sm(3.0, 3.9, c));
    const l = sm(0, 0.7, rowX(i) - gx) * (1 - sm(5.9, 6.0, c));
    if (i === ARQ_FIX) {
      const ar = sm(4.6, 5.1, c);
      if (ar <= 0) { y = -1.7 * l; op = (1 - 0.75 * l) * (1 - sm(4.2, 4.5, c)); red = l; }
      else { y = 3.0 * (1 - ar); op = ar; purple = 1 - sm(5.1, 5.6, c); }
    } else {
      const fr = sm(4.1, 4.6, c);
      const d = l * (1 - fr);
      y = -1.7 * d; op = 1 - 0.75 * d; red = d; blue = Math.max(blue, fr * (1 - sm(4.8, 5.4, c)));
    }
  }
  return { x, y, z, rotY, op, red, blue, purple, scale };
}

function paintFrame() {
  const cv = document.createElement("canvas");
  cv.width = 1280; cv.height = 720;
  const g = cv.getContext("2d");
  const sky = g.createLinearGradient(0, 0, 0, 720);
  sky.addColorStop(0, "#14234b"); sky.addColorStop(0.45, "#5b4a9e"); sky.addColorStop(0.72, "#f0846a"); sky.addColorStop(1, "#ffcf8a");
  g.fillStyle = sky; g.fillRect(0, 0, 1280, 720);
  const sun = g.createRadialGradient(860, 430, 10, 860, 430, 220);
  sun.addColorStop(0, "rgba(255,240,200,1)"); sun.addColorStop(0.35, "rgba(255,200,140,.9)"); sun.addColorStop(1, "rgba(255,160,120,0)");
  g.fillStyle = sun; g.fillRect(0, 0, 1280, 720);
  const ridge = (base, amp, color, seed) => {
    g.fillStyle = color; g.beginPath(); g.moveTo(0, 720);
    for (let x = 0; x <= 1280; x += 16) g.lineTo(x, base - amp * (0.55 * Math.sin(x / 140 + seed) + 0.3 * Math.sin(x / 57 + seed * 2) + 0.15 * Math.sin(x / 23 + seed * 3)));
    g.lineTo(1280, 720); g.closePath(); g.fill();
  };
  ridge(520, 90, "#6b4b8f", 1); ridge(570, 70, "#3f2f66", 2.3); ridge(630, 50, "#221a3d", 4.1);
  g.fillStyle = "rgba(255,255,255,.85)";
  g.font = "600 30px ui-monospace, Menlo, Consolas, monospace";
  g.fillText("00:00:04:08", 44, 676);
  g.fillStyle = "#ff453a"; g.beginPath(); g.arc(56, 56, 11, 0, Math.PI * 2); g.fill();
  g.fillStyle = "rgba(255,255,255,.9)"; g.fillText("LIVE", 78, 66);
  return cv;
}

function paintParity(label) {
  const cv = document.createElement("canvas");
  cv.width = 160; cv.height = 720;
  const g = cv.getContext("2d");
  const gr = g.createLinearGradient(0, 0, 0, 720);
  gr.addColorStop(0, "#2f8cff"); gr.addColorStop(1, "#5e5ce6");
  g.fillStyle = gr; g.fillRect(0, 0, 160, 720);
  g.fillStyle = "rgba(255,255,255,.16)";
  for (let y = 24; y < 640; y += 22) for (let x = 18; x < 150; x += 22) if (((x * 7 + y * 13) >> 3) % 3) g.fillRect(x, y, 12, 12);
  g.fillStyle = "#fff"; g.font = "700 46px -apple-system, Segoe UI, Inter, sans-serif"; g.textAlign = "center";
  g.fillText(label, 80, 690);
  return cv;
}

export default function FrameStory() {
  const wrap = useRef(null);
  const mount = useRef(null);
  const copyRefs = useRef([]);
  const labelRefs = useRef({});
  const dotsRef = useRef(null);
  const deadlineRef = useRef(null);
  const target = useRef(0);

  // scroll -> chapter position
  useEffect(() => {
    const on = () => {
      const el = wrap.current;
      if (!el) return;
      const total = el.offsetHeight - window.innerHeight;
      target.current = clamp(-el.getBoundingClientRect().top / total) * NCH;
    };
    on();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => { window.removeEventListener("scroll", on); window.removeEventListener("resize", on); };
  }, []);

  useEffect(() => {
    const el = mount.current;
    let renderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); } catch { return; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.NeutralToneMapping ?? THREE.ACESFilmicToneMapping;
    el.appendChild(renderer.domElement);

    const css = getComputedStyle(document.documentElement);
    const dark = false; // the site uses the light appearance only
    const edgeColor = new THREE.Color(dark ? 0xf5f5f7 : 0x1d1d1f);
    const scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.add(new THREE.HemisphereLight(0xffffff, 0x8890a0, dark ? 0.6 : 1.0));
    const key = new THREE.DirectionalLight(0xffffff, 1.2);
    key.position.set(4, 6, 8);
    scene.add(key);
    const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);

    const frameTex = new THREE.CanvasTexture(paintFrame());
    frameTex.colorSpace = THREE.SRGBColorSpace;
    const RED = new THREE.Color(css.getPropertyValue("--red").trim() || "#ff3b30");
    const BLUE = new THREE.Color("#2f8cff");
    const PURPLE = new THREE.Color(css.getPropertyValue("--purple").trim() || "#af52de");
    const WHITE = new THREE.Color(0xffffff);
    const SIDE = new THREE.Color(dark ? 0x3a3a3c : 0xf2f2f5);

    const root = new THREE.Group();
    scene.add(root);
    const boxGeo = new THREE.BoxGeometry(SW * 0.94, H, 0.09);
    const edgeGeo = new THREE.EdgesGeometry(boxGeo);
    const headGeo = new THREE.BoxGeometry(SW * 0.94, 0.16, 0.09);
    const disposables = [boxGeo, edgeGeo, headGeo, frameTex];

    const packets = Array.from({ length: N }, (_, i) => {
      let map;
      if (i < K) {
        map = frameTex.clone();
        map.repeat.set(1 / K, 1); map.offset.set(i / K, 0); map.needsUpdate = true;
      } else {
        map = new THREE.CanvasTexture(paintParity(`P${i - K + 1}`));
        map.colorSpace = THREE.SRGBColorSpace;
      }
      const front = new THREE.MeshStandardMaterial({ map, roughness: 0.35, transparent: true });
      const side = new THREE.MeshStandardMaterial({ color: i < K ? SIDE : BLUE, roughness: 0.5, transparent: true });
      const mesh = new THREE.Mesh(boxGeo, [side, side, side, side, front, side]);
      const edges = new THREE.LineSegments(edgeGeo, new THREE.LineBasicMaterial({ color: edgeColor, transparent: true, opacity: 0.28 }));
      const head = new THREE.Mesh(headGeo, new THREE.MeshStandardMaterial({ color: i < K ? (dark ? 0x8e8e93 : 0x1d1d1f) : BLUE, roughness: 0.4, transparent: true }));
      head.position.y = H / 2 + 0.13;
      const g = new THREE.Group();
      g.add(mesh, edges, head);
      root.add(g);
      disposables.push(map, front, side, edges.material, head.material);
      return { g, front, side, edges, head };
    });

    // the "network": a hairline gate the row passes through
    const gate = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(0.9, H + 0.9)), new THREE.LineBasicMaterial({ color: RED, transparent: true }));
    root.add(gate);
    disposables.push(gate.geometry, gate.material);

    // parity -> rebuilt packet links
    const links = [];
    for (let a = K; a < N; a++) for (const b of FEC_FIX) {
      const geo = new THREE.BufferGeometry().setFromPoints(Array.from({ length: 24 }, () => new THREE.Vector3()));
      const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: BLUE, transparent: true, opacity: 0 }));
      root.add(line);
      links.push({ a, b, line });
      disposables.push(geo, line.material);
    }

    let w = 1, h = 1;
    const resize = () => {
      w = el.clientWidth; h = el.clientHeight;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      if (w >= 900) camera.setViewOffset(w, h, -0.17 * w, 0, w, h);       // copy sits on the left
      else camera.setViewOffset(w, h, 0, 0.16 * h, w, h);                  // copy sits underneath
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(el);
    let visible = true;
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(el);

    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const v = new THREE.Vector3();
    const project = (x, y, z) => {
      v.set(x, y, z).applyMatrix4(root.matrixWorld).project(camera);
      return [(v.x * 0.5 + 0.5) * w, (-v.y * 0.5 + 0.5) * h];
    };
    const LABELS = {
      frame: { win: [0, 0.85], at: (c) => [-W / 2, H / 2 + 0.32, 0] },
      packets: { win: [1.15, 2.0], at: (c) => [rowX(3.5), H / 2 + 0.6, 0] },
      parity: { win: [2.15, 3.0], at: (c) => [rowX(8.5), H / 2 + 0.6, 0] },
      burst: { win: [3.35, 4.05], at: (c) => [rowX(4), -H / 2 - 2.0, 0] },
      rebuilt: { win: [4.3, 4.95], at: (c) => [rowX(3.5), H / 2 + 0.6, 0] },
      resent: { win: [4.95, 5.5], at: (c) => [rowX(5), H / 2 + 0.6, 0] },
    };

    let cur = target.current;
    const t0 = performance.now();
    let raf;
    const loop = () => {
      raf = requestAnimationFrame(loop);
      cur += (target.current - cur) * (reduce ? 1 : 0.14);
      const c = cur;

      // copy, progress dots and deadline overlay are DOM: update them even when the canvas is off screen
      copyRefs.current.forEach((node, k) => {
        if (!node) return;
        const d = c - (k + 0.5);
        const o = clamp(1 - (Math.abs(d) - 0.28) / 0.22);
        node.style.opacity = o;
        node.style.transform = `translateY(${(-d * 24).toFixed(1)}px)`;
        node.style.visibility = o > 0.01 ? "visible" : "hidden";
      });
      if (dotsRef.current) [...dotsRef.current.children].forEach((d, k) => d.classList.toggle("on", Math.floor(clamp(c, 0, NCH - 0.001)) === k));
      if (deadlineRef.current) {
        const q = sm(5.0, 5.8, c);
        deadlineRef.current.style.opacity = sm(4.9, 5.1, c) * (1 - sm(5.9, 6.1, c));
        deadlineRef.current.style.setProperty("--q", q);
      }
      if (!visible) return;

      const t = (performance.now() - t0) / 1000;
      const [, pos, look] = camAt(c);
      const fit = camera.aspect < 1 ? 1.75 : camera.aspect < 1.4 ? 1.5 : 1.4;
      camera.position.set(pos[0] * fit, pos[1] * fit, pos[2] * fit);
      camera.lookAt(look[0], look[1], look[2]);
      root.rotation.y = reduce ? 0 : Math.sin(t * 0.4) * 0.025;
      root.position.y = reduce ? 0 : Math.sin(t * 0.7) * 0.03;

      packets.forEach((p, i) => {
        const s = packetState(i, c);
        p.g.position.set(s.x, s.y, s.z);
        p.g.rotation.y = s.rotY;
        p.g.rotation.z = s.red * (i % 2 ? 0.25 : -0.2);
        p.g.scale.setScalar(s.scale);
        const tint = WHITE.clone().lerp(RED, s.red).lerp(BLUE, s.blue * 0.7).lerp(PURPLE, s.purple * 0.7);
        p.front.color.copy(tint);
        p.front.opacity = p.side.opacity = p.head.material.opacity = s.op;
        p.edges.material.opacity = (0.28 + 0.6 * s.red) * s.op;
        p.edges.material.color.copy(edgeColor).lerp(RED, s.red);
        const hv = sm(1.0, 1.6, c) * (1 - sm(5.9, 6.4, c));
        p.head.scale.y = Math.max(0.001, hv);
        p.head.visible = hv > 0.01;
      });

      const gv = sm(2.9, 3.1, c) * (1 - sm(3.85, 4.0, c));
      gate.visible = gv > 0.01;
      gate.material.opacity = gv;
      gate.position.set(lerp(6.5, -6.5, sm(3.0, 3.9, c)), 0, 0);

      const lv = sm(4.0, 4.25, c) * (1 - sm(4.6, 4.85, c));
      links.forEach(({ a, b, line }) => {
        line.material.opacity = lv * 0.9;
        line.visible = lv > 0.01;
        if (!line.visible) return;
        const pa = packetState(a, c), pb = packetState(b, c);
        const arr = line.geometry.attributes.position;
        for (let k = 0; k < 24; k++) {
          const u = k / 23;
          arr.setXYZ(k, lerp(pa.x, pb.x, u), lerp(pa.y, pb.y, u) + H / 2 + 0.25 + Math.sin(u * Math.PI) * 0.55, lerp(pa.z, pb.z, u));
        }
        arr.needsUpdate = true;
      });

      root.updateMatrixWorld();
      for (const [name, L] of Object.entries(LABELS)) {
        const node = labelRefs.current[name];
        if (!node) continue;
        const [a, b] = L.win;
        const o = sm(a, a + 0.12, c) * (1 - sm(b - 0.12, b, c));
        node.style.opacity = o;
        node.style.visibility = o > 0.01 ? "visible" : "hidden";
        if (o > 0.01) {
          const [px, py] = project(...L.at(c));
          node.style.transform = `translate(${px.toFixed(1)}px, ${py.toFixed(1)}px) translate(-50%, -100%)`;
        }
      }
      renderer.render(scene, camera);
    };
    loop();

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect(); io.disconnect();
      disposables.forEach((d) => d.dispose?.());
      pmrem.dispose(); renderer.dispose();
      el.removeChild(renderer.domElement);
    };
  }, []);

  const label = (name, text, tone) => (
    <span ref={(n) => (labelRefs.current[name] = n)} className={`story-label${tone ? ` ${tone}` : ""}`}>{text}</span>
  );

  return (
    <section ref={wrap} className="story" style={{ height: `${NCH * 95 + 100}vh` }} id="story" aria-label="How a frame survives the network">
      <div className="story-sticky">
        <div className="story-stage">
          <div ref={mount} className="story-canvas" aria-hidden="true" />
          <div className="story-labels" aria-hidden="true">
            {label("frame", "Frame 128 · 33 ms of video")}
            {label("packets", "8 packets · 36-byte header each")}
            {label("parity", "+2 parity · RS(8, 10)", "blue")}
            {label("burst", "Burst: 3 packets in a row lost", "red")}
            {label("rebuilt", "Rebuilt from parity", "blue")}
            {label("resent", "Resent · one RTT still fits", "purple")}
          </div>
          <div ref={deadlineRef} className="story-deadline" aria-hidden="true">
            <div className="sd-track"><div className="sd-fill" /></div>
            {[[14, "arrived", "up"], [24, "rebuilt from parity", "down"], [69, "resent", "up"]].map(([ms, l, side]) => (
              <span key={l} className={`sd-mark ${side}`} style={{ "--at": ms / 150 }}><i /><span>{l} · <b className="num">{ms} ms</b></span></span>
            ))}
            <span className="sd-ok">On time</span>
            <span className="sd-end">deadline · 150 ms</span>
          </div>
          <div className="story-copy">
            {CHAPTERS.map((ch, k) => (
              <div key={k} ref={(n) => (copyRefs.current[k] = n)} className="story-chapter">
                <span className="t-caption num">{String(k + 1).padStart(2, "0")} / {String(NCH).padStart(2, "0")}</span>
                <h3 className="t-title">{ch.title}</h3>
                <p className="t-body">{ch.body}</p>
              </div>
            ))}
          </div>
          <div ref={dotsRef} className="story-dots" aria-hidden="true">{CHAPTERS.map((_, k) => <i key={k} />)}</div>
        </div>
      </div>
      {/* the same story as plain text for screen readers */}
      <ol className="visually-hidden">{CHAPTERS.map((ch) => <li key={ch.title}>{ch.title} {ch.body}</li>)}</ol>
    </section>
  );
}
