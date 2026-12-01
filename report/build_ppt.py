"""Build the presentation deck (PowerPoint) in the BMSCE AAT format of ppt.pptx, with the Mender content.

    .venv\\Scripts\\python -m report.build_ppt        # -> final docs/Mender_NP_AAT_Presentation.pptx

ppt.pptx is used only as the template: its master, layouts (BMSCE logo, title placeholder, slide number), title
slide and visual style are kept; slides 2-10 are rebuilt. Numbers come from the same experiment summaries as the
report. Icons are white FontAwesome glyphs in report/presentation/icons.
"""

from __future__ import annotations

import copy
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Pt

from report.build_report import Data, GUIDE, TEAM, TITLE, PROJECT, COURSE, numbers

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "ppt.pptx"
FIG = ROOT / "report" / "figures"
ICON = ROOT / "report" / "presentation" / "icons"
OUT = ROOT / "final docs" / "Mender_NP_AAT_Presentation.pptx"

BLUE, GREEN, ORANGE, RED = "2F5597", "70AD47", "ED7D31", "C00000"
GRAY, CARD, LIGHT, BORDER, INK, MUTED = "595959", "F2F2F2", "DEEBF7", "C9D6D8", "000000", "595959"
GOLD = "FFE699"
L, R = 56, 940  # content margins in points (slide is 960 x 540 pt)

# names as printed on the template's title slide
SHASHANK, SOHAN, SRINIDHI, SRUJAN = "Shashank Ravindra Karanam", "Sohan R", "Srinidhi B V", "Srujan K R"


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


# ------------------------------------------------------------------------------------------------ primitives
DECK = None  # the deck being built (notes() needs its copied notes placeholders)


class Deck:
    def __init__(self) -> None:
        self.prs = Presentation(str(TEMPLATE))
        slides = list(self.prs.slides)
        self.slide_no = copy.deepcopy(next(s for s in slides[1].shapes if "Slide Number" in s.name)._element)
        self.layout = next(l for l in self.prs.slide_layouts if l.name == "TPL_CONTENT")
        self.title_slide = slides[0]
        # the template's notes master is empty, so new notes pages get the slide image and body from slide 2
        self.notes_shapes = [copy.deepcopy(sh._element) for sh in slides[1].notes_slide.shapes
                             if sh.placeholder_format.type in (101, 2)]
        # drop template slides 2..n
        lst = self.prs.slides._sldIdLst
        for sid in list(lst)[1:]:
            self.prs.part.drop_rel(sid.get(qn("r:id")))
            lst.remove(sid)

    def slide(self, title: str):
        s = self.prs.slides.add_slide(self.layout)
        ph = next(p for p in s.placeholders if p.placeholder_format.type == 1)  # title (idx 101, not 0)
        ph.text_frame.text = ""
        run = ph.text_frame.paragraphs[0].add_run()
        run.text = title
        font(run, 44, INK)
        s.shapes._spTree.append(copy.deepcopy(self.slide_no))
        return s


def font(run, size: float, color: str = INK, bold: bool = False, italic: bool = False) -> None:
    run.font.name = "Calibri"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = rgb(color)


def text(s, x, y, w, h, paras, size=12, color=INK, bold=False, italic=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, after=0, inset=0.04, name=None):
    """paras: list of paragraphs; each a str or a list of (text, {size,color,bold,italic}) runs."""
    tb = s.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Pt(inset))
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        if after and i < len(paras) - 1:
            para.space_after = Pt(after)
        runs = [(p, {})] if isinstance(p, str) else p
        for t, o in runs:
            r = para.add_run()
            r.text = t
            font(r, o.get("size", size), o.get("color", color), o.get("bold", bold), o.get("italic", italic))
    return tb


def box(s, x, y, w, h, fill=CARD, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.07, line=None, name=None):
    sh = s.shapes.add_shape(shape, Pt(x), Pt(y), Pt(w), Pt(h))
    if name:
        sh.name = name
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(fill)
    sh.line.color.rgb = rgb(line or fill)
    sh.line.width = Pt(0.75)
    sh.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = radius
    return sh


def icon(s, x, y, name, fill, d=43):
    box(s, x, y, d, d, fill, MSO_SHAPE.OVAL)
    g = d * 0.5
    s.shapes.add_picture(str(ICON / f"{name}.png"), Pt(x + (d - g) / 2), Pt(y + (d - g) / 2), Pt(g), Pt(g))


def head(s, x, y, w, t, color=BLUE, size=15):
    text(s, x, y, w, 24, t, size, color, bold=True)


def caption(s, x, y, w, t, h=30, color=MUTED, size=10.5):
    text(s, x, y, w, h, t, size, color, italic=True)


def flow(s, y, h, steps, x0=L, x1=R, gap=10, title_size=14, sub_size=10.5):
    """Coloured step boxes joined by small dark arrows, as in the template's process rows."""
    n = len(steps)
    w = (x1 - x0 - gap * (n - 1)) / n
    for i, (t, sub, fill) in enumerate(steps):
        x = x0 + i * (w + gap)
        b = box(s, x, y, w, h, fill, radius=0.08)
        tf = b.text_frame
        tf.word_wrap = True
        for side in ("left", "right"):
            setattr(tf, f"margin_{side}", Pt(5))
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = t
        font(r, title_size, "FFFFFF", bold=True)
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        r = p2.add_run()
        r.text = sub
        font(r, sub_size, "FFFFFF")
        if i < n - 1:
            a = s.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE, Pt(x + w - 2), Pt(y + h / 2 - 6), Pt(12), Pt(12))
            a.rotation = 90
            a.fill.solid()
            a.fill.fore_color.rgb = rgb("404040")
            a.line.fill.background()
            a.shadow.inherit = False


