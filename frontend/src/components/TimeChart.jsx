import { useEffect, useRef, useState } from "react";

/* Live time-series chart on canvas. All charts on the dashboard share one hover time, so the
   crosshair and the tooltip (now / avg / max over the visible window) move together. */

const resolve = (el, c) => {
  if (!c?.startsWith("var(")) return c;
  return getComputedStyle(el).getPropertyValue(c.slice(4, -1).split(",")[0].trim()).trim() || "#888";
};

export function TimeChart({ samples, series, height = 200, yMin, yMax, fmt = (v) => v, hline, marks = [], span = 60, hoverT, onHover }) {
  const box = useRef(null);
  const cv = useRef(null);
  const [size, setSize] = useState([0, height]);
  const geom = useRef(null);

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setSize([e.contentRect.width, height]));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, [height]);

  const tMax = samples.length ? samples[samples.length - 1].t : 0;
  const tMin = Math.max(0, tMax - span);
  const vis = samples.filter((m) => m.t >= tMin);

  // nearest sample to the shared hover time
  let hov = null;
  if (hoverT != null && vis.length) {
    hov = vis.reduce((a, m) => (Math.abs(m.t - hoverT) < Math.abs(a.t - hoverT) ? m : a), vis[0]);
    if (Math.abs(hov.t - hoverT) > 1) hov = null;
  }

  useEffect(() => {
    const c = cv.current;
    const [w, h] = size;
    if (!c || !w) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    c.width = w * dpr; c.height = h * dpr;
    const g = c.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    const col = (v) => resolve(c, v);
    const L = 46, R = 12, T = 12, B = 24;
    const pw = w - L - R, ph = h - T - B;

    let lo = yMin, hi = yMax;
    if (lo == null || hi == null) {
      const vals = vis.flatMap((m) => series.map((s) => s.get(m))).filter((v) => v != null && isFinite(v));
      if (hline?.value != null) vals.push(hline.value);
      const mn = vals.length ? Math.min(...vals) : 0, mx = vals.length ? Math.max(...vals) : 1;
      lo = lo ?? Math.max(0, mn - (mx - mn) * 0.1);
      hi = hi ?? (mx + (mx - mn) * 0.15 || 1);
      if (hi <= lo) hi = lo + 1;
    }
    // the axis grows with the data until it reaches the chosen window, so a new session fills the chart
    const range = Math.min(span, Math.max(5, tMax - tMin));
    const X = (t) => L + ((t - tMin) / range) * pw;
    const Y = (v) => T + ph - ((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * ph;
    geom.current = { L, pw, tMin, span: range };

    g.font = "11px -apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', sans-serif";
    g.fillStyle = col("var(--label-3)");
    g.strokeStyle = col("var(--sep)");
    g.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const v = lo + ((hi - lo) * i) / 4, y = Math.round(Y(v)) + 0.5;
      g.beginPath(); g.moveTo(L, y); g.lineTo(w - R, y); g.stroke();
      if (vis.length) { g.textAlign = "right"; g.textBaseline = "middle"; g.fillText(fmt(v), L - 8, y); }
    }
    g.textAlign = "center"; g.textBaseline = "alphabetic";
    const step = range > 90 ? 20 : range > 40 ? 10 : range > 15 ? 5 : 1;
    if (vis.length) for (let s = Math.ceil(tMin / step) * step; s <= tMax + 0.01; s += step) g.fillText(`${s}s`, X(s), h - 6);

    if (hline?.value != null && hline.value >= lo && hline.value <= hi) {
      g.strokeStyle = col(hline.color || "var(--red)"); g.setLineDash([4, 4]);
      const y = Math.round(Y(hline.value)) + 0.5;
      g.beginPath(); g.moveTo(L, y); g.lineTo(w - R, y); g.stroke(); g.setLineDash([]);
      if (hline.label) { g.fillStyle = col(hline.color || "var(--red)"); g.textAlign = "right"; g.fillText(hline.label, w - R, y - 5); }
    }
    marks.filter((mk) => mk.t >= tMin).forEach((mk) => {
      g.strokeStyle = col("var(--orange)"); g.globalAlpha = 0.6;
      const x = Math.round(X(mk.t)) + 0.5;
      g.beginPath(); g.moveTo(x, T); g.lineTo(x, T + ph); g.stroke(); g.globalAlpha = 1;
    });

    series.forEach((s) => {
      const color = col(s.color);
      const pts = [];
      vis.forEach((m) => { const v = s.get(m); pts.push(v == null || !isFinite(v) ? null : [X(m.t), Y(v)]); });
      if (s.area) {
        const grad = g.createLinearGradient(0, T, 0, T + ph);
        grad.addColorStop(0, color + "55"); grad.addColorStop(1, color + "08");
        g.fillStyle = grad;
        let run = [];
        const flush = () => {
          if (run.length > 1) { g.beginPath(); g.moveTo(run[0][0], T + ph); run.forEach(([x, y]) => g.lineTo(x, y)); g.lineTo(run.at(-1)[0], T + ph); g.closePath(); g.fill(); }
          run = [];
        };
        pts.forEach((p) => (p ? run.push(p) : flush())); flush();
      }
      g.strokeStyle = color; g.lineWidth = s.width || 1.75; g.lineJoin = "round"; g.setLineDash(s.dash || []);
      g.beginPath();
      let pen = false;
      pts.forEach((p) => { if (!p) { pen = false; return; } pen ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); pen = true; });
      g.stroke(); g.setLineDash([]);
    });

    if (hov) {
      const x = Math.round(X(hov.t)) + 0.5;
      g.strokeStyle = col("var(--label)"); g.globalAlpha = 0.7;
      g.beginPath(); g.moveTo(x, T); g.lineTo(x, T + ph); g.stroke(); g.globalAlpha = 1;
      series.forEach((s) => {
        const v = s.get(hov);
        if (v == null || !isFinite(v)) return;
        g.beginPath(); g.arc(x, Y(v), 4, 0, Math.PI * 2);
        g.fillStyle = col("var(--surface)"); g.fill();
        g.strokeStyle = col(s.color); g.lineWidth = 1.5; g.stroke();
      });
    }
    if (!vis.length) {
      g.fillStyle = col("var(--label-3)"); g.textAlign = "center"; g.font = "13px -apple-system, Inter, 'Segoe UI', sans-serif";
      g.fillText("Waiting for a session", L + pw / 2, T + ph / 2);
    }
  });

  const move = (e) => {
    const gm = geom.current;
    if (!gm || !vis.length) return;
    const x = e.clientX - cv.current.getBoundingClientRect().left;
    const t = gm.tMin + ((x - gm.L) / gm.pw) * gm.span;
    onHover?.(Math.min(tMax, Math.max(tMin, t)));
  };

  // tooltip: value at the hovered sample, plus average and maximum over the visible window
  let tip = null;
  if (hov && geom.current) {
    const gm = geom.current;
    const x = gm.L + ((hov.t - gm.tMin) / gm.span) * gm.pw;
    const left = x > size[0] * 0.55;
    tip = (
      <div className="tt" style={{ left: left ? undefined : x + 14, right: left ? size[0] - x + 14 : undefined }}>
        <div className="tt-head"><span className="num">t = {hov.t.toFixed(1)} s</span><span>last {Math.round(gm.span)} s</span></div>
        <table>
          <thead><tr><th /><th>Now</th><th>Avg</th><th>Max</th></tr></thead>
          <tbody>
            {series.map((s) => {
              const vals = vis.map(s.get).filter((v) => v != null && isFinite(v));
              const now = s.get(hov);
              const avg = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
              const max = vals.length ? Math.max(...vals) : null;
              const f = (v) => (v == null || !isFinite(v) ? "—" : fmt(v));
              return (
                <tr key={s.label}>
                  <th><i style={{ background: s.color }} />{s.label}</th>
                  <td className="num">{f(now)}</td><td className="num">{f(avg)}</td><td className="num">{f(max)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="tc">
      <div ref={box} className="tc-plot" style={{ height }} onPointerMove={move} onPointerLeave={() => onHover?.(null)}>
        <canvas ref={cv} style={{ width: "100%", height }} />
        {tip}
      </div>
      <div className="tc-legend">
        {series.map((s) => <span key={s.label}><i style={{ background: s.color, height: s.area ? 8 : 2.5 }} />{s.label}</span>)}
      </div>
    </div>
  );
}

/** Tiny SVG sparkline for KPI tiles. */
export function Sparkline({ values, color = "var(--accent)", min, max, height = 30 }) {
  const v = values.filter((x) => x != null && isFinite(x));
  if (v.length < 2) return <svg height={height} width="100%" aria-hidden="true" />;
  const lo = min ?? Math.min(...v), hi = max ?? Math.max(...v);
  const d = values.map((x, i) => {
    if (x == null || !isFinite(x)) return "";
    const px = (i / (values.length - 1)) * 100;
    const py = height - 2 - ((x - lo) / (hi - lo || 1)) * (height - 4);
    return `${px.toFixed(2)},${py.toFixed(2)}`;
  }).filter(Boolean).join(" ");
  return (
    <svg viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" height={height} width="100%" aria-hidden="true">
      <polyline points={d} fill="none" stroke={color} strokeWidth="1.5" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  );
}
