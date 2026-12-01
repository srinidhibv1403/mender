"""Build the team's presentation plan and speaker guide (Word): who presents what, which screen to show,
what to say and how to explain it, with screenshots of the Mender website and dashboard.

    python -m report.build_presentation        # -> final docs/Mender_Presentation_Guide.docx
    powershell -ExecutionPolicy Bypass -File report\\finalize_word.ps1 "final docs\\Mender_Presentation_Guide.docx"

Screenshots live in report/presentation/shots (website and dashboard) and report/figures (report figures).
Numbers come from the same experiment summaries as the report, so the speakers and the report agree.
"""

from __future__ import annotations

from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH

from report.build_report import GUIDE, PROJECT, TEAM, TITLE, COURSE, DATE, Data, numbers
from report.docx_kit import Report

ROOT = Path(__file__).resolve().parent.parent
SHOT = ROOT / "report" / "presentation" / "shots"
FIG = ROOT / "report" / "figures"
OUT = ROOT / "final docs" / "Mender_Presentation_Guide.docx"

SHASHANK, SOHAN, SRINIDHI, SRUJAN = (n for n, _ in TEAM)
SITE = "http://127.0.0.1:5173"


def screen(r: Report, img: Path, caption: str, show: str, say: list[str], how: list[str], width: float = 6.2) -> None:
    """One screen of a part: the screenshot, where it is, what to say, and how to explain it."""
    r.figure(img, caption, width)
    r.para(f"**Where:** {show}", WD_ALIGN_PARAGRAPH.LEFT)
    r.para("**What to say**", WD_ALIGN_PARAGRAPH.LEFT, keep=True, space_after=2)
    r.bullets(say)
    r.para("**How to explain it**", WD_ALIGN_PARAGRAPH.LEFT, keep=True, space_after=2)
    r.bullets(how)


def qa(r: Report, items: list[tuple[str, str]]) -> None:
    for q, a in items:
        r.para(f"**Q. {q}**", WD_ALIGN_PARAGRAPH.LEFT, keep=True, space_after=2)
        r.para(a, space_after=8)


# ------------------------------------------------------------------------------------------------
def front(r: Report) -> None:
    C = WD_ALIGN_PARAGRAPH.CENTER
    r.para("B.M.S. COLLEGE OF ENGINEERING", C, size=16, bold=True, space_after=0)
    r.para("Department of Computer Science and Engineering", C, size=12, space_after=0)
    r.para(f"{COURSE[1]} ({COURSE[0]}) · Alternate Assessment", C, size=12, space_after=36)
    r.para(PROJECT.upper(), C, size=30, bold=True, space_after=4)
    r.para(TITLE, C, size=14, bold=True, space_after=24, line=1.2)
    r.para("Presentation Plan and Speaker Guide", C, size=18, bold=True, space_after=30)
    r.table(["Presenter", "USN", "Part", "Time"], [
        [SHASHANK, TEAM[0][1], "1. Introduction · 4. Live demonstration", "3 + 6 min"],
        [SOHAN, TEAM[1][1], "2. How a frame travels: protocol, proxy and FEC", "5 min"],
        [SRINIDHI, TEAM[2][1], "3. The brain: burst model, estimator, controller, decisions", "5 min"],
        [SRUJAN, TEAM[3][1], "5. Results, conclusion and future work", "5 min"],
    ], "Presenters and their parts (about 24 minutes, then questions)", widths=[1.9, 1.05, 2.6, 0.75], size=10)
    # the cover table is not a numbered table: drop the "Table 0.1:" label from its caption
    cap = next(p for p in reversed(r.doc.paragraphs) if p.style.name == "Caption")
    cap.runs[0].text = ""
    r.tab_no = 0
    r.para("", space_after=18)
    r.para("Guide", C, size=12, space_after=0)
    r.para(GUIDE[0], C, size=13, bold=True, space_after=0)
    r.para(GUIDE[1], C, size=12, space_after=18)
    r.para(DATE, C, size=12)


