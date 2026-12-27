"""Rehace desde los datos brutos todos los resultados del artículo y los compara con los publicados.

1. Descomprime data/*.tar.xz (trazas de OMNeT++ y registros de Webots).
2. Recalcula metrics/*.csv y genera las tablas y figuras en manuscript_cep/.
3. Compara cada CSV y cada tabla con la versión publicada, y las cifras citadas en el texto.

No vuelve a simular: para eso, ver el README. Uso: python reproduce.py
"""

import csv
import glob
import math
import os
import subprocess
import sys
import tarfile

from net_trace import REPO_ROOT
from pack_data import DATA, SETS

HERE = os.path.dirname(os.path.abspath(__file__))
CSVS = ("per_run", "summary", "limits", "net_compensated", "robustness")
TABLES = os.path.join(REPO_ROOT, "manuscript_cep", "tables")


def unpack():
    for name, (folder, _, _) in SETS.items():
        os.makedirs(folder, exist_ok=True)
        with tarfile.open(os.path.join(DATA, name + ".tar.xz")) as tar:
            tar.extractall(folder, filter="data")
        print(f"descomprimido {name}", flush=True)


def run(*commands):
    """Ejecuta los guiones a la vez y se detiene si alguno falla."""
    procs = [(c, subprocess.Popen([sys.executable, *c], cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
             for c in commands]
    outs = [(c, p.communicate()[0], p.returncode) for c, p in procs]
    for c, out, code in outs:
        print(f"{' '.join(c)}: {'ok' if code == 0 else 'ERROR'}", flush=True)
        if code:
            raise SystemExit(out)
    return outs[-1][1]


def snapshot():
    out = {}
    for name in CSVS:
        with open(os.path.join(HERE, "metrics", name + ".csv"), encoding="utf-8", newline="") as f:
            out[name + ".csv"] = list(csv.reader(f))
    for path in sorted(glob.glob(os.path.join(TABLES, "*.tex"))):
        with open(path, encoding="utf-8") as f:
            out[os.path.basename(path)] = [[line] for line in f.read().splitlines()]
    return out


def same(a, b):
    try:
        x, y = float(a), float(b)
    except ValueError:
        return a == b
    return (math.isnan(x) and math.isnan(y)) or math.isclose(x, y, rel_tol=1e-6, abs_tol=1e-9)


def main():
    published = snapshot()
    unpack()
    run(["analyze_metrics.py"], ["limit_sweep.py", "analyze"], ["robustness.py", "analyze"])
    run(["net_compensated.py"])
    run(["make_paper_assets.py"])
    checks = run(["check_paper_numbers.py"])
    new, bad = snapshot(), 0
    for name, old in published.items():
        rows = new[name]
        ok = len(rows) == len(old) and all(len(a) == len(b) and all(map(same, a, b)) for a, b in zip(rows, old))
        bad += not ok
        print(f"{name}: {len(rows)} filas, {'coincide con lo publicado' if ok else 'DISTINTO'}")
    print(checks.strip().splitlines()[-1])
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
