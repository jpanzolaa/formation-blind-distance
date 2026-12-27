"""Métricas de red (OMNeT++/INET) y de formación (Webots) por corrida y por escenario.

Red (consignas k = 0..2200 de cada seguidor):
- E2E: llegada - envío, solo paquetes entregados.
- Jitter: media de |retardo_k - retardo_(k-1)| entre consignas consecutivas entregadas.
  No es la Ec. (12) literal, |TR_i - TR_(i-1)|, que incluye el periodo de 10 ms.
- AoI: edad de la consigna más reciente recibida, integrada de forma exacta. Los
  paquetes que llegan después de uno más nuevo no la reducen. Solo cuenta hasta los 22 s:
  después el líder ya no envía y una última consigna retransmitida inflaría el pico.
- Perdidos: consignas nunca entregadas.
- Descartes AP: desbordes de cola en a0 (control + respuestas al tráfico de fondo).

Formación (ventana fija de 22 s, igual para todas las corridas):
- e_i(t): distancia de cada seguidor a su posición objetivo ideal en ese instante.
- IAE, ISE, ITAE sobre la media de e_i; error RMS y máximo.
- sigma(d_i0), distancia mínima entre robots y contacto.
- t_R: primer instante desde el que todos quedan a menos de 10 cm del objetivo con el
  líder detenido. Sin valor si no ocurre (formación no completada).
"""

import csv
import math
import os
import re
import statistics

from net_trace import AGENTS, N_SETPOINTS, REPO_ROOT, RESULTS_DIR, TX_PERIOD, load_trace, vec_path

LOGS_DIR = os.path.join(REPO_ROOT, "cosim_bridge", "logs")
PLOTS_DIR = os.path.join(REPO_ROOT, "cosim_bridge", "plots")
OUT_DIR = os.path.join(REPO_ROOT, "cosim_bridge", "metrics")

BASELINE = [f"f{i}" for i in range(10)]
MITIGATION = [f"{f}_{m}" for f in ("f5", "f9") for m in ("80211g", "hcf", "edca", "udp")]
SCENARIOS = BASELINE + MITIGATION
N_RUNS = 10

CONTACT_DIST = 0.45   # m entre centros: por debajo, los chasis (~0.45 x 0.38 m) pueden tocarse
SETTLE_TOL = 0.10     # m
HORIZON = (N_SETPOINTS - 1) * TX_PERIOD  # s
T_CRIT = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262}


