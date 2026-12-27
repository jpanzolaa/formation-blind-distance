"""Repite f0 y f9 en Webots con el compensador, usando las mismas trazas de OMNeT++.

Uso: python net_compensated.py [--jobs 6]; escribe metrics/net_compensated.csv.
"""

import argparse
import os

import analyze_metrics as am
import run_webots as rw
from limit_sweep import LOGS, read, verdict

SCENARIOS = ("f0", "f9")


def log(s, r):
    return os.path.join(LOGS, f"net_{s}_ct_r{r}.csv")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    os.makedirs(LOGS, exist_ok=True)
    rw.run_batch([(s, r, 300, log(s, r), {"predict": "ct"}) for s in SCENARIOS for r in range(am.N_RUNS)
                  if not os.path.exists(log(s, r))], a.jobs)
    rows = []
    for s in SCENARIOS:
        for r in range(am.N_RUNS):
            base, comp = verdict(am.read_log(s, r)), verdict(read(log(s, r)))
            rows.append({"scenario": s, "run": r, **{f"base_{k}": v for k, v in base.items()},
                         **{f"ct_{k}": v for k, v in comp.items()}})
    am.write_csv(os.path.join(am.OUT_DIR, "net_compensated.csv"), rows)
    for s in SCENARIOS:
        g = [r for r in rows if r["scenario"] == s]
        for k in ("rms_cm", "max_cm"):
            b, c, d = (am.summarize(v) for v in ([r[f"base_{k}"] for r in g], [r[f"ct_{k}"] for r in g],
                                                 [r[f"ct_{k}"] - r[f"base_{k}"] for r in g]))
            print(f"{s} {k}: {b[0]:.3f} -> {c[0]:.3f}, diferencia pareada {d[0]:+.3f} +/- {d[1]:.3f} (n={d[2]})")


if __name__ == "__main__":
    main()