def overview(r: Report, N: dict) -> None:
    r.chapter("How the Presentation Works")
    r.section("The project in one paragraph")
    r.para(f"Live video and sound must arrive before a deadline, about 150 ms after capture, or they are useless. "
           f"UDP is fast but loses packets, often several in a row. There are two ways to repair a loss: send "
           f"parity in advance (FEC), or ask again (ARQ), which costs a round trip. {PROJECT} decides, for every "
           f"lost packet, which repair can still arrive before the deadline, and sizes its parity from a model "
           f"of how bursty the network is. In {N['runs_total']} measured runs it delivered the most packets on time "
           f"under burst loss, and it never wasted bandwidth on retransmissions that arrive too late.")
    r.para("Every speaker should be able to say that paragraph in their own words. Each part below adds one layer "
           "to it, and the live demo shows all of it working at once.")
    r.section("Running order")
    r.table(["#", "Part", "Presenter", "Time", "Shown on screen"], [
        ["1", "Introduction: the problem and our idea", SHASHANK, "3 min", "Website: hero and the 3D frame story"],
        ["2", "How a frame travels: protocol, proxy, FEC", SOHAN, "5 min", "Website story, header figure, architecture"],
        ["3", "The brain: model, estimator, controller", SRINIDHI, "5 min", "Website diagrams, estimator and decision map"],
        ["4", "Live demonstration", SHASHANK, "6 min", "Mender dashboard, live"],
        ["5", "Results, conclusion, future work", SRUJAN, "5 min", "Website compare and results, report charts"],
        ["", "Questions", "Everyone", "5+ min", "Any of the above"],
    ], "Running order", widths=[0.3, 2.2, 1.55, 0.6, 2.0], size=9.5)
    r.para("The demo comes after the technical parts so that the audience already knows what parity, a resend and a "
           "deadline are, so every freeze and every change of code on the dashboard means something to them. "
           "Srujan's results then show that what they just saw holds across hundreds of runs.")
    r.section("What we present from")
    r.bullets([
        f"**The Mender website** ({SITE}) is our slide deck. The home page tells the story in order: hero, a 3D "
        "frame that splits into packets as you scroll, results, the three ways to save a packet, the burst model, "
        "the architecture and the comparison of strategies. Scroll slowly; each scroll step is one idea.",
        f"**The dashboard** ({SITE}/demo) is the live demo: real video and sound through the real protocol.",
        "**Report figures** (charts from the experiments) are in this guide; open them from the report PDF or the "
        "website's Results page when a speaker needs them.",
    ])
    r.section("Rules for every speaker")
    r.bullets([
        "**One idea per screen.** Say the idea first in one sentence, then point at where it is on the screen.",
        "**Point before you explain.** Move the cursor to the thing you are talking about and let people look at it for "
        "two seconds before explaining.",
        "**Say every number with a comparison,** for example \"97.2%, where naive ARQ gets 95% and plain UDP "
        "79%\".",
        "**Use the same words as everyone else:** packet, frame, deadline, parity (FEC), resend (ARQ, NACK), "
        "skip, burst. The glossary at the end lists them.",
        "**Do not read.** The bullet points below list what to cover; say them in your own words. Practise until you "
        "can say each bullet without looking.",
        "**End with the hand-off line,** so the next speaker starts on time and the story stays connected.",
    ])