def _border(cell, color=BORDER, w=6350):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        for old in tcPr.findall(qn(tag)):
            tcPr.remove(old)
        ln = etree.SubElement(tcPr, qn(tag), w=str(w), cap="flat", cmpd="sng", algn="ctr")
        sf = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(sf, qn("a:srgbClr"), val=color)
        etree.SubElement(ln, qn("a:prstDash"), val="solid")
    # borders must precede the fill in CT_TableCellProperties
    fill = tcPr.find(qn("a:solidFill"))
    if fill is not None:
        tcPr.remove(fill)
        tcPr.append(fill)


def table(s, x, y, widths, rows, row_h=30, size=11.5, head_size=11.5, bold_first=False, right_cols=()):
    nr, nc = len(rows), len(widths)
    gf = s.shapes.add_table(nr, nc, Pt(x), Pt(y), Pt(sum(widths)), Pt(row_h * nr))
    tbl = gf.table
    tblPr = tbl._tbl.tblPr
    for attr in ("firstRow", "bandRow"):
        tblPr.set(attr, "0")
    sid = tblPr.find(qn("a:tableStyleId"))
    if sid is not None:
        tblPr.remove(sid)
    for j, w in enumerate(widths):
        tbl.columns[j].width = Pt(w)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Pt(row_h)
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.margin_left = c.margin_right = Pt(4)
            c.margin_top = c.margin_bottom = Pt(2)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid()
            c.fill.fore_color.rgb = rgb(BLUE if i == 0 else (CARD if i % 2 else "FFFFFF"))
            tf = c.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if (j in right_cols and i > 0) else PP_ALIGN.LEFT
            r = p.add_run()
            r.text = str(val)
            if i == 0:
                font(r, head_size, "FFFFFF", bold=True)
            else:
                font(r, size, INK, bold=bold_first and j == 0)
            _border(c)
    return gf


def check_rows(s, x, y, w, items, step=44, size=12, fill=GREEN, d=24):
    for i, t in enumerate(items):
        yy = y + i * step
        icon(s, x, yy, "FaCheck", fill, d)
        text(s, x + d + 12, yy - 3, w - d - 12, step - 2, t, size, anchor=MSO_ANCHOR.TOP)


def picture(s, path: Path, x, y, w):
    from PIL import Image
    iw, ih = Image.open(path).size
    h = w * ih / iw
    pic = s.shapes.add_picture(str(path), Pt(x), Pt(y), Pt(w), Pt(h))
    pic.line.color.rgb = rgb("D9D9D9")
    pic.line.width = Pt(0.75)
    return y + h


def notes(s, speaker: str, time: str, points: str, qa: list[tuple[str, str]], extra: str = "") -> None:
    lines = [f"SPEAKER: {speaker} ({time})", f"KEY POINTS: {points}", "LIKELY QUESTIONS:"]
    for q, a in qa:
        lines += [f"Q: {q} A: {a}"]
    if extra:
        lines += ["", extra]
    ns = s.notes_slide
    if ns.notes_text_frame is None:
        for el in DECK.notes_shapes:
            ns.shapes._spTree.append(copy.deepcopy(el))
    ns.notes_text_frame.text = "\n".join(lines)


# ------------------------------------------------------------------------------------------------ slides
def title_slide(d: Deck) -> None:
    s = d.title_slide
    sh = {x.name: x for x in s.shapes}
    tf = sh["txt-2"].text_frame
    paras = tf.paragraphs
    texts = ["AAT on", f"{PROJECT}: {TITLE}", "under the course", f"{COURSE[1]}-{COURSE[0]}"]
    for p, t in zip(paras, texts):
        p.runs[0].text = t
        for r in p.runs[1:]:
            r.text = ""
    paras[1].runs[0].font.size = Pt(19)
    sh["txt-2"].left, sh["txt-2"].width, sh["txt-2"].height = Pt(40), Pt(880), Pt(130)
    tf = sh["txt-5"].text_frame
    tf.paragraphs[1].runs[0].text = f"{GUIDE[0]}, {GUIDE[1]}."
    for r in tf.paragraphs[1].runs[1:]:
        r.text = ""
    sh["txt-5"].width = Pt(395)
    notes(s, SHASHANK, "~1 min",
          f"Introduce the team and the faculty in charge ({GUIDE[0]}). Mender is a transport for live media over "
          "UDP. Live video and sound expire: a frame that arrives after its playout time, about 150 ms after "
          "capture, is as useless as a lost one. Mender decides for every lost packet whether parity (FEC), a "
          "resend (ARQ) or nothing can still beat that deadline, and sizes its parity from a live model of how "
          "bursty the losses are. Hand over to slide 2.",
          [("Why the name Mender?", "It mends a stream: it repairs lost packets, and only the ones that can "
            "still be used."),
           ("Is this a simulation?", "No. Three real processes exchange real UDP datagrams on one laptop; only "
            "the loss and delay are injected, by our own proxy.")])


