"""Report diagrams drawn with matplotlib: F1 architecture, F2 header layout, F3 sequence diagram,
F4 Gilbert-Elliott chain. Written to report/figures/ as PNG + PDF.

    python -m report.diagrams
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle

FIG = Path(__file__).resolve().parent / "figures"

INK = "#0b0b0b"
MUTED = "#52514e"
LINE = "#a9a8a2"
BLUE = "#2a78d6"       # data path
ORANGE = "#eb6834"     # feedback path
GREEN = "#1baf7a"      # recovery
FILL = "#f3f2ee"


def _save(fig, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(FIG / f"{name}.{ext}", dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("figure", FIG / f"{name}.png")


def _box(ax, x, y, w, h, title, lines=(), fill=FILL, edge=INK, title_size=10):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fill, ec=edge, lw=1.2))
    ax.text(x + w / 2, y + h - 0.22, title, ha="center", va="top", fontsize=title_size, weight="bold", color=INK)
    for i, t in enumerate(lines):
        ax.text(x + w / 2, y + h - 0.62 - 0.32 * i, t, ha="center", va="top", fontsize=8, color=MUTED)


def _arrow(ax, a, b, color=INK, style="-|>", lw=1.4, ls="-", rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=12, color=color, lw=lw,
                                 linestyle=ls, connectionstyle=f"arc3,rad={rad}"))


def f1_architecture() -> None:
    fig, ax = plt.subplots(figsize=(10, 5.4))
    ax.set(xlim=(0, 14), ylim=(0, 7.6))
    ax.axis("off")
    _box(ax, 0.2, 4.2, 2.0, 2.4, "Frame source", ["synthetic CBR", "or video file", "30 fps"])
    _box(ax, 3.0, 3.6, 3.0, 3.6, "Sender", ["packetiser (1200 B)", "FEC block builder", "+ interleaver (k, n, d)",
                                            "controller (GE model)", "RTT / loss estimator", "pacer, retx buffer",
                                            "deadline guard"])
    _box(ax, 6.9, 3.6, 2.4, 3.6, "Impairment\nproxy", ["", "forward:", "GE / Bernoulli loss", "delay + jitter",
                                                       "reverse:", "delay (+ loss)", "seeded RNG"])
    _box(ax, 10.2, 3.6, 3.4, 3.6, "Receiver", ["gap / tail detection", "RS / XOR decoder", "recovery engine:",
                                               "WAIT FEC / NACK / SKIP", "playout at capture + D", "feedback every 100 ms",
                                               "metrics"])
    _arrow(ax, (2.2, 5.4), (3.0, 5.4))
    # data path
    _arrow(ax, (6.0, 6.2), (6.9, 6.2), BLUE, lw=2)
    _arrow(ax, (9.3, 6.2), (10.2, 6.2), BLUE, lw=2)
    ax.text(6.45, 6.35, "UDP", ha="center", fontsize=7.5, color=BLUE)
    ax.text(9.75, 6.35, "UDP", ha="center", fontsize=7.5, color=BLUE)
    ax.text(8.1, 7.38, "DATA / PARITY / RETX  (36-byte header + payload)", ha="center", fontsize=8.5, color=BLUE)
    # feedback path
    _arrow(ax, (10.2, 4.1), (9.3, 4.1), ORANGE, lw=2)
    _arrow(ax, (6.9, 4.1), (6.0, 4.1), ORANGE, lw=2)
    ax.text(8.1, 3.3, "FEEDBACK (48 B, every 100 ms) and NACK (RFC 4585 style)", ha="center", fontsize=8.5,
            color=ORANGE, bbox=dict(fc="white", ec="none", pad=1.5), zorder=5)
    # control server
    _box(ax, 4.2, 0.2, 5.6, 1.7, "Control server (aiohttp)", ["WebSocket /ws + HTTP /api for the frontend",
                                                              "spawns the three processes, live channel control"],
         fill="#ffffff")
    for x in (4.5, 8.1, 11.9):
        _arrow(ax, (x, 3.6), (min(max(x, 4.6), 9.4), 1.9), MUTED, style="<|-|>", lw=1.0, ls="--")
    ax.text(12.3, 2.5, "telemetry (UDP, 200 ms)\n+ control", fontsize=8, color=MUTED, ha="center")
    ax.text(0.2, 0.6, "Each box is a separate\nOS process with its own\nasyncio event loop and\nUDP sockets on 127.0.0.1",
            fontsize=8, color=MUTED, va="bottom")
    _save(fig, "F1_architecture")


HEADER = [  # (byte offset, size, label)
    (0, 1, "version 0xA1"), (1, 1, "type"), (2, 1, "flags"), (3, 1, "depth d"),
    (4, 4, "wire_seq"),
    (8, 4, "media_seq"),
    (12, 4, "frame_id"),
    (16, 8, "capture_ts (us, 64 bit)"),
    (24, 2, "deadline_ms"), (26, 4, "block_id = group << 8 | offset"),
    (30, 1, "block_idx"), (31, 1, "k"), (32, 1, "n"), (33, 1, "rtt_hint"), (34, 2, "payload_len"),
]


def f2_header() -> None:
    fig, ax = plt.subplots(figsize=(10, 4.4))
    W = 4.0                       # bytes per row
    rows = 9
    ax.set(xlim=(-0.9, W + 0.1), ylim=(-0.5, rows + 0.7))
    ax.axis("off")
    colors = {"version 0xA1": "#e9eef8", "type": "#e9eef8", "flags": "#e9eef8", "depth d": "#fde9df",
              "wire_seq": "#e3f4ec", "media_seq": "#e3f4ec", "frame_id": "#e3f4ec",
              "capture_ts (us, 64 bit)": "#fff4d6", "deadline_ms": "#fff4d6"}
    for off, size, label in HEADER:
        remaining, pos = size, off
        first = True
        while remaining > 0:
            row, col = divmod(pos, int(W))
            take = min(remaining, int(W) - col)
            y = rows - 1 - row
            ax.add_patch(Rectangle((col, y), take, 0.9, fc=colors.get(label, "#fde9df" if "block" in label or label in
                                                                         ("k", "n") else "#f3f2ee"),
                                   ec=INK, lw=1))
            txt = label if first else "(cont.)"
            ax.text(col + take / 2, y + 0.45, txt, ha="center", va="center", fontsize=8.5 if take > 1 else 7.5)
            first = False
            remaining -= take
            pos += take
    for r in range(rows):
        ax.text(-0.15, rows - 1 - r + 0.45, f"{r * 4:>2}", ha="right", va="center", fontsize=8, color=MUTED)
    for b in range(5):
        ax.text(b, rows + 0.05, f"{b * 8}", ha="center", fontsize=8, color=MUTED)
    ax.text(-0.85, rows + 0.05, "bit", fontsize=8, color=MUTED)
    ax.text(-0.85, rows - 0.55, "byte", fontsize=8, color=MUTED)
    ax.text(2, -0.4, "36-byte media header (DATA, PARITY, RETX), big-endian, struct format \"!BBBBIIIQHIBBBBH\"; "
                     "payload follows at byte 36", ha="center", fontsize=8.5, color=MUTED)
    _save(fig, "F2_header_layout")


def f3_sequence() -> None:
    fig, ax = plt.subplots(figsize=(10, 9.2))
    cols = {"S": 1.2, "X": 4.2, "R": 7.2, "P": 9.6}
    names = {"S": "Sender", "X": "Proxy", "R": "Receiver", "P": "Playout"}
    top, bottom = 12.6, 0.3
    ax.set(xlim=(0, 10.6), ylim=(bottom - 0.2, top + 0.6))
    ax.axis("off")
    for k, x in cols.items():
        ax.add_patch(FancyBboxPatch((x - 0.75, top - 0.1), 1.5, 0.55, boxstyle="round,pad=0.02", fc=FILL, ec=INK))
        ax.text(x, top + 0.17, names[k], ha="center", va="center", fontsize=9.5, weight="bold")
        ax.plot([x, x], [bottom, top - 0.1], color=LINE, lw=1, ls="--", zorder=0)

    y = [top - 0.6]

    def msg(a, b, text, color=INK, lost=False, dy=0.5, ls="-"):
        yy = y[0]
        xa, xb = cols[a], cols[b]
        if lost:
            xm = xa + (xb - xa) * 0.6
            ax.plot([xa, xm], [yy, yy], color=color, lw=1.3)
            ax.text(xm, yy, "x", color="#d0302e", ha="center", va="center", fontsize=13, weight="bold")
        else:
            _arrow(ax, (xa, yy), (xb, yy), color, lw=1.3, ls=ls)
        ax.text((xa + xb) / 2, yy + 0.08, text, ha="center", va="bottom", fontsize=8, color=color,
                bbox=dict(fc="white", ec="none", pad=0.3))
        y[0] -= dy

    def note(at, text, dy=0.5, color=MUTED):
        yy = y[0]
        ax.text(cols[at] + 0.15, yy, text, ha="left", va="center", fontsize=8, color=color,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=LINE))
        y[0] -= dy

    note("S", "packetise frame f, tag block (k, n, d), keep copy", 0.55)
    msg("S", "X", "DATA i, i+1, i+2, i+3 (paced)", BLUE)
    msg("X", "R", "DATA i, i+1", BLUE)
    msg("X", "R", "DATA i+2 dropped (GE Bad state)", BLUE, lost=True)
    msg("X", "R", "DATA i+3 reveals the gap", BLUE)
    note("R", "estimate deadline T, block, parity ETA", 0.6)

    def frame(y0, y1, label):
        ax.add_patch(Rectangle((0.25, y1), 10.1, y0 - y1, fc="none", ec=MUTED, lw=1))
        ax.text(0.35, y0 - 0.05, label, ha="left", va="top", fontsize=8, weight="bold", color=MUTED,
                bbox=dict(fc="white", ec="none", pad=0.5))

    y0 = y[0] + 0.2
    y[0] -= 0.3
    note("R", "[parity in time] WAIT FEC", 0.5, GREEN)
    msg("S", "X", "PARITY of the block", BLUE)
    msg("X", "R", "PARITY", BLUE)
    note("R", "RS decode: RECOVERED_FEC", 0.45, GREEN)
    ax.plot([0.25, 10.35], [y[0] + 0.12, y[0] + 0.12], color=MUTED, lw=0.8, ls=":")
    y[0] -= 0.2
    note("R", "[no FEC, now + RTT + mu < T] NACK", 0.5, ORANGE)
    msg("R", "X", "NACK(i+2)", ORANGE)
    msg("X", "S", "NACK(i+2)", ORANGE)
    note("S", "deadline guard: now + OWD <= T", 0.45)
    msg("S", "X", "RETX(i+2), ahead of new data", BLUE)
    msg("X", "R", "RETX(i+2): RECOVERED_ARQ", GREEN)
    ax.plot([0.25, 10.35], [y[0] + 0.12, y[0] + 0.12], color=MUTED, lw=0.8, ls=":")
    y[0] -= 0.2
    note("R", "[neither in time] SKIP", 0.45, "#d0302e")
    frame(y0, y[0] + 0.1, "alt")
    y[0] -= 0.35
    y0 = y[0] + 0.2
    y[0] -= 0.25
    msg("R", "X", "FEEDBACK: c00..c11, echo wire_seq, hold time", ORANGE)
    msg("X", "S", "FEEDBACK", ORANGE)
    note("S", "RTT sample, GE estimate -> controller picks (k, n, d)", 0.45)
    frame(y0, y[0] + 0.1, "loop 100 ms")
    y[0] -= 0.3
    msg("R", "P", "frame f at capture_ts + D", INK)
    ax.set_ylim(y[0] + 0.1, top + 0.6)
    _save(fig, "F3_sequence_diagram")


def f4_gilbert() -> None:
    fig, ax = plt.subplots(figsize=(7.5, 3.0))
    ax.set(xlim=(0, 10), ylim=(0, 4))
    ax.axis("off")
    for x, name, sub, fc in ((2.8, "G", "Good\nloss prob. h_G (= 0)", "#e3f4ec"),
                             (7.2, "B", "Bad\nloss prob. h_B (= 1)", "#fde9df")):
        ax.add_patch(Circle((x, 2.2), 0.8, fc=fc, ec=INK, lw=1.4))
        ax.text(x, 2.2, name, ha="center", va="center", fontsize=18, weight="bold")
        ax.text(x, 0.75, sub, ha="center", va="top", fontsize=8.5, color=MUTED)
    _arrow(ax, (3.55, 2.55), (6.45, 2.55), INK, rad=-0.25)
    _arrow(ax, (6.45, 1.85), (3.55, 1.85), INK, rad=-0.25)
    ax.text(5.0, 3.35, "p = P(G -> B)", ha="center", fontsize=10)
    ax.text(5.0, 0.95, "r = P(B -> G)", ha="center", fontsize=10)
    ax.add_patch(FancyArrowPatch((2.2, 2.75), (2.2, 1.65), connectionstyle="arc3,rad=1.6", arrowstyle="-|>",
                                 mutation_scale=12, lw=1.2, color=INK))
    ax.add_patch(FancyArrowPatch((7.8, 1.65), (7.8, 2.75), connectionstyle="arc3,rad=1.6", arrowstyle="-|>",
                                 mutation_scale=12, lw=1.2, color=INK))
    ax.text(0.55, 2.2, "1 - p", ha="center", va="center", fontsize=10)
    ax.text(9.45, 2.2, "1 - r", ha="center", va="center", fontsize=10)
    _save(fig, "F4_gilbert_elliott")


def main() -> None:
    f1_architecture()
    f2_header()
    f3_sequence()
    f4_gilbert()


if __name__ == "__main__":
    main()
