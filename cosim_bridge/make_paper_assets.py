"""Figuras (PDF) y tablas (LaTeX) del manuscrito, generadas desde metrics/*.csv y los registros.

Ejecutar después de analyze_metrics.py, limit_sweep.py analyze y robustness.py analyze. Escribe en
manuscript_cep/figures y manuscript_cep/tables; no escribe ninguna cifra a mano.
"""

import csv
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

import limit_sweep as ls
from analyze_metrics import BASELINE, OUT_DIR, REPO_ROOT
from plot_compensator import worst
from plot_results import points, style
from plot_routes import ROUTES, limits

PAPER = os.path.join(REPO_ROOT, "manuscript_cep")
HOLD, COMP = "#d9730d", "#1f5fa8"
SPEED = {0.3: "#1a8f5a", 0.45: "#d9730d", 0.6: "#2a78d6"}
MARK = {0.3: "s", 0.45: "^", 0.6: "o"}  # el color no basta para distinguir las series
INK, FAIL = "#333333", "#b3261e"
CONTROL = (("", "Zero-order hold", HOLD), ("ct", "Age compensation", COMP))
SAFE = {"": 0.30, "ct": 0.50}  # m; check() comprueba que ningún caso falla por debajo
EXAMPLE = (0.45, 0.01, 1.2, 0.6, 0.0)

plt.rcParams.update({"font.size": 8, "axes.labelsize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
                     "legend.fontsize": 7.5, "pdf.fonttype": 42, "axes.linewidth": 0.7})