def part1(r: Report, N: dict) -> None:
    r.chapter(f"Part 1 · Introduction ({SHASHANK})")
    r.para(f"**Goal:** in three minutes, make the audience feel the problem and remember the idea. **Time:** "
           f"3 minutes. **Screens:** the website home page, from the hero into the first chapters of the 3D story.")
    screen(r, SHOT / "01_home_hero.png", "Home page hero",
           f"{SITE}, top of the page.",
           ["Good morning. We are presenting Mender, a loss-adaptive, deadline-aware hybrid of FEC and ARQ for "
            "real-time streams over UDP.",
            "Video calls, cloud gaming and live broadcast share one property most applications do not: data "
            "expires. A video frame that arrives after its playout time is as good as lost.",
            "Our tagline says the goal: every frame, on time."],
           ["Introduce the team and the guide in one line each, then go straight to the problem.",
            "Contrast with a file download: a late file is still useful, a late frame is not. That one comparison "
            "explains why TCP-style reliability is the wrong tool."])
    screen(r, SHOT / "02_story_frame.png", "3D story, chapter 1: a frame and its deadline",
           "Scroll down into the story; stop when the frame faces the camera.",
           ["Thirty times a second the source hands over a picture. It has about 150 ms to reach the screen.",
            "We use UDP because TCP would hold everything back while it retransmits one lost packet "
            "(head-of-line blocking) and would keep retransmitting even after the deadline has passed."],
           ["Point at the frame and say \"this has 150 milliseconds to live\". Keep the deadline as the hero of "
            "the whole talk; every later idea is about beating it.",
            "If asked why 150 ms: interactive voice and video guidelines (ITU-T G.114) put the comfortable "
            "one-way delay at about 150 ms."])
    screen(r, SHOT / "05_story_burst.png", "3D story, chapter 4: the network drops a burst",
           "Keep scrolling past the packets and parity (Sohan explains those) to the burst chapter.",
           ["On a real network, losses come in runs: here three packets in a row are lost.",
            "There are two classic repairs. FEC sends parity in advance, so the receiver rebuilds without asking. "
            "ARQ asks the sender again, which costs a round trip. FEC wastes bandwidth when nothing is lost; ARQ "
            "is useless when the round trip does not fit before the deadline.",
            "Existing systems pick between them with fixed rules, assume losses are independent, and often resend "
            "data that is already too late."],
           ["Point at the three falling red packets and say \"on real networks, packets are often lost several in "
            "a row\".",
            "Hold up two fingers for the two repairs, FEC and ARQ, and name the weakness of each in one sentence."])
    screen(r, SHOT / "06_story_rebuild.png", "3D story, chapter 5: rebuilding and resending",
           "Scroll to the rebuild chapter.",
           [f"Our idea: decide per packet. Here two packets are rebuilt from parity immediately, and the third is "
            f"resent, because one round trip still fits before the deadline. If it did not fit, "
            f"{PROJECT} would skip it and save the bandwidth.",
            "And we size the parity from a model of how bursty the network currently is, measured live.",
            "In the next fifteen minutes: Sohan shows how a frame travels, Srinidhi shows how Mender decides, "
            "I show it live with real video and sound, and Srujan shows the measured results."],
           ["This screen is the thesis of the project: make sure it lands. Say it slowly.",
            "Give the agenda with the four names; it tells the examiners the work is shared."])
    r.section("Hand-off")
    r.para(f"\"So how does a frame actually get from the sender to the receiver, and where does the parity come "
           f"from? {SOHAN} will take you through it.\"")


def part2(r: Report, N: dict) -> None:
    r.chapter(f"Part 2 · How a Frame Travels ({SOHAN})")
    r.para("**Goal:** explain the protocol, the test bed and the FEC codec, so the audience knows what a packet "
           "carries and how a lost packet can be rebuilt. **Time:** 5 minutes. **Screens:** 3D story chapters 2 and "
           "3, the header figure, the architecture diagram, the proxy validation chart.")
    screen(r, SHOT / "03_story_packets.png", "3D story, chapter 2: the frame is cut into packets",
           f"{SITE}, scroll back up to the \"Splitting the frame into packets\" chapter.",
           ["Each frame is cut into UDP packets of up to 1200 bytes; at 2 Mb/s and 30 frames per second that is "
            "about 7 packets per frame, 208 per second.",
            "Every packet gets a 36-byte header. The dark strip on top of each packet in the animation is that "
            "header."],
           ["Point at one packet and its header strip. Describe it simply: \"a slice of the picture plus a label\"."])
    screen(r, FIG / "F2_header_layout.png", "Media packet header (36 bytes, network byte order)",
           "Report figure 7.2 (also on the website's Technical page).",
           ["`wire_seq` numbers every transmission, so the receiver can measure loss runs. `media_seq` numbers "
            "source packets, which is what a resend request refers to.",
            "`capture_ts` and `deadline_ms` give every packet its own absolute deadline.",
            "`block_id`, `k`, `n` and `depth` let the receiver place any packet, even a missing one, in its FEC "
            "block, so the sender can change the code at any block boundary without extra signalling.",
            "Besides media packets there are FEEDBACK packets every 100 ms (loss counts, an RTT echo, jitter) and "
            "NACKs in the RFC 4585 format: a packet id plus a 16-bit bitmap of the following lost packets."],
           ["Do not read every field. Group them: \"which packet\", \"when it expires\", \"which FEC block it "
            "belongs to\".",
            "Mention network byte order and `struct` packing: this is the network-programming core of the course."])
    screen(r, SHOT / "11_architecture.png", "Architecture: sender, impairment proxy, receiver, feedback path",
           f"{SITE}, the \"Three processes over UDP\" section.",
           ["Three separate processes talk only through UDP sockets on loopback: the sender, an impairment proxy "
            "and the receiver. Feedback flows back from receiver to sender.",
            "The proxy is our network: it drops packets independently or in Gilbert-Elliott bursts and adds delay "
            "and jitter in each direction. The loss pattern is seeded, so every strategy faces exactly the same "
            "losses.",
            "Each process runs its own asyncio event loop on non-blocking sockets, so Python's interpreter lock "
            "never makes one process wait for another."],
           ["Trace a packet with the cursor from left to right, then trace the dashed feedback line back.",
            "Stress \"same seed, same losses\": it is why the comparison between strategies is fair."])
    screen(r, FIG / "F5_proxy_validation.png", "Proxy validation: configured against measured values",
           "Report figure 8.1.",
           ["Before trusting any result, we checked the proxy: the measured loss rate, burst length, delay and "
            "jitter match what we configured, over 10,000-packet runs.",
            "Its release timer is late by only about 1.2-1.5 ms at the 95th percentile, small next to the delays "
            "we study."],
           ["Point at the points sitting on the diagonal line: \"what we asked for is what we got\"."])
    screen(r, SHOT / "04_story_parity.png", "3D story, chapter 3: Reed-Solomon parity",
           f"{SITE}, the \"Adding parity\" chapter.",
           ["The FEC codec is a systematic Reed-Solomon code over GF(2^8): k data packets go out unchanged, plus "
            "n - k parity packets. Any k of the n packets rebuild the block, so up to n - k losses are repaired "
            "without asking.",
            "Here RS(8, 10): two blue parity packets protect eight data packets.",
            "Interleaving sends members of a block several slots apart, so one burst hits many blocks lightly "
            "instead of destroying one block.",
            "The arithmetic is done on whole packets at once with NumPy, so encoding keeps up with the stream."],
           ["Analogy: parity is like a spare tyre that fits any one wheel. With two spares you survive any two "
            "flat tyres, no matter which ones.",
            "Finish by saying the open question: how many spares to carry, and when to ask for a resend instead. "
            "That is Srinidhi's part."])
    r.section("Hand-off")
    r.para(f"\"We now have packets, a lossy network and parity. But how much parity, and when do we ask again "
           f"instead? That is the brain of {PROJECT}, and {SRINIDHI} will explain it.\"")


