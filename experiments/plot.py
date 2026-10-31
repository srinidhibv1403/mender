"""Figures and tables for the report, from results/<exp>/summary.csv and report/tables/*.csv.

    python -m experiments.plot            # everything whose data exists
    python -m experiments.plot --only F8 F10

Writes report/figures/<id>_<name>.{png,pdf} and report/tables/<id>_<name>.{csv,md,tex}.
Each figure is skipped (with a message) if its experiment has not been run yet.

Style: one categorical colour per mode in a fixed, colour-vision-validated order (hybrid first),
plus a distinct marker per mode so the figures also work in black-and-white print. Means are
over seeds with 95% confidence intervals (Student t).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from experiments.check_runs import MAX_LATENCY_MS, MAX_TIMER_LATE_MS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIG = ROOT / "report" / "figures"
TAB = ROOT / "report" / "tables"     # inputs from validate_proxy / model_check / bench_fec
OUT_TAB = TAB                         # where generated tables go (overridable, e.g. in tests)

TEXT = "#0b0b0b"
TEXT2 = "#52514e"
GRID = "#e4e3de"
MUTED = "#b9b8b2"
WIDTH = 6.0   # inches: A4 text width with 1.25" / 1" margins

# mode -> (label, colour, marker, linestyle); colours follow the validated categorical order
MODES = {
    "hybrid": ("Hybrid (ours)", "#2a78d6", "o", "-"),
    "bolot": ("Adaptive FEC (Bolot)", "#eb6834", "s", "-"),
    "fixed_fec": ("Fixed FEC RS(10,12)", "#1baf7a", "^", "-"),
    "arq": ("ARQ (naive NACK)", "#eda100", "D", "-"),
    "plain": ("Plain UDP", "#e87ba4", "v", "-"),
    "hybrid_noburst": ("Hybrid, no burst model", "#008300", "P", "-"),
    "hybrid_nointerleave": ("Hybrid, no interleaving", "#6250d6", "X", "-"),
    "fec_arq": ("Fixed FEC + deadline ARQ", "#e34948", "*", "-"),
    "arq_dl": ("Deadline-aware ARQ", "#eda100", "d", "--"),   # ARQ family: arq's hue, dashed + hollow
}
MAIN_MODES = ["hybrid", "bolot", "fixed_fec", "arq", "plain"]
ABLATION_MODES = ["hybrid", "hybrid_noburst", "hybrid_nointerleave", "fec_arq", "arq_dl"]
SEQ_BLUE = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}


def style() -> None:
    plt.rcParams.update({
        "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5, "legend.fontsize": 8,
        "xtick.labelsize": 8, "ytick.labelsize": 8,
        "text.color": TEXT, "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2,
        "axes.edgecolor": MUTED, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "lines.linewidth": 1.6, "lines.markersize": 5, "legend.frameon": False,
        "figure.dpi": 100, "savefig.dpi": 220, "savefig.bbox": "tight", "figure.facecolor": "white",
    })


def save(fig, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(FIG / f"{name}.{ext}")
    plt.close(fig)
    print("figure", FIG / f"{name}.png")


def load(exp: str) -> pd.DataFrame | None:
    """Run summaries of an experiment, without runs whose timing was disturbed (see check_runs)."""
    path = RESULTS / exp / "summary.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    bad = pd.Series(False, index=df.index)
    if "channel.release_lateness_p95_ms" in df:
        bad |= df["channel.release_lateness_p95_ms"] > MAX_TIMER_LATE_MS
    if "latency_ms.max" in df:
        bad |= df["latency_ms.max"] > MAX_LATENCY_MS
    if bad.any():
        print(f"{exp}: ignoring {int(bad.sum())} disturbed run(s)")
    return df[~bad]


def ci95(values) -> tuple[float, float]:
    v = np.asarray(values, dtype=float)
    v = v[~np.isnan(v)]
    if v.size == 0:
        return math.nan, math.nan
    if v.size == 1:
        return float(v[0]), 0.0
    t = T975.get(v.size - 1, 1.96)
    return float(v.mean()), float(t * v.std(ddof=1) / math.sqrt(v.size))


def agg(df: pd.DataFrame, by: list[str], col: str, scale: float = 1.0) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(by):
        key = key if isinstance(key, tuple) else (key,)
        mean, half = ci95(g[col] * scale)
        rows.append({**dict(zip(by, key)), "mean": mean, "ci": half, "n": len(g)})
    return pd.DataFrame(rows)


def mode_line(ax, data: pd.DataFrame, x: str, mode: str, label: bool = True) -> None:
    lbl, color, marker, ls = MODES[mode]
    d = data.sort_values(x)
    hollow = ls == "--"
    ax.plot(d[x], d["mean"], ls, color=color, marker=marker, label=lbl if label else None,
            markerfacecolor="white" if hollow else color, markeredgecolor=color, zorder=3)
    if (d["ci"] > 0).any():
        ax.fill_between(d[x], d["mean"] - d["ci"], d["mean"] + d["ci"], color=color, alpha=0.13, lw=0, zorder=2)


def legend_top(fig, axes, modes, ncol=5) -> None:
    handles, labels = [], []
    for m in modes:
        lbl, color, marker, ls = MODES[m]
        handles.append(plt.Line2D([], [], color=color, marker=marker, ls=ls,
                                  markerfacecolor="white" if ls == "--" else color))
        labels.append(lbl)
    fig.legend(handles, labels, loc="upper center", ncol=ncol, bbox_to_anchor=(0.5, 1.02), handlelength=2.2)


def bool_col(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower().isin(["true", "1"])


def write_table(df: pd.DataFrame, name: str, caption: str) -> None:
    OUT_TAB.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_TAB / f"{name}.csv", index=False)
    cols = list(df.columns)
    md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    md += ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    (OUT_TAB / f"{name}.md").write_text(f"{caption}\n\n" + "\n".join(md) + "\n", encoding="utf-8")
    esc = lambda s: str(s).replace("%", r"\%").replace("_", r"\_").replace("±", r"$\pm$")  # noqa: E731
    tex = [r"\begin{table}[ht]", r"\centering", r"\small", rf"\caption{{{esc(caption)}}}",
           r"\begin{tabular}{" + "l" * len(cols) + "}", r"\hline", " & ".join(esc(c) for c in cols) + r" \\",
           r"\hline"]
    tex += [" & ".join(esc(v) for v in row) + r" \\" for row in df.itertuples(index=False)]
    tex += [r"\hline", r"\end{tabular}", r"\end{table}"]
    (OUT_TAB / f"{name}.tex").write_text("\n".join(tex) + "\n", encoding="utf-8")
    print("table ", OUT_TAB / f"{name}.csv")


def fmt(mean: float, ci: float, digits: int = 2) -> str:
    if math.isnan(mean):
        return "-"
    return f"{mean:.{digits}f} ± {ci:.{digits}f}" if ci else f"{mean:.{digits}f}"


# --------------------------------------------------------------------------------------- figures

def f5_proxy_validation() -> None:
    path = TAB / "proxy_validation.csv"
    if not path.exists():
        print("skip F5: run python -m experiments.validate_proxy")
        return
    df = pd.read_csv(path)
    fig, (a, b) = plt.subplots(1, 2, figsize=(WIDTH, 2.6))
    loss = df[df["case"].str.startswith("loss")]
    for kind, color, marker in (("random", MODES["hybrid"][1], "o"), ("burst", MODES["bolot"][1], "s")):
        d = loss[loss["case"].str.contains(kind)]
        a.plot(d["cfg_loss_pct"], d["measured_loss_pct"], marker, color=color, label=f"{kind} loss")
    lim = [0, 22]
    a.plot(lim, lim, color=MUTED, lw=1, ls=":", zorder=1)
    a.set(xlabel="configured loss (%)", ylabel="measured loss (%)", title="(a) Packet loss", xlim=lim, ylim=lim)
    a.legend(loc="upper left")
    jit = df[df["case"].str.startswith("delay") & ~df["case"].str.contains("FIFO")]
    for delay, color, marker in ((25, MODES["hybrid"][1], "o"), (75, MODES["bolot"][1], "s")):
        d = jit[jit["cfg_delay_ms"] == delay]
        b.plot(d["cfg_jitter_ms"], d["measured_jitter_ms"], marker + "-", color=color, label=f"delay {delay} ms")
    b.plot([0, 11], [0, 11], color=MUTED, lw=1, ls=":", zorder=1)
    b.set(xlabel="configured jitter σ (ms)", ylabel="measured delay σ (ms)", title="(b) Delay jitter",
          xlim=[-0.5, 11], ylim=[-0.5, 11])
    b.legend(loc="upper left")
    fig.tight_layout()
    save(fig, "F5_proxy_validation")


def measured_channel(chan: pd.DataFrame, t0_us: int, window_s: float = 2.0, step_s: float = 0.25):
    """Ground truth from the proxy log: loss rate and mean burst length over a sliding window."""
    t = (chan["t_us"].to_numpy() - t0_us) / 1e6
    lost = chan["lost"].to_numpy().astype(bool)
    starts = np.flatnonzero(lost & ~np.r_[False, lost[:-1]])          # first packet of each burst
    ends = np.flatnonzero(lost & ~np.r_[lost[1:], False])              # last packet of each burst
    lengths = ends - starts + 1
    xs, loss, burst = [], [], []
    for x in np.arange(window_s, t.max(), step_s):
        sel = (t > x - window_s) & (t <= x)
        if sel.sum() < 50:
            continue
        in_win = (t[starts] > x - window_s) & (t[starts] <= x)
        xs.append(x)
        loss.append(100 * lost[sel].mean())
        burst.append(lengths[in_win].mean() if in_win.any() else math.nan)
    return xs, loss, burst


def f6_estimator(c: pd.DataFrame | None) -> None:
    if c is None:
        print("skip F6: run expC_adapt")
        return
    fig, (a, b) = plt.subplots(1, 2, figsize=(WIDTH, 2.5), sharex=True)
    schedule = json.loads(c["schedule"].iloc[0])
    steps = [(0.0, c["fwd.loss_pct"].iloc[0], False)] + [(s["t"], s["loss_pct"], s.get("burst", False))
                                                          for s in schedule]
    burst_len = {s["t"]: s.get("burst_len", 4.0) for s in schedule}
    hyb = c[c["mode"] == "hybrid"]
    for i, (_, row) in enumerate(hyb.iterrows()):
        trace = json.loads((RESULTS / "expC_adapt" / row["run_id"] / "sender.json").read_text())["controller_trace"]
        t = [(x["t_us"] - row["t0_us"]) / 1e6 for x in trace]
        a.plot(t, [100 * x["loss_est"] for x in trace], color=MODES["hybrid"][1], lw=1.1, alpha=0.8,
               label="estimate (each seed)" if i == 0 else None)
        b.plot(t, [x["burst_est"] for x in trace], color=MODES["hybrid"][1], lw=1.1, alpha=0.8,
               label="estimate (each seed)" if i == 0 else None)
    end = hyb["stream.duration_s"].iloc[0]
    xs, loss_y, burst_y = [], [], []
    for (t0, loss, burst), t1 in zip(steps, [s[0] for s in steps[1:]] + [end]):
        xs += [t0, t1]
        loss_y += [loss, loss]
        bl = burst_len.get(t0, 4.0) if burst else (1 / (1 - loss / 100) if loss else math.nan)
        burst_y += [bl, bl]
    a.plot(xs, loss_y, color=TEXT2, ls="--", lw=1.2, label="configured")
    b.plot(xs, burst_y, color=TEXT2, ls="--", lw=1.2, label="configured")
    row = hyb.iloc[0]
    chan = pd.read_csv(RESULTS / "expC_adapt" / row["run_id"] / "channel.csv")
    if "t_us" in chan:
        t, loss, burst = measured_channel(chan, row["t0_us"])
        a.plot(t, loss, color=TEXT, lw=0.9, label="measured (2 s window)")
        b.plot(t, burst, color=TEXT, lw=0.9, label="measured (2 s window)")
    a.set(xlabel="time (s)", ylabel="loss rate (%)", title="(a) Loss rate")
    b.set(xlabel="time (s)", ylabel="mean burst length (packets)", title="(b) Burst length")
    a.legend(loc="upper left")
    fig.tight_layout()
    save(fig, "F6_estimator_tracking")


def f7_model_validation(frames: list[pd.DataFrame]) -> None:
    path = TAB / "model_vs_montecarlo.csv"
    if not path.exists():
        print("skip F7: run python -m experiments.model_check")
        return
    mc = pd.read_csv(path)
    mc = mc[(mc["q_montecarlo"] > 0) & (mc["q_analytic"] > 0)]
    fig, (a, b) = plt.subplots(1, 2, figsize=(WIDTH, 2.8))
    markers = {"iid": "o", "2": "s", "4": "^", "8": "D"}
    colors = {1: MODES["hybrid"][1], 2: MODES["bolot"][1], 4: MODES["fixed_fec"][1]}
    for d, color in colors.items():
        for burst, marker in markers.items():
            g = mc[(mc["depth"] == d) & (mc["burst_len"].astype(str) == burst)]
            a.plot(g["q_analytic"], g["q_montecarlo"], marker, color=color, ms=4.5, alpha=0.9)
    lo, hi = 1e-5, 0.2
    a.plot([lo, hi], [lo, hi], color=MUTED, ls=":", lw=1)
    a.set(xscale="log", yscale="log", xlim=[lo, hi], ylim=[lo, hi], xlabel="analytic residual loss q_fec",
          ylabel="Monte Carlo residual loss", title="(a) FEC model vs simulation")
    h1 = [plt.Line2D([], [], ls="", marker="o", color=c, label=f"depth {d}") for d, c in colors.items()]
    h2 = [plt.Line2D([], [], ls="", marker=m, color=TEXT2, label="random" if k == "iid" else f"burst {k}")
          for k, m in markers.items()]
    a.legend(handles=h1 + h2, loc="upper left", fontsize=7, ncol=2)
    rows = []
    for df in frames:
        if df is None:
            continue
        h = df[df["mode"] == "hybrid"].copy()
        if "controller.predicted_residual_mean" not in h:
            continue
        h["measured"] = 1 - h["ontime_pkt_ratio"]
        keys = [c for c in ("fwd.loss_pct", "fwd.burst", "fwd.delay_ms", "stream.deadline_ms") if c in h]
        rows.append(h.groupby(keys)[["controller.predicted_residual_mean", "measured"]].mean().reset_index())
    if rows:
        r = pd.concat(rows)
        r = r[r["controller.predicted_residual_mean"] > 0]
        b.plot(r["controller.predicted_residual_mean"], r["measured"].clip(lower=1e-4), "o",
               color=MODES["hybrid"][1], ms=4.5)
        lo, hi = 1e-4, 0.3
        b.plot([lo, hi], [lo, hi], color=MUTED, ls=":", lw=1)
        b.set(xscale="log", yscale="log", xlim=[lo, hi], ylim=[lo, hi])
    b.set(xlabel="predicted residual loss (controller)", ylabel="measured packets not on time",
          title="(b) Hybrid: prediction vs measurement")
    fig.tight_layout()
    save(fig, "F7_model_validation")


def f8_ontime_vs_loss(a_df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 4.6), sharex=True)
    for col, burst in enumerate((False, True)):
        d = a_df[bool_col(a_df["fwd.burst"]) == burst]
        for row, (metric, name) in enumerate((("ontime_pkt_ratio", "packets"), ("ontime_frame_ratio", "frames"))):
            ax = axes[row][col]
            for m in MAIN_MODES:
                g = agg(d[d["mode"] == m], ["fwd.loss_pct"], metric, 100)
                if not g.empty:
                    mode_line(ax, g, "fwd.loss_pct", m)
            ax.set_ylabel(f"on-time {name} (%)")
            if row == 0:
                ax.set_title(("(a) Random loss" if not burst else "(b) Burst loss, mean burst 4"))
            if row == 1:
                ax.set_xlabel("loss rate (%)")
    legend_top(fig, axes, MAIN_MODES)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    save(fig, "F8_ontime_vs_loss")


def f9_overhead_vs_loss(a_df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.6), sharey=True)
    for ax, burst in zip(axes, (False, True)):
        d = a_df[bool_col(a_df["fwd.burst"]) == burst]
        for m in MAIN_MODES:
            g = agg(d[d["mode"] == m], ["fwd.loss_pct"], "overhead_pct")
            if not g.empty:
                mode_line(ax, g, "fwd.loss_pct", m)
        ax.set(xlabel="loss rate (%)", title="(a) Random loss" if not burst else "(b) Burst loss")
    axes[0].set_ylabel("redundancy overhead (%)")
    legend_top(fig, axes, MAIN_MODES)
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    save(fig, "F9_overhead_vs_loss")


def f10_ontime_vs_rtt(b_df: pd.DataFrame) -> None:
    deadlines = sorted(b_df["stream.deadline_ms"].unique())
    fig, axes = plt.subplots(1, len(deadlines), figsize=(WIDTH, 2.6), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, dl in zip(axes, deadlines):
        d = b_df[b_df["stream.deadline_ms"] == dl].copy()
        d["rtt"] = d["fwd.delay_ms"] * 2
        for m in MAIN_MODES:
            g = agg(d[d["mode"] == m], ["rtt"], "ontime_pkt_ratio", 100)
            if not g.empty:
                mode_line(ax, g, "rtt", m)
        ax.set(xlabel="RTT (ms)", title=f"deadline {dl} ms")
    axes[0].set_ylabel("on-time packets (%)")
    legend_top(fig, axes, MAIN_MODES)
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    save(fig, "F10_ontime_vs_rtt")


def pick_loss(a_df: pd.DataFrame, wanted: float = 10) -> float:
    losses = sorted(a_df.loc[bool_col(a_df["fwd.burst"]), "fwd.loss_pct"].unique())
    return wanted if wanted in losses else (losses[-1] if losses else wanted)


def f11_latency_cdf(a_df: pd.DataFrame, exp: str, loss: float | None = None) -> None:
    loss = pick_loss(a_df) if loss is None else loss
    d = a_df[bool_col(a_df["fwd.burst"]) & (a_df["fwd.loss_pct"] == loss) & (a_df["param.seed"] == a_df["param.seed"].min())]
    if d.empty:
        print("skip F11: no burst run at", loss, "% loss")
        return
    fig, ax = plt.subplots(figsize=(WIDTH, 2.8))
    deadline = d["stream.deadline_ms"].iloc[0]
    for m in MAIN_MODES:
        row = d[d["mode"] == m]
        if row.empty:
            continue
        row = row.iloc[0]
        pk = pd.read_csv(RESULTS / exp / row["run_id"] / "packets.csv")
        lat = np.sort((pk["avail_us"] - pk["capture_us"]).to_numpy() / 1000)
        y = np.arange(1, lat.size + 1) / row["src_pkts"] * 100
        lbl, color, marker, ls = MODES[m]
        ax.step(lat, y, where="post", color=color, label=lbl)
    ax.axvline(deadline, color=TEXT2, ls="--", lw=1)
    ax.set(xlabel="end-to-end latency (ms)", ylabel="source packets usable (%)", xlim=[0, deadline * 1.8],
           title=f"Latency CDF, {loss:g}% burst loss, RTT {2 * d['fwd.delay_ms'].iloc[0]:g} ms")
    ax.set_ylim(80, 100.5)
    ax.text(deadline + 3, 81, f"deadline {deadline} ms", color=TEXT2, fontsize=7.5, va="bottom")
    ax.legend(loc="lower right")
    fig.tight_layout()
    save(fig, "F11_latency_cdf")


def single_metric_vs_loss(a_df: pd.DataFrame, col: str, ylabel: str, name: str, title: str) -> None:
    d = a_df[bool_col(a_df["fwd.burst"])]
    fig, ax = plt.subplots(figsize=(WIDTH, 2.6))
    for m in MAIN_MODES:
        g = agg(d[d["mode"] == m], ["fwd.loss_pct"], col)
        if not g.empty:
            mode_line(ax, g, "fwd.loss_pct", m)
    ax.set(xlabel="loss rate (%)", ylabel=ylabel, title=title)
    ax.legend(ncol=3, loc="best")
    fig.tight_layout()
    save(fig, name)


def f14_recovery_breakdown(a_df: pd.DataFrame, loss: float | None = None) -> None:
    loss = pick_loss(a_df) if loss is None else loss
    d = a_df[bool_col(a_df["fwd.burst"]) & (a_df["fwd.loss_pct"] == loss)].copy()
    if d.empty:
        print("skip F14")
        return
    d["late"] = d["src_pkts"] * (1 - d["ontime_pkt_ratio"]) - d["skipped"]
    parts = [("recovered_fec", "recovered by FEC", "#008300", "////"),
             ("recovered_arq", "recovered by ARQ", "#6250d6", "\\\\\\\\"),
             ("late", "arrived too late", "#eda100", "...."),
             ("skipped", "lost", "#e34948", "")]
    modes = [m for m in MAIN_MODES if m in set(d["mode"])]
    fig, ax = plt.subplots(figsize=(WIDTH, 2.6))
    for i, m in enumerate(modes):
        g = d[d["mode"] == m]
        left = 0.0
        for col, lbl, color, hatch in parts:
            v = float((g[col] / g["src_pkts"]).mean() * 100)
            ax.barh(i, v, left=left, color=color, hatch=hatch, edgecolor="white", linewidth=1.5, height=0.62,
                    label=lbl if i == 0 else None)
            if v >= 0.9:
                ax.text(left + v / 2, i, f"{v:.1f}", ha="center", va="center", fontsize=7, color="white",
                        bbox=dict(boxstyle="round,pad=0.12", fc=TEXT, ec="none", alpha=0.55))
            left += v
    ax.set_yticks(range(len(modes)), [MODES[m][0] for m in modes])
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set(xlabel="share of source packets (%)", title=f"Fate of lost packets, {loss:g}% burst loss, RTT 50 ms, deadline 150 ms")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.25))
    fig.tight_layout()
    save(fig, "F14_recovery_breakdown")


def f15_adaptation(c: pd.DataFrame | None) -> None:
    if c is None:
        print("skip F15: run expC_adapt")
        return
    seed = c["param.seed"].min()
    c = c[c["param.seed"] == seed]
    fig, axes = plt.subplots(3, 1, figsize=(WIDTH, 5.2), sharex=True)
    schedule = json.loads(c["schedule"].iloc[0])
    end = c["stream.duration_s"].iloc[0]
    xs, ys = [], []
    steps = [(0.0, c["fwd.loss_pct"].iloc[0], False)] + [(s["t"], s["loss_pct"], s.get("burst", False)) for s in schedule]
    for (t0, loss, _), t1 in zip(steps, [s[0] for s in steps[1:]] + [end]):
        xs += [t0, t1]
        ys += [loss, loss]
    axes[0].plot(xs, ys, color=TEXT2, ls="--", lw=1.2, label="configured")
    for t0, loss, burst in steps:
        if burst:
            axes[0].text(t0 + 0.3, loss + 0.4, "burst", fontsize=7, color=TEXT2)
    for m in ("hybrid", "bolot"):
        row = c[c["mode"] == m]
        if row.empty:
            continue
        row = row.iloc[0]
        trace = json.loads((RESULTS / "expC_adapt" / row["run_id"] / "sender.json").read_text())["controller_trace"]
        t = [(x["t_us"] - row["t0_us"]) / 1e6 for x in trace]
        lbl, color, marker, _ = MODES[m]
        if m == "hybrid":
            axes[0].plot(t, [100 * x["loss_est"] for x in trace], color=color, label="estimated (hybrid)")
        axes[1].step(t, [100 * (x["n"] - x["k"]) / x["k"] for x in trace], where="post", color=color, label=lbl)
    axes[0].set(ylabel="loss (%)", title="(a) Channel")
    axes[1].set(ylabel="FEC redundancy (%)", title="(b) Controller decision: parity per source packet")
    for m in MAIN_MODES:
        row = c[c["mode"] == m]
        if row.empty:
            continue
        row = row.iloc[0]
        pk = pd.read_csv(RESULTS / "expC_adapt" / row["run_id"] / "packets.csv")
        pk["t"] = (pk["capture_us"] - row["t0_us"]) / 1e6
        pk["win"] = pk["t"].astype(int)
        win = pk.groupby("win").agg(ontime=("ontime", "sum"), lo=("media_seq", "min"), hi=("media_seq", "max"))
        rate = 100 * win["ontime"] / (win["hi"] - win["lo"] + 1)
        lbl, color, marker, _ = MODES[m]
        axes[2].plot(win.index + 0.5, rate, color=color, marker=marker, ms=3, lw=1.2, label=lbl)
    axes[2].set(ylabel="on-time packets (%)", xlabel="time (s)", title="(c) Delivery per 1 s window")
    axes[2].set_ylim(min(80, axes[2].get_ylim()[0]), 100.5)
    axes[0].legend(loc="upper left")
    axes[1].legend(loc="upper left")
    axes[2].legend(loc="lower left", ncol=2)
    fig.tight_layout()
    save(fig, "F15_adaptation_timeline")


def f16_decision_map() -> None:
    names = [("random5", "5% random loss"), ("burst5_L4", "5% burst loss, L=4"), ("burst10_L8", "10% burst loss, L=8")]
    maps = [(TAB / f"decision_map_{n}.csv", t) for n, t in names if (TAB / f"decision_map_{n}.csv").exists()]
    if not maps:
        print("skip F16: run python -m experiments.model_check")
        return
    cmap = LinearSegmentedColormap.from_list("seqblue", SEQ_BLUE)
    cmap.set_under("#fcfcfb")      # exactly 0 % redundancy (ARQ only) shows as the surface colour
    fig, axes = plt.subplots(1, len(maps), figsize=(WIDTH, 2.7), sharey=True)
    for ax, (path, title) in zip(np.atleast_1d(axes), maps):
        df = pd.read_csv(path)
        piv = df.pivot(index="deadline_ms", columns="rtt_ms", values="fec_overhead_pct")
        depth = df.pivot(index="deadline_ms", columns="rtt_ms", values="depth")
        miss = df.pivot(index="deadline_ms", columns="rtt_ms", values="predicted_residual") > 0.005
        dx = (piv.columns[1] - piv.columns[0]) / 2
        im = ax.imshow(piv.values, origin="lower", aspect="auto", cmap=cmap, vmin=0.01, vmax=100,
                       extent=[piv.columns.min() - dx, piv.columns.max() + dx, piv.index.min() - 12.5, piv.index.max() + 12.5])
        for (i, dl) in enumerate(piv.index):
            for (j, rtt) in enumerate(piv.columns):
                if miss.iloc[i, j]:
                    ax.plot(rtt, dl, "x", color=TEXT2, ms=3, mew=0.8)
                elif depth.iloc[i, j] > 1:
                    ax.text(rtt, dl, str(int(depth.iloc[i, j])), ha="center", va="center", fontsize=6.5, color="white")
        ax.plot([0, 320], [0, 320], color=TEXT2, lw=0.8, ls=":")
        ax.set(xlabel="RTT (ms)", title=title, xlim=[0, 300], ylim=[87.5, 412.5], xticks=[50, 150, 250])
        ax.grid(False)
    np.atleast_1d(axes)[0].set_ylabel("deadline (ms)")
    fig.subplots_adjust(bottom=0.27, wspace=0.12)
    cb = fig.colorbar(im, ax=axes, shrink=0.9, pad=0.02, extend="min")
    cb.set_label("FEC redundancy (%)")
    cb.outline.set_visible(False)
    fig.text(0.07, 0.02, "White: no FEC (ARQ only). Digits: interleaving depth > 1. x: the 0.5% target is not "
             "reachable (lowest-loss choice shown). Dotted: RTT = deadline.", fontsize=7, color=TEXT2)
    save(fig, "F16_decision_map")


def f17_frontier(frames: list[pd.DataFrame]) -> None:
    rows = []
    for df in frames:
        if df is None:
            continue
        keys = [c for c in ("fwd.loss_pct", "fwd.burst", "fwd.delay_ms", "stream.deadline_ms") if c in df]
        rows.append(df[df["mode"].isin(MAIN_MODES)].groupby(keys + ["mode"])[["overhead_pct", "ontime_pkt_ratio"]]
                    .mean().reset_index())
    if not rows:
        print("skip F17")
        return
    r = pd.concat(rows)
    r = r[r["fwd.loss_pct"] > 0]
    fig, axes = plt.subplots(1, len(MAIN_MODES), figsize=(WIDTH, 2.3), sharex=True, sharey=True)
    for ax, m in zip(axes, MAIN_MODES):
        others = r[r["mode"] != m]
        mine = r[r["mode"] == m]
        ax.plot(others["overhead_pct"], 100 * others["ontime_pkt_ratio"], "o", color=GRID, ms=3)
        lbl, color, marker, _ = MODES[m]
        ax.plot(mine["overhead_pct"], 100 * mine["ontime_pkt_ratio"], marker, color=color, ms=4,
                markeredgecolor="white", markeredgewidth=0.6)
        ax.set_title(lbl, fontsize=7.5, color=TEXT)
        ax.set_xlabel("overhead (%)")
    axes[0].set_ylabel("on-time packets (%)")
    axes[0].set_ylim(max(75, 100 * r["ontime_pkt_ratio"].min() - 1), 100.5)
    fig.tight_layout()
    save(fig, "F17_efficiency_frontier")


# ---------------------------------------------------------------------------------------- tables

METRIC_COLS = [("ontime_pkt_ratio", "on-time pkts (%)", 100, 2), ("ontime_frame_ratio", "on-time frames (%)", 100, 1),
               ("overhead_pct", "overhead (%)", 1, 1), ("latency_ms.p95", "p95 latency (ms)", 1, 0),
               ("jitter_ms", "jitter (ms)", 1, 1), ("goodput_kbps", "goodput (kb/s)", 1, 0),
               ("useless_retx", "useless retx", 1, 0)]


def results_table(df: pd.DataFrame, modes: list[str], scenario: str) -> list[dict]:
    out = []
    for m in modes:
        g = df[df["mode"] == m]
        if g.empty:
            continue
        row = {"scenario": scenario, "mode": MODES[m][0]}
        for col, name, scale, digits in METRIC_COLS:
            row[name] = fmt(*ci95(g[col] * scale), digits)
        out.append(row)
    return out


def t3_main(a_df, b_df) -> None:
    rows = []
    if a_df is not None:
        for burst, loss in ((False, 5), (True, 5), (True, 10)):
            d = a_df[(bool_col(a_df["fwd.burst"]) == burst) & (a_df["fwd.loss_pct"] == loss)]
            rows += results_table(d, MAIN_MODES, f"{loss}% {'burst' if burst else 'random'}, RTT 50, D 150")
    if b_df is not None:
        for rtt, dl in ((150, 150), (50, 100), (150, 300)):
            d = b_df[(b_df["fwd.delay_ms"] * 2 == rtt) & (b_df["stream.deadline_ms"] == dl)]
            rows += results_table(d, MAIN_MODES, f"5% burst, RTT {rtt}, D {dl}")
    if rows:
        write_table(pd.DataFrame(rows), "T3_main_results", "Main results: mean ± 95% CI over seeds")


def t4_ablation(e_df) -> None:
    if e_df is None:
        print("skip T4: run expE_ablation")
        return
    rows = []
    for (loss, delay, dl), d in e_df.groupby(["fwd.loss_pct", "fwd.delay_ms", "stream.deadline_ms"]):
        rows += results_table(d, ABLATION_MODES, f"{loss:g}% burst, RTT {2 * delay:g}, D {dl}")
    write_table(pd.DataFrame(rows), "T4_ablation", "Ablation of the hybrid: mean ± 95% CI over seeds")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Make report figures and tables")
    ap.add_argument("--only", nargs="*", help="figure/table ids, e.g. F8 T3")
    ap.add_argument("--expA", default="expA_loss")
    ap.add_argument("--expB", default="expB_rtt_deadline")
    ap.add_argument("--expC", default="expC_adapt")
    ap.add_argument("--expE", default="expE_ablation")
    args = ap.parse_args(argv)
    style()
    a_df, b_df, c_df, e_df = load(args.expA), load(args.expB), load(args.expC), load(args.expE)
    want = lambda k: not args.only or k in args.only  # noqa: E731
    if want("F5"):
        f5_proxy_validation()
    if want("F6"):
        f6_estimator(c_df)
    if want("F7"):
        f7_model_validation([a_df, b_df])
    if a_df is not None:
        if want("F8"):
            f8_ontime_vs_loss(a_df)
        if want("F9"):
            f9_overhead_vs_loss(a_df)
        if want("F11"):
            f11_latency_cdf(a_df, args.expA)
        if want("F12"):
            single_metric_vs_loss(a_df, "jitter_ms", "RFC 3550 jitter (ms)", "F12_jitter_vs_loss",
                                  "Interarrival jitter, burst loss")
        if want("F13"):
            single_metric_vs_loss(a_df, "goodput_kbps", "on-time goodput (kb/s)", "F13_goodput_vs_loss",
                                  "Goodput (media delivered on time), burst loss; stream rate 2000 kb/s")
        if want("F14"):
            f14_recovery_breakdown(a_df)
    else:
        print(f"skip F8-F14: run {args.expA}")
    if want("F10"):
        if b_df is not None:
            f10_ontime_vs_rtt(b_df)
        else:
            print("skip F10: run expB_rtt_deadline")
    if want("F15"):
        f15_adaptation(c_df)
    if want("F16"):
        f16_decision_map()
    if want("F17"):
        f17_frontier([a_df, b_df])
    if want("T3"):
        t3_main(a_df, b_df)
    if want("T4"):
        t4_ablation(e_df)


if __name__ == "__main__":
    main()
