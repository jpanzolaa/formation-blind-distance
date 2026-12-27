"""Busca cuánta degradación tolera la formación: velocidad, periodo de envío y cortes.

Canal impuesto (no OMNeT++): latencia fija igual a la media de f0 y, si se pide, un corte
que pierde todas las consignas enviadas a los tres seguidores durante D segundos.

Criterio de fallo, fijado antes de ejecutar el barrido:
- contacto: dos robots a menos de 0.45 m entre centros;
- desvío: algún seguidor a 0.5 m o más de su objetivo (la mitad de la distancia de seguridad);
- sin recuperar: no todos quedan a menos de 10 cm al final, 4.5 s después del último evento.

Uso: python limit_sweep.py model            modelo cinemático rápido, solo orienta
     python limit_sweep.py webots [--sweeps speed period outage combined ...] [--jobs 6]
     python limit_sweep.py analyze          metrics/limits.csv desde los registros
"""

import argparse
import csv
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import analyze_metrics as am
import run_webots as rw
from bridge_server import imposed_channel
from net_trace import REPO_ROOT

sys.path.insert(0, os.path.join(REPO_ROOT, "webots_robotics", "controllers", "formation_supervisor"))
import formation_core as fc  # noqa: E402

LOGS = os.path.join(REPO_ROOT, "cosim_bridge", "logs_limits")
LATENCY = 0.002     # s, media de f0
MAX_ERROR = 0.5     # m
TAIL = 4.64         # s tras el último evento (como en la campaña principal: 22 - 17.36)
DT = 0.002


def make_case(speed, period=0.01, outage=0.0, where=0.0, delay=0.0, predict=None, route="u"):
    """where: fracción del recorrido del líder en la que empieza el corte."""
    path = fc.PATHS[route](DT, speed=speed)
    end, outages = path.duration + delay, []
    if outage:
        s, i = 0.0, 0
        while s < where * path.length:
            s += path.points[i][3] * DT
            i += 1
        start = round(i * DT + delay, 3)
        outages = [[start, outage]]
        end = max(end, start + outage)
    return {"speed": speed, "period": period, "leader_delay": delay, "horizon": round(end + TAIL, 2), "predict": predict,
            "channel": {"latency": LATENCY, "outages": outages}, **({} if route == "u" else {"path": route})}


def name(speed, period=0.01, outage=0.0, where=0.0, delay=0.0, predict=None, route="u"):
    return f"v{speed * 100:.0f}_T{period * 1000:.0f}_D{outage * 1000:.0f}_w{where * 100:.0f}_l{delay * 1000:.0f}" + (f"_{predict}" if predict else "") + ("" if route == "u" else f"_{route}")


def verdict(rows):
    m = am.formation_metrics(rows)
    why = [w for w, bad in (("contacto", m["min_dist_m"] < am.CONTACT_DIST),
                            ("desvio", m["max_cm"] >= 100 * MAX_ERROR),
                            ("sin recuperar", math.isnan(m["t_r_s"]))) if bad]
    return {"rms_cm": m["rms_cm"], "max_cm": m["max_cm"], "min_dist_m": m["min_dist_m"],
            "failed": int(bool(why)), "why": "+".join(why)}