def part3(r: Report, N: dict) -> None:
    r.chapter(f"Part 3 · The Brain of {PROJECT} ({SRINIDHI})")
    r.para("**Goal:** explain how Mender measures the network and decides, for the stream and for every packet. "
           "**Time:** 5 minutes. **Screens:** the burst model and deadline diagrams, estimator tracking, the three "
           "ways to save a packet, the decision map.")
    screen(r, SHOT / "10_deadline_and_burst_model.png", "The deadline timeline and the Gilbert-Elliott model",
           f"{SITE}, the two cards under \"Three ways to handle a lost packet\". Talk about the right card first.",
           ["Right card: we model the network as two states. In the Good state packets arrive; in the Bad state "
            "they are lost. p is the chance of falling into Bad, r the chance of climbing out.",
            "The mean loss rate is p / (p + r) and the mean burst length is 1 / r. Five percent loss in runs of "
            "four is a very different network from five percent at random, and this model can tell them apart.",
            "Left card: everything is judged against the clock. Parity is useful if the block completes before the "
            "deadline; a resend only if one round trip plus a safety margin still fits."],
           ["Draw the two circles in the air: \"good, bad, and how often we switch\".",
            "For the left card, trace the time axis with the cursor from \"gap seen\" to the red deadline line."])
    screen(r, FIG / "F6_estimator_tracking.png", "Online estimator following the true channel",
           "Report figure (Results page of the website, validation section).",
           ["The receiver counts loss transitions (good to bad, bad to good) and reports them every 100 ms.",
            "The sender turns the counts into estimates of p and r, with older reports decaying by 0.98 per "
            "report, so the estimate follows a changing network within a few seconds.",
            "The round-trip time is smoothed like TCP's timer, and decisions use the cautious value SRTT + 4 x "
            "RTTVAR."],
           ["Point at the estimate line catching up with the true line after each change.",
            "If asked about the delay in catching up: it is a stated limitation (2-4 s), see Srujan's part."])
    screen(r, SHOT / "09_three_ways.png", "Three ways to handle a lost packet: rebuild, resend, let go",
           f"{SITE}, \"Three ways to handle a lost packet\".",
           ["For every missing packet the receiver decides between three actions.",
            "Wait for FEC if the block's parity arrives in time. Send a NACK if one round trip still fits. "
            "Otherwise skip the packet: conceal it and spend nothing on it.",
            "The sender double-checks: it refuses a resend request if the resend could no longer arrive before "
            "the packet's deadline. Naive ARQ has no such check, which is why it wastes bandwidth."],
           ["Go left to right through the three cards and say one sentence per card.",
            "Explain \"let go\" carefully: the receiver chooses to skip a packet when no repair can arrive in time, "
            "which saves bandwidth for packets that can still be saved."])
    screen(r, FIG / "F16_decision_map.png", "Controller decision map: which code it chooses for each RTT and deadline",
           "Report figure (Results page of the website, adaptation section).",
           ["Every 500 ms the controller searches about 250 codes: k from 4 to 16, up to 8 parity packets, and "
            "interleaving depth 1 to 8. For each it computes the expected leftover loss with an analytical model "
            "of the burst channel, and keeps the cheapest code that meets our target of 0.5% leftover loss.",
            "No RTT threshold is written anywhere. When the round trip is short, resends are enough and parity "
            "switches off. When the round trip approaches the deadline, resends cannot fit and the model chooses "
            "strong parity with deeper interleaving for longer bursts.",
            f"We checked the model against Monte-Carlo simulation: the median error is {N['model_err']}%."],
           ["Read the map along one axis only: \"as RTT grows from left to right, parity grows\".",
            "Close with the key sentence: the switch from ARQ to FEC emerges from the model, we did not hard-code "
            "it. Shashank will now show exactly that happening live."])
    r.section("Hand-off")
    r.para(f"\"That is the theory. Now let us break a real network and watch {PROJECT} react. Over to "
           f"{SHASHANK} for the live demo.\"")