def s2_problem(d: Deck, N: dict) -> None:
    s = d.slide("Problem and Proposed Approach")
    head(s, L, 111, 308, "Why real-time media over UDP is hard")
    cards = [("150 ms", RED, "playout deadline for interactive media; a late frame is a lost frame"),
             ("≈ 7", RED, "UDP packets in every video frame at 2 Mb/s and 30 frames/s"),
             ("Bursts", BLUE, "real paths lose several packets in a row, so the loss rate alone misleads"),
             ("1 RTT", BLUE, "the cost of every resend, which may not fit before the deadline")]
    for i, (big, col, desc) in enumerate(cards):
        y = 143 + i * 92
        box(s, L, y, 308, 81)
        text(s, 67, y + 7, 130, 65, big, 30, col, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 200, y + 7, 156, 65, desc, 12, anchor=MSO_ANCHOR.MIDDLE)

    head(s, 389, 111, 265, "Two ways to repair a loss")
    rows = [("FaLayerGroup", GREEN, "FEC: send parity ahead",
             "Rebuilds a lost packet without asking, and costs bandwidth even when nothing is lost"),
            ("FaRedo", BLUE, "ARQ: ask again (NACK)",
             "Costs only what is lost, and needs a round trip that may not fit before the deadline"),
            ("FaBan", GRAY, "TCP reliability",
             "Head-of-line blocking stalls later frames, and it resends data after its deadline")]
    for i, (ic, col, t, body) in enumerate(rows):
        y = 143 + i * 92
        icon(s, 389, y + 9, ic, col)
        text(s, 442, y, 211, 86, [[(t, {"bold": True})], body], 13, after=2)

    head(s, 675, 111, 265, f"{PROJECT}'s approach")
    tiles = [(BLUE, "Decide per lost packet", "rebuild from parity, resend, or skip"),
             (GREEN, "Size parity from burst loss", "live Gilbert-Elliott estimate of the path"),
             (RED, "Send no late repairs", "a NACK goes out only if it can arrive in time")]
    for i, (col, t, sub) in enumerate(tiles):
        y = 143 + i * 71
        b = box(s, 675, y, 265, 61, col, radius=0.1)
        text(s, 683, y + 4, 249, 53, [[(t, {"bold": True, "size": 15})], sub], 11.5, "FFFFFF",
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, after=1)
    caption(s, 675, 356, 265, "Three UDP processes on one laptop; the loss and delay come from our own "
            "impairment proxy.", 40)

    head(s, 389, 424, 551, "Existing approaches (research gap)")
    gaps = [("Fixed FEC", "UDPspeeder, SRT FEC filter: one code for every condition"),
            ("Loss-rate FEC", "Bolot, WebRTC tables: size parity from the average loss only"),
            ("Naive NACK", "resends every gap, even after the deadline has passed"),
            ("Fixed switching", "hybrids that pick FEC or ARQ by a set RTT threshold")]
    w = (R - 389 - 3 * 9) / 4
    for i, (t, body) in enumerate(gaps):
        x = 389 + i * (w + 9)
        box(s, x, 450, w, 58, LIGHT)
        text(s, x + 6, 453, w - 12, 52, [[(t, {"bold": True, "size": 12})], body], 10.5, anchor=MSO_ANCHOR.MIDDLE)
    notes(s, SHASHANK, "~1 min 30 s",
          "Live media has a deadline of about 150 ms (ITU-T G.114). At 2 Mb/s and 30 frames/s each frame is about "
          "7 UDP packets, 208 per second. Real paths lose packets in bursts. There are two classic repairs: FEC "
          "sends parity ahead and wastes bandwidth when nothing is lost; ARQ asks again and costs a round trip "
          "that may not fit. TCP is the wrong tool: head-of-line blocking, and it keeps resending after the "
          "deadline. Existing schemes use one fixed code, size parity from the loss rate only, resend without a "
          "deadline check, or switch between FEC and ARQ on a fixed RTT threshold. Mender combines burst-aware "
          f"parity, a per-packet deadline check and a model-based FEC/ARQ balance. Hand over to {SOHAN}.",
          [("Why not QUIC or WebRTC?", "WebRTC sizes FEC from loss-rate tables; QUIC is a reliable transport. "
            "Neither decides per packet from a burst model and the remaining time to the deadline."),
           ("Why 150 ms?", "ITU-T G.114 puts comfortable one-way delay for interactive voice and video at about "
            "150 ms; experiment B also tests 100 and 300 ms.")])


