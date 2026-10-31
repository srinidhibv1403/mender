"""Offline checks of the analytical model and the controller (no sockets).

Writes to report/tables/:
  model_vs_montecarlo.csv  analytic q_fec vs Monte Carlo simulation of the GE channel (Ch 9 validation, F7 data)
  decision_map_<name>.csv  controller choice over an RTT x deadline grid for a given channel (F16 data)

    python -m experiments.model_check
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

from hfec import model as M
from hfec.channel import GilbertElliottLoss
from hfec.controller import FecController

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "tables"
SRC_PPS = 210.0


def monte_carlo_q(ge: M.GE, k: int, n: int, d: int, slots: int = 400_000, seed: int = 0) -> float:
    ch = GilbertElliottLoss(ge.p, ge.r, ge.h_g, ge.h_b, random.Random(seed))
    lost = total = 0
    group = n * d
    for _ in range(slots // group):
        losses = [ch.lost() for _ in range(group)]
        for b in range(d):
            members = losses[b::d]
            if sum(members) > n - k:
                lost += sum(members[:k])
            total += k
    return lost / total


def channel(eps: float, burst: float) -> M.GE:
    return M.GE.bernoulli(eps) if burst <= 1 else M.GE.from_loss_burst(eps, burst)


def model_vs_montecarlo() -> list[dict]:
    rows = []
    for eps in (0.02, 0.05, 0.10):
        for burst in (1, 2, 4, 8):
            for k, n in ((10, 12), (8, 12)):
                for d in (1, 2, 4):
                    ge = channel(eps, burst)
                    analytic = M.q_fec(M.loss_count_dists(ge, n, d), k, n)
                    sim = monte_carlo_q(ge, k, n, d)
                    rows.append({"loss": eps, "burst_len": burst if burst > 1 else "iid", "k": k, "n": n,
                                 "depth": d, "q_analytic": round(analytic, 6), "q_montecarlo": round(sim, 6),
                                 "rel_error": round((analytic - sim) / sim, 3) if sim else None})
                    print(rows[-1], flush=True)
    return rows


def decision_map(ge: M.GE) -> list[dict]:
    rows = []
    for deadline in range(100, 425, 25):
        for rtt in range(10, 310, 10):
            ch = FecController(deadline, SRC_PPS).choose(ge, rtt, rtt / 2, 10)
            rows.append({"deadline_ms": deadline, "rtt_ms": rtt, "k": ch.k, "n": ch.n, "depth": ch.depth,
                         "fec_overhead_pct": round(100 * (ch.n - ch.k) / ch.k, 1),
                         "total_overhead_pct": round(100 * ch.overhead, 1), "arq_attempts": ch.arq_attempts,
                         "predicted_residual": round(ch.residual, 5)})
    return rows


def write(name: str, rows: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("wrote", OUT / name)


def main() -> None:
    write("model_vs_montecarlo.csv", model_vs_montecarlo())
    for name, ge in (("random5", M.GE.bernoulli(0.05)), ("burst5_L4", M.GE.from_loss_burst(0.05, 4)),
                     ("burst10_L8", M.GE.from_loss_burst(0.10, 8))):
        write(f"decision_map_{name}.csv", decision_map(ge))


if __name__ == "__main__":
    main()
