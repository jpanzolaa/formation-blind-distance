"""Comprime en data/ los datos brutos de las simulaciones que respaldan el artículo.

Solo hace falta tras volver a simular. reproduce.py los descomprime.
"""

import glob
import os
import tarfile
from concurrent.futures import ProcessPoolExecutor

from net_trace import REPO_ROOT, RESULTS_DIR

DATA = os.path.join(REPO_ROOT, "data")
LOGS = os.path.join(REPO_ROOT, "cosim_bridge", "logs")
LIMITS = os.path.join(REPO_ROOT, "cosim_bridge", "logs_limits")
# archivo: (carpeta, patrones, prefijo excluido)
SETS = {"omnetpp_traces": (RESULTS_DIR, ("*.vec", "*.sca"), None),
        "webots_network": (LOGS, ("*.csv",), None),
        "webots_limits": (LIMITS, ("*.csv",), "rob_"),
        "webots_robustness": (LIMITS, ("rob_*.csv",), None)}


def anonymous(info):
    """Sin usuario ni fecha: el archivo solo depende del contenido."""
    info.uid = info.gid = info.mtime = 0
    info.uname = info.gname = ""
    info.mode = 0o644
    return info


def pack(name):
    folder, patterns, skip = SETS[name]
    files = sorted(f for p in patterns for f in glob.glob(os.path.join(folder, p))
                   if not (skip and os.path.basename(f).startswith(skip)))
    out = os.path.join(DATA, name + ".tar.xz")
    with tarfile.open(out, "w:xz", preset=6) as tar:
        for f in files:
            tar.add(f, arcname=os.path.basename(f), filter=anonymous)
    return f"{name}: {len(files)} archivos, {os.path.getsize(out) / 1e6:.1f} MB"


def main():
    os.makedirs(DATA, exist_ok=True)
    with ProcessPoolExecutor(len(SETS)) as pool:
        for line in pool.map(pack, SETS):
            print(line)


if __name__ == "__main__":
    main()