def s3_architecture(d: Deck) -> None:
    s = d.slide("System Architecture")
    head(s, L, 108, 500, "Data path of one frame")
    flow(s, 136, 84, [("1 Capture", "video frame and its audio, 30 frames/s", BLUE),
                      ("2 Packetise", "1200-byte payloads, 36-byte header", BLUE),
                      ("3 Protect", "Reed-Solomon parity and interleaving", GREEN),
                      ("4 Impair", "proxy adds loss, delay and jitter", GREEN),
                      ("5 Recover", "rebuild, resend or skip", ORANGE),
                      ("6 Play out", "release each frame at its deadline", RED)])
    head(s, L, 240, 540, "Packet types on the wire")
    table(s, L, 268, [108, 282, 150], [
        ["Type", "Carries", "Size and rate"],
        ["DATA / RETX", "one slice of a frame; RETX is a resend after a NACK", "36 B header + up to 1200 B"],
        ["PARITY", "Reed-Solomon parity for one FEC block", "36 B header + 1200 B"],
        ["FEEDBACK", "loss counts c00–c11, RTT echo, RFC 3550 jitter", "48 B every 100 ms"],
        ["NACK", "RFC 4585 entries: packet id + 16-bit bitmap", "batched, receiver to sender"],
    ], row_h=34, size=11.5, bold_first=True)
    caption(s, L, 448, 540, "Every packet is packed with Python struct in network byte order; the receiver "
            "sends feedback to the sender through the same proxy.", 34)
    box(s, 620, 240, 320, 268)
    head(s, 638, 252, 290, "Socket implementation")
    check_rows(s, 638, 288, 290, [
        "Sender, proxy and receiver are separate processes joined only by UDP sockets",
        "Each runs an asyncio event loop on non-blocking sockets",
        "Seeded loss: every scheme faces exactly the same losses",
        "Loss, delay and jitter applied separately in each direction",
        "Control server exposes metrics over a WebSocket/HTTP API",
    ], step=43, size=12)
    notes(s, SOHAN, "~1 min 30 s",
          "Follow one frame from left to right. The sender cuts each frame into 1200-byte payloads with a 36-byte "
          "header, groups them into FEC blocks, adds Reed-Solomon parity and interleaves blocks. The proxy is our "
          "network: seeded independent or Gilbert-Elliott loss, delay and jitter per direction. The receiver "
          "rebuilds from parity, sends NACKs when a resend fits, or skips, and releases each frame at its "
          "deadline. Four packet families share one socket. FEEDBACK every 100 ms carries the loss transition "
          "counts, an RTT echo (like RTCP LSR/DLSR) and jitter. NACKs use the RFC 4585 format.",
          [("Why separate processes?", "So that the only link between them is the network, as on two machines, "
            "and Python's interpreter lock never makes one wait for another."),
           ("Why seeded loss?", "The seed fixes the loss pattern, so all five schemes are compared on exactly "
            "the same losses.")])


def s4_packet_fec(d: Deck) -> None:
    s = d.slide("Packet Format, FEC Codec and Test Bed")
    head(s, L, 108, 520, "Media packet header (36 bytes, network byte order)")
    bottom = picture(s, FIG / "F2_header_layout.png", L, 136, 520)
    groups = [("Which packet", "wire_seq counts every send; media_seq is what a NACK names"),
              ("When it expires", "capture_ts and deadline_ms give each packet its own deadline"),
              ("Which FEC block", "block_id, k, n and depth place even a missing packet")]
    w = (520 - 2 * 10) / 3
    for i, (t, body) in enumerate(groups):
        x = L + i * (w + 10)
        box(s, x, bottom + 12, w, 74)
        text(s, x + 8, bottom + 16, w - 16, 66, [[(t, {"bold": True, "color": BLUE, "size": 12.5})], body], 11,
             after=2)
    caption(s, L, bottom + 94, 520, "Because each header names its block and code, the sender can change the "
            "code at any block boundary without extra signalling.", 34)

    head(s, 600, 108, 340, "Erasure codec speed (per block)")
    table(s, 600, 136, [92, 72, 88, 88], [
        ["Code", "Overhead", "Encode (µs)", "Decode (µs)"],
        ["RS(10, 12)", "20%", "150", "420"],
        ["RS(16, 20)", "25%", "601", "1,372"],
        ["RS(8, 12)", "50%", "311", "558"],
        ["XOR(10, 11)", "10%", "28", "26"],
    ], row_h=27, size=11.5, bold_first=True, right_cols=(1, 2, 3))
    caption(s, 600, 274, 340, "Systematic Reed-Solomon over GF(2^8): data packets go out unchanged and parity "
            "follows. Decoding stays far below one frame time (33 ms).", 44)
    head(s, 600, 326, 340, "Impairment proxy validation")
    stats = [("20.6%", RED, "measured loss with 20% burst loss set"),
             ("4.1", RED, "measured mean burst, 4 packets set"),
             ("1.2 ms", BLUE, "95th-percentile release lateness")]
    w = (340 - 2 * 10) / 3
    for i, (big, col, desc) in enumerate(stats):
        x = 600 + i * (w + 10)
        box(s, x, 354, w, 96)
        text(s, x + 8, 360, w - 16, 34, big, 24, col, bold=True)
        text(s, x + 8, 396, w - 16, 50, desc, 11)
    caption(s, 600, 458, 340, "10,000 packets per case. Runs with lateness over 3 ms were discarded and "
            "repeated.", 34)
    notes(s, SOHAN, "~1 min 30 s",
          "Group the header fields: which packet (wire_seq for loss runs, media_seq for NACKs), when it expires "
          "(capture_ts, deadline_ms) and which FEC block it belongs to (block_id, k, n, depth). With that the "
          "receiver can place even a missing packet, so the code can change at any block boundary. Our codec is "
          "a systematic Reed-Solomon code over GF(2^8): any k of the n packets rebuild the block. Encoding "
          "RS(10,12) takes 150 µs and decoding 420 µs per block, far below the 33 ms frame time. The proxy was "
          "validated first: 20% burst loss set gives 20.6% measured with a 4.1-packet mean burst, and delayed "
          f"packets leave on time within 1.2 ms at the 95th percentile. Hand over to {SRINIDHI}.",
          [("Why Reed-Solomon over XOR?", "XOR repairs only one loss per block; Reed-Solomon is MDS, so any "
            "n - k losses in a block can be rebuilt, which bursts need."),
           ("What does interleaving do?", "It puts members of a block d slots apart on the wire, so one burst "
            "hits several blocks a little instead of one block heavily.")])