def part4(r: Report, N: dict) -> None:
    r.chapter(f"Part 4 · Live Demonstration ({SHASHANK})")
    r.para("**Goal:** show the whole system working with real video and real sound, and show the controller "
           "adapting on its own. **Time:** 6 minutes. **Screen:** the Mender dashboard.")
    r.section("Before the presentation (do this 15 minutes early)")
    r.bullets([
        "Plug the laptop into mains power and keep it awake. On battery, Windows coalesces timers and adds delay "
        "that the experiment did not ask for (we measured this; see the report, Section 8.1).",
        "Terminal 1, in the repository folder: `.venv\\Scripts\\activate` then `python -m api.server`.",
        "Terminal 2: `cd frontend` then `npm run dev`.",
        f"Open Chrome at {SITE}/demo, press F11 for full screen, and set the zoom to 100%.",
        "Close every other dashboard tab: all tabs share the same session.",
        "Check the sound on the room's speakers: press play, listen for the ticks, then press Stop.",
        "Keep this guide open on a second device: if anything fails, show the screenshots below and narrate them.",
    ], numbered=True)
    r.section("Demo script")
    screen(r, SHOT / "13_dash_idle.png", "Step 1: the dashboard before streaming",
           "Dashboard, idle. The demo clip previews in the video panel.",
           ["This is the Mender dashboard. On the left, the video and the network controls; on the right, live "
            "measurements.",
            "The demo clip has a frame counter, a moving ball, and a soundtrack: a note on every beat and a tick "
            "every second, so we can hear every lost frame."],
           ["Click the round play button (it also enables the sound in the browser)."])
    screen(r, SHOT / "14_dash_live.png", "Step 2: streaming at 5% burst loss, RTT 50 ms, deadline 150 ms",
           "Dashboard, streaming with the default settings.",
           ["The video and the sound you hear have gone through the real protocol: packetised, sent over UDP, "
            "dropped by the proxy, repaired and played at their deadline. The small picture is the original.",
            "Top numbers: about 98-99% of packets and 96-97% of whole frames are on time while the network loses "
            "around 9% of packets in bursts. The overhead is the bandwidth spent on parity and resends.",
            "When a frame cannot be saved, the picture freezes, the video gets a red outline, and you hear a short "
            "gap."],
           ["Hover over the On-time delivery chart: one crosshair moves across every chart, with now, average and "
            "maximum values.",
            "Wait for a red outline and point at it while the gap is audible: it connects the numbers to something "
            "everyone can see and hear."])
    screen(r, SHOT / "15_dash_heavy_burst.png", "Step 3: heavy burst loss, 15% in runs of 6",
           "Drag Packet loss to 15% and Mean burst length to 6. These change the proxy live; there is no restart.",
           ["The network now loses up to a fifth of all packets in a second, in long runs. Freezes and gaps become "
            "more frequent, and the on-time numbers dip (in our rehearsals into the mid-90s for packets).",
            "Over the next 10 to 20 seconds the overhead climbs: the estimator has seen longer bursts and the "
            "controller adds parity on its own. In the Loss chart, the green estimate follows the red measured "
            "loss. Loss arrives in bursts, so the numbers swing from second to second; describe the trend over "
            "several seconds."],
           ["Change one slider at a time and say what you changed out loud.",
            "Point at the Overhead number rising, then at the Loss chart. Then return loss to 5% and burst length "
            "to 4."])
    screen(r, SHOT / "16_dash_rtt_equals_deadline.png", "Step 4: round-trip time equal to the deadline (150 ms)",
           "Drag Round-trip time to 150 ms. A note appears under the slider: a resend can no longer arrive before "
           "the deadline.",
           ["A resend now takes a full round trip, 150 ms, which is the whole deadline. Naive ARQ would keep asking "
            "and every answer would arrive too late.",
            "Look at the video badge: the controller has switched to a strong code, RS(4, 8) here, half the "
            "packets are parity. Frames on time recover to the high nineties.",
            "The switch is automatic: the model found that resends cannot fit and that parity can. This is what "
            "Srinidhi's decision map predicts."],
           ["Point first at the note under the slider, then at the RS(k, n) badge on the video, then at the "
            "on-time numbers.",
            "Say plainly that the overhead is high (above 100% here): it is the price of saving frames when "
            "resends are impossible, and Srujan will discuss it as a limitation."])
    screen(r, SHOT / "17_dash_controller_recovery.png", "Step 5: controller, recovery and resend counters",
           "Scroll down to the three cards under the charts.",
           ["Controller: the code in use, the round trip used for decisions, the estimated loss and burst length, "
            "and the leftover loss the model predicts against the target.",
            "Recovery: how this session's packets became usable: arrived as sent, rebuilt by FEC, resent by ARQ, "
            "or not on time, and how often the receiver chose wait, ask or skip.",
            "Resends: requests refused by the sender because they would be too late, and useless resends."],
           ["Keep this step short (about 40 seconds); it shows where the numbers on the charts come from.",
            "Press Stop at the end. Every stopped session is added to the Compare sessions table, which can be "
            "exported to CSV."])
    r.section("Optional extras if time allows")
    r.bullets([
        "**Naive ARQ for contrast:** at RTT 150 ms, choose \"ARQ (naive NACK)\" in the mode menu (this restarts the "
        "session) and show the useless resends counter climbing while frames on time fall.",
        "**Your own video:** drag any video file onto the video panel. It is uploaded to the server and streamed "
        "with its own sound at its own frame rate.",
        "**Scenarios menu:** one click sets any of the report's six test conditions.",
    ])
    r.section("If something goes wrong")
    r.bullets([
        "\"Server offline\" banner: terminal 1 has stopped. Run `python -m api.server` again; the page reconnects "
        "by itself.",
        "No sound: click the speaker button on the video. Browsers only play sound after a click on the page.",
        "Anything else: do not debug in front of the examiners. Say \"here is the same run recorded earlier\" and "
        "walk through the screenshots in this chapter.",
    ])
    r.section("Hand-off")
    r.para(f"\"You have seen one network, a few minutes long. {SRUJAN} will show what happened across "
           f"{N['runs_total']} runs and five strategies.\"")