def percentile(values, p):
    s = sorted(values)
    pos = (len(s) - 1) * p / 100.0
    lo = math.floor(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def aoi(arrivals, end_time=math.inf):
    """AoI media y pico (s) de {k: llegada}, de la primera llegada útil a la última o a end_time."""
    fresh, newest = [], -1
    for t, k in sorted((t, k) for k, t in arrivals.items()):
        if k > newest:
            newest = k
            if fresh and fresh[-1][0] == t:
                fresh[-1] = (t, k)
            else:
                fresh.append((t, k))
    if fresh[-1][0] > end_time:
        fresh = [f for f in fresh if f[0] < end_time] + [(end_time, None)]
    area = peak = 0.0
    for (t0, k0), (t1, _) in zip(fresh, fresh[1:]):
        start, end = t0 - k0 * TX_PERIOD, t1 - k0 * TX_PERIOD
        area += (end ** 2 - start ** 2) / 2.0
        peak = max(peak, end)
    return area / (fresh[-1][0] - fresh[0][0]), peak


def ap_queue_drops(scenario, run):
    total = 0
    with open(os.path.join(RESULTS_DIR, f"{scenario}-#{run}.sca"), encoding="utf-8") as f:
        for line in f:
            if re.match(r"scalar \S+\.a0\.wlan\[0\]\.mac\.\S*pendingQueue droppedPacketsQueueOverflow:count ", line):
                total += int(float(line.split()[-1]))
    return total


def network_metrics(scenario, run):
    trace = load_trace(scenario, run)
    delays, jitter, means, peaks = [], [], [], []
    for a in AGENTS:
        d = {k: (t - k * TX_PERIOD) * 1000.0 for k, t in trace[a].items()}
        delays += d.values()
        jitter += [abs(d[k] - d[k - 1]) for k in d if k - 1 in d]
        m, p = aoi(trace[a], HORIZON)
        means.append(m * 1000.0)
        peaks.append(p * 1000.0)
    return {
        "e2e_ms": statistics.mean(delays),
        "p95_ms": percentile(delays, 95),
        "p99_ms": percentile(delays, 99),
        "jitter_ms": statistics.mean(jitter),
        "aoi_ms": statistics.mean(means),
        "peak_aoi_ms": max(peaks),
        "lost_pct": 100.0 * (1.0 - len(delays) / (len(AGENTS) * N_SETPOINTS)),
        "ap_drops": ap_queue_drops(scenario, run),
    }


def read_log(scenario, run):
    with open(os.path.join(LOGS_DIR, f"robotics_{scenario}_r{run}.csv"), encoding="utf-8") as f:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def formation_metrics(rows):
    dt = rows[1]["t"] - rows[0]["t"]
    err = [[r["ex1"], r["ex2"], r["ex3"]] for r in rows]
    mean_err = [sum(e) / 3.0 for e in err]

    def dist(r, i, j):
        return math.hypot(r[f"x{i}"] - r[f"x{j}"], r[f"y{i}"] - r[f"y{j}"])

    min_dist = min(dist(r, i, j) for r in rows for i in range(4) for j in range(i))
    t_r = math.nan
    for r, e in zip(reversed(rows), reversed(err)):
        if not r["ref_done"] or max(e) > SETTLE_TOL:
            break
        t_r = r["t"]
    out = {
        "iae": sum(mean_err) * dt,
        "ise": sum(e * e for e in mean_err) * dt,
        "itae": sum(r["t"] * e for r, e in zip(rows, mean_err)) * dt,
        "rms_cm": 100.0 * math.sqrt(sum(x * x for e in err for x in e) / (3 * len(err))),
        "max_cm": 100.0 * max(max(e) for e in err),
        "min_dist_m": min_dist,
        "contact": float(min_dist < CONTACT_DIST),
        "t_r_s": t_r,
    }
    for i in (1, 2, 3):
        out[f"sd_d{i}0_cm"] = 100.0 * statistics.stdev(dist(r, i, 0) for r in rows)
    return out


def summarize(values):
    """(media, semiancho del IC 95 %, n) ignorando valores ausentes."""
    v = [x for x in values if not math.isnan(x)]
    if not v:
        return math.nan, math.nan, 0
    if len(v) == 1:
        return v[0], math.nan, 1
    return statistics.mean(v), T_CRIT[len(v)] * statistics.stdev(v) / math.sqrt(len(v)), len(v)


def collect(scenarios=SCENARIOS, runs=range(N_RUNS)):
    """Una fila por corrida con red y robot; solo corridas con ambas partes."""
    rows = []
    for s in scenarios:
        for r in runs:
            log = os.path.join(LOGS_DIR, f"robotics_{s}_r{r}.csv")
            if os.path.exists(vec_path(s, r)) and os.path.exists(log):
                rows.append({"scenario": s, "run": r, **network_metrics(s, r), **formation_metrics(read_log(s, r))})
    return rows


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    rows = collect()
    if not rows:
        raise SystemExit("No hay corridas completas (red + robot).")
    os.makedirs(OUT_DIR, exist_ok=True)
    write_csv(os.path.join(OUT_DIR, "per_run.csv"), rows)

    keys = [k for k in rows[0] if k not in ("scenario", "run")]
    summary = []
    for s in SCENARIOS:
        group = [r for r in rows if r["scenario"] == s]
        if not group:
            continue
        line = {"scenario": s, "n": len(group), "completed": sum(not math.isnan(r["t_r_s"]) for r in group)}
        for k in keys:
            line[k], line[f"{k}_ci95"], _ = summarize([r[k] for r in group])
        summary.append(line)
    write_csv(os.path.join(OUT_DIR, "summary.csv"), summary)

    cols = [("e2e_ms", 2), ("p99_ms", 1), ("jitter_ms", 2), ("aoi_ms", 1), ("peak_aoi_ms", 0), ("lost_pct", 1),
            ("ap_drops", 0), ("rms_cm", 2), ("max_cm", 1), ("iae", 3), ("min_dist_m", 2), ("t_r_s", 2)]
    print(f"{'esc':<10}{'n':>3}{'compl':>6}" + "".join(f"{c:>16}" for c, _ in cols))
    for r in summary:
        print(f"{r['scenario']:<10}{r['n']:>3}{r['completed']:>6}"
              + "".join(f"{r[c]:.{d}f}±{r[c + '_ci95']:.{d}f}".rjust(16) for c, d in cols))


if __name__ == "__main__":
    main()