def s5_model(d: Deck, N: dict) -> None:
    s = d.slide("Burst-Loss Model and Online Estimation")
    head(s, L, 108, 430, "Gilbert-Elliott two-state channel")
    bottom = picture(s, FIG / "F4_gilbert_elliott.png", L, 136, 430)
    w = (430 - 10) / 2
    forms = [("Channel", ["πB = p / (p + r)", "mean burst length L = 1 / r"]),
             ("Interleaving depth d", ["Pᵈ = Π + λᵈ (I − Π),  λ = 1 − p − r", "correlation decays as λᵈ"])]
    for i, (t, lines) in enumerate(forms):
        x = L + i * (w + 10)
        box(s, x, bottom + 12, w, 76)
        text(s, x + 10, bottom + 17, w - 20, 68, [[(t, {"bold": True, "color": BLUE, "size": 12.5})]] + lines, 12,
             after=2)
    box(s, L, bottom + 100, 430, 72, LIGHT)
    text(s, L + 10, bottom + 105, 410, 64, [
        [("Residual loss after FEC (model)", {"bold": True, "color": BLUE, "size": 12.5})],
        "q_fec(k, n, d) = (1/n) Σ j·Pₙ(j) over j > n − k, with Pₙ from an O(n²) forward recursion over the "
        "d-step chain"], 12, after=2)

    head(s, 510, 108, 430, "Online estimation at the sender")
    rows = [("FaWaveSquare", BLUE, "Loss transitions",
             "Receiver counts c00, c01, c10, c11 on wire_seq and reports every 100 ms"),
            ("FaSlidersH", GREEN, "Smoothed estimates",
             "p̂ = (c01 + 1) / (c00 + c01 + 2),  r̂ = (c10 + 1) / (c10 + c11 + 2), decay 0.98 per report"),
            ("FaClock", ORANGE, "Round-trip time",
             "Jacobson/Karels smoothing; decisions use the safe value SRTT + 4·RTTVAR")]
    for i, (ic, col, t, body) in enumerate(rows):
        y = 140 + i * 66
        icon(s, 510, y + 4, ic, col)
        text(s, 563, y, 377, 62, [[(t, {"bold": True, "size": 13})], body], 12, after=2)
    box(s, 510, 352, 430, 156, BLUE, radius=0.06)
    text(s, 530, 362, 390, 140, [
        [("Model check", {"bold": True, "size": 15})],
        [(f"{N['model_err']}%", {"bold": True, "size": 40})],
        f"median error of the residual-loss model against Monte-Carlo simulation over {N['model_cases']} cases",
        [("On real sockets the measured residual loss is about twice the prediction", {"color": GOLD,
                                                                                         "bold": True})],
    ], 12, "FFFFFF", after=3)
    notes(s, SRINIDHI, "~1 min 30 s",
          "Losses are modelled as a two-state Markov chain: good state (no loss) and bad state (loss), with "
          "P(G to B) = p and P(B to G) = r. The loss rate is p/(p+r) and the mean burst is 1/r. With interleaving "
          "depth d a block sees the d-step chain, and correlation decays as λ^d. A forward recursion gives the "
          "distribution of losses in a block, and from it the residual loss of any (k, n, d). The receiver counts "
          "loss transitions and the sender turns them into p̂ and r̂ with a Beta(1,1) prior and decay 0.98. RTT "
          f"uses the Jacobson/Karels estimator. The model is within {N['model_err']}% (median) of Monte-Carlo; on "
          "real sockets the residual is about twice the prediction, which we report as a limitation.",
          [("Why not just use the loss rate?", "The same 10% loss with 8-packet bursts needs a different code "
            "than 10% random loss; the burst length decides how many losses land in one block."),
           ("Why is the measured loss higher than the model?", "Feedback lag and estimator lag: the code is "
            "chosen from estimates that trail the real channel by a few seconds.")])


def s6_controller(d: Deck) -> None:
    s = d.slide("Controller and Per-Packet Decisions")
    flow(s, 108, 80, [("Gap found", "wire_seq jumps; a packet is missing", BLUE),
                      ("Time left", "deadline − now − one-way delay", BLUE),
                      ("Rebuild", "parity arrives in time: wait for it", GREEN),
                      ("Resend", "a round trip fits: send a NACK", GREEN),
                      ("Skip", "neither fits: spend nothing", ORANGE),
                      ("Re-tune", "every 500 ms: new code and attempts", RED)])
    head(s, L, 206, 335, "Controller loop (every 500 ms)")
    steps = [("1. Estimate", "loss p, burst r and RTT"),
             ("2. Predict", "residual loss for each (k, n, d)"),
             ("3. Choose", "cheapest code meeting q* = 0.5%"),
             ("4. Cap", "overhead at 100% of the media rate"),
             ("5. Attempts", "m = ⌊(D − OWD − τw − μ) / (RTT̂ + μ)⌋")]
    for i, (t, body) in enumerate(steps):
        y = 234 + i * 44
        last = i == len(steps) - 1
        box(s, L, y, 335, 36, RED if last else CARD, radius=0.15)
        col = "FFFFFF" if last else INK
        text(s, L + 12, y, 315, 36, [[(t + "  ", {"bold": True, "size": 14}), (body, {})]], 12.5, col,
             anchor=MSO_ANCHOR.MIDDLE)
    caption(s, L, 456, 335, "When the target cannot be met, the controller takes the strongest code within the "
            "cap and the lowest predicted loss.", 40)
    head(s, 415, 206, 525, "What the controller picks for each RTT and deadline")
    bottom = picture(s, FIG / "F16_decision_map.png", 415, 234, 525)
    caption(s, 415, bottom + 6, 525, "Model output. With a short RTT the controller uses ARQ alone; as the RTT "
            "nears the deadline FEC takes over, and under bursts it adds interleaving.", 44)
    notes(s, SRINIDHI, "~1 min 30 s",
          "Two loops. Per packet: when the receiver sees a gap it checks the time left before the deadline. If "
          "parity for that block will arrive in time it waits and rebuilds. If not, and a round trip still fits, "
          "it sends a NACK. If neither fits it skips the packet and spends nothing. Every 500 ms the controller "
          "re-runs the model on the latest estimates, picks the cheapest (k, n, d) that meets the 0.5% target "
          "within a 100% overhead cap, and sets the number of resend attempts that fit the deadline. The map "
          "shows its choices: with short RTT it uses ARQ only (white); as RTT approaches the deadline it moves to "
          f"FEC, and with bursts it adds interleaving. Hand over to {SHASHANK} for the live demo.",
          [("What is mu (μ) in the formula?", "A safety margin for processing and jitter; τw is the time spent "
            "waiting for FEC or for gap detection."),
           ("Does the sender also check the deadline?", "Yes. The sender drops a NACKed packet whose deadline "
            "has already passed, so no late resend is put on the wire.")])