def rows_of(name):
    with open(os.path.join(OUT_DIR, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save(fig, name, **kw):
    fig.tight_layout(**kw)
    fig.savefig(os.path.join(PAPER, "figures", name), bbox_inches="tight", metadata={"CreationDate": None})
    plt.close(fig)


def network_cases(rows):
    """Casos distintos de los barridos de red (sin los de velocidad máxima)."""
    keys = ("speed", "period", "outage", "where", "leader_delay", "predict", "route")
    return list({tuple(r[k] for k in keys): r for r in rows if "speed" not in r["sweep"]}.values())


def check(cases):
    for p, lim in SAFE.items():
        below = [r for r in cases if r["predict"] == p and float(r["blind_dist_m"]) < lim]
        assert below and not any(r["failed"] == "1" for r in below), (p, lim)


def fig_network():
    runs = rows_of("per_run.csv")
    fig, axes = plt.subplots(1, 3, figsize=(6.9, 2.2))
    for ax, (key, label) in zip(axes, (("e2e_ms", "Mean latency (ms)"), ("peak_aoi_ms", "Peak AoI (ms)"),
                                       ("rms_cm", "RMS formation error (cm)"))):
        points(ax, runs, BASELINE, [str(i) for i in range(10)], key)
        for line in ax.lines:
            line.set_markersize(min(line.get_markersize(), 7))
        style(ax, label)
        ax.set_xlabel("Background sources")
    save(fig, "network.pdf")


def fig_frontier(rows):
    fig, axes = plt.subplots(1, 2, figsize=(6.9, 2.9), sharey=True)
    for ax, key, label in zip(axes, ("outage", "period"), ("Blackout duration (s)", "Update period (s)")):
        for v, color in SPEED.items():
            for sweeps, ls_ in ((("outage", "base_check") if key == "outage" else ("period",), "--"), ((f"ct_{key}",), "-")):
                pts = worst([r for r in rows if r["sweep"] in sweeps and float(r["speed"]) == v and float(r[key]) > 0], key)
                ax.plot([p[0] for p in pts], [p[1] for p in pts], ls_, lw=1.2, color=color)
                for bad, face in ((False, color), (True, "white")):
                    g = [p for p in pts if p[2] == bad]
                    ax.plot([p[0] for p in g], [p[1] for p in g], MARK[v], ls="", ms=3.8, color=color, mfc=face, mew=1)
        ax.axhline(100 * ls.MAX_ERROR, color=FAIL, lw=0.9, ls=":")
        ax.set_xlabel(label)
        style(ax, "Worst peak error (cm)")
        ax.set_ylim(0, 100)
    axes[1].set_ylabel("")
    handles = [Line2D([], [], color=c, marker=MARK[v], ms=4, label=f"{v:g} m/s") for v, c in SPEED.items()] + [
        Line2D([], [], color=INK, ls="--", label="zero-order hold"),
        Line2D([], [], color=INK, label="age compensation"),
        Line2D([], [], color=INK, ls="", marker="D", ms=3.6, mfc="white", label="fails (open)")]
    fig.legend(handles=handles, frameon=False, ncol=6, loc="upper center", columnspacing=1.2, handlelength=1.8)
    save(fig, "frontier.pdf", rect=(0, 0, 1, 0.93))


def fig_blind(cases, top=150):
    fig, axes = plt.subplots(1, 2, figsize=(6.9, 2.7), sharey=True, sharex=True)
    for ax, (p, title, color) in zip(axes, CONTROL):
        ax.axvspan(0, SAFE[p], color="#e9eef3", lw=0)
        ax.axvline(SAFE[p], color=INK, lw=0.8)
        ax.text(SAFE[p] - 0.02, 0.97 * top, f"no failure\nbelow {SAFE[p]:.2f} m", ha="right", va="top", fontsize=7, color=INK)
        for route, marker in (("u", "o"), ("s", "^")):
            for bad in (False, True):
                g = [r for r in cases if r["predict"] == p and r["route"] == route and (r["failed"] == "1") == bad
                     and float(r["max_cm"]) <= top]
                ax.plot([float(r["blind_dist_m"]) for r in g], [float(r["max_cm"]) for r in g], marker, ms=3.4,
                        color=color, mfc="white" if bad else color, mew=0.7, alpha=0.75, ls="")
        off = sum(float(r["max_cm"]) > top for r in cases if r["predict"] == p)
        print(f"fig_blind {title}: {off} casos fuera de escala")
        ax.axhline(100 * ls.MAX_ERROR, color=FAIL, lw=0.9, ls=":")
        ax.set_title(title, loc="left", fontsize=8)
        ax.set_xlabel("Blind distance (m)")
        style(ax, "Peak formation error (cm)")
        ax.set_ylim(0, top)
        ax.set_xlim(0, 1.25)
    axes[1].set_ylabel("")
    axes[1].legend(handles=[Line2D([], [], color=INK, ls="", marker=m, ms=4, mfc=f, label=t) for m, f, t in (
        ("o", INK, "U route"), ("^", INK, "S route"), ("s", "white", "fails (open marker)"))], frameon=False, loc="upper right")
    save(fig, "blind_distance.pdf")


def fig_example():
    fig, axes = plt.subplots(1, 3, figsize=(6.9, 2.5), gridspec_kw={"width_ratios": (1, 1, 1.25)})
    names = {0: ("leader $a_0$", INK, "-"), 1: ("$a_1$", "#2a78d6", "-"), 2: ("$a_2$", "#d9730d", "--"), 3: ("$a_3$", "#1a8f5a", "-.")}
    start, length = ls.make_case(*EXAMPLE, None, "s")["channel"]["outages"][0]
    for ax, (p, title, color) in zip(axes, CONTROL):
        rows = ls.read(ls.log_of((*EXAMPLE, p or None, "s")))
        for i, (n, c, st) in names.items():
            ax.plot([r[f"x{i}"] for r in rows], [r[f"y{i}"] for r in rows], st, color=c, lw=1.5 if i == 0 else 1, label=n)
        ax.set_title(title, loc="left", fontsize=8)
        ax.set_aspect("equal")
        ax.set_xlabel("x (m)")
        ax.set_xlim(-1.2, 8.2)
        ax.grid(color="#e3e3e3", lw=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        axes[2].plot([r["t"] for r in rows], [100 * max(r[f"ex{j}"] for j in (1, 2, 3)) for r in rows], color=color, lw=1.2,
                     label=title)
    axes[0].set_ylabel("y (m)")
    axes[2].axvspan(start, start + length, color="#dddddd", lw=0, label="blackout")
    axes[2].axhline(100 * ls.MAX_ERROR, color=FAIL, lw=0.9, ls=":")
    style(axes[2], "Largest follower error (cm)")
    axes[2].set_xlabel("Time (s)")
    axes[2].set_ylim(0, 115)
    axes[2].legend(frameon=False, loc="upper left", handlelength=1.4)
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, ncol=4, loc="upper left", bbox_to_anchor=(0.05, 1.0))
    save(fig, "example.pdf", rect=(0, 0, 1, 0.92))


def fig_routes():
    fig, ax = plt.subplots(figsize=(3.3, 2.7))
    for route, st, i in (("u", "--", 1500), ("s", "-", 5200)):
        p = ls.fc.PATHS[route](ls.DT, speed=0.5).points
        ax.plot([q[0] for q in p], [q[1] for q in p], st, color=INK, lw=1.3, label=f"{route.upper()} route")
        x, y, th, _ = p[i]
        t = ls.fc.formation_targets(x, y, th)
        for n, q in t.items():
            ax.plot([x, q[0]], [y, q[1]], color="#999999", lw=0.8)
            ax.plot(*q, "o", ms=4, color=COMP)
            if route == "s":
                ax.annotate(f"$a_{n[1]}$", q, xytext=(4, 3), textcoords="offset points", fontsize=7)
        ax.plot(x, y, "s", ms=4.5, color=INK)
    ax.plot([], [], "s", ms=4.5, color=INK, label="leader $a_0$")
    ax.plot([], [], "o", ms=4, color=COMP, label="follower targets")
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.grid(color="#e3e3e3", lw=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, loc="center left", bbox_to_anchor=(1.0, 0.5))
    save(fig, "routes.pdf")


def noise_limits(rob, route, p, sigma, key="outage", sweep="fit_outage"):
    """(mayor valor sin ningún fallo, primero con alguno) sumando posiciones, fases y semillas."""
    bad = {}
    for r in rob:
        if (r["sweep"], r["route"], r["predict"], float(r["sigma"])) == (sweep, route, p, sigma):
            bad[float(r[key])] = bad.get(float(r[key]), False) or r["failed"] == "1"
    first = min(v for v, b in bad.items() if b)
    return max(v for v in bad if v < first), first  # sin valor por debajo no hay límite: error


def fig_noise(rob):
    fig, axes = plt.subplots(1, 2, figsize=(6.9, 2.6), sharey=True)
    styles = ((0.0, "-", "o"), (0.005, "--", "s"), (0.01, ":", "^"))
    for ax, route in zip(axes, ("u", "s")):
        for p, title, color in CONTROL:
            for sg, st, m in styles:
                g = [r for r in rob if (r["sweep"], r["route"], r["predict"], float(r["sigma"])) == ("fit_outage", route, p, sg)]
                pts = [(D, max(float(r["max_cm"]) for r in g if float(r["outage"]) == D),
                        any(r["failed"] == "1" for r in g if float(r["outage"]) == D)) for D in sorted({float(r["outage"]) for r in g})]
                ax.plot([q[0] for q in pts], [q[1] for q in pts], st, color=color, lw=1.2)
                for D, e, b in pts:
                    ax.plot(D, e, m, ms=4, color=color, mfc="white" if b else color, mew=1)
        ax.axhline(100 * ls.MAX_ERROR, color=FAIL, lw=0.9, ls=":")
        ax.set_title({"u": "U route, 0.6 m/s", "s": "S route, 0.45 m/s"}[route], loc="left", fontsize=8)
        ax.set_xlabel("Blackout duration (s)")
        style(ax, "Worst peak error (cm)")
        ax.set_ylim(30, 75)
    axes[1].set_ylabel("")
    handles = [Line2D([], [], color=c, lw=2, label=t.lower()) for _, t, c in CONTROL] + [
        Line2D([], [], color=INK, ls=st, marker=m, ms=4, label=f"{1000 * sg:.0f} mm") for sg, st, m in styles] + [
        Line2D([], [], color=INK, ls="", marker="D", ms=3.6, mfc="white", label="fails (open)")]
    fig.legend(handles=handles, frameon=False, ncol=6, loc="upper center", columnspacing=1.2, handlelength=2.2)
    save(fig, "noise.pdf", rect=(0, 0, 1, 0.93))


def tab_noise(rob):
    out = []
    for route, v in (("u", 0.6), ("s", 0.45)):
        for sg in (0.0, 0.005, 0.01):
            a, b = (noise_limits(rob, route, p, sg) for p in ("", "ct"))
            out.append(f"{route.upper()} & {v:g} & {1000 * sg:.0f} & {a[0]:.2f} / {a[1]:.2f} & {b[0]:.2f} / {b[1]:.2f} & {b[0] / a[0]:.1f} \\\\")
        if route == "u":
            out.append(r"\midrule")
    table("noise.tex", out)


def table(name, lines):
    with open(os.path.join(PAPER, "tables", name), "w", encoding="utf-8", newline="\n") as f:
        f.write("% Generado por cosim_bridge/make_paper_assets.py; no editar a mano\n" + "\n".join(lines) + "\n")


def pm(r, key, d):
    ci = float(r[key + "_ci95"])
    return f"${float(r[key]):.{d}f} \\pm {ci:.{d}f}$"


def tab_network():
    s = {r["scenario"]: r for r in rows_of("summary.csv")}

    def line(k, label):
        r = s[k]
        return " & ".join([label, pm(r, "e2e_ms", 2), f"{float(r['p99_ms']):.1f}", pm(r, "jitter_ms", 2), pm(r, "aoi_ms", 1),
                           pm(r, "peak_aoi_ms", 0), f"{float(r['lost_pct']):.1f}", pm(r, "rms_cm", 2), pm(r, "max_cm", 1)]) + r" \\"
    table("baseline.tex", [line(k, f"${k[0]}_{k[1]}$") for k in BASELINE])
    kinds = (("", "802.11b DCF, TCP"), ("_80211g", "802.11g"), ("_hcf", "HCF, no priority"), ("_edca", "EDCA, control in AC\\_VO"),
             ("_udp", "UDP control"))
    table("mitigation.tex", [x for f in ("f5", "f9") for x in
                             ([f"\\multicolumn{{9}}{{@{{}}l}}{{\\emph{{${f[0]}_{f[1]}$}}}} \\\\"] + [line(f + k, t) for k, t in kinds]
                              + ([r"\midrule"] if f == "f5" else []))])


def tab_limits(rows):
    out = []
    for route in ROUTES:
        for v in ROUTES[route][1]:
            cells = [route.upper(), f"{v:g}"]
            for key in ("outage", "period"):
                a, b = (limits(rows, route, key, p, v) for p in ("", "ct"))
                cells += [f"{a[0]:.2f} / {a[1]:.2f}", f"{b[0]:.2f} / {b[1]:.2f}", f"{b[0] / a[0]:.1f}"]
            out.append(" & ".join(cells) + r" \\")
        if route == "u":
            out.append(r"\midrule")
    table("limits.tex", out)


def main():
    for d in ("figures", "tables"):
        os.makedirs(os.path.join(PAPER, d), exist_ok=True)
    rows = rows_of("limits.csv")
    cases = network_cases(rows)
    check(cases)
    fig_network()
    fig_frontier(rows)
    fig_blind(cases)
    fig_example()
    fig_routes()
    tab_network()
    tab_limits(rows)
    rob = rows_of("robustness.csv")
    fig_noise(rob)
    tab_noise(rob)


if __name__ == "__main__":
    main()