def part5(r: Report, N: dict) -> None:
    r.chapter(f"Part 5 · Results and Conclusion ({SRUJAN})")
    r.para("**Goal:** show the measured evidence, be honest about the costs, and close the presentation. "
           "**Time:** 5 minutes. **Screens:** the website's compare section and results tiles, three report charts, "
           "then the conclusion.")
    screen(r, SHOT / "12_compare.png", "The five strategies compared",
           f"{SITE}, the \"Comparing the five strategies\" section.",
           ["We compared five strategies in the same code, changing only the recovery policy: plain UDP (no "
            "repair), fixed FEC RS(10, 12), naive ARQ (always ask, no deadline check), Bolot-style adaptive FEC "
            "(sizes parity from the loss rate only), and Mender.",
            f"Setup: one laptop, loopback, 30 frames per second at 2 Mb/s, deadline 150 ms. Four experiments, "
            f"{N['runs_total']} runs in total, 3 to 5 seeds per setting, with 95% confidence intervals. Runs with "
            f"disturbed timing were detected and repeated."],
           ["Name each column briefly; the ticks show that only Mender combines all five features.",
            "Mention the run checks: runs with disturbed timing were discarded and repeated."])
    screen(r, FIG / "F8_ontime_vs_loss.png", "On-time packets against loss rate",
           "Report figure 9.2 (Results page of the website).",
           [f"Under burst loss Mender had the highest on-time ratio at every loss rate. At 20% burst loss: "
            f"{PROJECT} {N['h_b20']}%, naive ARQ {N['arq_b20']}%, Bolot-style FEC {N['bolot_b20']}%, fixed FEC "
            f"{N['fix_b20']}%, plain UDP {N['plain_b20']}%.",
            f"Plain UDP follows one minus the loss rate, which confirms the test bed is behaving.",
            f"Naive ARQ sent {N['arq_late_b20']} retransmissions per run that arrived too late; Mender sent none."],
           ["Trace the top line with the cursor and name it, then the bottom line.",
            "Always pair the percentage with the competitor's percentage."])
    screen(r, FIG / "F10_ontime_vs_rtt.png", "On-time packets as the RTT approaches the deadline",
           "Report figure (Results page of the website).",
           [f"With RTT equal to the deadline (150 ms and 150 ms), Mender kept {N['h_150_150']}% on time by switching "
            f"to FEC; naive ARQ fell to {N['arq_150_150']}% and sent {N['arq_late_150_150']} useless resends per "
            f"run. This is the same switch you saw in the live demo."],
           ["Connect it to the demo: \"this is the same switch you saw in the live demo, measured over many "
            "runs\"."])
    screen(r, FIG / "F9_overhead_vs_loss.png", "Bandwidth overhead against loss rate",
           "Report figure (Results page of the website).",
           [f"The price is bandwidth. At light loss Mender is cheap: at 5% random loss it spends about 6% overhead "
            f"against 20% for fixed FEC, because cheap resends replace parity.",
            f"At heavy burst loss it is the most expensive: about {N['h_ovh_b20']}% at 20% burst loss against "
            f"{N['arq_ovh_b20']}% for ARQ, because it buys the last few points of on-time delivery with parity."],
           ["Say the trade-off plainly before anyone asks: it shows we understand our own system."])
    screen(r, SHOT / "08_results_bento.png", "Headline results on the website",
           f"{SITE}, the \"What we measured\" section.",
           ["Three headline numbers: 95.7% of frames on time at 10% burst loss against 74.2% for plain UDP; zero "
            "wasted resends when the RTT equals the deadline; 6.2% overhead on 5% random loss."],
           ["Use this as the summary slide of the results, 20 seconds."])
    r.section("Conclusion (say this, about one minute)")
    r.bullets([
        "We built a complete real-time transport over UDP sockets: three processes, a binary protocol, a "
        "Reed-Solomon codec with interleaving, an online burst-loss estimator, an analytical model, a controller, "
        "and a per-packet deadline-aware decision engine, plus a live dashboard with video and sound.",
        "It delivered the most packets on time under burst loss, switched between ARQ and FEC on its own, and never "
        "wasted bandwidth on late resends.",
        "Limitations: high overhead under heavy bursts; interleaving helped little at the burst lengths we tested; "
        "the estimator needs 2-4 seconds to follow a change; and everything ran on one laptop with an emulated "
        "network.",
        "Future work: streaming (sliding-window) codes to cut the FEC wait, a bandwidth cost and congestion "
        "control, faster change detection, and tests across two machines and over Wi-Fi.",
    ])
    r.section("Closing line")
    r.para(f"\"{PROJECT} delivers frames before their deadline and spends no bandwidth on repairs that would arrive "
           f"too late. Thank you. We are happy to take questions.\"")


