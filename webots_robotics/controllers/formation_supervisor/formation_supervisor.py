"""Supervisor Webots de la formación, acoplado al puente de red (TCP).

El líder a0 sigue una U (o la ruta de COSIM_CASE) y cada 10 ms envía a a1..a3 su posición objetivo. Los
seguidores solo conocen las consignas que el puente les entrega.

Variables de entorno: COSIM_SCENARIO, COSIM_RUN, COSIM_BRIDGE_PORT, COSIM_LOG,
WEBOTS_BATCH_QUIT. Con COSIM_SCENARIO=ideal no usa red (entrega inmediata).
COSIM_CASE (JSON, opcional) cambia el experimento: speed (m/s), period (s), horizon (s),
leader_delay (s), path ("u" o "s"), receiver (opciones de SetpointReceiver: window, turn_window,
clock_offset), noise (opciones de Localizer: sigma, sigma_th, seed), predict/max_age (compensador de la edad del dato) y channel, el canal impuesto que aplica el puente (ver bridge_server).
"""

import csv
import json
import math
import os
import socket
import struct
import sys
import time
import traceback

from controller import Supervisor

import formation_core as fc

SCENARIO = os.environ.get("COSIM_SCENARIO", "ideal")
RUN = int(os.environ.get("COSIM_RUN", "0"))
HOST = os.environ.get("COSIM_BRIDGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("COSIM_BRIDGE_PORT", "19999"))
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
LOG_PATH = os.environ.get(
    "COSIM_LOG", os.path.join(REPO_ROOT, "cosim_bridge", "logs", f"robotics_{SCENARIO}_r{RUN}.csv"))
CASE = json.loads(os.environ.get("COSIM_CASE", "{}"))
PERIOD = CASE.get("period", fc.TX_PERIOD)
LOG_PERIOD = 0.01  # s, independiente del periodo de envío
ROBOTS = ("a0",) + fc.FOLLOWERS


class Bridge:
    def __init__(self):
        for attempt in range(40):
            try:
                self.sock = socket.create_connection((HOST, PORT), timeout=10.0)
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise ConnectionError(f"No hay puente en {HOST}:{PORT}")
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.file = self.sock.makefile("r", encoding="utf-8")
        ack = self.call({"cmd": "init", "scenario": SCENARIO, "run": RUN,
                         "period": PERIOD, "channel": CASE.get("channel")})
        if ack.get("status") != "ok":
            raise RuntimeError(f"El puente rechazó {SCENARIO} r{RUN}: {ack}")

    def call(self, msg):
        self.sock.sendall((json.dumps(msg) + "\n").encode("utf-8"))
        line = self.file.readline()
        if not line:
            raise ConnectionError("El puente cerró la conexión")
        return json.loads(line)


def pose_2d(node):
    p, r = node.getPosition(), node.getOrientation()
    return p[0], p[1], math.atan2(r[3], r[0])


def run(sup):
    step_ms = int(sup.getBasicTimeStep())
    dt = step_ms / 1000.0
    tx_every = round(PERIOD / dt)
    log_every = round(LOG_PERIOD / dt)
    delay = round(CASE.get("leader_delay", 0.0) / dt)
    emitter = sup.getDevice("cmd_emitter")
    nodes = {n: sup.getFromDef(n.upper()) for n in ROBOTS}
    # Sin red solo si se pide de forma explícita; un fallo del puente aborta la corrida.
    bridge = None if SCENARIO == "ideal" else Bridge()

    path = fc.PATHS[CASE.get("path", "u")](dt, speed=CASE.get("speed", fc.LEADER_SPEED))
    trackers = {n: fc.Tracker(dt) for n in ROBOTS}
    poses = {n: pose_2d(node) for n, node in nodes.items()}
    receivers = {n: fc.SetpointReceiver(poses[n], period=PERIOD, predict=CASE.get("predict"),
                                          max_age=CASE.get("max_age", fc.MAX_AGE),
                                          **CASE.get("receiver", {})) for n in fc.FOLLOWERS}
    sensors = {n: fc.Localizer(n, dt, **CASE.get("noise", {})) for n in ROBOTS}

    pending = {n: [] for n in fc.FOLLOWERS}
    video = None
    if os.environ.get("COSIM_VIDEO"):
        import video_hook
        video = video_hook.Recorder(sup, dt, os.environ["COSIM_VIDEO"])

    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    tmp = LOG_PATH + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["t", "x0", "y0", "theta0", "x1", "y1", "x2", "y2", "x3", "y3",
                      "ex1", "ex2", "ex3", "k1", "k2", "k3", "ref_done"])
        for i in range(int(round(CASE.get("horizon", fc.HORIZON) / dt)) + 1):
            t = i * dt
            poses = {n: pose_2d(node) for n, node in nodes.items()}
            # El error se evalúa con las poses reales; el control solo ve las medidas
            ideal = fc.formation_targets(*poses["a0"])
            if video:
                video.frame(i, poses, ideal)
            seen = {n: sensors[n].measure(i, poses[n]) for n in ROBOTS}
            send = i % tx_every == 0
            k = i // tx_every
            if send:
                targets = fc.formation_targets(*seen["a0"])
                if bridge is None:
                    delivered = {n: [[t, k, *targets[n]]] for n in fc.FOLLOWERS}
                else:
                    delivered = bridge.call({"cmd": "step", "k": k, "targets": targets})["delivered"]
                for n, pkts in delivered.items():
                    pending[n] += pkts
            for n in fc.FOLLOWERS:
                while pending[n] and pending[n][0][0] <= t + 1e-9:
                    receivers[n].receive(*pending[n].pop(0)[1:])

            for n in ROBOTS:
                ref = path.at(max(0, i - delay)) if n == "a0" else receivers[n].reference(t)
                emitter.send(struct.pack("4sdd", n.encode(), *trackers[n].command(seen[n], ref)))

            if i % log_every == 0:
                err = [math.dist(poses[n][:2], ideal[n]) for n in fc.FOLLOWERS]
                out.writerow([f"{t:.3f}"] + [f"{v:.5f}" for v in poses["a0"]]
                             + [f"{v:.5f}" for n in fc.FOLLOWERS for v in poses[n][:2]]
                             + [f"{e:.5f}" for e in err]
                             + [receivers[n].hist[-1][0] for n in fc.FOLLOWERS]
                             + [int(i - delay >= len(path.points))])
            if sup.step(step_ms) == -1:
                return
    os.replace(tmp, LOG_PATH)
    print(f"[Webots] {SCENARIO} r{RUN} -> {LOG_PATH}")


def main():
    sup = Supervisor()
    ok = 1
    try:
        run(sup)
        ok = 0
    except Exception:
        # Antes de cerrar Webots: si no, el error se pierde
        traceback.print_exc()
        sys.stderr.flush()
    finally:
        if os.environ.get("WEBOTS_BATCH_QUIT") == "1":
            sup.simulationQuit(ok)
            sup.step(int(sup.getBasicTimeStep()))


if __name__ == "__main__":
    main()
