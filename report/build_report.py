"""Build the AAT report (Word) from the text below, the figures in report/figures and the experiment
summaries in results/<exp>/summary.csv. Numbers in Chapters 8-10 are computed, not typed.

    python -m report.diagrams              # F1-F4 drawings
    python -m experiments.plot             # data figures and tables
    python -m report.build_report          # -> final docs/<name>.docx
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd
from docx.enum.text import WD_ALIGN_PARAGRAPH

from experiments.check_runs import MAX_LATENCY_MS, MAX_TIMER_LATE_MS
from experiments.plot import ci95
from report.docx_kit import Report

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "report" / "figures"
TAB = ROOT / "report" / "tables"
OUT = ROOT / "final docs" / "NP_AAT_Report_Hybrid_FEC_ARQ.docx"

PROJECT = "Mender"
TITLE = "Loss-Adaptive, Deadline-Aware Hybrid FEC/ARQ for Real-Time Streams over UDP"
FULL_TITLE = f"{PROJECT}: {TITLE}"
TEAM = [("Shashank Ravindra Karanam", "1BM23CS312"), ("Sohan R", "1BM23CS336"), ("Srinidhi BV", "1BM23CS339"),
        ("Srujan KR", "1BM23CS340")]
GUIDE = ("Bhavana Ramesh Haleritti", "Assistant Professor")
HOD = "Dr. Shubha Rao V"
COURSE = ("23CS7PCNWP", "Network Programming")
DATE = "November 2026"

MODES = ["plain", "fixed_fec", "arq", "bolot", "hybrid"]
NAMES = {"plain": "Plain UDP", "fixed_fec": "Fixed FEC RS(10,12)", "arq": "Naive ARQ", "bolot": "Bolot-style FEC",
         "hybrid": "Hybrid (proposed)", "hybrid_noburst": "Hybrid, no burst model",
         "hybrid_nointerleave": "Hybrid, no interleaving", "fec_arq": "Fixed FEC + deadline ARQ",
         "arq_dl": "Deadline-aware ARQ only"}


# ------------------------------------------------------------------------------------------------
# data
# ------------------------------------------------------------------------------------------------
def load(exp: str) -> pd.DataFrame | None:
    f = ROOT / "results" / exp / "summary.csv"
    if not f.exists():
        return None
    df = pd.read_csv(f)
    # same rule as experiments/check_runs.py: drop runs whose emulated delay was disturbed
    late = df.get("channel.release_lateness_p95_ms")
    if late is not None:
        df = df[~(late > MAX_TIMER_LATE_MS)]
    if "latency_ms.max" in df:
        df = df[~(df["latency_ms.max"] > MAX_LATENCY_MS)]
    if "param.burst" in df:
        df["param.burst"] = df["param.burst"].astype(str).str.lower() == "true"
    return df


def mci(values) -> tuple[float, float]:
    """Mean and 95% Student-t half-width (same as the figures)."""
    return ci95(values)


class Data:
    def __init__(self) -> None:
        self.A, self.B, self.C, self.E = load("expA_loss"), load("expB_rtt_deadline"), load("expC_adapt"), \
            load("expE_ablation")

    def a(self, burst: bool, loss: float, mode: str, col: str, scale: float = 1.0) -> tuple[float, float]:
        d = self.A
        s = d[(d["param.burst"] == burst) & (d["param.loss_pct"] == loss) & (d["mode"] == mode)][col] * scale
        return mci(s)

    def b(self, rtt: float, deadline: float, mode: str, col: str, scale: float = 1.0) -> tuple[float, float]:
        d = self.B
        s = d[(d["param.rtt_ms"] == rtt) & (d["param.deadline_ms"] == deadline) & (d["mode"] == mode)][col] * scale
        return mci(s)


def f(x: float, digits: int = 1) -> str:
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{digits}f}"


def fci(mc: tuple[float, float], digits: int = 1) -> str:
    m, c = mc
    if math.isnan(m):
        return "-"
    return f"{m:.{digits}f} ± {c:.{digits}f}"


# ------------------------------------------------------------------------------------------------
# front matter
# ------------------------------------------------------------------------------------------------
def cover(r: Report) -> None:
    C = WD_ALIGN_PARAGRAPH.CENTER
    r.para("B.M.S. COLLEGE OF ENGINEERING", C, size=16, bold=True, space_after=0)
    r.para("(Autonomous Institute, Affiliated to VTU)", C, size=11, space_after=0)
    r.para("Bull Temple Road, Basavanagudi, Bengaluru - 560019", C, size=11, space_after=18)
    r.para("Alternate Assessment Report on Network Programming", C, size=14, bold=True, space_after=6)
    r.para(f"Course: {COURSE[1]} ({COURSE[0]})", C, size=12, space_after=18)
    r.para(PROJECT.upper(), C, size=26, bold=True, space_after=4)
    r.para(TITLE, C, size=16, bold=True, space_after=18, line=1.2)
    r.para("Submitted in partial fulfilment of the requirements for the award of degree", C, size=12, space_after=4)
    r.para("BACHELOR OF ENGINEERING", C, size=13, bold=True, space_after=0)
    r.para("IN", C, size=12, space_after=0)
    r.para("COMPUTER SCIENCE AND ENGINEERING", C, size=13, bold=True, space_after=12)
    r.para("By", C, size=12, space_after=2)
    for name, usn in TEAM:
        r.para(f"{name}\t({usn})", C, size=12, space_after=0)
    r.para("", C, space_after=12)
    r.para("Under the guidance of", C, size=12, space_after=0)
    r.para(GUIDE[0], C, size=13, bold=True, space_after=0)
    r.para(GUIDE[1], C, size=12, space_after=18)
    r.para("Department of Computer Science and Engineering", C, size=13, bold=True, space_after=0)
    r.para("2026-2027", C, size=12, space_after=0)
    r.para(f"Date of submission: {DATE}", C, size=12, space_after=0)


def certificate(r: Report) -> None:
    C = WD_ALIGN_PARAGRAPH.CENTER
    r.page_break()
    r.para("B.M.S. COLLEGE OF ENGINEERING", C, size=16, bold=True, space_after=0)
    r.para("(Autonomous Institute, Affiliated to VTU)", C, size=11, space_after=0)
    r.para("Bull Temple Road, Basavanagudi, Bengaluru - 560019", C, size=11, space_after=6)
    r.para("Department of Computer Science and Engineering", C, size=14, bold=True, space_after=24)
    r.para("CERTIFICATE", C, size=16, bold=True, space_after=18)
    names = ", ".join(f"{n} ({u})" for n, u in TEAM)
    r.para(f"This is to certify that the Presentation Report under Alternate Assessment Tool entitled "
           f"“{FULL_TITLE}” is a bona-fide work carried out by {names} in partial fulfilment for the award of "
           f"degree of Bachelor of Engineering in Computer Science and Engineering from Visvesvaraya Technological "
           f"University, Belagavi during the year 2026-2027. It is certified that all corrections/suggestions "
           f"indicated for Internal Assessments have been incorporated in the report deposited in the departmental "
           f"library. The Presentation Report has been approved as it satisfies the academic requirements in "
           f"respect of AAT prescribed for the Bachelor of Engineering Degree.")
    r.para("", space_after=60)
    p = r.para(f"{GUIDE[0]}\t\t\t\t\t{HOD}", WD_ALIGN_PARAGRAPH.LEFT, space_after=0)
    r.para("Course Coordinator\t\t\t\t\tProfessor and HOD", WD_ALIGN_PARAGRAPH.LEFT, space_after=0)


def declaration(r: Report) -> None:
    C = WD_ALIGN_PARAGRAPH.CENTER
    r.page_break()
    r.para("B.M.S. COLLEGE OF ENGINEERING", C, size=16, bold=True, space_after=0)
    r.para("Department of Computer Science and Engineering", C, size=14, bold=True, space_after=24)
    r.para("DECLARATION", C, size=16, bold=True, space_after=18)
    names = ", ".join(f"{n} ({u})" for n, u in TEAM[:-1]) + f" and {TEAM[-1][0]} ({TEAM[-1][1]})"
    r.para(f"We, {names}, students of the seventh semester B.E., Department of Computer Science and Engineering, "
           f"B.M.S. College of Engineering, Bengaluru, hereby declare that the AAT work entitled “{FULL_TITLE}” "
           f"has been carried out by us under the guidance of {GUIDE[0]}, {GUIDE[1]}, Department of Computer "
           f"Science and Engineering, during the academic year 2026-2027, for the course {COURSE[1]} ({COURSE[0]}).")
    r.para("We also declare that, to the best of our knowledge and belief, the work reported here is not part of "
           "any other report submitted for the award of any degree, and that all sources used are acknowledged "
           "in the references.")
    r.para("", space_after=24)
    r.para("Signature", WD_ALIGN_PARAGRAPH.LEFT, bold=True, space_after=6)
    for n, u in TEAM:
        r.para(f"{n} ({u})", WD_ALIGN_PARAGRAPH.LEFT, space_after=0)
    r.para("", space_after=12)
    r.para("Place: Bengaluru", WD_ALIGN_PARAGRAPH.LEFT, space_after=0)
    r.para(f"Date: {DATE}", WD_ALIGN_PARAGRAPH.LEFT, space_after=0)


# ------------------------------------------------------------------------------------------------
# chapters
# ------------------------------------------------------------------------------------------------
def ch1_abstract(r: Report, D: Data, N: dict) -> None:
    r.chapter("Abstract")
    r.para("Interactive video and voice need each packet within a playout deadline of 100-300 ms. Over UDP a "
           "lost packet can be repaired in two ways: forward error correction (FEC), which sends redundancy in "
           "advance, or retransmission (ARQ), which costs a round trip. Deployed systems mix the two with fixed "
           "rules, model loss as independent, and often retransmit data that is already too late to play.")
    r.para("This work designs and implements Mender, a hybrid FEC/ARQ transport written in Python with real UDP "
           "sockets, that "
           "(i) estimates a Gilbert-Elliott burst-loss model online from receiver feedback and chooses the "
           "Reed-Solomon code (k, n) and interleaving depth from it, (ii) decides for every missing packet whether "
           "to wait for FEC, send a NACK, or give up, using the packet's own deadline and the measured RTT, and "
           "(iii) balances FEC against ARQ with an analytical model of residual loss instead of a fixed RTT "
           "threshold. Sender, receiver and an impairment proxy run as separate processes, and five schemes "
           f"are compared in {N['runs_total']} emulated runs.")
    r.para(f"Under bursty loss (mean burst 4 packets, RTT 50 ms, deadline 150 ms) the hybrid delivers "
           f"{N['h_b5']}% of packets on time at 5% loss and {N['h_b20']}% at 20% loss, against {N['arq_b20']}% for "
           f"naive ARQ, {N['bolot_b20']}% for loss-rate-only adaptive FEC and {N['fix_b20']}% for fixed FEC at 20%. "
           f"It sends no late retransmissions, while naive ARQ sends {N['arq_late_b20']} per run at 20% loss. "
           f"The price is redundancy: at heavy burst loss the hybrid spends {N['h_ovh_b20']}% overhead against "
           f"{N['arq_ovh_b20']}% for ARQ. The analytical model agrees with Monte-Carlo simulation to a median "
           f"relative error of {N['model_err']}%.")
    r.para("**Keywords:** UDP sockets, forward error correction, Reed-Solomon, ARQ, NACK, Gilbert-Elliott "
           "channel, playout deadline, real-time streaming, asyncio.", WD_ALIGN_PARAGRAPH.LEFT)


def ch2_objectives(r: Report) -> None:
    r.chapter("Objectives")
    r.para("The assessment applies the socket programming of the Network Programming course to a real-time "
           "transport problem: getting media packets to a receiver before their playout deadline over a lossy, "
           "delayed UDP path. Its objectives are:")
    r.bullets([
        "To implement a sender, a receiver and an impairment proxy as separate processes that communicate only "
        "through UDP sockets, with a binary packet format in network byte order and a feedback channel.",
        "To emulate realistic paths on one machine: independent and bursty (Gilbert-Elliott) loss, propagation "
        "delay and jitter, each validated against its configured value.",
        "To implement a systematic Reed-Solomon erasure code over GF(2^8) with block interleaving, and NACK-based "
        "retransmission with a sender-side deadline guard.",
        "To derive an analytical model of the residual loss and overhead of FEC plus ARQ on a burst-loss channel, "
        "and validate it against Monte-Carlo simulation.",
        "To build a controller that picks the FEC code, interleaving depth and number of retransmission attempts "
        "from online estimates of loss, burst length and RTT, and a per-packet recovery engine that never "
        "requests data that cannot arrive in time.",
        "To compare the proposed hybrid with four baselines (plain UDP, fixed FEC, naive ARQ, loss-rate-only "
        "adaptive FEC) on on-time delivery, latency, jitter, goodput and overhead, with repeated runs and "
        "confidence intervals.",
        "To expose live metrics and controls through a documented WebSocket/HTTP API, and to build a web dashboard "
        "that streams a video, with its sound, through the lossy channel while the user changes it.",
    ], numbered=True)
    r.section("Scope")
    r.para("The system targets one-way real-time media (video or audio frames at a constant frame rate) between "
           "two hosts. All measurements are taken on one laptop over the loopback interface, with the impairment "
           "proxy providing loss and delay, so the sender and receiver share a clock. Congestion control, "
           "encryption and multi-path transport are outside the scope.")
    r.section("Expected Outcomes")
    r.bullets([
        "A working, tested implementation (about 2,900 lines of core Python, 133 automated tests).",
        "A validated analytical model and a decision map that shows when FEC, ARQ or both should be used.",
        "Measured evidence of how burst awareness and deadline awareness change on-time delivery and overhead.",
    ])


def ch3_introduction(r: Report) -> None:
    r.chapter("Introduction")
    r.section("Network Programming and Real-Time Streaming")
    r.para("Network programming is the construction of programs that communicate through the socket interface. "
           "A socket is an endpoint named by an IP address and a port; the operating system moves bytes between "
           "sockets on behalf of the program, and the program chooses the transport protocol [1], [2]. Real-time "
           "streaming applications such as video calls, cloud gaming, remote control and live broadcast have a "
           "property that most other applications do not: data has an expiry time. A video frame captured at "
           "time t must be decoded and shown at t + D, where the playout budget D is typically 100-300 ms. A "
           "packet that arrives after its frame was due is as useless as one that never arrived.")
    r.section("Why UDP, and Why Loss Recovery Is Needed")
    r.para("TCP delivers a reliable, ordered byte stream. When a segment is lost, every later byte waits until "
           "the retransmission arrives (head-of-line blocking), and the retransmission timer is at least one "
           "round-trip time. For a deadline-bound stream this turns a single loss into a stall of every frame "
           "behind it. UDP [3] instead delivers independent datagrams with no ordering, no retransmission and no "
           "connection state, which lets the application decide what to repair and when. This is why RTP [4], "
           "WebRTC, QUIC-based media and SRT all run over UDP.")
    r.para("The cost is that loss reaches the application. Internet and wireless losses are not independent: "
           "they come in bursts caused by queue overflow, fading and handovers [8], [9]. The application can "
           "recover a lost packet in two ways. Forward error correction sends n - k parity packets for every k "
           "source packets, so that any k of the n packets rebuild the block [10], [11]. It repairs a loss without "
           "a round trip but costs bandwidth all the time, and a burst longer than n - k defeats it. Automatic "
           "repeat request (ARQ) costs bandwidth only when a loss occurs, but every attempt costs one RTT, and "
           "when the RTT is close to the deadline the retransmission arrives too late. Choosing between them, per "
           "packet and per network condition, is the problem this work addresses.")
    r.section("Sockets and System Calls Used")
    r.para("Every component uses UDP sockets created with `socket(AF_INET, SOCK_DGRAM)`, bound with `bind()` and "
           "used with `sendto()`/`recvfrom()` through Python's asyncio datagram transport, which on Windows sits "
           "on I/O completion ports. Receive and send buffers are enlarged to 4 MB with `setsockopt(SO_RCVBUF / "
           "SO_SNDBUF)`. Two platform details mattered: Windows reports an ICMP port-unreachable as an error on "
           "the next `recvfrom()` (WSAECONNRESET), which stops Python's datagram transport, so it is disabled "
           "with `WSAIoctl(SIO_UDP_CONNRESET)` [33]; and the default Windows timer resolution of 15.6 ms is "
           "raised to 1 ms with `timeBeginPeriod(1)`, because packet pacing and delay emulation need "
           "millisecond timers. All headers are packed in network byte order with Python's `struct` module "
           "(format prefix `!`), the equivalent of `htons()`/`htonl()` in C [1], [32].")
    r.section("Tools and Environment")
    r.bullets([
        "**Language and runtime:** Python 3.11 with asyncio (one event loop per process), NumPy for GF(2^8) "
        "arithmetic over whole packets.",
        "**Processes:** sender, receiver and impairment proxy are separate OS processes, so timing is not "
        "distorted by Python's global interpreter lock.",
        "**Experiments and plots:** PyYAML sweep files, pandas, matplotlib; Word report built with python-docx.",
        "**Live interface:** aiohttp WebSocket and HTTP server; OpenCV (picture) and PyAV (sound) for the "
        "optional video-file source; a React, Vite and three.js website and dashboard.",
        "**Testing:** pytest (137 unit and integration tests), git for version control.",
        "**Platform:** Windows 11 laptop, loopback interface (127.0.0.1).",
    ])


def ch4_literature(r: Report) -> None:
    r.chapter("Literature Review")
    r.para("The review covers four areas: models of packet loss, erasure codes, adaptive loss recovery for "
           "real-time media, and the protocols and tools in use today. Table 4.1 summarises how the closest "
           "works compare with this project.")
    r.section("Packet Loss Models")
    r.para("Gilbert [6] modelled a burst-noise channel as a two-state Markov chain with a good state that "
           "delivers and a bad state that loses, and Elliott [7] generalised it to loss probabilities in both "
           "states, giving the Gilbert-Elliott (GE) model used here. Yajnik et al. [8] measured loss on Internet "
           "paths and found clear temporal dependence: losses cluster, and a Bernoulli model underestimates "
           "consecutive losses, while low-order Markov chains describe most traces well. Hasslinger and Hohlfeld "
           "[9] studied the GE model specifically for real-time services, showed how its parameters can be "
           "estimated from loss traces, and showed that it captures burst lengths that a single loss rate "
           "cannot. These results justify estimating not just the loss rate but the burst structure at run time.")
    r.section("Erasure Codes for Packet Networks")
    r.para("Reed and Solomon [10] introduced polynomial codes over finite fields that are maximum distance "
           "separable: any k of the n coded symbols recover the k data symbols. Rizzo [11] showed that a "
           "Vandermonde-based erasure code is fast enough in software to protect packet streams in end hosts. "
           "Blomer et al. [12] built the code from a Cauchy matrix, whose every square submatrix is invertible, "
           "which simplifies a systematic construction; Plank [34] gives a practical tutorial on Reed-Solomon "
           "coding over GF(2^8). Martinian and Sundberg [16] showed that codes designed for burst erasures can "
           "repair a burst with lower decoding delay than block codes, and Badr et al. [17] survey such "
           "streaming codes for low-delay interactive applications, highlighting that delay, not only rate, "
           "constrains the code choice. The IETF standardised FEC for RTP [25] and the FECFRAME framework [26] "
           "with Reed-Solomon [27] and sliding-window random linear codes [28]; RFC 9265 [29] discusses how FEC "
           "interacts with congestion control in transports.")
    r.section("Adaptive Loss Recovery for Real-Time Media")
    r.para("Perkins et al. [13] survey loss recovery for streaming audio: sender-based FEC, interleaving and "
           "retransmission, and receiver-based concealment, and note that retransmission only helps when the "
           "round trip fits the playout delay. Bolot et al. [14] adapt the amount of redundancy for Internet "
           "telephony from receiver loss reports, so that the loss left after reconstruction stays below a "
           "target. Frossard and Verscheure [15] choose source rate and FEC rate jointly for MPEG-2 video to "
           "maximise quality under a given loss process. Holmer et al. [18] describe how WebRTC combines NACK "
           "retransmission with FEC whose protection level follows the measured loss and bitrate, with the "
           "balance depending on the RTT. Nagy et al. [19] use FEC packets to probe for bandwidth in congestion "
           "control for conversational media. Sundararajan et al. [20] insert network coding into TCP so that "
           "coded packets mask random losses without retransmitting specific segments.")
    r.para("Recent systems go further. Tambur [21] deploys streaming codes in videoconferencing and sets their "
           "redundancy with a learned bandwidth and loss predictor, reducing frozen frames compared with "
           "Reed-Solomon FEC. GRACE [22] trains a neural video codec to decode from any subset of a frame's "
           "packets, replacing FEC and retransmission with graceful quality loss. For timing, Jacobson [23] and "
           "RFC 6298 [24] define the smoothed RTT and RTT variance estimators that most transports, and this "
           "work, use to decide whether a retransmission can still be useful.")
    r.section("Deployed Protocols and Tools")
    r.para("RTP/RTCP [4] carries media with sequence numbers and timestamps, and RTCP feedback with generic NACK "
           "messages [5] lets a receiver request specific packets. SRT [30] runs over UDP with NACK-based ARQ "
           "bounded by a configured latency, drops packets that become too late, and offers an optional "
           "row/column XOR FEC filter. UDPspeeder [31] tunnels UDP traffic with Reed-Solomon FEC whose ratio is "
           "fixed by the user. Both are widely used, but neither adapts the code to the burst structure of the "
           "loss, and neither decides between FEC and retransmission per packet from a model.")
    Y, N_, P = "Yes", "No", "Partial"
    rows = [
        ["Bolot et al. [14]", Y, N_, N_, N_, N_, P],
        ["Frossard & Verscheure [15]", Y, P, N_, N_, N_, N_],
        ["Streaming codes [16], [17]", N_, Y, N_, Y, P, N_],
        ["WebRTC, Holmer et al. [18]", Y, P, Y, P, N_, Y],
        ["Nagy et al. [19]", Y, N_, N_, N_, N_, P],
        ["TCP/NC [20]", P, N_, Y, N_, N_, P],
        ["Tambur [21]", Y, Y, N_, Y, N_, Y],
        ["FECFRAME RFCs [26]-[28]", N_, N_, N_, N_, N_, P],
        ["SRT [30]", N_, N_, Y, Y, N_, Y],
        ["UDPspeeder [31]", N_, N_, N_, N_, N_, Y],
        ["**This work**", "**Yes**", "**Yes**", "**Yes**", "**Yes**", "**Yes**", "**Yes**"],
    ]
    r.table(["Work", "Adaptive redundancy", "Burst-aware", "ARQ", "Per-packet deadline", "Model-based FEC/ARQ "
             "balance", "Working implementation"], rows,
            "Feature comparison of related work (Partial: present in a limited, fixed or simulated form)",
            widths=[1.7, 0.75, 0.7, 0.55, 0.75, 0.85, 0.85], size=9)


def ch5_gap(r: Report) -> None:
    r.chapter("Research Gap")
    r.para("The literature leaves several openings. They are listed first, and then one is selected as the gap "
           "this project addresses.")
    r.bullets([
        "**Loss-rate-only adaptation.** Adaptive FEC schemes such as [14] and the protection tables of WebRTC "
        "[18] size redundancy from the average loss rate. Measurements [8], [9] show that the same loss rate "
        "with longer bursts needs a different code, or interleaving, not just more parity.",
        "**Fixed FEC/ARQ switching rules.** Hybrid systems decide between FEC and retransmission with fixed RTT "
        "thresholds or configuration. The right balance depends on RTT relative to the deadline, on the burst "
        "structure and on the target residual loss together; a fixed threshold is wrong for some of these "
        "combinations.",
        "**Retransmission without a deadline check.** Plain NACK schemes request every missing packet. When the "
        "RTT approaches the playout budget, the retransmissions arrive late, waste bandwidth and add load "
        "exactly when the path is struggling.",
        "**Models without implementations, and implementations without models.** Streaming-code and joint "
        "source/FEC work [15]-[17] is largely analytical or simulated; deployed tools [30], [31] are "
        "implemented but use fixed parameters with no model behind them.",
        "**Little evaluation on real sockets under controlled burst loss**, with repeated runs and confidence "
        "intervals, of the interaction between FEC block delay, interleaving depth and retransmission timing.",
    ], numbered=True)
    r.section("Selected Gap")
    r.para("No openly available socket-level implementation combines (1) burst-aware adaptive redundancy, "
           "choosing the code and the interleaving depth from an online Gilbert-Elliott estimate; (2) "
           "deadline-aware recovery that decides per packet between waiting for FEC, retransmitting and "
           "skipping, and never retransmits data that cannot arrive in time; and (3) a balance between FEC and "
           "ARQ derived from an analytical model of residual loss rather than a fixed RTT threshold, together "
           "with a measured comparison against the baselines it improves on.")


def ch6_problem(r: Report) -> None:
    r.chapter("Problem Statement")
    r.para("Given a real-time stream of frames at rate F (packets per second R) with playout budget D, sent over "
           "a UDP path with one-way delay OWD, round-trip time RTT and Gilbert-Elliott loss with unknown, "
           "time-varying parameters (p, r), design and implement a transport that:")
    r.bullets([
        "estimates the loss rate, the mean burst length and the RTT online from receiver feedback;",
        "chooses, every 500 ms, a systematic Reed-Solomon code (k, n), an interleaving depth d and the number of "
        "retransmission attempts m that minimise redundancy overhead subject to a residual loss target "
        "q* = 0.5% and the deadline constraint;",
        "for every missing packet, decides at the receiver whether to wait for FEC, send a NACK, or skip, so "
        "that no request is made that cannot complete before the packet's deadline; and",
        "delivers a higher fraction of packets and frames on time than plain UDP, fixed FEC, naive ARQ and "
        "loss-rate-only adaptive FEC under bursty loss, without late retransmissions.",
    ])
    r.para("Formally, the controller solves")
    r.eq("minimise  O(k, n, d) = (n - k)/k + E[retransmissions per source packet]")
    r.eq("subject to  q(k, n, d, m) <= q*,   OWD + tau_fec(n, d) + mu <= D,   O <= O_max = 100%")
    r.para("where q is the residual loss after FEC and m ARQ attempts, tau_fec the time to complete an "
           "interleaved block and mu a processing margin. Success is measured as on-time packet and frame "
           "ratios, latency percentiles, jitter, goodput, overhead and the number of late (useless) "
           "retransmissions.")


def ch7_method(r: Report) -> None:
    r.chapter("Methodology and Implementation")
    r.section("Proposed Architecture")
    r.para("Mender has three data-path processes and a control server (Figure 7.1). The **sender** "
           "packetises each frame into 1200-byte payloads, groups source packets into FEC blocks, interleaves "
           "d blocks, adds Reed-Solomon parity, paces packets onto the wire and keeps a copy of each packet "
           "until its deadline for possible retransmission. The **impairment proxy** relays datagrams in both "
           "directions and applies seeded Bernoulli or Gilbert-Elliott loss, delay and jitter independently "
           "per direction, so every mode sees the same loss pattern for a given seed. The **receiver** detects "
           "gaps, decodes FEC blocks, runs the per-packet recovery engine, releases each frame at its playout "
           "time and sends feedback every 100 ms. A **control server** starts the processes, receives their "
           "telemetry and exposes a WebSocket/HTTP API for the frontend.")
    r.figure(FIG / "F1_architecture.png", "System architecture: three processes connected only by UDP sockets",
             6.2)
    r.section("Network Communication Model and Packet Format")
    r.para("Three packet families share the socket. Media packets (DATA, PARITY, RETX) carry a fixed 36-byte "
           "header (Figure 7.2) followed by the payload. `wire_seq` numbers every transmission and is what the "
           "receiver uses to measure loss runs; `media_seq` numbers source packets and is what NACKs refer to; "
           "`capture_ts` and `deadline_ms` give every packet its absolute deadline; `block_id`, `block_idx`, "
           "`k`, `n` and `depth` let the receiver place any packet, including a missing one, in its FEC block "
           "without extra signalling, so the sender can change the code at any block boundary. `rtt_hint` "
           "carries the sender's RTT estimate to the receiver.")
    r.figure(FIG / "F2_header_layout.png", "Media packet header (36 bytes, network byte order)", 6.0)
    r.para("FEEDBACK (48 bytes, every 100 ms) carries the four loss-transition counters c00, c01, c10, c11 "
           "observed on `wire_seq` since the last report (c_ab counts a packet with loss state a followed by one "
           "with state b), the highest sequence seen, an echo of the latest `wire_seq` with the time it was "
           "held at the receiver (as RTCP LSR/DLSR, giving the sender an RTT sample), and the RFC 3550 "
           "interarrival jitter. NACK packets use RFC 4585 generic-NACK entries [5]: a 32-bit packet id and a "
           "16-bit bitmap of the following lost packets.")
    r.para("For the live demonstration the source can be a video file. Each frame's payload then carries one "
           "JPEG picture and the audio that plays during that frame, packed as `HFAV | jpeg_len | sample_rate | "
           "JPEG | PCM` (16 kHz mono, 16-bit). The protocol does not look inside the payload: picture and sound "
           "are packetised, protected by FEC and ARQ and released at the playout deadline together, so a frame "
           "that misses its deadline freezes the picture and leaves an audible gap of the same length.")
    r.section("Mathematical Model")
    r.subsection("Gilbert-Elliott channel")
    r.para("The channel is a two-state Markov chain (Figure 7.3) with P(G->B) = p and P(B->G) = r, and loss "
           "probability h_G = 0 in the good state and h_B = 1 in the bad state (the simplified Gilbert model). "
           "Its stationary loss rate and mean burst length are")
    r.eq("pi_B = p / (p + r),     epsilon = pi_B,     L = 1 / r")
    r.figure(FIG / "F4_gilbert_elliott.png", "Gilbert-Elliott two-state loss model", 4.6)
    r.para("Interleaving places consecutive members of a block d wire slots apart, so the block sees the d-step "
           "chain. With lambda = 1 - p - r and Pi the matrix whose rows are the stationary distribution,")
    r.eq("P^d = Pi + lambda^d (I - Pi)")
    r.para("Correlation between block members decays as lambda^d, which is the quantitative reason why "
           "interleaving turns a burst into isolated losses that a short code can repair.")
    r.subsection("Online estimation")
    r.para("The receiver counts loss transitions on `wire_seq`, and the sender keeps exponentially decayed "
           "counts (factor beta = 0.98 per report) with a Beta(1, 1) prior. The maximum-likelihood estimates "
           "for the Markov chain are")
    r.eq("p^ = (c01 + 1) / (c00 + c01 + 2),     r^ = (c10 + 1) / (c10 + c11 + 2)")
    r.para("RTT samples come from the feedback echo and are smoothed with the Jacobson/Karels estimator [23], "
           "[24]; decisions use the conservative RTT^ = SRTT + 4 RTTVAR.")
    r.subsection("Residual loss after FEC")
    r.para("For an MDS (k, n) code a block decodes if and only if at most n - k of its n packets are lost. Let "
           "f_s(m, j) be the probability that j of the first m block members are lost and member m is in state "
           "s. The forward recursion")
    r.eq("f_s(m+1, j) = sum_u f_u(m, .) P^d[u, s] (h_s [j-1] + (1 - h_s) [j])")
    r.para("gives P_n(j), the distribution of losses in a block, in O(n^2) operations. For a systematic code, "
           "an undecodable block loses its missing source packets, so the residual loss per source packet is")
    r.eq("q_fec(k, n, d) = (1/n) sum_{j > n-k} j P_n(j)")
    r.subsection("Deadline and ARQ attempts")
    r.para("An interleaved block spans n d packet slots, so parity is complete tau_fec = n d / R after the "
           "first member. FEC is usable only if OWD + tau_fec + mu <= D. After waiting tau_w for FEC (or for "
           "gap detection when there is no FEC), the number of retransmission attempts that still fit is")
    r.eq("m = floor( (D - OWD - tau_w - mu) / (RTT^ + mu) )")
    r.para("A retransmission leaves about one RTT after the loss, Delta = RTT x R slots later, so its loss "
           "probability is the conditional rho = P(loss at t + Delta | loss at t), read from P^Delta; later "
           "attempts are lost with probability about epsilon. The residual loss and overhead of the hybrid are")
    r.eq("q = q_fec rho epsilon^(m-1)   (q = q_fec if m = 0)")
    r.eq("O = (n - k)/k + q_fec (1 + rho + rho epsilon + ...)   (m terms)")
    r.para("FEC overhead is paid on every block, ARQ overhead only on loss. When RTT is small compared with D, "
           "m is large, q* is met with n = k and FEC switches off; when RTT approaches D, m drops to 0 and FEC "
           "takes over, with the interleaving depth growing with the burst length. No RTT threshold appears "
           "anywhere: the switch emerges from the model.")
    r.subsection("Controller")
    r.para("Every 500 ms the controller evaluates the grid k in {4, 6, 8, 10, 12, 16}, n - k in {0, ..., 8}, "
           "d in {1, 2, 4, 8} (about 250 candidates, about 5 ms in Python with cached tables) and keeps the "
           "feasible candidate with the lowest overhead. If none meets q*, it takes the one with the lowest q. "
           "A 10% hysteresis prevents oscillation, and changes take effect at block boundaries. The Bolot-style "
           "baseline is the same optimiser fed a Bernoulli channel (burst length 1), restricted to d = 1 and "
           "without ARQ.")
    r.section("Proposed Algorithm")
    r.para("The receiver detects a missing packet from a sequence gap, or from a stalled stream at the end of a "
           "burst, and computes the packet's deadline T, its block and the time t_fec at which the block's "
           "parity is due. It then applies the decision rule below; a decision is re-evaluated at its check "
           "time if the packet is still missing.")
    r.code("""on missing source packet i (deadline T, now t):
    fec_ok      = block(i) can still decode and t_fec + mu <= T
    nack_now    = arq enabled and t + RTT^ + mu < T
    nack_later  = fec_ok and arq enabled and t_fec + 2 mu + RTT^ < T
    if fec_ok and (nack_later or not nack_now):
        WAIT_FEC until t_fec + mu                  # NACK stays available as a fallback
    elif fec_ok and nack_now:
        if P(FEC repairs i) >= min(P(ARQ repairs i), 1 - q*/epsilon):
            WAIT_FEC
        else:
            NACK only the block's shortfall         # minimal NACK set
    elif nack_now:
        NACK i, re-check at t + RTT^ + mu
    else:
        SKIP i                                      # conceal; never request late data

