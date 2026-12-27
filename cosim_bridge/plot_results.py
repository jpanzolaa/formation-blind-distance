"""Figuras a partir de metrics/per_run.csv y de los registros por corrida.

Ejecutar antes analyze_metrics.py. Escribe en cosim_bridge/plots/ (no toca el manuscrito).
"""

import csv
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_metrics import BASELINE, OUT_DIR, PLOTS_DIR, read_log, summarize

BLUE, GREY = "#2a78d6", "#6b6b6b"
ROBOT_COLORS = {0: "#222222", 1: "#2a78d6", 2: "#d9730d", 3: "#1a8f5a"}
MIT_LABELS = ["802.11b\nTCP", "802.11g\nTCP", "HCF, no\npriority", "EDCA\npriority", "802.11b\nUDP"]
MIT_SUFFIX = ["", "_80211g", "_hcf", "_edca", "_udp"]


def style(ax, ylabel):
    ax.set_ylabel(ylabel)
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color="#e3e3e3", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)


def points(ax, runs, scenarios, labels, key):
    """Cada corrida como punto y la media con su IC del 95 %."""
    for i, s in enumerate(scenarios):
        vals = [float(r[key]) for r in runs if r["scenario"] == s]
        if not vals:
            continue
        ax.plot([i] * len(vals), vals, "o", ms=4, color=BLUE, alpha=0.3, mew=0)
        mean, ci, n = summarize(vals)
        ax.errorbar(i, mean, yerr=ci if n > 1 else None, fmt="_", ms=16, mew=2, color="#222222", capsize=4, lw=1.4)
    ax.set_xticks(range(len(scenarios)), labels)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(PLOTS_DIR, name), dpi=200)
    plt.close(fig)


def main():
    os.makedirs(PLOTS_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "per_run.csv"), encoding="utf-8") as f:
        runs = list(csv.DictReader(f))
    metrics = [("e2e_ms", "Mean latency (ms)"), ("peak_aoi_ms", "Peak AoI (ms)"),
               ("jitter_ms", "Mean jitter (ms)"), ("rms_cm", "Formation RMS error (cm)")]

    fig, axes = plt.subplots(2, 2, figsize=(10, 6.5))
    for ax, (key, label) in zip(axes.flat, metrics):
        points(ax, runs, BASELINE, [f"$f_{i}$" for i in range(10)], key)
        style(ax, label)
    for ax in axes[1]:
        ax.set_xlabel("Background sources")
    save(fig, "baseline_metrics.png")

    fig, axes = plt.subplots(2, 4, figsize=(15, 6.5))
    for row, load in zip(axes, ("f5", "f9")):
        for ax, (key, label) in zip(row, metrics):
            points(ax, runs, [load + m for m in MIT_SUFFIX], MIT_LABELS, key)
            style(ax, label)
            ax.tick_params(axis="x", labelsize=7)
            ax.set_title(f"$f_{load[1]}$", loc="left", fontsize=10)
    save(fig, "mitigation_metrics.png")

    shown = ("f0", "f5", "f9")
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.6), sharex=True, sharey=True)
    for ax, s in zip(axes, shown):
        rows = read_log(s, 0)
        for i, color in ROBOT_COLORS.items():
            ax.plot([r[f"x{i}"] for r in rows], [r[f"y{i}"] for r in rows], color=color,
                    lw=2 if i == 0 else 1.4, label="$a_0$ (leader)" if i == 0 else f"$a_{i}$")
        ax.set_title(f"$f_{s[1]}$ (run 0)", loc="left", fontsize=10)
        ax.set_xlabel("x (m)")
        ax.set_aspect("equal")
        ax.grid(color="#e3e3e3", linewidth=0.8)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("y (m)")
    axes[0].legend(frameon=False, fontsize=8)
    save(fig, "trajectories.png")
    print(f"Figuras en {PLOTS_DIR}")


if __name__ == "__main__":
    main()
