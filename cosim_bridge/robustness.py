"""Mide cuánto queda de los límites con ruido de medida y relojes desfasados.

Mismo canal impuesto y criterio de fallo que limit_sweep.py. El ruido es gaussiano, se
renueva cada 10 ms y afecta a la pose que mide cada robot de sí mismo; de la del líder
salen las consignas. sigma vale en metros para x, y y en radianes para el rumbo. El error
se evalúa siempre con las poses reales.

Estimadores: "chord", el original, y "fit", que ajusta una parábola a los últimos 0.8 s.
La ventana se eligió con el modelo en la ruta U y no se cambió para la S.

Uso: python robustness.py model | webots [--jobs 6] | analyze
"""

import argparse
import os
from concurrent.futures import ProcessPoolExecutor

import analyze_metrics as am
import limit_sweep as ls
import run_webots as rw

FIT = 0.8            # s
SEEDS = range(5)
SPEED = {"u": 0.6, "s": 0.45}
# Posiciones del corte más críticas con "fit" entre las 24 probadas en el modelo
FIT_CRITICAL = {("u", None): (0.28,), ("u", "ct"): (0.28, 0.76), ("s", None): (0.6,), ("s", "ct"): (0.48, 0.52)}
# Alrededor del límite que da el modelo, que suele ser algo optimista
FIT_OUTAGES = {("u", None, 0.0): (0.55, 0.6, 0.65, 0.7), ("u", None, 0.005): (0.45, 0.5, 0.55, 0.6, 0.65, 0.7),
               ("u", None, 0.01): (0.45, 0.5, 0.55, 0.6, 0.65, 0.7), ("u", "ct", 0.0): (0.8, 0.9, 1.0, 1.1),
               ("u", "ct", 0.005): (0.8, 0.9, 1.0, 1.1), ("u", "ct", 0.01): (0.7, 0.8, 0.9, 1.0),
               ("s", None, 0.0): (0.75, 0.8, 0.85, 0.9), ("s", None, 0.005): (0.75, 0.8, 0.85, 0.9),
               ("s", None, 0.01): (0.75, 0.8, 0.85, 0.9), ("s", "ct", 0.0): (1.5, 1.6, 1.7, 1.8),
               ("s", "ct", 0.005): (1.4, 1.5, 1.6, 1.7), ("s", "ct", 0.01): (1.2, 1.3, 1.4, 1.5)}
FIELDS = ("route", "predict", "estimator", "sigma", "clock", "period", "outage", "where", "phase", "seed")


def cases():
    """{barrido: [caso]} con los campos de FIELDS."""
    def seeds(sigma):
        return SEEDS if sigma else (0,)

    out = {"fit_outage": [(r, p, "fit", sg, 0.0, 0.01, D, w, 0.0, s) for (r, p, sg), Ds in FIT_OUTAGES.items()
                          for D in Ds for w in FIT_CRITICAL[r, p] for s in seeds(sg)],
           "fit_nominal": [("u", p, "fit", sg, 0.0, 0.01, 0.0, 0.0, 0.0, s) for p in (None, "ct")
                           for sg in (0.0, 0.005, 0.01, 0.02) for s in seeds(sg)],
           # El estimador original, dentro de sus límites sin ruido
           "chord_noise": [("u", p, "chord", sg, 0.0, 0.01, D, w, 0.0, s) for p, D, w in
                           ((None, 0.0, 0.0), (None, 0.6, 0.3), ("ct", 1.0, 0.26))
                           for sg in (0.002, 0.005, 0.01) for s in SEEDS],
           # clock > 0: el reloj del seguidor adelanta
           "clock": [("u", "ct", "chord", 0.0, c, 0.01, D, w, 0.0, 0) for c in (-0.2, -0.1, -0.05, 0.05, 0.1, 0.2)
                     for D, w in ((0.0, 0.0), *((D, w) for D in (1.0, 1.1) for w in (0.26, 0.76, 0.96)))]
                    + [("s", "ct", "chord", 0.0, c, 0.01, D, w, 0.0, 0) for c in (-0.1, 0.1)
                       for D in (1.6, 1.7) for w in (0.52, 0.84)],
           "both": [("u", "ct", "fit", 0.01, c, 0.01, D, 0.28, 0.0, s) for c in (-0.05, 0.05)
                    for D in (0.7, 0.8, 0.9) for s in SEEDS],
           # Con periodos largos las cuerdas ya abarcan mucho tiempo: estimador original
           "period_noise": [(r, p, "chord", 0.01, 0.0, T, 0.0, 0.0, round(f * T, 3), s)
                            for r, p, Ts in (("u", None, (0.45, 0.5)), ("u", "ct", (0.6, 0.7, 0.8)),
                                             ("s", None, (0.7, 0.8)), ("s", "ct", (0.8, 0.9, 1.0)))
                            for T in Ts for f in (0.0, 0.25, 0.5, 0.75) for s in range(3)]}
    return out


