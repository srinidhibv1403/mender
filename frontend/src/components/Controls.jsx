/* HIG-style controls: slider, segmented control, switch, pop-up button. */

export function Slider({ label, value, min, max, step = 1, unit = "", onChange, fmt, hint, disabled }) {
  const fill = ((value - min) / (max - min)) * 100;
  return (
    <label className={`sl${disabled ? " off" : ""}`}>
      <span className="sl-top">
        <span className="sl-label">{label}</span>
        <span className="sl-val num">{fmt ? fmt(value) : value}{unit}</span>
      </span>
      <input type="range" min={min} max={max} step={step} value={value} disabled={disabled}
        style={{ "--fill": `${fill}%` }} onChange={(e) => onChange(parseFloat(e.target.value))} aria-label={label} />
      {hint && <span className="sl-hint">{hint}</span>}
    </label>
  );
}

export function Segmented({ value, options, onChange, label, size }) {
  return (
    <div className={`seg${size === "sm" ? " sm" : ""}`} role="radiogroup" aria-label={label}>
      {options.map(([v, l]) => (
        <button key={String(v)} role="radio" aria-checked={value === v} className={value === v ? "on" : ""} onClick={() => onChange(v)}>{l}</button>
      ))}
    </div>
  );
}

export function Switch({ label, checked, onChange }) {
  return (
    <label className="sw-row">
      <span>{label}</span>
      <button role="switch" aria-checked={checked} aria-label={label} className={`switch${checked ? " on" : ""}`} onClick={() => onChange(!checked)}><i /></button>
    </label>
  );
}

export function PopUp({ value, options, onChange, label, className = "" }) {
  return (
    <label className={`popup ${className}`}>
      <span className="visually-hidden">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => Array.isArray(o.options)
          ? <optgroup key={o.label} label={o.label}>{o.options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</optgroup>
          : <option key={o[0]} value={o[0]}>{o[1]}</option>)}
      </select>
      <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" /></svg>
    </label>
  );
}

/** SF Symbols-like hairline icons. */
export function Icon({ name, size = 20 }) {
  const p = {
    grid: <><rect x="3" y="3" width="6" height="6" rx="1.5" /><rect x="11" y="3" width="6" height="6" rx="1.5" /><rect x="3" y="11" width="6" height="6" rx="1.5" /><rect x="11" y="11" width="6" height="6" rx="1.5" /></>,
    home: <path d="M3 9l7-6 7 6v8H12v-5H8v5H3z" />,
    flow: <><circle cx="4.5" cy="10" r="2" /><circle cx="15.5" cy="5" r="2" /><circle cx="15.5" cy="15" r="2" /><path d="M6.5 10h3m0 0c2 0 2-5 4-5M9.5 10c2 0 2 5 4 5" /></>,
    chart: <path d="M3 17h14M5 14V9m4 5V5m4 9v-3m4 3V7" />,
    doc: <><path d="M5 2.5h6l4 4v11H5z" /><path d="M11 2.5v4h4M8 11h5M8 14h5" /></>,
    people: <><circle cx="7" cy="7" r="2.5" /><circle cx="14" cy="8" r="2" /><path d="M2.5 16c.5-3 2.5-4.5 4.5-4.5s4 1.5 4.5 4.5M12 12.2c2.4-.3 4.6.9 5 3.8" /></>,
    upload: <><path d="M10 13V3m-4 4l4-4 4 4" /><path d="M3 12v3.5A1.5 1.5 0 004.5 17h11a1.5 1.5 0 001.5-1.5V12" /></>,
    expand: <path d="M11.5 3H17v5.5M8.5 17H3v-5.5M17 3l-6 6M3 17l6-6" />,
    collapse: <path d="M12 3v5h5M8 17v-5H3M12 8l5-5M8 12l-5 5" />,
    pip: <><rect x="2.5" y="4" width="15" height="12" rx="2" /><rect x="10" y="10" width="5.5" height="4" rx="1" /></>,
    play: <path d="M6 4l10 6-10 6z" />,
    stop: <rect x="5" y="5" width="10" height="10" rx="2" />,
    download: <><path d="M10 3v10m-4-4l4 4 4-4" /><path d="M3 14v1.5A1.5 1.5 0 004.5 17h11a1.5 1.5 0 001.5-1.5V14" /></>,
    info: <><circle cx="10" cy="10" r="7.5" /><path d="M10 9v5M10 6.2v.1" /></>,
    film: <><rect x="3" y="3" width="14" height="14" rx="2" /><path d="M6.5 3v14M13.5 3v14M3 7h3.5M3 13h3.5M13.5 7H17M13.5 13H17" /></>,
    wave: <path d="M2 10c1.5 0 1.5-5 3-5s1.5 10 3 10 1.5-10 3-10 1.5 10 3 10 1.5-5 3-5" />,
    speaker: <><path d="M3 8v4h3l4 3.5v-11L6 8z" /><path d="M13 7.5a3.5 3.5 0 010 5M15.2 5.3a6.6 6.6 0 010 9.4" /></>,
    mute: <><path d="M3 8v4h3l4 3.5v-11L6 8z" /><path d="M13.5 8l4 4m0-4l-4 4" /></>,
  }[name];
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{p}</svg>
  );
}
