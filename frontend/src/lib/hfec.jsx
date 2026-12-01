// Live connection to the control/metrics server (api/server.py, protocol in API.md).
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

const params = new URLSearchParams(location.search);
export const API_HOST = params.get("api") || import.meta.env.VITE_HFEC_API || "127.0.0.1:8765";
export const HTTP = `${location.protocol === "https:" ? "https" : "http"}://${API_HOST}`;
const WS_URL = `${location.protocol === "https:" ? "wss" : "ws"}://${API_HOST}/ws`;
const HISTORY = 600; // 120 s of 200 ms samples

const Ctx = createContext(null);

export function HfecProvider({ children }) {
  const [status, setStatus] = useState("connecting"); // connecting | open | closed
  const [state, setState] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [events, setEvents] = useState([]);
  const [results, setResults] = useState([]);      // finished sessions, newest last
  const [lastAck, setLastAck] = useState(null);
  const history = useRef([]);
  const marks = useRef([]);                         // {t, label} annotations for charts
  const ws = useRef(null);
  const nextId = useRef(1);
  const sessionRef = useRef(null);

  const log = useCallback((kind, text) => {
    setEvents((ev) => [...ev.slice(-199), { at: new Date(), kind, text }]);
  }, []);

  useEffect(() => {
    let stopped = false;
    let retry = 0;
    let timer;
    const connect = () => {
      setStatus("connecting");
      const sock = new WebSocket(WS_URL);
      ws.current = sock;
      sock.onopen = () => { retry = 0; setStatus("open"); };
      sock.onclose = () => {
        setStatus("closed");
        if (!stopped) timer = setTimeout(connect, Math.min(8000, 500 * 2 ** retry++));
      };
      sock.onerror = () => sock.close();
      sock.onmessage = (ev) => {
        let m;
        try { m = JSON.parse(ev.data); } catch { return; }
        if (m.type === "state") setState(m);
        else if (m.type === "metrics") {
          if (m.session_id !== sessionRef.current) {
            sessionRef.current = m.session_id;
            history.current = [];
            marks.current = [];
          }
          history.current.push(m);
          if (history.current.length > HISTORY) history.current.shift();
          setMetrics(m);
        } else if (m.type === "ack") {
          setLastAck(m);
          if (!m.ok) log("error", m.error);
        } else if (m.type === "event") {
          if (m.event === "started") log("event", `session ${m.session_id} started`);
          else if (m.event === "restarted") log("event", `restarted (${(m.changed || []).join(", ")})`);
          else if (m.event === "finished") {
            log("event", `session finished → ${m.result_dir}`);
            if (m.result) setResults((r) => [...r, m.result]);
          } else if (m.event === "error") log("error", m.message);
        }
      };
    };
    connect();
    return () => { stopped = true; clearTimeout(timer); ws.current?.close(); };
  }, [log]);

  const send = useCallback((cmd, extra = {}) => {
    const sock = ws.current;
    const msg = { cmd, id: nextId.current++, ...extra };
    if (sock && sock.readyState === 1) { sock.send(JSON.stringify(msg)); return msg.id; }
    // fall back to HTTP when the socket is down
    fetch(`${HTTP}/api/control`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(msg) })
      .then((r) => r.json()).then(setLastAck).catch(() => log("error", "server unreachable"));
    return msg.id;
  }, [log]);

  const start = useCallback((config) => { log("cmd", `start ${JSON.stringify(config)}`); return send("start", { config }); }, [send, log]);
  const stop = useCallback(() => { log("cmd", "stop"); return send("stop"); }, [send, log]);
  const set = useCallback((p) => {
    const t = history.current.at(-1)?.t;
    if (t != null) marks.current.push({ t, label: Object.entries(p).map(([k, v]) => `${k}=${v}`).join(" ") });
    log("cmd", `set ${JSON.stringify(p)}`);
    return send("set", { params: p });
  }, [send, log]);

  const value = { status, state, metrics, events, results, lastAck, history, marks, start, stop, set, setResults };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useHfec = () => useContext(Ctx);