def s7_demo(d: Deck) -> None:
    s = d.slide("Live Demonstration")
    bottom = picture(s, FIG / "F0_live_dashboard.png", L, 110, 540)
    caption(s, L, bottom + 6, 540, f"{PROJECT} dashboard (127.0.0.1:5173/demo): a video file and its sound "
            "streamed through the real protocol, the proxy and the receiver.", 34)
    box(s, 620, 110, 320, 398)
    head(s, 638, 122, 290, "What the demo shows")
    check_rows(s, 638, 160, 290, [
        "Raise the loss rate or burst length: the code (k, n) and the parity rate change within seconds",
        "Raise the RTT towards the deadline: recovery moves from NACK to FEC",
        "Switch the mode to naive ARQ: late resends appear and the picture freezes more often",
        "Switch to plain UDP: every loss shows as a frozen picture or a gap in the sound",
        "Every number comes from the receiver's live telemetry over WebSocket",
    ], step=66, size=12.5, fill=BLUE)
    notes(s, SHASHANK, "~3 min",
          "Open the dashboard. Start the demo clip in Hybrid mode at 5% burst loss, RTT 50 ms, deadline 150 ms. "
          "Point at the on-time packets and frames cards and at the code shown in the controller panel. Move the "
          "loss slider to 15% bursty: the parity rate rises within a few seconds and the picture keeps playing. "
          "Raise the RTT to 150 ms: NACKs stop and FEC carries the recovery. Switch the mode to naive ARQ (the "
          "session restarts): late retransmissions appear and frames freeze. Loss, burst length, RTT and jitter "
          f"change live; mode, deadline and source restart the session. Hand over to {SRUJAN} for the measured "
          "results.",
          [("Is the video real?", "Yes. Each frame payload carries a JPEG picture and 16 kHz PCM audio, so a "
            "frame that misses its deadline freezes the picture and leaves an audible gap."),
           ("What if the demo fails?", "The screenshot on this slide and the recorded demo video show the same "
            "run.")])