def questions(r: Report) -> None:
    r.chapter("Questions and Answers")
    r.para(f"Whoever presented the topic answers first; others add only if needed. Protocol and FEC: {SOHAN}. "
           f"Model, estimator and controller: {SRINIDHI}. Results and limitations: {SRUJAN}. Demo, architecture "
           f"and anything about the system as a whole: {SHASHANK}.")
    qa(r, [
        ("Why not just use TCP?",
         "TCP delivers every byte in order, so one lost packet holds back everything after it (head-of-line "
         "blocking), and it keeps retransmitting even after the data's deadline has passed. For live media a "
         "late packet is worthless, so we need control over what to repair and when to give up, which UDP gives us."),
        ("How is this different from WebRTC?",
         "WebRTC also combines NACK-based retransmission with FEC, but with heuristic rules. Mender sizes its "
         "parity from a burst-loss model, chooses per packet with an explicit deadline check at both ends, and "
         "balances FEC and ARQ from an analytical model instead of a fixed RTT threshold."),
        ("Why Reed-Solomon and not simple XOR parity?",
         "XOR parity repairs only one loss per block. Reed-Solomon is maximum distance separable: with n - k "
         "parity packets it repairs any n - k losses, which matters when losses come in bursts."),
        ("What does interleaving do, and did it help?",
         "It spreads a block's packets several slots apart, so a burst hits several blocks lightly instead of one "
         "block heavily. In our ablation it changed on-time delivery by less than the confidence interval at the "
         "burst lengths tested; a longer code did nearly the same job. It should matter more for longer bursts."),
        ("How do you know the emulated network is realistic and accurate?",
         "The proxy was validated: measured loss, burst length, delay and jitter match the configured values over "
         "10,000-packet runs, and its timer is late by only about 1.5 ms at the 95th percentile. The Gilbert-Elliott "
         "model is the standard model for bursty loss in the literature."),
        ("Why is the overhead so high under heavy burst loss?",
         "When the 0.5% target cannot be met, the controller picks the strongest code within its cap. It trades "
         "bandwidth for the last points of on-time delivery. A bandwidth cost in the controller is listed as future "
         "work."),
        ("Why is the deadline 150 ms?",
         "It is the usual comfort limit for interactive media (ITU-T G.114 recommends about 150 ms one-way for "
         "voice). We also tested 100 ms and 300 ms."),
        ("Is Python fast enough for this?",
         "Each process runs its own asyncio loop with non-blocking sockets, and the Reed-Solomon arithmetic uses "
         "NumPy on whole packets. We measured timer accuracy (about 1.5 ms late at the 95th percentile) and "
         "discarded runs where timing was disturbed."),
        ("How does the sound reach the browser?",
         "Each frame's payload carries its JPEG picture plus the audio for that frame interval (16 kHz mono). The "
         "protocol treats it as one frame, so the sound gets the same protection and deadline. The server forwards "
         "played-out audio to the browser over a WebSocket; a lost frame becomes a short silence."),
        ("What would you do differently on a real network?",
         "Test across two machines and over Wi-Fi, synchronise clocks or use one-way delay estimation, add "
         "congestion control, and react faster to changes in the network with a change detector."),
    ])


