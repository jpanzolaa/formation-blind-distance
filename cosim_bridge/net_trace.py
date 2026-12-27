"""Lee las trazas de OMNeT++ (.vec) como entregas por paquete: consigna k -> llegada.

Cada consigna k sale en T0 + k*10 ms. El vector endToEndDelay da (llegada, retardo),
así que k = (llegada - retardo - T0) / 10 ms. Una k ausente es un paquete perdido
(o aún sin entregar al terminar la simulación).
"""

import os
import re

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RESULTS_DIR = os.path.join(REPO_ROOT, "omnetpp_network", "simulations", "results_v2")

T0 = 2.0            # inicio del envío de consignas en la simulación de red (s)
TX_PERIOD = 0.01    # s
N_SETPOINTS = 2201  # k = 0..2200 (22 s)
AGENTS = ("a1", "a2", "a3")


def vec_path(scenario, run):
    return os.path.join(RESULTS_DIR, f"{scenario}-#{run}.vec")


def load_trace(scenario, run, path=None):
    """Devuelve {agente: {k: llegada relativa a T0 (s)}}."""
    ids, out = {}, {a: {} for a in AGENTS}
    with open(path or vec_path(scenario, run), encoding="utf-8") as f:
        for line in f:
            if line.startswith("vector "):
                parts = line.split()
                m = re.search(r"\.(a[123])\.app\[0\]", parts[2])
                if m and parts[3] == "endToEndDelay:vector":
                    ids[parts[1]] = m.group(1)
            elif line[:1].isdigit():
                vid, _event, t, delay = line.split()
                agent = ids.get(vid)
                if agent is None:
                    continue
                t, delay = float(t), float(delay)
                pos = (t - delay - T0) / TX_PERIOD
                k = round(pos)
                if abs(pos - k) > 1e-3:
                    raise ValueError(f"{scenario} r{run} {agent}: envío fuera de la rejilla de 10 ms ({pos})")
                # Un mensaje TCP partido en segmentos está completo con su último trozo
                if 0 <= k < N_SETPOINTS:
                    out[agent][k] = max(out[agent].get(k, 0.0), t - T0)
    if any(not d for d in out.values()):
        raise ValueError(f"{scenario} r{run}: hay agentes sin ninguna entrega")
    return out
