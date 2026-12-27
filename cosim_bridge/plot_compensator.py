"""Error máximo con y sin compensador a partir de metrics/limits.csv."""

import csv
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from analyze_metrics import OUT_DIR, PLOTS_DIR
from limit_sweep import MAX_ERROR
from plot_limits import COLORS
from plot_results import style


def worst(rows, key):
    """(x, peor error, ¿falla algún caso?) para cada valor de key."""
    out = {}
    for r in rows:
        x = float(r[key])
        e, bad = out.get(x, (0.0, False))
        out[x] = max(e, float(r["max_cm"])), bad or r["failed"] == "1"
    return [(x, *v) for x, v in sorted(out.items())]


def main():
    with open(os.path.join(OUT_DIR, "limits.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, key, label in zip(axes, ("outage", "period"), ("Blackout duration (s)", "Update period (s)")):
        for v, color in COLORS.items():
            for sweeps, ls in (((key, "base_check") if key == "outage" else (key,), "--"), ((f"ct_{key}",), "-")):
                pts = worst([r for r in rows if r["sweep"] in sweeps and float(r["speed"]) == v
                             and float(r[key]) > 0], key)
                ax.plot([p[0] for p in pts], [p[1] for p in pts], ls, lw=1.4, color=color)
                for bad, face in ((False, color), (True, "white")):
                    g = [p for p in pts if p[2] == bad]
                    ax.plot([p[0] for p in g], [p[1] for p in g], "o", ms=5, color=color, mfc=face)
        ax.axhline(100 * MAX_ERROR, color="#b3261e", lw=1, ls=":")
        ax.set_xlabel(label)
        style(ax, "Worst peak formation error (cm)")
        ax.set_ylim(0, 100)
    axes[1].set_ylabel("")
    grey = "#444444"
    handles = [Line2D([], [], color=c, label=f"{v:g} m/s") for v, c in COLORS.items()] + [
        Line2D([], [], color=grey, ls="--", label="zero-order hold"),
        Line2D([], [], color=grey, label="age compensation"),
        Line2D([], [], color=grey, ls="", marker="o", mfc="white", label="fails criterion")]
    fig.legend(handles=handles, frameon=False, fontsize=8, ncol=6, loc="upper center")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(os.path.join(PLOTS_DIR, "compensator.png"), dpi=200)


if __name__ == "__main__":
    main()