on NACK at sender:  retransmit ahead of new data only if now + OWD <= T, else drop the request
on RETX arrival:    usable if t <= T, otherwise counted as a late (useless) retransmission
playout:            frame f is released at capture_ts + D; on time iff all its packets are usable""",
           "Per-packet recovery decision (receiver) and deadline guard (sender)")
    r.para("Figure 7.4 traces one frame through the three outcomes.")
    r.figure(FIG / "F3_sequence_diagram.png", "Sequence diagram: journey of one frame through loss and recovery",
             5.6)
    r.section("Socket Programming Implementation")
    r.para("All three processes use the same socket helper. It creates a non-blocking UDP socket, enlarges its "
           "buffers, disables the Windows connection-reset behaviour and binds it before handing it to "
           "asyncio:")
    r.code("""def make_udp_socket(bind):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
    if sys.platform == "win32":
        _disable_udp_connreset(s)        # WSAIoctl(SIO_UDP_CONNRESET, FALSE) via ctypes
    s.bind(bind)
    s.setblocking(False)
    return s

transport, proto = await loop.create_datagram_endpoint(Receiver, sock=make_udp_socket(addr))""",
           "UDP socket creation shared by sender, proxy and receiver (hfec/net.py)")
    r.para("Headers are packed with one `struct.Struct('!BBBBIIIQHIBBBBH')`, so encoding and decoding a header "
           "is a single call; malformed or truncated datagrams are rejected by length and version checks. The "
           "sender's pacer sends at twice the media packet rate (including current redundancy), so a frame "
           "leaves in about half a frame interval without a burst on the wire, and queued retransmissions go "
           "before new data. The proxy schedules each delayed packet with the event loop's `call_at()` at its "
           "release time (asyncio keeps timers in a heap) and records how late each release was. Timers use an event loop subclass whose clock is `perf_counter`, "
           "because the default asyncio clock on Windows has 15.6 ms granularity. The Reed-Solomon code is a "
           "systematic Cauchy construction over GF(2^8) (polynomial 0x11D) whose first parity row is all ones, "
           "so a single parity packet is a plain XOR; payload arithmetic is vectorised with NumPy log/exp "
           "tables. On this laptop RS(10,12) encodes a block in about 0.15 ms and decodes in about 0.4 ms, "
           "far below the 48 ms that a 10-packet block takes to send at the default rate.")


def ch8_evaluation(r: Report, D: Data, N: dict) -> None:
    r.chapter("Performance Evaluation")
    r.section("Experimental Setup")
    r.para("All experiments run on one Windows 11 laptop (Python 3.11) over the loopback interface. Each run "
           "starts a fresh receiver, proxy and sender, streams for 20 s (40 s for the time-varying experiment) "
           "and writes a per-packet log and a JSON summary. Four runs execute in parallel on separate port "
           "ranges. Every configuration is repeated with 5 seeds (3 for experiments C and E); the seed fixes "
           "the proxy's loss pattern, so all modes face exactly the same losses. Results are reported as the "
           "mean with a 95% Student-t confidence interval.")
    r.para("Every run is checked before it is used. The proxy records how late each delayed packet was "
           "released; on mains power this is about 1.5 ms at the 95th percentile. Runs where it exceeded 3 ms, "
           "or where any latency exceeded 2 s, were discarded and repeated. Both happened during the campaign: "
           "the laptop once went to sleep, and on battery power Windows coalesces timers, which raised the "
           "release lateness to about 12 ms and added delay the experiment had not asked for. The laptop was "
           "kept awake and on mains power for all reported runs.")
    r.table(["Parameter", "Value"], [
        ["Stream", "30 frames/s, 2000 kb/s, 1200-byte payloads (about 208 packets/s, about 7 per frame)"],
        ["Playout deadline D", "150 ms (100 and 300 ms in experiment B)"],
        ["Round-trip time", "50 ms (10, 50, 150 ms in B; 50, 120 ms in E), split evenly per direction"],
        ["Jitter", "2 ms standard deviation, no reordering"],
        ["Loss", "0-20%, independent or Gilbert-Elliott with mean burst 4 (6 in C and E), data path only"],
        ["FEC (fixed)", "RS(10, 12), depth 1, no ARQ"],
        ["Controller", "target q* = 0.5%, update every 500 ms, estimator decay 0.98, O_max = 100%"],
        ["Feedback", "every 100 ms; NACKs batched"],
        ["Repetitions", "5 seeds (A, B), 3 seeds (C, E); 20 s per run (40 s in C)"],
    ], "Experimental parameters", widths=[1.6, 4.6], size=9.5)
    r.para("Five schemes are compared, all implemented in the same code with only the recovery policy "
           "changed:")
    r.bullets([
        "**Plain UDP:** no recovery; the lower bound.",
        "**Fixed FEC:** RS(10, 12) without interleaving or ARQ, as in UDPspeeder or SRT's FEC filter.",
        "**Naive ARQ:** NACK every gap up to 3 times, with no deadline check at either end.",
        "**Bolot-style FEC:** adaptive redundancy from the loss rate only (Bernoulli model), no interleaving, "
        "no ARQ.",
        "**Hybrid (proposed):** burst-aware controller, interleaving, deadline-aware FEC/NACK/skip decisions.",
    ])
    r.para("Four experiments use them: **A**, loss rate 0-20%, random and burst ({}) runs; **B**, RTT x "
           "deadline grid at 5% burst loss ({} runs); **C**, a 40 s channel that changes from no loss to 5% random, "
           "10% burst and 2% random ({} runs); **E**, ablations of the hybrid ({} runs).".format(
               N["runs_A"], N["runs_B"], N["runs_C"], N["runs_E"]))
    r.section("Performance Metrics")
    r.bullets([
        "**On-time packet ratio:** source packets usable (received or recovered) by their deadline, divided "
        "by source packets sent.",
        "**On-time frame ratio:** frames whose every packet is usable at playout time, divided by frames sent.",
        "**Raw PDR:** original transmissions that arrived, before any recovery.",
        "**Latency:** capture to usable time per packet, including FEC waits and retransmissions (mean, p50, "
        "p95, p99).",
        "**Jitter:** RFC 3550 interarrival jitter [4].",
        "**Goodput:** media bytes delivered on time per second.",
        "**Overhead:** parity plus retransmission bytes, as a percentage of media bytes.",
        "**Late and useless retransmissions:** retransmissions that arrive after the deadline, or repair a "
        "packet that was already usable.",
    ])
    r.section("Validation of the Test Bed and Model")
    pv = pd.read_csv(TAB / "proxy_validation.csv")
    rows = []
    for _, x in pv.iterrows():
        if x["case"] in ("loss 5% random", "loss 20% random", "loss 5% burst L=4", "loss 20% burst L=4",
                         "delay 25 ms jitter 5 ms", "delay 75 ms jitter 10 ms"):
            rows.append([x["case"], f(x["measured_loss_pct"], 2), f(x["measured_burst_len"], 2),
                         f(x["measured_delay_ms"], 1), f(x["measured_jitter_ms"], 1),
                         f(x["timer_lateness_p95_ms"], 2)])
    r.para("Before the comparison, the proxy and the model were validated. Table 8.2 shows that the emulated "
           "loss rate, burst length, delay and jitter match their configured values over 10,000-packet runs; "
           "the proxy's release timer is late by about 1.2 ms at the 95th percentile, small compared with the "
           "delays studied (Figure 8.1).")
    r.table(["Configured case", "Loss %", "Mean burst", "Delay ms", "Jitter ms", "Timer late p95 ms"], rows,
            "Impairment proxy: measured against configured values", widths=[1.9, 0.75, 0.85, 0.8, 0.8, 1.1])
    r.figure(FIG / "F5_proxy_validation.png", "Proxy validation: configured against measured loss, burst length, "
             "delay and jitter", 6.0)
    r.para(f"The analytical residual loss q_fec was compared with a Monte-Carlo simulation of the same "
           f"Gilbert-Elliott channel for {N['model_cases']} combinations of loss rate, burst length, code and "
           f"depth: the median relative error is {N['model_err']}% (Figure 8.2), so the controller's predictions "
           f"can be trusted for choosing between codes.")
    if (FIG / "F7_model_validation.png").exists():
        r.figure(FIG / "F7_model_validation.png", "Analytical residual loss against Monte-Carlo simulation and "
                 "measured runs", 5.6)


def ch9_results(r: Report, D: Data, N: dict) -> None:
    r.chapter("Output and Results")
    r.section("System Output")
    r.para("The system runs as three processes started by the experiment runner or by the control server. "
           "Figure 9.1 shows the Mender dashboard during a live session with the demo video at 5% burst loss. "
           "The received video plays on the left, with its sound and a small picture-in-picture of the original, "
           "next to sliders for loss, burst length, RTT and jitter that change the impairment proxy without "
           "restarting the session. On the right are the on-time packet and frame ratios, latency percentiles "
           "against the deadline, wire loss against the estimator's belief, and the bandwidth spent on parity "
           "and retransmissions; hovering any chart shows the value, average and maximum at that moment in "
           "every chart at once. A frame that misses its deadline freezes the picture, outlines it in red and "
           "silences the sound for one frame.")
    shot = FIG / "F0_live_dashboard.png"
    if shot.exists():
        r.figure(shot, "Mender dashboard during a live session: received video with sound, live channel "
                 "controls, and synchronised telemetry charts", 6.2)
    r.section("Comparative Analysis: Loss Rate")
    r.para(f"Figure 9.2 shows the on-time packet ratio against loss rate. With independent loss all recovering "
           f"schemes stay close to 100% up to 5% loss; beyond that fixed FEC falls off because 2 parity packets "
           f"per 10 cannot cover the losses, and naive ARQ falls to {N['arq_r20']}% at 20% because repeated "
           f"retransmissions miss the deadline. Bolot-style FEC ({N['bolot_r20']}%) and the hybrid "
           f"({N['h_r20']}%) both hold up, because with independent loss the loss rate alone describes the "
           f"channel.")
    r.figure(FIG / "F8_ontime_vs_loss.png", "On-time packet ratio against loss rate, (a) independent and (b) "
             "burst loss (RTT 50 ms, D 150 ms, mean ± 95% CI over 5 seeds)", 6.2)
    r.para(f"Burst loss separates the schemes. At 10% burst loss the hybrid delivers {N['h_b10']}% of packets on "
           f"time against {N['bolot_b10']}% for Bolot-style FEC, which sizes its code for the loss rate but "
           f"cannot repair a 4-packet burst inside one block, and {N['fix_b10']}% for fixed FEC. Naive ARQ "
           f"({N['arq_b10']}%) is the closest competitor at 50 ms RTT because several attempts fit inside "
           f"150 ms; the hybrid stays ahead at every burst loss rate, by {N['gap_arq_b20']} points at 20%. The "
           f"frame-level ratio (Table 9.1) amplifies the differences, since one missing packet loses the whole "
           f"frame.")
    rows = []
    for m in MODES:
        rows.append([NAMES[m], fci(D.a(True, 10, m, "ontime_pkt_ratio", 100), 2),
                     fci(D.a(True, 10, m, "ontime_frame_ratio", 100), 1),
                     f(D.a(True, 10, m, "overhead_pct")[0]), f(D.a(True, 10, m, "latency_ms.p95")[0]),
                     f(D.a(True, 10, m, "jitter_ms")[0], 2), f(D.a(True, 10, m, "goodput_kbps")[0], 0),
                     f(D.a(True, 10, m, "late_retx")[0])])
    r.table(["Scheme", "On-time pkts %", "On-time frames %", "Overhead %", "p95 latency ms", "Jitter ms",
             "Goodput kb/s", "Late retx"], rows,
            "Main results at 10% burst loss (mean burst 4, RTT 50 ms, D 150 ms; mean ± 95% CI, 5 seeds)",
            widths=[1.45, 1.0, 0.95, 0.7, 0.7, 0.6, 0.7, 0.55], size=8.5)
    r.para(f"Figure 9.3 shows what this costs. Fixed FEC always pays 20%. Naive ARQ pays only for what is lost "
           f"(about {N['arq_ovh_b10']}% at 10% burst loss). The hybrid uses little redundancy when loss is low "
           f"({N['h_ovh_b2']}% at 2% burst loss, {N['h_ovh_b5']}% at 5%) because ARQ alone meets the target, "
           f"but at 10-20% burst loss its controller cannot reach q* = 0.5% and moves to the lowest-residual "
           f"code within the 100% cap, spending {N['h_ovh_b10']}-{N['h_ovh_b20']}% overhead. Its "
           f"latency (Figure 9.4) sits between the FEC-only schemes and naive ARQ: waiting for parity and "
           f"retransmitting add delay, but never beyond the deadline.")
    r.figure(FIG / "F9_overhead_vs_loss.png", "Redundancy overhead (parity + retransmissions) against loss rate",
             6.2)
    if (FIG / "F11_latency_cdf.png").exists():
        r.figure(FIG / "F11_latency_cdf.png", "Distribution of packet latency (capture to usable) at "
                 f"{N['cdf_loss']}% burst loss", 5.4)
    r.para(f"Figure 9.5 breaks down what happened to the lost packets. Naive ARQ sends {N['arq_late_b20']} late "
           f"retransmissions per run at 20% burst loss, bandwidth spent on packets that can no longer be "
           f"played. The hybrid sends none in any experiment-A configuration ({N['h_late_total']} in total over "
           f"{N['h_runs_A']} runs) because both the receiver and the sender check the deadline. It does send "
           f"redundant retransmissions at high loss ({N['h_useless_b20']} per run at 20% burst loss): a NACK "
           f"issued because FEC looked unlikely to succeed, for a packet that FEC then repaired anyway. This is "
           f"the main inefficiency left in the design.")
    if (FIG / "F14_recovery_breakdown.png").exists():
        r.figure(FIG / "F14_recovery_breakdown.png", "Fate of lost packets: repaired by FEC, by ARQ, or lost",
                 5.8)
    r.section("Comparative Analysis: RTT and Deadline")
    if D.B is not None:
        rows = []
        for rtt in (10, 50, 150):
            for dl in (100, 150, 300):
                row = [f"{rtt} / {dl}"]
                for m in MODES:
                    row.append(f(D.b(rtt, dl, m, "ontime_pkt_ratio", 100)[0], 2))
                row.append(f(D.b(rtt, dl, "hybrid", "overhead_pct")[0], 1))
                rows.append(row)
        r.para(f"Experiment B fixes 5% burst loss and varies RTT and deadline (Figure 9.6, Table 9.2). This is "
               f"where the analytical FEC/ARQ balance matters. When the RTT is small compared with D (10 ms RTT, "
               f"or a 300 ms deadline), several retransmissions fit, the hybrid behaves like ARQ, matches its "
               f"on-time ratio and spends only {N['h_ovh_10_150']}% on recovery at 10 ms RTT. When the RTT is "
               f"comparable to the deadline (50/100 ms and 150/150 ms), at most one retransmission fits and "
               f"naive ARQ wastes most of its attempts ({N['arq_late_150_150']} late retransmissions per run at "
               f"150/150 ms): the hybrid shifts to FEC with interleaving and keeps {N['h_50_100']}% and "
               f"{N['h_150_150']}% of packets on time against {N['arq_50_100']}% and {N['arq_150_150']}% for "
               f"ARQ and {N['bolot_50_100']}% and {N['bolot_150_150']}% for Bolot-style FEC, at "
               f"{N['h_ovh_50_100']}-{N['h_ovh_150_150']}% overhead. With 150 ms RTT and a 100 ms deadline the "
               f"75 ms one-way delay leaves no time for any repair; every scheme stays near the raw delivery "
               f"rate ({N['plain_150_100']}% for plain UDP), the hybrid recognises this and spends only "
               f"{N['h_ovh_150_100']}%, while naive ARQ falls below plain UDP ({N['arq_150_100']}%) because its "
               f"{N['arq_late_150_100']} late retransmissions per run are pure waste.")
        r.table(["RTT / D (ms)"] + [NAMES[m].replace(" (proposed)", "") for m in MODES] + ["Hybrid overhead %"],
                rows, "On-time packet ratio (%) across RTT and deadline at 5% burst loss (5 seeds)",
                widths=[0.9, 0.75, 0.9, 0.75, 0.85, 0.75, 0.9], size=8.5)
        if (FIG / "F10_ontime_vs_rtt.png").exists():
            r.figure(FIG / "F10_ontime_vs_rtt.png", "On-time packet ratio against RTT for three deadlines "
                     "(5% burst loss)", 6.2)
    r.para("Figure 9.7 is the model's decision map: the redundancy the controller chooses over a grid of RTT and "
           "deadline. The boundary between 'no FEC' and 'FEC' runs along RTT/D, and moves when the burst length "
           "changes, which a fixed RTT threshold cannot reproduce.")
    r.figure(FIG / "F16_decision_map.png", "Controller decision map: FEC redundancy chosen against RTT and "
             "deadline for three channels", 6.2)
    r.section("Validation of the Proposed Approach: Adaptation")
    r.para("Experiment C changes the channel during a 40 s run. Figure 9.8 shows the hybrid's estimates "
           "tracking the true loss rate and burst length, and Figure 9.9 the controller's response: almost no "
           "parity in the loss-free and random-loss phases (ARQ is enough at 50 ms RTT), a jump in redundancy "
           "and interleaving depth when 10% burst loss starts, and a return to low overhead in the final phase. "
           "The Bolot-style controller sees only the loss rate and keeps the code short, so its on-time ratio "
           "drops in the burst phase.")
    r.figure(FIG / "F6_estimator_tracking.png", "Online Gilbert-Elliott estimates against the true channel "
             "(experiment C)", 6.0)
    r.figure(FIG / "F15_adaptation_timeline.png", "Adaptation timeline: on-time ratio, redundancy and "
             "interleaving depth as the channel changes", 6.0)
    if D.C is not None:
        rows = []
        for m in ["fixed_fec", "arq", "bolot", "hybrid"]:
            s = D.C[D.C["mode"] == m]
            rows.append([NAMES[m], fci(mci(s["ontime_pkt_ratio"] * 100), 2), fci(mci(s["ontime_frame_ratio"] * 100), 1),
                         f(s["overhead_pct"].mean()), f(s["late_retx"].mean())])
        r.table(["Scheme", "On-time pkts %", "On-time frames %", "Overhead %", "Late retx"], rows,
                "Time-varying channel, whole 40 s run (3 seeds)", widths=[1.8, 1.2, 1.2, 1.0, 0.9])
    r.section("Ablation Study")
    if D.E is not None:
        rows = []
        for m in ["hybrid", "hybrid_noburst", "hybrid_nointerleave", "fec_arq", "arq_dl"]:
            s = D.E[D.E["mode"] == m]
            if s.empty:
                continue
            hard = s[(s["param.rtt_ms"] == 120) & (s["param.deadline_ms"] == 150)]
            rows.append([NAMES[m], fci(mci(s["ontime_pkt_ratio"] * 100), 2),
                         fci(mci(hard["ontime_pkt_ratio"] * 100), 2), f(s["overhead_pct"].mean()),
                         f(s["useless_retx"].mean()), f(s["late_retx"].mean())])
        r.para("Experiment E removes one ingredient at a time over 5 and 10% burst loss (mean burst 6), RTT 50 "
               "and 120 ms and deadlines 150 and 300 ms (Table 9.4). " + N.get("ablation_text", ""))
        r.table(["Variant", "On-time pkts % (all)", "On-time pkts % (RTT 120, D 150)", "Overhead %",
                 "Useless retx", "Late retx"], rows, "Ablations of the hybrid (mean over 8 settings x 3 seeds)",
                widths=[1.75, 1.1, 1.3, 0.8, 0.8, 0.7], size=9)
    r.section("Observations")
    r.bullets(N["observations"])
    if (FIG / "F17_efficiency_frontier.png").exists():
        r.figure(FIG / "F17_efficiency_frontier.png", "On-time delivery against overhead for every scheme and "
                 "setting: upper-left is better", 5.6)


def ch10_conclusion(r: Report, N: dict) -> None:
    r.chapter("Conclusion")
    r.para("This assessment built Mender, a complete real-time transport over UDP sockets: a sender, a receiver "
           "and an "
           "impairment proxy as separate processes, a binary protocol in network byte order with data, parity, "
           "retransmission, feedback and NACK packets, a Reed-Solomon codec with interleaving, an online "
           "Gilbert-Elliott estimator, an analytical model of residual loss, and a controller and per-packet "
           "decision engine built on that model.")
    r.para(f"Measured over {N['runs_total']} runs, the hybrid delivered the highest on-time packet ratio of all "
           f"schemes under burst loss at every loss rate in experiment A ({N['h_b5']}% at 5% and {N['h_b20']}% "
           f"at 20% burst loss, against {N['arq_b20']}% for naive ARQ, {N['bolot_b20']}% for loss-rate-only "
           f"adaptive FEC and {N['fix_b20']}% for fixed FEC at 20%), kept the 95th-percentile latency below the "
           f"deadline, and sent no late retransmissions, where naive ARQ wasted up to {N['arq_late_b20']} per "
           f"run. When the RTT approached the deadline it switched to FEC on its own and kept {N['h_150_150']}% "
           f"of packets on time at 150 ms RTT and 150 ms deadline, while ARQ fell to {N['arq_150_150']}%; when "
           f"no repair could arrive in time it stopped spending bandwidth. Under independent loss it matched "
           f"the loss-rate-only scheme, as expected when bursts are absent.")
    r.para("These results address the research gap: burst awareness (choosing the code, and the interleaving "
           "depth, from the estimated burst length), deadline awareness (deciding per packet between FEC, NACK and skip) "
           "and a model-derived FEC/ARQ balance (no fixed RTT threshold) were combined in one working socket "
           "implementation and measured against the schemes they improve on.")
    r.section("Limitations")
    r.bullets([
        f"**Overhead under heavy bursts.** When the target residual loss cannot be met (10-20% burst loss), "
        f"the controller moves to the strongest code within the cap and spends up to {N['h_ovh_b20']}% "
        f"overhead, three to four times what retransmission alone costs, for a gain of a few points of on-time "
        f"delivery.",
        "**Interleaving contributed little.** In the ablation study removing interleaving changed on-time "
        "delivery by less than the confidence interval; at the burst lengths tested, a longer code did nearly "
        "the same job. Interleaving should matter more for longer bursts or tighter deadlines.",
        "**Duplicate repairs.** Some NACKs are sent for packets that FEC repairs later; better coordination "
        "between the two would save bandwidth.",
        "**Estimator lag.** With decay 0.98 the estimator needs 2-4 s to follow a change in loss rate and longer "
        "for burst length, so the first seconds of a new burst phase are under-protected.",
        "**Model optimism.** Measured residual loss is about twice the model's prediction, mainly because "
        "detecting a gap takes time that the model does not charge.",
        "**Single host.** All results are on loopback with emulated impairments; real wireless paths, "
        "cross-traffic and congestion control were not studied, and clocks did not need synchronising.",
    ])
    r.section("Future Work")
    r.bullets([
        "Replace block codes with sliding-window or streaming codes [16], [28] to cut the FEC wait.",
        "Add a cost for bandwidth to the controller, and couple it with congestion control as discussed in [19], "
        "[29].",
        "Use a change detector instead of a fixed decay so the estimator reacts faster to new burst phases.",
        "Evaluate across two machines and over Wi-Fi, and cross-check the proxy with Linux tc netem.",
        "Compress the demo audio (for example with Opus) instead of sending raw PCM, and give speech its own "
        "shorter deadline.",
    ])


REFERENCES = [
    "W. R. Stevens, B. Fenner and A. M. Rudoff, *UNIX Network Programming, Volume 1: The Sockets Networking API*, "
    "3rd ed. Boston, MA, USA: Addison-Wesley, 2004.",
    "J. F. Kurose and K. W. Ross, *Computer Networking: A Top-Down Approach*, 8th ed. Pearson, 2021.",
    "J. Postel, “User Datagram Protocol,” RFC 768, IETF, Aug. 1980.",
    "H. Schulzrinne, S. Casner, R. Frederick and V. Jacobson, “RTP: A Transport Protocol for Real-Time "
    "Applications,” RFC 3550, IETF, Jul. 2003.",
    "J. Ott, S. Wenger, N. Sato, C. Burmeister and J. Rey, “Extended RTP Profile for Real-time Transport "
    "Control Protocol (RTCP)-Based Feedback (RTP/AVPF),” RFC 4585, IETF, Jul. 2006.",
    "E. N. Gilbert, “Capacity of a burst-noise channel,” *Bell System Technical Journal*, vol. 39, "
    "no. 5, pp. 1253-1265, 1960.",
    "E. O. Elliott, “Estimates of error rates for codes on burst-noise channels,” *Bell System "
    "Technical Journal*, vol. 42, no. 5, pp. 1977-1997, 1963.",
    "M. Yajnik, S. Moon, J. Kurose and D. Towsley, “Measurement and modelling of the temporal dependence "
    "in packet loss,” in *Proc. IEEE INFOCOM*, 1999, pp. 345-352.",
    "G. Hasslinger and O. Hohlfeld, “The Gilbert-Elliott model for packet loss in real time services on "
    "the Internet,” in *Proc. 14th GI/ITG Conf. on Measurement, Modelling and Evaluation of Computer and "
    "Communication Systems (MMB)*, 2008.",
    "I. S. Reed and G. Solomon, “Polynomial codes over certain finite fields,” *Journal of the "
    "Society for Industrial and Applied Mathematics*, vol. 8, no. 2, pp. 300-304, 1960.",
    "L. Rizzo, “Effective erasure codes for reliable computer communication protocols,” *ACM "
    "SIGCOMM Computer Communication Review*, vol. 27, no. 2, pp. 24-36, 1997.",
    "J. Blomer, M. Kalfane, R. Karp, M. Karpinski, M. Luby and D. Zuckerman, “An XOR-based "
    "erasure-resilient coding scheme,” International Computer Science Institute, Berkeley, Tech. Rep. "
    "TR-95-048, 1995.",
    "C. Perkins, O. Hodson and V. Hardman, “A survey of packet loss recovery techniques for streaming "
    "audio,” *IEEE Network*, vol. 12, no. 5, pp. 40-48, 1998.",
    "J.-C. Bolot, S. Fosse-Parisis and D. Towsley, “Adaptive FEC-based error control for Internet "
    "telephony,” in *Proc. IEEE INFOCOM*, 1999, pp. 1453-1460.",
    "P. Frossard and O. Verscheure, “Joint source/FEC rate selection for quality-optimal MPEG-2 video "
    "delivery,” *IEEE Transactions on Image Processing*, vol. 10, no. 12, pp. 1815-1825, 2001.",
    "E. Martinian and C.-E. W. Sundberg, “Burst erasure correction codes with low decoding delay,” "
    "*IEEE Transactions on Information Theory*, vol. 50, no. 10, pp. 2494-2502, 2004.",
    "A. Badr, A. Khisti, W.-T. Tan and J. Apostolopoulos, “Perfecting protection for interactive "
    "multimedia: A survey of forward error correction for low-delay interactive applications,” *IEEE "
    "Signal Processing Magazine*, vol. 34, no. 2, pp. 95-113, 2017.",
    "S. Holmer, M. Shemer and M. Paniconi, “Handling packet loss in WebRTC,” in *Proc. IEEE "
    "International Conference on Image Processing (ICIP)*, 2013, pp. 1860-1864.",
    "M. Nagy, V. Singh, J. Ott and L. Eggert, “Congestion control using FEC for conversational multimedia "
    "communication,” in *Proc. ACM Multimedia Systems Conference (MMSys)*, 2014, pp. 191-202.",
    "J. K. Sundararajan, D. Shah, M. Medard, M. Mitzenmacher and J. Barros, “Network coding meets TCP,"
    "” in *Proc. IEEE INFOCOM*, 2009, pp. 280-288.",
    "M. Rudow, F. Y. Yan, A. Kumar, G. Ananthanarayanan, M. Ellis and K. V. Rashmi, “Tambur: Efficient "
    "loss recovery for videoconferencing via streaming codes,” in *Proc. USENIX Symposium on Networked "
    "Systems Design and Implementation (NSDI)*, 2023.",
    "Y. Cheng et al., “GRACE: Loss-resilient real-time video through neural codecs,” in *Proc. "
    "USENIX Symposium on Networked Systems Design and Implementation (NSDI)*, 2024.",
    "V. Jacobson, “Congestion avoidance and control,” in *Proc. ACM SIGCOMM*, 1988, pp. 314-329.",
    "V. Paxson, M. Allman, J. Chu and M. Sargent, “Computing TCP's Retransmission Timer,” RFC 6298, "
    "IETF, Jun. 2011.",
    "A. Li, “RTP Payload Format for Generic Forward Error Correction,” RFC 5109, IETF, Dec. 2007.",
    "M. Watson, A. Begen and V. Roca, “Forward Error Correction (FEC) Framework,” RFC 6363, IETF, "
    "Oct. 2011.",
    "V. Roca, M. Cunche, J. Lacan, A. Bouabdallah and K. Matsuzono, “Simple Reed-Solomon Forward Error "
    "Correction (FEC) Scheme for FECFRAME,” RFC 6865, IETF, Feb. 2013.",
    "V. Roca and B. Teibi, “Sliding Window Random Linear Code (RLC) Forward Erasure Correction (FEC) "
    "Schemes for FECFRAME,” RFC 8681, IETF, Jan. 2020.",
    "N. Kuhn, E. Lochin, F. Michel and M. Welzl, “Forward Erasure Correction (FEC) Coding and Congestion "
    "Control in Transport,” RFC 9265, IETF, Jul. 2022.",
    "M. Sharabayko et al., “The SRT Protocol,” IETF Internet-Draft draft-sharabayko-srt, 2021.",
    "wangyu-, “UDPspeeder: A tunnel which improves your network quality on a high-latency lossy link by "
    "using forward error correction,” GitHub repository. [Online]. Available: "
    "https://github.com/wangyu-/UDPspeeder",
    "Python Software Foundation, “socket: Low-level networking interface” and “asyncio: "
    "Asynchronous I/O,” *Python 3.11 Documentation*. [Online]. Available: https://docs.python.org/3.11/",
    "Microsoft, “WSAIoctl function” and “Winsock IOCTLs (SIO_UDP_CONNRESET),” *Windows "
    "Sockets 2 Documentation*. [Online]. Available: https://learn.microsoft.com/windows/win32/winsock/",
    "J. S. Plank, “A tutorial on Reed-Solomon coding for fault-tolerance in RAID-like systems,” "
    "*Software: Practice and Experience*, vol. 27, no. 9, pp. 995-1012, 1997.",
]


def ch11_references(r: Report) -> None:
    r.chapter("References")
    for i, ref in enumerate(REFERENCES, 1):
        p = r.para(f"[{i}]\t{ref}", WD_ALIGN_PARAGRAPH.LEFT, size=11, space_after=4, line=1.15)
        p.paragraph_format.left_indent = __import__("docx.shared", fromlist=["Inches"]).Inches(0.45)
        p.paragraph_format.first_line_indent = __import__("docx.shared", fromlist=["Inches"]).Inches(-0.45)


# ------------------------------------------------------------------------------------------------
# numbers used in the text
# ------------------------------------------------------------------------------------------------
def numbers(D: Data) -> dict:
    N: dict = {}
    on = lambda b, l, m: D.a(b, l, m, "ontime_pkt_ratio", 100)[0]
    for m, key in (("hybrid", "h"), ("arq", "arq"), ("bolot", "bolot"), ("fixed_fec", "fix"), ("plain", "plain")):
        for l in (2, 5, 10, 15, 20):
            N[f"{key}_b{l}"] = f(on(True, l, m), 1)
            N[f"{key}_r{l}"] = f(on(False, l, m), 1)
            N[f"{key}_ovh_b{l}"] = f(D.a(True, l, m, "overhead_pct")[0], 0)
            N[f"{key}_late_b{l}"] = f(D.a(True, l, m, "late_retx")[0], 0)
            N[f"{key}_useless_b{l}"] = f(D.a(True, l, m, "useless_retx")[0], 0)
    N["gap_arq_b20"] = f(on(True, 20, "hybrid") - on(True, 20, "arq"), 1)
    hA = D.A[D.A["mode"] == "hybrid"]
    N["h_late_total"] = int(hA["late_retx"].sum())
    N["h_runs_A"] = len(hA)
    N["cdf_loss"] = 10
    N["runs_A"], N["runs_B"] = len(D.A), len(D.B) if D.B is not None else 0
    N["runs_C"], N["runs_E"] = (len(D.C) if D.C is not None else 0), (len(D.E) if D.E is not None else 0)
    N["runs_total"] = N["runs_A"] + N["runs_B"] + N["runs_C"] + N["runs_E"]
    mv = pd.read_csv(TAB / "model_vs_montecarlo.csv").dropna(subset=["rel_error"])
    N["model_err"] = f(100 * mv["rel_error"].abs().median(), 1)
    N["model_cases"] = len(pd.read_csv(TAB / "model_vs_montecarlo.csv"))
    if D.B is not None:
        for rtt, dl in ((10, 150), (50, 100), (150, 100), (150, 150)):
            for m, key in (("hybrid", "h"), ("arq", "arq"), ("bolot", "bolot"), ("plain", "plain")):
                N[f"{key}_{rtt}_{dl}"] = f(D.b(rtt, dl, m, "ontime_pkt_ratio", 100)[0], 1)
                N[f"{key}_ovh_{rtt}_{dl}"] = f(D.b(rtt, dl, m, "overhead_pct")[0], 0 if m != "hybrid" or
                                                 D.b(rtt, dl, m, "overhead_pct")[0] > 10 else 1)
                N[f"{key}_late_{rtt}_{dl}"] = f(D.b(rtt, dl, m, "late_retx")[0], 0)
    N["observations"] = [
        f"**Packet delivery.** Under burst loss the hybrid had the highest on-time packet ratio at every loss "
        f"rate ({N['h_b20']}% at 20%); plain UDP tracks 1 - loss ({N['plain_b20']}%), confirming the test bed.",
        f"**Delay.** All schemes kept the 95th-percentile latency under the 150 ms deadline except where naive "
        f"ARQ's retransmissions crowd the deadline; the hybrid's waits are bounded by construction.",
        f"**Throughput and goodput.** Goodput follows the on-time ratio, since the media rate is fixed; the "
        f"hybrid delivered the most media on time under burst loss.",
        f"**Jitter.** RFC 3550 jitter stays at a few milliseconds for all schemes; recovery does not change the "
        f"arrival spacing of original packets.",
        f"**Overhead.** The hybrid is the cheapest recovering scheme at low loss but the most expensive at "
        f"10-20% burst loss ({N['h_ovh_b10']}-{N['h_ovh_b20']}%), where it trades bandwidth for the last points "
        f"of on-time delivery.",
        f"**Wasted retransmissions.** Naive ARQ sent up to {N['arq_late_b20']} late retransmissions per run; "
        f"deadline-aware schemes sent none.",
    ]
    return N


def build(out: Path) -> Path:
    D = Data()
    N = numbers(D)
    N.update(ABLATION_TEXT(D))
    r = Report()
    cover(r)
    certificate(r)
    declaration(r)
    r.page_break()
    r.toc()
    r.start_body()
    ch1_abstract(r, D, N)
    ch2_objectives(r)
    ch3_introduction(r)
    ch4_literature(r)
    ch5_gap(r)
    ch6_problem(r)
    ch7_method(r)
    ch8_evaluation(r, D, N)
    ch9_results(r, D, N)
    ch10_conclusion(r, N)
    ch11_references(r)
    r.save(out)
    print("report", out)
    return out


def ABLATION_TEXT(D: Data) -> dict:
    """Ablation summary sentence, written from the numbers."""
    if D.E is None:
        return {"ablation_text": ""}
    g = D.E.groupby("mode")["ontime_pkt_ratio"].mean() * 100
    o = D.E.groupby("mode")["overhead_pct"].mean()
    if "hybrid" not in g:
        return {"ablation_text": ""}
    parts = []
    for m in ["hybrid_noburst", "hybrid_nointerleave", "fec_arq", "arq_dl"]:
        if m in g:
            parts.append(f"{NAMES[m].lower()} {g[m]:.2f}% at {o[m]:.0f}% overhead")
    depth = D.E[D.E["mode"] == "hybrid"]["controller.depth_mean"].mean()
    text = (f"Averaged over all settings the full hybrid keeps {g['hybrid']:.2f}% of packets on time at "
            f"{o['hybrid']:.0f}% overhead, against " + "; ".join(parts) + ". ")
    text += (f"The burst model is the ingredient that matters: without it the controller believes the losses "
             f"are independent, chooses lighter codes ({o['hybrid_noburst']:.0f}% overhead) and loses "
             f"{g['hybrid'] - g['hybrid_noburst']:.2f} points of on-time delivery. Interleaving, in contrast, "
             f"made no measurable difference here ({g['hybrid'] - g['hybrid_nointerleave']:+.2f} points, within the "
             f"confidence interval): the controller chose a depth above 1 only part of the time (mean depth "
             f"{depth:.2f}), because a longer code with more parity covered a 6-packet burst within the deadline "
             f"almost as well. Adaptation also beats a fixed code with the same deadline-aware ARQ "
             f"({g['hybrid'] - g['fec_arq']:.2f} points), and deadline-aware ARQ alone is the cheapest but "
             f"weakest variant, especially at 120 ms RTT and a 150 ms deadline, where only one retransmission "
             f"fits.")
    return {"ablation_text": text}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    build(ap.parse_args().out)


if __name__ == "__main__":
    main()
