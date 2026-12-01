// Plays the audio the receiver actually played out (api/server.py /ws/audio, format in API.md).
// Each message is one frame's slice of sound; a lost frame arrives as a silence of the same length,
// so packet loss that FEC/ARQ could not repair is heard as a gap.
import { useCallback, useEffect, useRef, useState } from "react";
import { API_HOST } from "./hfec.jsx";

const HDR = 13;        // frame_id u32 | ok u8 | sample_rate u32 | samples u32 (network byte order)
const LEAD_S = 0.08;   // small jitter buffer: the picture is shown as soon as it arrives
const MAX_AHEAD_S = 0.5;
const FADE = 48;       // samples of fade-in after a gap, so a repaired gap does not click
const WS_PROTOCOL = location.protocol === "https:" ? "wss" : "ws";

export function useReceivedAudio(active) {
  const ctxRef = useRef(null);
  const [unlocked, setUnlocked] = useState(false);

  // browsers only allow sound after a user gesture: call this from a click handler
  const unlock = useCallback(() => {
    try {
      ctxRef.current ||= new (window.AudioContext || window.webkitAudioContext)();
      ctxRef.current.resume();
      setUnlocked(true);
    } catch {
      setUnlocked(false);
    }
  }, []);

  useEffect(() => {
    const ctx = ctxRef.current;
    if (!active || !unlocked || !ctx) return;
    const out = ctx.createGain();
    out.connect(ctx.destination);
    let next = 0, afterGap = true, closed = false, retry, ws;
    const open = () => {
      ws = new WebSocket(`${WS_PROTOCOL}://${API_HOST}/ws/audio`);
      ws.binaryType = "arraybuffer";
      ws.onmessage = (ev) => {
        if (!(ev.data instanceof ArrayBuffer) || ev.data.byteLength < HDR) return;
        const dv = new DataView(ev.data);
        const ok = dv.getUint8(4), rate = dv.getUint32(5), n = dv.getUint32(9);
        if (!rate || !n) return;
        const now = ctx.currentTime;
        if (next < now + 0.01 || next > now + MAX_AHEAD_S) { next = now + LEAD_S; afterGap = true; }
        if (ok) {
          const pcm = new Int16Array(ev.data.slice(HDR, HDR + 2 * n));
          const buf = ctx.createBuffer(1, n, rate);
          const ch = buf.getChannelData(0);
          for (let i = 0; i < n; i++) ch[i] = pcm[i] / 32768;
          if (afterGap) for (let i = 0; i < Math.min(FADE, n); i++) ch[i] *= i / FADE;
          const src = ctx.createBufferSource();
          src.buffer = buf;
          src.connect(out);
          src.start(next);
        }
        afterGap = !ok;
        next += n / rate;
      };
      ws.onclose = () => { if (!closed) retry = setTimeout(open, 1000); };
    };
    open();
    return () => { closed = true; clearTimeout(retry); ws?.close(); out.disconnect(); };
  }, [active, unlocked]);

  return { unlocked, unlock };
}
