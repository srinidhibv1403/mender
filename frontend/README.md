# hfec frontend

Project site and live dashboard for the hybrid FEC/ARQ system. The design follows
`frontend docs/NP_AAT_Frontend_Design_Replication.docx`, and the content follows
`frontend docs/NP_AAT_Frontend_Components.docx`.

## Run

```powershell
# terminal 1: backend (from the repo root)
.venv\Scripts\activate
python -m api.server            # ws://127.0.0.1:8765/ws

# terminal 2: this site
cd frontend
npm install
npm run sync-assets             # copy report figures, tables and PDF into public/
npm run dev                     # http://127.0.0.1:5173
```

The site works without the backend. Only the Live Demo needs it, and the nav pill shows
whether the backend is connected. To point the site at another host, use `?api=host:port`
or set `VITE_HFEC_API`.

`npm run build` writes a static build to `dist/`.

## Pages

| Route | Content |
|---|---|
| `/` | Home: 3D hero, statement, timeline, modes, channel dials, controller explorer, features, recover-in-3-ways, scenario carousel (Table T3), team |
| `/how-it-works` | Architecture, frame journey, header explorer, FEC playground, Gilbert–Elliott toy, estimation, decision explorer, controller |
| `/demo` | Live dashboard on the WebSocket API: session and mode, live channel, KPIs, charts, controller, recovery, retransmissions, video, log, session comparison and CSV export |
| `/results` | Experiments, key findings, Tables T3/T4 (filter and sort), figure gallery, codec speed |
| `/technical` | Protocol, model, controller, decision rules, estimators, metrics, timing, code map, API |
| `/about` | Team (placeholders), references, report download |

## Notes

- Fonts: Inter Tight, JetBrains Mono and Pacifico (Google Fonts). These are free stand-ins for the reference site's commercial fonts.
- Every number on the site comes from `report/tables/*.csv` or the live API. The decision explorer is a port of `hfec/recovery.py decide()`.
- Team names, USNs and the faculty guide are placeholders in `src/lib/data.js` (`TEAM`) and `src/pages/About.jsx`.