def simulate(case):
    """Mismo controlador con uniciclos ideales (sin dinámica ni contacto)."""
    path = fc.PATHS[case.get("path", "u")](DT, speed=case["speed"])
    names = ("a0",) + fc.FOLLOWERS
    pose = {"a0": [0.0, 0.0, 0.0]}
    pose.update({n: [*p, 0.0] for n, p in fc.formation_targets(0.0, 0.0, 0.0).items()})
    track = {n: fc.Tracker(DT) for n in names}
    rec = {n: fc.SetpointReceiver(pose[n], period=case["period"], predict=case["predict"],
                                   max_age=case.get("max_age", fc.MAX_AGE), **case.get("receiver", {})) for n in fc.FOLLOWERS}
    sensors = {n: fc.Localizer(n, DT, **case.get("noise", {})) for n in names}
    every, delay = round(case["period"] / DT), round(case["leader_delay"] / DT)
    steps = int(round(case["horizon"] / DT))
    arrivals = imposed_channel(case["period"], **case["channel"], n=steps // every + 1)["a1"]
    due, rows = {}, []
    for i in range(steps + 1):
        ideal = fc.formation_targets(*pose["a0"])
        seen = {n: sensors[n].measure(i, pose[n]) for n in names}
        if i % every == 0 and i // every in arrivals:
            due[math.ceil(arrivals[i // every] / DT - 1e-6)] = (i // every, fc.formation_targets(*seen["a0"]))
        if i in due:
            k, tgt = due.pop(i)
            for n in fc.FOLLOWERS:
                rec[n].receive(k, *tgt[n])
        if i % 5 == 0:
            r = {"t": i * DT, "ref_done": float(i - delay >= len(path.points))}
            for j, n in enumerate(names):
                r[f"x{j}"], r[f"y{j}"] = pose[n][:2]
                if j:
                    r[f"ex{j}"] = math.dist(pose[n][:2], ideal[n])
            rows.append(r)
        cmd = {n: track[n].command(seen[n], path.at(max(0, i - delay)) if n == "a0" else rec[n].reference(i * DT))
               for n in names}
        for n, (vl, vr) in cmd.items():
            v, w = (vl + vr) * fc.WHEEL_RADIUS / 2, (vr - vl) * fc.WHEEL_RADIUS / fc.AXLE_LENGTH
            p = pose[n]
            p[0] += v * math.cos(p[2] + w * DT / 2) * DT
            p[1] += v * math.sin(p[2] + w * DT / 2) * DT
            p[2] += w * DT
    return rows


def model_one(args):
    return args, verdict(simulate(make_case(*args)))


SPEEDS = (0.3, 0.45, 0.6)


# Posiciones del corte más críticas según el modelo: entrada y salida de curva y frenada
CRITICAL = {0.3: (0.24, 0.74, 0.96), 0.45: (0.22, 0.26, 0.76, 0.96), 0.6: (0.26, 0.76, 0.96)}


def compensated():
    """Mismos barridos con el compensador de la edad del dato ("ct")."""
    outages = {0.3: (0.5, 1.0, 1.5, 2.0, 2.5, 2.7, 2.8, 2.9, 3.0),
               0.45: (0.5, 1.0, 1.25, 1.5, 1.7, 1.8, 1.9, 2.0),
               0.6: (0.5, 0.75, 1.0, 1.1, 1.2, 1.3, 1.4)}
    periods = {0.3: (1.0, 1.5, 1.7, 1.8, 1.9, 2.0), 0.45: (0.5, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4),
               0.6: (0.3, 0.5, 0.6, 0.7, 0.8, 0.9)}
    return {
        "ct_speed": [(v, 0.01, 0.0, 0.0, 0.0, "ct") for v in (0.3, 0.45, 0.6, 0.65, 0.67, 0.7, 0.72, 0.75)],
        "ct_outage": [(v, 0.01, D, w, 0.0, "ct") for v in outages for D in outages[v] for w in CRITICAL[v]],
        "ct_period": [(v, T, 0.0, 0.0, round(f * T, 3), "ct") for v in periods for T in periods[v]
                      for f in (0.0, 0.25, 0.5, 0.75)],
    }


# Ruta S: posiciones más críticas de cada controlador entre las 24 probadas en el modelo. El líder va como
# mucho a 0.5 m/s porque el giro cerrado satura las ruedas: falla a 0.65 m/s aun con buena red.
S_CRITICAL = {None: (0.6, 0.76, 0.52, 0.84), "ct": (0.52, 0.84, 0.48, 0.96)}
S_OUTAGES = {(0.3, None): (0.5, 1.0, 1.2, 1.25, 1.3, 1.35), (0.45, None): (0.5, 0.75, 0.8, 0.85, 0.9, 0.95),
             (0.5, None): (0.4, 0.6, 0.7, 0.75, 0.8, 0.85), (0.3, "ct"): (1.0, 2.0, 2.5, 2.7, 2.8, 2.9, 3.0, 3.1, 3.2),
             (0.45, "ct"): (1.0, 1.4, 1.6, 1.7, 1.8, 1.9), (0.5, "ct"): (0.8, 1.1, 1.2, 1.3, 1.4, 1.5)}
S_PERIODS = {(0.3, None): (1.0, 1.2, 1.3, 1.4), (0.45, None): (0.5, 0.7, 0.8, 0.9), (0.5, None): (0.5, 0.6, 0.7),
             (0.3, "ct"): (1.0, 1.4, 1.6, 1.8, 1.9, 2.0), (0.45, "ct"): (0.5, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2),
             (0.5, "ct"): (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)}


def s_route():
    """La misma frontera en una ruta distinta, sin reajustar control ni compensador."""
    out = {}
    for predict, prefix in ((None, "s"), ("ct", "s_ct")):
        out[f"{prefix}_speed"] = [(v, 0.01, 0.0, 0.0, 0.0, predict, "s")
                                  for v in (0.3, 0.45, 0.5, 0.52, 0.55, 0.57, 0.6, 0.62, 0.65)]
        # Los dos cortes más cortos solo en las dos posiciones peores
        out[f"{prefix}_outage"] = [(v, 0.01, D, w, 0.0, predict, "s") for (v, p), Ds in S_OUTAGES.items()
                                   if p == predict for i, D in enumerate(Ds)
                                   for w in S_CRITICAL[predict][:4 if i >= 2 else 2]]
        out[f"{prefix}_period"] = [(v, T, 0.0, 0.0, round(f * T, 3), predict, "s") for (v, p), Ts in S_PERIODS.items()
                                   if p == predict for T in Ts for f in (0.0, 0.25, 0.5, 0.75)]
    return out


def sweeps():
    """Casos (velocidad, periodo, corte, posición del corte, retraso del líder, compensador, ruta)."""
    return {
        "speed": [(v,) for v in (0.3, 0.4, 0.5, 0.6, 0.65, 0.67, 0.68, 0.7, 0.72, 0.75, 0.8)],
        # El retraso del líder cambia la fase entre el recorrido y los envíos
        "period": [(v, T, 0.0, 0.0, round(f * T, 3)) for v in SPEEDS
                   for T in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 1.0, 1.5)
                   for f in ((0.0, 0.5) if T >= 0.4 else (0.0,))]
                  + [(v, T, 0.0, 0.0, 0.0) for v, Ts in ((0.3, (1.2, 1.3, 1.4)), (0.45, (0.8, 0.9)), (0.6, (0.45,)))
                     for T in Ts]
                  # Junto a la frontera, las mismas cuatro fases que con el compensador
                  + [(v, T, 0.0, 0.0, round(f * T, 3)) for v, Ts in ((0.3, (1.2, 1.3, 1.4)), (0.45, (0.7, 0.8, 0.9)),
                                                                     (0.6, (0.4, 0.45, 0.5)))
                     for T in Ts for f in (0.25, 0.5, 0.75)],
        "outage": [(v, 0.01, D, w) for v in SPEEDS
                   for D in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0) for w in (0.1, 0.3, 0.5, 0.7)]
                  # Frontera afinada en la posición más crítica (entrada a la curva)
                  + [(v, 0.01, D, 0.3) for v, Ds in ((0.3, (1.3, 1.35, 1.4)), (0.45, (0.8, 0.85, 0.9, 0.95)),
                                                     (0.6, (0.55, 0.6, 0.65, 0.7))) for D in Ds],
        "combined": [(0.6, T, D, w) for T in (0.1, 0.2, 0.3, 0.4)
                     for D in (0.25, 0.5, 0.75, 1.0) for w in (0.3, 0.5)],
        # El controlador sin compensador, en las posiciones críticas del compensado
        "base_check": [(v, 0.01, D, w) for v, Ds in ((0.3, (1.25, 1.3)), (0.45, (0.85, 0.9)), (0.6, (0.6, 0.65)))
                       for D in Ds for w in CRITICAL[v]],
        **compensated(),
        **s_route(),
    }


def peak_age(arrivals, period):
    ks = sorted(arrivals)
    return max(arrivals[b] - a * period for a, b in zip(ks, ks[1:]))


def log_of(args):
    return os.path.join(LOGS, name(*args) + ".csv")


def run_cases(cases, workers, timeout=300):
    os.makedirs(LOGS, exist_ok=True)
    todo = [c for c in dict.fromkeys(cases) if not os.path.exists(log_of(c))]
    print(f"{len(todo)} corridas pendientes", flush=True)
    ok = rw.run_batch([(name(*c), 0, timeout, log_of(c), make_case(*c)) for c in todo], workers)
    print(f"{sum(ok)}/{len(ok)} corridas correctas")
    return all(ok)


def read(path):
    with open(path, encoding="utf-8") as f:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def analyze(workers=8):
    """Un renglón por caso con Webots y, al lado, lo que predice el modelo."""
    cases = [(s, c) for s, cs in sweeps().items() for c in cs if os.path.exists(log_of(c))]
    with ProcessPoolExecutor(workers) as pool:
        model = dict(pool.map(model_one, list(dict.fromkeys(c for _, c in cases)), chunksize=4))
    rows = []
    for s, c in cases:
        speed, period, outage, where, delay, predict, route = c + (0.01, 0.0, 0.0, 0.0, None, "u")[len(c) - 1:]
        case = make_case(*c)
        n = int(case["horizon"] / period) + 1
        # Edad máxima real: un corte corto puede no coincidir con ningún envío
        age = peak_age(imposed_channel(period, n=n, **case["channel"])["a1"], period)
        rows.append({"sweep": s, "route": route, "speed": speed, "period": period, "outage": outage, "where": where,
                     "leader_delay": delay, "predict": predict or "", "peak_age_s": age, "blind_dist_m": speed * age,
                     **verdict(read(log_of(c))),
                     **{f"model_{k}": v for k, v in model[c].items()}})
    os.makedirs(am.OUT_DIR, exist_ok=True)
    am.write_csv(os.path.join(am.OUT_DIR, "limits.csv"), rows)
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("model", "webots", "analyze"))
    p.add_argument("--sweeps", nargs="+", default=list(sweeps()), choices=list(sweeps()))
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    cases = [c for s in a.sweeps for c in sweeps()[s]]
    if a.mode == "webots":
        raise SystemExit(0 if run_cases(cases, a.jobs) else 1)
    if a.mode == "model":
        with ProcessPoolExecutor(a.jobs) as pool:
            for c, r in pool.map(model_one, cases, chunksize=4):
                print(f"{name(*c):<32}max {r['max_cm']:6.1f} cm  min {r['min_dist_m']:.2f} m  {r['why'] or 'ok'}")
    else:
        rows = analyze()
        print(f"{len(rows)} casos -> metrics/limits.csv")


if __name__ == "__main__":
    main()