def glossary(r: Report) -> None:
    r.chapter("Glossary: Words Everyone Uses the Same Way")
    r.table(["Term", "Meaning"], [
        ["Frame", "One picture (and its sound) captured at one instant, 30 per second"],
        ["Packet", "One UDP datagram: 36-byte header plus up to 1200 bytes of a frame"],
        ["Deadline (D)", "Time after capture by which a packet must be usable: 150 ms by default"],
        ["On time", "Usable (arrived or repaired) before its deadline"],
        ["FEC / parity", "Extra packets sent in advance so lost ones can be rebuilt without asking"],
        ["RS(k, n)", "Reed-Solomon code: k data packets plus n - k parity, any k rebuild the block"],
        ["Interleaving depth", "How many blocks are woven together so a burst is spread across them"],
        ["ARQ / NACK / resend", "Asking the sender to send a lost packet again; costs one round trip"],
        ["Skip", "Giving up on a packet that nothing can save in time, and spending nothing on it"],
        ["Burst", "Several consecutive packets lost together"],
        ["Gilbert-Elliott model", "Two-state (good/bad) model of bursty loss: p to enter bad, r to leave it"],
        ["RTT", "Round-trip time: sender to receiver and back"],
        ["Overhead", "Parity plus resend bytes as a percentage of media bytes"],
        ["Useless resend", "A resend that arrives too late, or for a packet that was already usable"],
    ], "Glossary", widths=[1.7, 4.5], size=10)


def build(out: Path = OUT) -> Path:
    N = numbers(Data())
    r = Report()
    front(r)
    r.page_break()
    r.toc()
    r.start_body()
    overview(r, N)
    part1(r, N)
    part2(r, N)
    part3(r, N)
    part4(r, N)
    part5(r, N)
    questions(r)
    glossary(r)
    r.save(out)
    return out


if __name__ == "__main__":
    print("presentation guide", build())