def build(c):
    d = dict(zip(FIELDS, c))
    case = ls.make_case(SPEED[d["route"]], d["period"], d["outage"], d["where"], d["phase"], d["predict"], d["route"])
    if d["sigma"]:
        case["noise"] = {"sigma": d["sigma"], "sigma_th": d["sigma"], "seed": d["seed"]}
    case["receiver"] = {"clock_offset": d["clock"], **({"fit": FIT} if d["estimator"] == "fit" else {})}
    return case


def name(c):
    d = dict(zip(FIELDS, c))
    return (f"rob_{d['route']}_{d['predict'] or 'hold'}_{d['estimator']}_n{d['sigma'] * 1000:.0f}_c{d['clock'] * 1000:.0f}"
            f"_T{d['period'] * 1000:.0f}_D{d['outage'] * 1000:.0f}_w{d['where'] * 100:.0f}_l{d['phase'] * 1000:.0f}_s{d['seed']}")


def log_of(c):
    return os.path.join(ls.LOGS, name(c) + ".csv")


def model_one(c):
    return c, ls.verdict(ls.simulate(build(c)))


def model(cs, workers):
    with ProcessPoolExecutor(workers) as pool:
        return dict(pool.map(model_one, cs, chunksize=4))


def summary(rows):
    """Fallos y peor error de cada combinación, sumando posiciones, fases y semillas."""
    groups = {}
    for r in rows:
        groups.setdefault((r["sweep"],) + tuple(r[f] for f in FIELDS[:7]), []).append(r)
    for k, g in groups.items():
        print(f"{' '.join(str(x or 0) for x in k):<48} fallos {sum(r['failed'] for r in g):>2}/{len(g):<2} "
              f"max {max(r['max_cm'] for r in g):6.1f} cm  dmin {min(r['min_dist_m'] for r in g):.2f}  "
              f"{', '.join(sorted({r['why'] for r in g if r['why']}))}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("model", "webots", "analyze"))
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    todo = [(s, c) for s, cs in cases().items() for c in cs]
    if a.mode == "webots":
        os.makedirs(ls.LOGS, exist_ok=True)
        # Primero la semilla 0 de todo: una interrupción deja una muestra completa
        cs = sorted((c for c in dict.fromkeys(c for _, c in todo) if not os.path.exists(log_of(c))), key=lambda c: c[-1])
        print(f"{len(cs)} corridas pendientes", flush=True)
        ok = rw.run_batch([(name(c), 0, 300, log_of(c), build(c)) for c in cs], a.jobs)
        print(f"{sum(ok)}/{len(ok)} corridas correctas")
        raise SystemExit(0 if all(ok) else 1)
    if a.mode == "analyze":
        todo = [(s, c) for s, c in todo if os.path.exists(log_of(c))]
    m = model([c for _, c in todo], a.jobs)
    rows = []
    for s, c in todo:
        row = {"sweep": s, **dict(zip(FIELDS, c)), "predict": c[1] or ""}
        if a.mode == "model":
            row.update(m[c])
        else:
            row.update(ls.verdict(ls.read(log_of(c))), **{f"model_{k}": v for k, v in m[c].items()})
        rows.append(row)
    if a.mode == "analyze":
        am.write_csv(os.path.join(am.OUT_DIR, "robustness.csv"), rows)
        print(f"{len(rows)} casos -> metrics/robustness.csv")
    summary(rows)


if __name__ == "__main__":
    main()