def s8_setup(d: Deck, N: dict) -> None:
    s = d.slide("Experimental Setup")
    stats = [(str(N["runs_total"]), "measured runs across four experiments", True),
             ("5", "seeds per setting (3 in C and E); every scheme sees the same losses", False),
             ("20 s", "per run at 30 frames/s and 2 Mb/s (about 208 packets/s)", False),
             ("150 ms", "playout deadline (100 and 300 ms in experiment B)", False)]
    w = (R - L - 3 * 10) / 4
    for i, (big, desc, hero) in enumerate(stats):
        x = L + i * (w + 10)
        box(s, x, 108, w, 90, BLUE if hero else CARD)
        text(s, x + 12, 114, w - 24, 38, big, 28, "FFFFFF" if hero else RED, bold=True)
        text(s, x + 12, 152, w - 24, 42, desc, 11.5, "FFFFFF" if hero else INK)
    head(s, L, 214, 420, "Schemes compared (same code, only the recovery policy changes)")
    schemes = [("Plain UDP", GRAY, "no recovery; the lower bound"),
               ("Fixed FEC", ORANGE, "RS(10, 12), no interleaving, no ARQ"),
               ("Naive ARQ", BLUE, "NACK every gap up to 3 times, no deadline check"),
               ("Bolot-style", GREEN, "adaptive parity from the loss rate only"),
               ("Hybrid", RED, "burst-aware controller, interleaving, FEC / NACK / skip per packet")]
    for i, (t, col, body) in enumerate(schemes):
        y = 244 + i * 52
        b = box(s, L, y, 112, 30, col, radius=0.5)
        text(s, L, y, 112, 30, t, 13, "FFFFFF", bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        text(s, L + 124, y - 4, 300, 40, body, 12.5, anchor=MSO_ANCHOR.MIDDLE)
    head(s, 500, 214, 440, "Experiments")
    table(s, 500, 244, [44, 330, 66], [
        ["Exp.", "What changes", "Runs"],
        ["A", "loss rate 0–20%, random and burst", str(N["runs_A"])],
        ["B", "RTT 10 / 50 / 150 ms × deadline 100 / 150 / 300 ms, 5% burst", str(N["runs_B"])],
        ["C", "one channel that changes every 10 s over 40 s", str(N["runs_C"])],
        ["E", "ablations: no burst model, no interleaving, ARQ variants", str(N["runs_E"])],
    ], row_h=34, size=11.5, bold_first=True, right_cols=(2,))
    caption(s, 500, 422, 440, "One Windows 11 laptop over loopback, four runs in parallel on separate ports. "
            "Results are means with 95% Student-t confidence intervals. Runs with timer lateness over 3 ms or "
            "any latency over 2 s were repeated.", 60)
    notes(s, SRUJAN, "~1 min 15 s",
          f"{N['runs_total']} runs in four experiments: A sweeps the loss rate, B crosses RTT and deadline, C "
          "changes the channel during a run, E removes one part of the hybrid at a time. Each setting is "
          "repeated with 5 seeds (3 in C and E), and the seed fixes the loss pattern so all schemes face the same "
          "losses. All five schemes are the same code with only the recovery policy changed. Every run was "
          "checked: when the laptop went on battery, Windows timer coalescing raised the proxy's lateness to about "
          "12 ms, so those runs were discarded and repeated on mains power.",
          [("Why one laptop?", "It gives one shared clock for exact latency, and the proxy makes the loss and "
            "delay controlled and repeatable. Two machines and Wi-Fi are future work."),
           ("Why 5 seeds?", "Enough for 95% confidence intervals that separate the schemes at every loss rate "
            "in A.")])


def s9_results(d: Deck, N: dict) -> None:
    s = d.slide("Results")
    cd = CategoryChartData()
    cd.categories = ["2%", "5%", "10%", "15%", "20%"]
    series = [("Hybrid (ours)", "h", RED), ("Naive ARQ", "arq", BLUE), ("Bolot-style FEC", "bolot", GREEN),
              ("Fixed FEC", "fix", ORANGE), ("Plain UDP", "plain", "7F7F7F")]
    for name, key, _ in series:
        cd.add_series(name, [float(N[f"{key}_b{l}"]) for l in (2, 5, 10, 15, 20)])
    gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Pt(L), Pt(108), Pt(470), Pt(336), cd)
    ch = gf.chart
    ch.has_title = True
    ch.chart_title.text_frame.text = "On-time packets (%) vs burst loss rate"
    font(ch.chart_title.text_frame.paragraphs[0].runs[0], 13, BLUE)
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.BOTTOM
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(10)
    ch.legend.font.name = "Calibri"
    ch.legend.font.color.rgb = rgb(GRAY)
    va, ca = ch.value_axis, ch.category_axis
    va.minimum_scale, va.maximum_scale, va.major_unit = 75, 100, 5
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = rgb("E3E3E3")
    for ax in (va, ca):
        ax.tick_labels.font.size = Pt(10)
        ax.tick_labels.font.name = "Calibri"
        ax.tick_labels.font.color.rgb = rgb(GRAY)
        ax.format.line.color.rgb = rgb("BFBFBF")
    for plot_series, (_, _, col) in zip(ch.plots[0].series, series):
        plot_series.format.line.color.rgb = rgb(col)
        plot_series.format.line.width = Pt(3 if col == RED else 1.75)
        plot_series.smooth = False
        m = plot_series.marker
        m.style = XL_MARKER_STYLE.CIRCLE
        m.size = 7 if col == RED else 5
        m.format.fill.solid()
        m.format.fill.fore_color.rgb = rgb(col)
        m.format.line.color.rgb = rgb(col)

    head(s, 548, 108, 392, "Key results")
    cards = [(f"{N['h_b20']}%", RED, f"on time at 20% burst loss; naive ARQ {N['arq_b20']}%, Bolot-style "
              f"{N['bolot_b20']}%, fixed FEC {N['fix_b20']}%, plain UDP {N['plain_b20']}%"),
             (str(N["h_late_total"]), RED, f"late resend in the hybrid's {N['h_runs_A']} runs of experiment A; "
              f"naive ARQ sent up to {N['arq_late_b20']} per run"),
             (f"{N['h_150_150']}%", BLUE, f"on time with RTT 150 ms and deadline 150 ms, where naive ARQ gets "
              f"{N['arq_150_150']}%"),
             (f"{N['h_ovh_b20']}%", BLUE, "overhead at 20% burst loss: the price of the last points of "
              "on-time delivery")]
    for i, (big, col, desc) in enumerate(cards):
        y = 136 + i * 78
        box(s, 548, y, 392, 70)
        text(s, 558, y + 4, 112, 62, big, 26, col, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 672, y + 4, 260, 62, desc, 11.5, anchor=MSO_ANCHOR.MIDDLE)
    box(s, L, 456, R - L, 52, LIGHT)
    text(s, L + 12, 458, R - L - 24, 48,
         f"Under random loss the adaptive schemes stay near 99% (hybrid {N['h_r20']}%, Bolot-style "
         f"{N['bolot_r20']}% at 20%), as expected without bursts. The 95th-percentile latency stayed under the "
         "deadline except where naive ARQ's late resends crowd it.", 12, anchor=MSO_ANCHOR.MIDDLE)
    notes(s, SRUJAN, "~1 min 30 s",
          f"Under burst loss the hybrid has the highest on-time ratio at every loss rate: {N['h_b20']}% at 20%, "
          f"against {N['arq_b20']}% for naive ARQ, {N['bolot_b20']}% for loss-rate-only FEC, {N['fix_b20']}% for "
          f"fixed FEC and {N['plain_b20']}% for plain UDP, which tracks 1 minus the loss and confirms the test bed. "
          f"The hybrid sent {N['h_late_total']} late resend in {N['h_runs_A']} runs; naive ARQ wasted up to {N['arq_late_b20']} per run. In experiment B, "
          f"when the RTT reaches the deadline the hybrid moves to FEC on its own and keeps {N['h_150_150']}% on "
          f"time while ARQ falls to {N['arq_150_150']}%. The cost: {N['h_ovh_b10']}–{N['h_ovh_b20']}% overhead at "
          "10–20% burst loss.",
          [("Is the overhead acceptable?", "Only when delivery matters more than bandwidth. The cap is a "
            "parameter; adding a bandwidth cost to the controller is future work."),
           ("Did interleaving help?", "Little at the burst lengths tested: removing it changed on-time delivery "
            "by less than the confidence interval. Removing the burst model did hurt: 92.6% against 95.8% at "
            "10% burst, RTT 120 ms.")])


