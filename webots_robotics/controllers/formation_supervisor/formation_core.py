"""Lógica pura de la formación (sin Webots): trayectoria, geometría y control.

Separada del supervisor para poder probarla sin simulador.
"""

import math
from collections import deque

WHEEL_RADIUS = 0.0975    # m
AXLE_LENGTH = 0.33       # m
MAX_WHEEL_SPEED = 12.3   # rad/s, maxVelocity del PROTO Pioneer3dx R2027a (~1.2 m/s)

# Ganancias del RIAI 2024, definidas para un periodo de 10 ms
KP, KI, KD = 2.0, 0.01, 0.001
TS_GAINS = 0.01

SAFETY_DIST = 1.0        # d1,0 = d2,0 = d3,0 = d
FOLLOWER_ANGLES = {"a1": 0.0, "a2": 2.0 * math.pi / 3.0, "a3": -2.0 * math.pi / 3.0}
FOLLOWERS = tuple(FOLLOWER_ANGLES)
TX_PERIOD = 0.01         # periodo de envío de consignas (s)
MAX_AGE = 3.0            # s, edad a partir de la cual el compensador detiene al robot
HORIZON = 22.0           # duración fija de cada corrida (s)

LEADER_SPEED = 0.6       # m/s
K_LATERAL = 1.5          # 1/s, corrección del error lateral en la referencia de rumbo
STOP_SPEED = 0.05        # m/s, por debajo la referencia se considera detenida
DOCK_START = 0.05        # m, con la referencia detenida, error que inicia la aproximación final
DOCK_END = 0.02          # m, error con el que termina


def wrap_angle(a: float) -> float:
    return math.atan2(math.sin(a), math.cos(a))


def clamp(x: float, lim: float) -> float:
    return max(-lim, min(lim, x))


class IncrementalPID:
    """PID incremental, Ec. (9)-(10). Reescala Ki y Kd si el lazo no corre a 10 ms."""

    def __init__(self, dt: float, limit: float, kp=KP, ki=KI, kd=KD):
        self.kp = kp
        self.ki = ki * dt / TS_GAINS
        self.kd = kd * TS_GAINS / dt
        self.limit = limit
        self.u = self.e1 = self.e2 = 0.0

    def update(self, e: float) -> float:
        du = self.kp * (e - self.e1) + self.ki * e + self.kd * (e - 2.0 * self.e1 + self.e2)
        self.u = clamp(self.u + du, self.limit)
        self.e2, self.e1 = self.e1, e
        return self.u


def formation_targets(x0, y0, th0, d=SAFETY_DIST):
    """Ec. (14) con los tres seguidores a distancia d, como indica el texto del RIAI."""
    return {n: (x0 + d * math.cos(th0 + a), y0 + d * math.sin(th0 + a)) for n, a in FOLLOWER_ANGLES.items()}


class Path:
    """Referencia temporal del líder: curvatura(s) dada y perfil de velocidad trapezoidal."""

    def __init__(self, dt, curvature, length, speed=LEADER_SPEED, accel=0.4):
        self.length = length
        t_acc = speed / accel
        self.duration = self.length / speed + t_acc
        self.points = []
        x = y = th = s = t = 0.0
        while t <= self.duration:
            v = max(0.0, min(speed, accel * t, accel * (self.duration - t)))
            k = curvature(s)
            self.points.append((x, y, th, v))
            th_mid = th + 0.5 * v * k * dt
            x += v * math.cos(th_mid) * dt
            y += v * math.sin(th_mid) * dt
            th += v * k * dt
            s += v * dt
            t += dt
        px, py, pth, _ = self.points[-1]
        self.final = (px, py, pth, 0.0)

    def at(self, i):
        return self.points[i] if i < len(self.points) else self.final


class UPath(Path):
    """U con curvatura y velocidad continuas."""

    def __init__(self, dt, speed=LEADER_SPEED, straight=2.0, radius=1.5, ramp=0.8, accel=0.4):
        turn = math.pi * radius + ramp

        def curvature(s):
            c = s - straight
            return max(0.0, min(1.0, c / ramp, (turn - c) / ramp)) / radius

        super().__init__(dt, curvature, 2.0 * straight + turn, speed, accel)


class SPath(Path):
    """S asimétrica: 120 grados a la izquierda (R 2.0 m) y 150 a la derecha (R 1.3 m).

    El giro se invierte sin recta intermedia. La curvatura cambia al mismo ritmo por
    metro que en la U.
    """

    def __init__(self, dt, speed=LEADER_SPEED, straight=1.5, accel=0.4):
        rate = 1.0 / (1.5 * 0.8)
        k1, k2 = 1.0 / 2.0, -1.0 / 1.3
        up, back = k1 / rate, -k2 / rate
        # Cada arco completa su ángulo descontando lo que ya giran sus dos rampas
        arc1 = math.radians(120) / k1 - up
        arc2 = math.radians(150) / -k2 - back
        s, knots = straight, [(0.0, 0.0), (straight, 0.0)]
        for ds, k in ((up, k1), (arc1, k1), (up + back, k2), (arc2, k2), (back, 0.0)):
            s += ds
            knots.append((s, k))

        def curvature(s):
            for (s0, a), (s1, b) in zip(knots, knots[1:]):
                if s < s1:
                    return a + (b - a) * (s - s0) / (s1 - s0)
            return 0.0

        super().__init__(dt, curvature, s + straight, speed, accel)


PATHS = {"u": UPath, "s": SPath}


