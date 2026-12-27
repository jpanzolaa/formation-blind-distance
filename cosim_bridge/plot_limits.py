"""Figura del límite de la formación a partir de metrics/limits.csv (limit_sweep.py analyze)."""

import csv
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_metrics import OUT_DIR
from limit_sweep import MAX_ERROR
from plot_results import save, style

COLORS = {0.3: "#1a8f5a", 0.45: "#d9730d", 0.6: "#2a78d6"}
MARKERS = {"period": "o", "outage": "s", "combined": "^"}


def worst_by(rows, key):
    """Peor error máximo (cm) para cada valor de key."""
    out = {}
    for r in rows:
        out[r[key]] = max(out.get(r[key], 0.0), r["max_cm"])
    return sorted(out.items())


def main():
    with open(os.path.join(OUT_DIR, "limits.csv"), encoding="utf-8") as f:
        rows = [{k: v if k in ("sweep", "why", "model_why", "predict", "route") else float(v) for k, v in r.items()}
                for r in csv.DictReader(f)]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.4))
    panels = (("outage", "outage", "Blackout duration (s)"), ("period", "period", "Update period (s)"))
    for ax, (sweep, key, label) in zip(axes, panels):
        for v, color in COLORS.items():
            pts = worst_by([r for r in rows if r["sweep"] == sweep and r["speed"] == v], key)
            if pts:
                ax.plot(*zip(*pts), "o-", ms=4, lw=1.4, color=color, label=f"{v:g} m/s")
        ax.set_xlabel(label)
        style(ax, "Worst peak formation error (cm)")
        ax.legend(frameon=False, fontsize=8, title="Leader speed", title_fontsize=8)
    ax = axes[2]
    for sweep, marker in MARKERS.items():
        g = [r for r in rows if r["sweep"] == sweep]
        ax.scatter([r["blind_dist_m"] for r in g], [r["max_cm"] for r in g], s=18, marker=marker,
                   c=[COLORS[r["speed"]] for r in g], alpha=0.6, linewidths=0, label=sweep)
    ax.set_xlabel("Leader travel at peak setpoint age (m)")
    style(ax, "Peak formation error (cm)")
    legend = ax.legend(frameon=False, fontsize=8)
    for h in legend.legend_handles:
        h.set_facecolor("#6b6b6b")
    for ax in axes:
        ax.axhline(100 * MAX_ERROR, color="#b3261e", lw=1.2, ls="--")
        ax.set_ylim(0, 200)
    save(fig, "limits.png")


if __name__ == "__main__":
    main()