def s10_conclusion(d: Deck, N: dict) -> None:
    s = d.slide("Conclusion and Future Work")
    w = (R - L - 14) / 2
    cards = [("What we built", "Sender, proxy and receiver over UDP sockets, a binary protocol, a Reed-Solomon "
              "codec with interleaving, a burst-loss estimator, a residual-loss model and a per-packet decision "
              "engine (about 2,900 lines, 133 tests)"),
             ("What we found", f"The most packets on time under burst loss at every loss rate tested, almost no late "
              f"resends ({N['h_late_total']} in {N['h_runs_A']} runs of experiment A), and an automatic move to FEC when the "
              "RTT nears the deadline")]
    for i, (t, body) in enumerate(cards):
        x = L + i * (w + 14)
        box(s, x, 110, w, 110)
        text(s, x + 16, 118, w - 32, 96, [[(t, {"bold": True, "color": BLUE, "size": 15})], body], 12.5,
             after=3, anchor=MSO_ANCHOR.MIDDLE)
    head(s, L, 236, 400, "Future work")
    items = [("Streaming codes", "sliding-window codes to cut the FEC wait"),
             ("Bandwidth cost", "couple the controller with congestion control"),
             ("Faster estimator", "change detection in place of a fixed decay"),
             ("Real networks", "two machines, Wi-Fi, cross-check with tc netem"),
             ("Smaller audio", "Opus in place of raw PCM, own speech deadline")]
    n = len(items)
    step = (R - L) / n
    line = s.shapes.add_connector(1, Pt(L + 12), Pt(285), Pt(R - 10), Pt(285))
    line.line.color.rgb = rgb("A6A6A6")
    line.line.width = Pt(1.25)
    for i, (t, body) in enumerate(items):
        x = L + i * step
        box(s, x + 2, 274, 22, 22, ORANGE, MSO_SHAPE.OVAL)
        text(s, x, 304, step - 12, 64, [[(t, {"bold": True, "color": BLUE, "size": 13.5})], body], 11.5,
             after=2)
    cards = [("Limitations", f"Up to {N['h_ovh_b20']}% overhead at 10–20% burst loss; interleaving added little "
              "at the burst lengths tested; the estimator needs 2–4 s to follow a change"),
             ("Course topics applied", "UDP sockets, struct packing in network byte order, asyncio event loops, "
              "feedback and NACK protocols, a WebSocket/HTTP API")]
    for i, (t, body) in enumerate(cards):
        x = L + i * (w + 14)
        box(s, x, 382, w, 76, LIGHT)
        text(s, x + 16, 386, w - 32, 68, [[(t, {"bold": True, "color": BLUE, "size": 13.5})], body], 12,
             after=2, anchor=MSO_ANCHOR.MIDDLE)
    text(s, L, 470, R - L - 50, 40, f"{PROJECT} sends a repair only when it can arrive before the deadline, and "
         "sizes its parity from the burst loss it measures. Thank you; we welcome your questions.", 15, RED,
         bold=True, italic=True, anchor=MSO_ANCHOR.MIDDLE)
    notes(s, SRUJAN, "~1 min",
          "Summarise: a complete real-time transport over UDP sockets, with a model-based controller and a "
          "per-packet deadline check. It delivered the most packets on time under burst loss and almost never spent "
          "bandwidth on resends that would arrive late. Be honest about the limits: overhead under heavy bursts, "
          "interleaving that helped little at the burst lengths tested, and estimator lag. Next steps: streaming "
          "codes, a bandwidth cost tied to congestion control, a faster estimator, tests on real networks, and "
          "compressed audio. Close and invite questions.",
          [("What would you do first?", "Sliding-window codes: they remove the wait for a full block, which is "
            "the main cost of FEC near the deadline."),
           ("Would this work on the internet?", "The protocol and sockets are the same; we still need to test "
            "across two machines and Wi-Fi, and add congestion control before wide use.")],
          f"TIMING SUMMARY (about 15 min): {SHASHANK} slides 1–2 (2:30) · {SOHAN} slides 3–4 (3:00) · "
          f"{SRINIDHI} slides 5–6 (3:00) · {SHASHANK} slide 7, live demo (3:00) · {SRUJAN} slides 8–10 (3:45).")


def build(out: Path = OUT) -> Path:
    N = numbers(Data())
    global DECK
    d = DECK = Deck()
    title_slide(d)
    s2_problem(d, N)
    s3_architecture(d)
    s4_packet_fec(d)
    s5_model(d, N)
    s6_controller(d)
    s7_demo(d)
    s8_setup(d, N)
    s9_results(d, N)
    s10_conclusion(d, N)
    out.parent.mkdir(parents=True, exist_ok=True)
    d.prs.save(str(out))
    return out


if __name__ == "__main__":
    print(build())
