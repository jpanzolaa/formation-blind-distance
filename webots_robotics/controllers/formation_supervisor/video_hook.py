"""Grabación opcional para el video del artículo (COSIM_VIDEO = carpeta de fotogramas).

Solo mueve la cámara y los discos de los objetivos ideales, que no tienen física. El control
y el registro no cambian: video/record_webots.py lo comprueba comparando los registros.
"""

import math
import os

FPS = 25
BACK = (-3.6, -4.2, 4.6)  # m, posición de la cámara respecto al punto que mira


def look_at(d):
    """Rotación eje-ángulo que lleva +x hacia d, con z hacia arriba."""
    n = math.sqrt(sum(c * c for c in d))
    f = [c / n for c in d]
    h = math.hypot(f[0], f[1])
    l = [-f[1] / h, f[0] / h, 0.0]
    u = [f[1] * l[2] - f[2] * l[1], f[2] * l[0] - f[0] * l[2], f[0] * l[1] - f[1] * l[0]]
    ang = math.acos((f[0] + l[1] + u[2] - 1) / 2)
    ax = [l[2] - u[1], u[0] - f[2], f[1] - l[0]]
    n = math.sqrt(sum(c * c for c in ax))
    return [c / n for c in ax] + [ang]


class Recorder:
    def __init__(self, sup, dt, folder):
        self.folder, self.every, self.n = folder, round(1 / FPS / dt), 0
        self.cam = sup.getDevice("video_cam")
        self.cam.enable(int(1000 / FPS))
        me = sup.getSelf()
        me.getField("rotation").setSFRotation(look_at([-c for c in BACK]))
        self.pos = me.getField("translation")
        self.rings = {n: sup.getFromDef("RING_" + n.upper()).getField("translation") for n in ("a1", "a2", "a3")}
        self.mid = None

    def frame(self, i, poses, ideal):
        if i % self.every == 0:
            if i:  # la imagen disponible es la del instante anterior
                self.cam.saveImage(os.path.join(self.folder, f"v_{self.n:05d}.jpg"), 92)
                self.n += 1
            x, y = poses["a0"][:2]
            mx, my = self.mid or (x, y)
            self.mid = (mx + 0.06 * (x - mx), my + 0.06 * (y - my))
            self.pos.setSFVec3f([self.mid[0] + BACK[0], self.mid[1] + BACK[1], BACK[2]])
            for n, field in self.rings.items():
                field.setSFVec3f([*ideal[n], 0.004])