class Tracker:
    """Seguimiento de una referencia (x, y, rumbo, velocidad) con dos PID incrementales.

    Con la referencia detenida, un error lateral no se puede corregir sin girar: si el
    robot queda a más de DOCK_START, apunta al objetivo, va hacia él (marcha adelante o
    atrás, lo que exija girar menos) hasta DOCK_END y después recupera el rumbo.
    """

    def __init__(self, dt):
        self.lin = IncrementalPID(dt, 1.2)
        self.ang = IncrementalPID(dt, 3.0)
        self.dock = 0  # 0: no; 1: adelante; -1: marcha atrás

    def command(self, pose, ref):
        x, y, th = pose
        rx, ry, rth, rv = ref
        dx, dy = rx - x, ry - y
        e_lon = math.cos(th) * dx + math.sin(th) * dy
        e_lat = -math.sin(rth) * dx + math.cos(rth) * dy
        dist = math.hypot(dx, dy)
        if rv > STOP_SPEED or dist < DOCK_END:
            self.dock = 0
        elif self.dock or dist > DOCK_START:
            # Con histéresis para no alternar el sentido si el objetivo queda justo de lado
            if not self.dock or self.dock * e_lon < -0.2 * dist:
                self.dock = 1 if e_lon >= 0 else -1
        if self.dock:
            heading = math.atan2(self.dock * dy, self.dock * dx)
        else:
            # Con la referencia detenida no se gira por errores laterales pequeños
            blend = min(1.0, rv / 0.2)
            heading = rth + blend * math.atan2(K_LATERAL * e_lat, max(rv, 0.2))
        e_th = wrap_angle(heading - th)
        v = rv * math.cos(e_th) + self.lin.update(e_lon)
        w = self.ang.update(e_th)
        return wheel_speeds(v, w)


class SetpointReceiver:
    """Reconstruye la referencia de un seguidor SOLO con las consignas (k, x, y) recibidas.

    Sin compensador mantiene la última consigna (retención de orden cero). Con predict la
    proyecta hasta el instante actual según su edad t - k*T, lo que supone relojes
    sincronizados: "cv" en línea recta y "ct" con giro constante. Pasada la edad
    max_age deja de avanzar y se detiene en el último punto proyectado.
    """

    def __init__(self, pose, window=0.1, period=TX_PERIOD, predict=None, max_age=MAX_AGE, turn_window=0.3):
        if predict not in (None, "cv", "ct"):
            raise ValueError(f"predictor desconocido: {predict}")
        self.period, self.predict, self.max_age = period, predict, max_age
        # Tres puntos (dos cuerdas) para estimar la velocidad de giro
        self.turn_hist = deque([(0, pose[0], pose[1])], maxlen=max(2, int(round(turn_window / period))) + 1)
        self.turn_rate = 0.0
        # Con periodos mayores que la ventana se usan las dos últimas consignas
        self.hist = deque([(0, pose[0], pose[1])], maxlen=max(1, int(round(window / period))) + 1)
        self.heading = pose[2]
        self.speed = 0.0

    def receive(self, k, x, y):
        if k <= self.hist[-1][0]:
            return
        self.hist.append((k, x, y))
        k0, x0, y0 = self.hist[0]
        h = (k - k0) * self.period
        vx, vy = (x - x0) / h, (y - y0) / h
        self.speed = min(1.2, math.hypot(vx, vy))
        if self.speed > 0.05:
            self.heading = math.atan2(vy, vx)
        if self.predict:
            self.turn_hist.append((k, x, y))
            self._estimate_turn()

    def _estimate_turn(self):
        self.turn_rate = 0.0
        if self.predict != "ct" or len(self.turn_hist) < 3 or self.speed < 0.05:
            return
        (ka, xa, ya), (kb, xb, yb), (kc, xc, yc) = (self.turn_hist[i] for i in (0, len(self.turn_hist) // 2, -1))
        if min(math.hypot(xb - xa, yb - ya), math.hypot(xc - xb, yc - yb)) < 1e-3:
            return
        dth = wrap_angle(math.atan2(yc - yb, xc - xb) - math.atan2(yb - ya, xb - xa))
        # Cada cuerda da el rumbo en su punto medio
        self.turn_rate = clamp(dth / (0.5 * (kc - ka) * self.period), 1.5)

    def reference(self, t=0.0):
        k, x, y = self.hist[-1]
        if not self.predict:
            return x, y, self.heading, self.speed
        age = max(0.0, t - k * self.period)
        run = min(age, self.max_age)
        # self.heading es el de la cuerda de la ventana: se lleva a la última consigna
        th0 = self.heading + 0.5 * self.turn_rate * (k - self.hist[0][0]) * self.period
        th = th0 + self.turn_rate * run
        mid = th0 + 0.5 * self.turn_rate * run
        half = 0.5 * self.turn_rate * run
        chord = self.speed * run * (math.sin(half) / half if abs(half) > 1e-9 else 1.0)
        return (x + chord * math.cos(mid), y + chord * math.sin(mid), wrap_angle(th),
                self.speed if age <= self.max_age else 0.0)


def wheel_speeds(v, w):
    """Ec. (7) en rad/s. Al saturar conserva la curvatura."""
    vr = (v + 0.5 * AXLE_LENGTH * w) / WHEEL_RADIUS
    vl = (v - 0.5 * AXLE_LENGTH * w) / WHEEL_RADIUS
    m = max(abs(vr), abs(vl)) / MAX_WHEEL_SPEED
    return (vl / m, vr / m) if m > 1.0 else (vl, vr)
