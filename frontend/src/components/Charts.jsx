import { useEffect, useRef } from "react";

/**
 * Canvas line chart for live telemetry.
 * series: [{ label, color, get: (m) => number|null, dash? }]
 * samples: array of metrics messages; x = m.t (s). yMin/yMax fixed or auto.
 */
export function LiveChart({ samples, series, height = 160, yMin, yMax, fmt = (v) => v, hline, marks = [], span = 60 }) {
  const ref = useRef(null);
  useEffect(() => {
    const cv = ref.current;
    if (!cv) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = cv.clientWidth, h = cv.clientHeight;
    cv.width = w * dpr; cv.height = h * dpr;
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const L = 44, R = 10, T = 10, B = 22;
    const pw = w - L - R, ph = h - T - B;
    const tMax = samples.length ? samples[samples.length - 1].t : 0;
    const tMin = Math.max(0, tMax - span);
    const vis = samples.filter((m) => m.t >= tMin);
    let lo = yMin, hi = yMax;
    if (lo == null || hi == null) {
      const vals = vis.flatMap((m) => series.map((s) => s.get(m))).filter((v) => v != null && isFinite(v));
      if (hline != null) vals.push(hline);
      const mn = vals.length ? Math.min(...vals) : 0, mx = vals.length ? Math.max(...vals) : 1;
      lo = lo ?? Math.max(0, mn - (mx - mn) * 0.1);
      hi = hi ?? (mx + (mx - mn) * 0.15 || 1);
      if (hi === lo) hi = lo + 1;
    }
    const X = (t) => L + ((t - tMin) / Math.max(1, tMax - tMin || span)) * pw;
    const Y = (v) => T + ph - ((v - lo) / (hi - lo)) * ph;
    // grid
    ctx.font = "10px 'JetBrains Mono', monospace";
    ctx.fillStyle = "rgba(250,250,250,.4)";
    ctx.strokeStyle = "rgba(250,250,250,.07)";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 3; i++) {
      const v = lo + ((hi - lo) * i) / 3, y = Y(v);
      ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(w - R, y); ctx.stroke();
      ctx.textAlign = "right"; ctx.fillText(fmt(v), L - 6, y + 3);
    }
    ctx.textAlign = "center";
    for (let s = Math.ceil(tMin / 10) * 10; s <= tMax; s += 10) ctx.fillText(`${s}s`, X(s), h - 6);
    if (hline != null && hline >= lo && hline <= hi) {
      ctx.strokeStyle = "rgba(250,250,250,.5)"; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(L, Y(hline)); ctx.lineTo(w - R, Y(hline)); ctx.stroke(); ctx.setLineDash([]);
    }
    marks.filter((mk) => mk.t >= tMin).forEach((mk) => {
      ctx.strokeStyle = "rgba(233,211,82,.45)";
      ctx.beginPath(); ctx.moveTo(X(mk.t), T); ctx.lineTo(X(mk.t), T + ph); ctx.stroke();
    });
    series.forEach((s) => {
      ctx.strokeStyle = s.color; ctx.lineWidth = 2; ctx.setLineDash(s.dash || []);
      ctx.beginPath();
      let pen = false;
      vis.forEach((m) => {
        const v = s.get(m);
        if (v == null || !isFinite(v)) { pen = false; return; }
        const x = X(m.t), y = Y(Math.min(hi, Math.max(lo, v)));
        pen ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        pen = true;
      });
      ctx.stroke();
      ctx.setLineDash([]);
    });
    if (!vis.length) {
      ctx.fillStyle = "rgba(250,250,250,.35)"; ctx.textAlign = "center";
      ctx.fillText("waiting for data", L + pw / 2, T + ph / 2);
    }
  });
  return (
    <div>
      <canvas ref={ref} style={{ width: "100%", height }} />
      <div className="row" style={{ gap: "1.4rem", marginTop: "0.6rem" }}>
        {series.map((s) => (
          <span key={s.label} className="chip mono" style={{ fontSize: "1.1rem", color: "var(--paper-65)" }}>
            <i style={{ background: s.color, height: 3, width: 12 }} />{s.label}
          </span>
        ))}
      </div>
    </div>
  );
}
