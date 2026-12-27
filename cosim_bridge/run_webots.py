"""Ejecuta corridas Webots en paralelo, cada una con su propio puente y puerto.

Uso: python run_webots.py --scenarios f0 f9 --runs 0 1 2 --jobs 4 [--force]
"""

import argparse
import json
import os
import queue
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import bridge_server
from net_trace import REPO_ROOT, vec_path

WEBOTS = os.environ.get("WEBOTS_EXE", r"C:\Program Files\Webots\msys64\ucrt64\bin\webots.exe")
WORLD = os.path.join(REPO_ROOT, "webots_robotics", "worlds", "formation_u_world.wbt")
LOGS_DIR = os.path.join(REPO_ROOT, "cosim_bridge", "logs")


def log_path(scenario, run):
    return os.path.join(LOGS_DIR, f"robotics_{scenario}_r{run}.csv")


# Un puerto propio por Webots simultáneo. Si está ocupado, Webots prueba los 10
# anteriores, así que se separan 20 y quedan lejos de los puertos efímeros del puente.
webots_ports = queue.Queue()


def run_one(job):
    port = webots_ports.get()
    try:
        return run_webots(*job, webots_port=port)
    finally:
        webots_ports.put(port)


def run_webots(scenario, run, timeout, out=None, case=None, *, webots_port, rendering=False):
    out = out or log_path(scenario, run)
    if os.path.exists(out):
        os.remove(out)  # así un fallo no deja pasar por nuevo un registro viejo
    start = time.time()
    with bridge_server.listen(port=0) as srv:
        srv.settimeout(timeout)
        port = srv.getsockname()[1]

        def serve():
            try:
                bridge_server.handle(srv.accept()[0])
            except OSError:
                pass

        threading.Thread(target=serve, daemon=True).start()
        env = dict(os.environ, COSIM_SCENARIO=scenario, COSIM_RUN=str(run),
                   COSIM_BRIDGE_PORT=str(port), WEBOTS_BATCH_QUIT="1")
        env["COSIM_LOG"] = out
        env["COSIM_CASE"] = json.dumps(case or {})
        cmd = [WEBOTS, "--batch", "--mode=fast", *([] if rendering else ["--no-rendering"]), "--minimize",
               "--stdout", "--stderr", f"--port={webots_port}", WORLD]
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace")
        try:
            text, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            # Solo el árbol del Webots que lanzó esta función
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            text, _ = proc.communicate()
            text += "\n[tiempo agotado]"
    ok = os.path.exists(out)
    print(f"{scenario} r{run}: {'ok' if ok else 'FALLO'} {time.time() - start:.0f}s", flush=True)
    if not ok:
        print(text[-1500:], flush=True)
    return ok


def run_batch(jobs, workers):
    for i in range(workers):
        webots_ports.put(21020 + 20 * i)
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(run_one, jobs))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scenarios", nargs="+", required=True)
    p.add_argument("--runs", nargs="+", type=int, default=list(range(10)))
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--timeout", type=float, default=240)
    p.add_argument("--force", action="store_true", help="repite aunque el registro sea reciente")
    a = p.parse_args()
    jobs = []
    for s in a.scenarios:
        for r in a.runs:
            log = log_path(s, r)
            fresh = (s != "ideal" and os.path.exists(log)
                     and os.path.getmtime(log) > os.path.getmtime(vec_path(s, r)))
            if a.force or not fresh:
                jobs.append((s, r, a.timeout))
    results = run_batch(jobs, a.jobs)
    print(f"{sum(results)}/{len(results)} corridas correctas")
    raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
