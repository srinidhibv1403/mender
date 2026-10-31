"""Network impairment proxy: a UDP relay between sender and receiver.

    sender --> [front socket]  PROXY  [back socket] --> receiver
    sender <-- [front socket]  PROXY  [back socket] <-- receiver   (feedback, NACKs)

Each direction has its own loss model (none / Bernoulli / Gilbert-Elliott) and
delay model (fixed delay + Gaussian jitter), each with its own seeded RNG, so a
given seed gives the same loss pattern per wire slot in every mode.
Settings can be changed while running through a UDP JSON control socket:

    {"cmd": "set", "dir": "fwd" | "rev" | "both", "params": {"loss_pct": 10, "burst": true}}
    {"cmd": "stats"}     -> {"fwd": {...}, "rev": {...}}
    {"cmd": "stop"}

    python -m hfec.proxy --listen 127.0.0.1:50001 --forward 127.0.0.1:50000 \
        --fwd-loss-pct 5 --fwd-burst true --fwd-delay-ms 25 --rev-delay-ms 25
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import random
import struct
from dataclasses import fields, replace

from . import protocol as P
from .channel import DelayModel, make_loss_model
from .clock import run
from .config import ImpairCfg, add_dataclass_args, dataclass_from_args, to_dict
from .net import Addr, open_udp, parse_addr
from .telemetry import maybe_start

LATENESS_SAMPLES = 50_000
_WIRE_SEQ = struct.Struct("!I")


class Direction:
    """Loss/delay state and statistics for one direction of the relay."""

    def __init__(self, name: str, cfg: ImpairCfg, log: bool = False) -> None:
        self.name = name
        salt = 0 if name == "fwd" else 1
        self.loss_rng = random.Random(cfg.seed * 1000 + salt * 2)
        self.delay_rng = random.Random(cfg.seed * 1000 + salt * 2 + 1)
        self.log_rows: list[tuple] | None = [] if log else None
        self.configure(cfg)
        self.n_in = self.n_drop = self.n_bad = 0
        self.cur_run = self.n_runs = self.sum_runs = 0
        self.delay_sum = self.delay_sq = 0.0
        self.lateness: list[float] = []
        self.last_release = 0.0

    def configure(self, cfg: ImpairCfg) -> None:
        """Apply new settings; the RNG streams continue so changes are reproducible."""
        self.cfg = cfg
        self.loss = make_loss_model(cfg, self.loss_rng)
        self.delay = DelayModel(cfg, self.delay_rng)

    def update(self, params: dict) -> None:
        known = {f.name for f in fields(ImpairCfg)}
        unknown = set(params) - known
        if unknown:
            raise ValueError(f"unknown impairment parameters: {sorted(unknown)}")
        self.configure(replace(self.cfg, **params))

    def admit(self, now: float, data: bytes) -> float | None:
        """Decide the fate of one datagram: None if dropped, else its release time."""
        self.n_in += 1
        lost = self.loss.lost()
        bad = self.loss.last_bad
        self.n_bad += bad
        if self.log_rows is not None:
            ptype = data[1] if len(data) > 1 else 0
            wire = _WIRE_SEQ.unpack_from(data, 4)[0] if ptype in P.MEDIA_TYPES and len(data) >= 8 else -1
            self.log_rows.append((self.n_in - 1, wire, ptype, int(lost), int(bad), int(now * 1e6)))
        if lost:
            self.n_drop += 1
            self.cur_run += 1
            return None
        if self.cur_run:
            self.n_runs += 1
            self.sum_runs += self.cur_run
            self.cur_run = 0
        d = self.delay.sample()
        self.delay_sum += d
        self.delay_sq += d * d
        release = now + d
        if not self.cfg.reorder:
            # keep arrival order: never release before the previous packet
            release = max(release, self.last_release + 1e-6)
        self.last_release = max(self.last_release, release)
        return release

    def on_release(self, lateness: float) -> None:
        if len(self.lateness) < LATENESS_SAMPLES:
            self.lateness.append(lateness)

    def stats(self) -> dict:
        passed = self.n_in - self.n_drop
        runs = self.n_runs + (1 if self.cur_run else 0)
        mean_d = self.delay_sum / passed if passed else 0.0
        var_d = max(0.0, self.delay_sq / passed - mean_d ** 2) if passed else 0.0
        late = sorted(self.lateness)
        pct = (lambda q: 1000 * late[min(len(late) - 1, int(q * len(late)))]) if late else (lambda q: None)
        return {
            "config": to_dict(self.cfg),
            "packets_in": self.n_in,
            "dropped": self.n_drop,
            "loss_rate": self.n_drop / self.n_in if self.n_in else None,
            "mean_burst_len": (self.sum_runs + self.cur_run) / runs if runs else None,
            "bad_state_fraction": self.n_bad / self.n_in if self.n_in else None,
            "applied_delay_ms": {"mean": 1000 * mean_d, "std": 1000 * math.sqrt(var_d)},
            "release_lateness_ms": {"p50": pct(0.5), "p95": pct(0.95), "max": pct(1.0)},
        }

    def live(self) -> dict:
        """Cheap counters for telemetry (stats() sorts the lateness samples)."""
        runs = self.n_runs + (1 if self.cur_run else 0)
        return {"config": to_dict(self.cfg), "packets_in": self.n_in, "dropped": self.n_drop,
                "bursts": runs, "burst_packets": self.sum_runs + self.cur_run}

    def write_log(self, path: str) -> None:
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(("idx", "wire_seq", "ptype", "lost", "bad", "t_us"))
            w.writerows(self.log_rows or [])


class _Endpoint(asyncio.DatagramProtocol):
    def __init__(self, on_datagram) -> None:
        self.on_datagram = on_datagram

    def datagram_received(self, data: bytes, addr) -> None:
        self.on_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:
        pass


class Proxy:
    def __init__(self, listen: Addr, forward: Addr, fwd: ImpairCfg, rev: ImpairCfg,
                 control: Addr | None = None, log_fwd: bool = False, telemetry: Addr | None = None) -> None:
        self.telemetry_addr = telemetry
        self.telemetry = None
        self.listen = listen
        self.forward = forward
        self.control_addr = control
        self.fwd = Direction("fwd", fwd, log=log_fwd)
        self.rev = Direction("rev", rev)
        self.sender_addr: Addr | None = None
        self.front = self.back = self.ctrl = None
        self.last_activity: float | None = None
        self.stopped = asyncio.Event()

    async def start(self) -> dict:
        """Open the sockets; returns the bound ports."""
        self.front, _ = await open_udp(lambda: _Endpoint(self._from_sender), self.listen)
        self.back, _ = await open_udp(lambda: _Endpoint(self._from_receiver), ("127.0.0.1", 0))
        ports = {"front": self.front.get_extra_info("sockname")[1],
                 "back": self.back.get_extra_info("sockname")[1]}
        if self.control_addr:
            self.ctrl, _ = await open_udp(lambda: _Endpoint(self._control), self.control_addr)
            ports["control"] = self.ctrl.get_extra_info("sockname")[1]
        return ports

    def close(self) -> None:
        for t in (self.front, self.back, self.ctrl):
            if t is not None:
                t.close()

    # --- relay ----------------------------------------------------------------------

    def _from_sender(self, data: bytes, addr) -> None:
        self.sender_addr = addr
        self._relay(self.fwd, data, self.back, self.forward)

    def _from_receiver(self, data: bytes, addr) -> None:
        if self.sender_addr is not None:
            self._relay(self.rev, data, self.front, self.sender_addr)

    def _relay(self, direction: Direction, data: bytes, transport, dest: Addr) -> None:
        loop = asyncio.get_running_loop()
        now = loop.time()
        self.last_activity = now
        release = direction.admit(now, data)
        if release is not None:
            loop.call_at(release, self._release, direction, release, transport, dest, data)

    def _release(self, direction: Direction, release: float, transport, dest: Addr, data: bytes) -> None:
        direction.on_release(asyncio.get_running_loop().time() - release)
        transport.sendto(data, dest)

    # --- control --------------------------------------------------------------------

    def _control(self, data: bytes, addr) -> None:
        try:
            reply = self.handle_command(json.loads(data))
        except Exception as exc:  # report any bad command back to the caller
            reply = {"ok": False, "error": str(exc)}
        self.ctrl.sendto(json.dumps(reply).encode(), addr)

    def handle_command(self, msg: dict) -> dict:
        cmd = msg.get("cmd")
        if cmd == "set":
            dirs = {"fwd": [self.fwd], "rev": [self.rev], "both": [self.fwd, self.rev]}[msg.get("dir", "fwd")]
            for d in dirs:
                d.update(msg.get("params", {}))
            return {"ok": True}
        if cmd == "stats":
            return {"ok": True, **self.stats()}
        if cmd == "stop":
            self.stopped.set()
            return {"ok": True}
        raise ValueError(f"unknown command {cmd!r}")

    def stats(self) -> dict:
        return {"fwd": self.fwd.stats(), "rev": self.rev.stats()}

    # --- lifecycle --------------------------------------------------------------------

    async def run(self, idle_timeout: float, max_runtime: float) -> dict:
        ports = await self.start()
        self.telemetry = await maybe_start("proxy", self.telemetry_addr,
                                           lambda: {"fwd": self.fwd.live(), "rev": self.rev.live()})
        print("READY " + " ".join(f"{k}={v}" for k, v in ports.items()), flush=True)
        loop = asyncio.get_running_loop()
        start = loop.time()
        try:
            while not self.stopped.is_set():
                await asyncio.sleep(0.1)
                now = loop.time()
                if now - start > max_runtime:
                    break
                if self.last_activity is not None and now - self.last_activity > idle_timeout:
                    break
        finally:
            self.close()
            if self.telemetry is not None:
                self.telemetry.close()
        return {"role": "proxy", **self.stats()}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="UDP impairment proxy")
    ap.add_argument("--listen", default="127.0.0.1:50001", help="address the sender sends to")
    ap.add_argument("--forward", default="127.0.0.1:50000", help="receiver address")
    ap.add_argument("--control", default="127.0.0.1:50002", help="UDP JSON control address ('' = off)")
    ap.add_argument("--idle-timeout", type=float, default=3.0)
    ap.add_argument("--max-runtime", type=float, default=3600.0)
    ap.add_argument("--out", help="write summary JSON here")
    ap.add_argument("--log", help="write per-packet ground truth (forward direction) CSV here")
    ap.add_argument("--telemetry", help="push live stats to this host:port (control server)")
    add_dataclass_args(ap, ImpairCfg, prefix="fwd-")
    add_dataclass_args(ap, ImpairCfg, prefix="rev-")
    args = ap.parse_args(argv)
    proxy = Proxy(parse_addr(args.listen), parse_addr(args.forward),
                  dataclass_from_args(ImpairCfg, args, "fwd-"), dataclass_from_args(ImpairCfg, args, "rev-"),
                  parse_addr(args.control) if args.control else None, log_fwd=bool(args.log),
                  telemetry=parse_addr(args.telemetry) if args.telemetry else None)
    summary = run(proxy.run(args.idle_timeout, args.max_runtime))
    if args.log:
        proxy.fwd.write_log(args.log)
    text = json.dumps(summary, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
    else:
        print(text)


if __name__ == "__main__":
    main()
