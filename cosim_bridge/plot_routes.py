"""Frontera en la U y en la S, con y sin compensador, a partir de metrics/limits.csv."""

import csv
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_metrics import OUT_DIR, PLOTS_DIR
from limit_sweep import DT, fc
from plot_compensator import worst
from plot_results import style

SWEEPS = {("u", "outage", ""): ("outage", "base_check"), ("u", "outage", "ct"): ("ct_outage",),
          ("u", "period", ""): ("period",), ("u", "period", "ct"): ("ct_period",),
          ("s", "outage", ""): ("s_outage",), ("s", "outage", "ct"): ("s_ct_outage",),
          ("s", "period", ""): ("s_period",), ("s", "period", "ct"): ("s_ct_period",)}
ROUTES = {"u": ("U route", (0.3, 0.45, 0.6)), "s": ("S route", (0.3, 0.45, 0.5))}
CONTROL = {"": ("zero-order hold", "#8a8a8a"), "ct": ("age compensation", "#1f5fa8")}


def limits(rows, route, key, predict, speed):
    """(último valor que aguanta en todos sus casos, primero que falla en alguno)."""
    pts = worst([r for r in rows if r["sweep"] in SWEEPS[route, key, predict] and float(r["speed"]) == speed
                 and float(r[key]) > 0], key)
    bad = [x for x, _, f in pts if f]
    first = min(bad) if bad else None
    return max(x for x, _, f in pts if not f and (first is None or x < first)), first


def main():
    with open(os.path.join(OUT_DIR, "limits.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.3))
    for route, ls in (("u", "--"), ("s", "-")):
        p = fc.PATHS[route](DT, speed=0.5).points
        axes[0].plot([q[0] for q in p], [q[1] for q in p], ls, color="#333333", label=ROUTES[route][0])
    axes[0].set_aspect("equal")
    axes[0].set_xlabel("x (m)")
    style(axes[0], "y (m)")
    axes[0].legend(frameon=False, fontsize=8)
    for ax, key, label in zip(axes[1:], ("outage", "period"),
                              ("Longest tolerated blackout (s)", "Longest tolerated update period (s)")):
        ticks = []
        for i, (route, v) in enumerate((r, v) for r in ROUTES for v in ROUTES[r][1]):
            x = i + (0.5 if route == "s" else 0.0)
            ticks.append((x, f"{ROUTES[route][0][0]}\n{v:g}"))
            for off, (predict, (text, color)) in zip((-0.2, 0.2), CONTROL.items()):
                ok, bad = limits(rows, route, key, predict, v)
                ax.bar(x + off, ok, 0.36, color=color, label=text if i == 0 else None)
                ax.annotate(f"{ok:g}", (x + off, ok), ha="center", va="bottom", fontsize=7)
                print(f"{route} {key:<7}{v:<5g}{text:<18}{ok:g} -> {bad}")
        ax.set_xticks([t[0] for t in ticks], [t[1] for t in ticks])
        ax.set_xlabel("Route and leader speed (m/s)")
        style(ax, label)
        ax.set_ylim(top=ax.get_ylim()[1] * 1.15)
        ax.legend(frameon=False, fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(os.path.join(PLOTS_DIR, "routes.png"), dpi=200)


if __name__ == "__main__":
    main()
