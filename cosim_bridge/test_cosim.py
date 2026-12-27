"""Pruebas sin simuladores: python -m unittest test_cosim (desde cosim_bridge/)."""

import math
import os
import random
import sys
import tempfile
import unittest

import analyze_metrics as am
import bridge_server as bs
import net_trace as nt

sys.path.insert(0, os.path.join(nt.REPO_ROOT, "webots_robotics", "controllers", "formation_supervisor"))
import formation_core as fc  # noqa: E402


class TraceTest(unittest.TestCase):
    def load(self, body):
        head = "".join(f"vector {i} FormationNet.a{i + 1}.app[0] endToEndDelay:vector ETV\n" for i in range(3))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.vec")
            with open(path, "w") as f:
                f.write(head + body)
            return nt.load_trace("x", 0, path)

    def test_maps_arrivals_to_setpoints(self):
        t = self.load("0\t1\t2.003\t0.003\n0\t2\t2.045\t0.025\n1\t3\t2.001\t0.001\n2\t4\t2.001\t0.001\n")
        self.assertEqual(sorted(t["a1"]), [0, 2])  # k=1 se perdió
        self.assertAlmostEqual(t["a1"][2], 0.045)

    def test_rejects_off_grid_sends(self):
        with self.assertRaises(ValueError):
            self.load("0\t1\t2.008\t0.003\n1\t3\t2.001\t0.001\n2\t4\t2.001\t0.001\n")


class BridgeTest(unittest.TestCase):
    def test_delay_loss_and_burst(self):
        full = {0: 0.0, 1: 0.01, 2: 0.02, 3: 0.03}
        m = bs.DeliveryModel({"a1": {0: 0.004, 2: 0.05, 3: 0.05}, "a2": full, "a3": full})
        tgt = {a: (1.0, 2.0) for a in nt.AGENTS}
        got = []
        for k in range(8):
            if k < 4:
                m.send(k, tgt)
            got += [(p[0], p[1]) for p in m.deliver_before((k + 1) * 0.01).get("a1", [])]
        self.assertEqual(got, [(0.004, 0), (0.05, 2), (0.05, 3)])


    def test_imposed_outage(self):
        ch = bs.imposed_channel(0.05, 0.002, [[0.1, 0.1]], n=6)
        self.assertEqual(sorted(ch["a1"]), [0, 1, 4, 5])  # se pierden los envíos de 0.10 y 0.15 s
        self.assertAlmostEqual(ch["a1"][4], 0.202)


class MetricsTest(unittest.TestCase):
    def test_aoi_constant_delay(self):
        mean, peak = am.aoi({k: k * 0.01 + 0.005 for k in range(100)})
        self.assertAlmostEqual(mean, 0.010)
        self.assertAlmostEqual(peak, 0.015)

    def test_aoi_ignores_stale_packets(self):
        base = {0: 0.001, 2: 0.021, 3: 0.031}
        self.assertEqual(am.aoi(base), am.aoi({**base, 1: 0.025}))

    def test_aoi_stops_at_horizon(self):
        arrivals = {**{k: k * 0.01 + 0.005 for k in range(100)}, 100: 1.7}
        self.assertAlmostEqual(am.aoi(arrivals, 1.0)[1], 0.015)
        self.assertGreater(am.aoi(arrivals)[1], 0.7)

    def rows(self, offset):
        out = []
        for i in range(2201):
            pos = fc.formation_targets(i * 0.001, 0.0, 0.0)
            r = {"t": i * 0.01, "x0": i * 0.001, "y0": 0.0, "ref_done": float(i >= 1700)}
            for j, a in enumerate(fc.FOLLOWERS, 1):
                r[f"x{j}"], r[f"y{j}"] = pos[a][0] + offset, pos[a][1]
                r[f"ex{j}"] = offset
            out.append(r)
        return out

    def test_perfect_formation_scores_zero(self):
        m = am.formation_metrics(self.rows(0.0))
        self.assertEqual((m["iae"], m["ise"], m["contact"]), (0.0, 0.0, 0.0))
        self.assertAlmostEqual(m["min_dist_m"], 1.0)
        self.assertAlmostEqual(m["t_r_s"], 17.0)

    def test_constant_error(self):
        m = am.formation_metrics(self.rows(0.2))
        self.assertAlmostEqual(m["rms_cm"], 20.0)
        self.assertAlmostEqual(m["iae"], 0.2 * 22.01)
        self.assertTrue(math.isnan(m["t_r_s"]))


class ControlTest(unittest.TestCase):
    def test_targets_at_safety_distance(self):
        for x, y in fc.formation_targets(3.0, -1.0, 0.7).values():
            self.assertAlmostEqual(math.hypot(x - 3.0, y + 1.0), fc.SAFETY_DIST)

    def test_path_is_a_u(self):
        p = fc.UPath(0.002)
        self.assertAlmostEqual(p.final[2], math.pi, places=2)
        self.assertLess(p.duration, fc.HORIZON - 3.0)

    def test_s_path_reverses_the_turn(self):
        p = fc.SPath(0.002, speed=0.5)
        th = [q[2] for q in p.points]
        self.assertAlmostEqual(max(th), math.radians(120), places=3)
        self.assertAlmostEqual(p.final[2], math.radians(-30), places=3)
        k = [(b[2] - a[2]) / (a[3] * 0.002) for a, b in zip(p.points, p.points[1:]) if a[3] > 0.4]
        self.assertAlmostEqual(max(k), 1 / 2.0, places=3)
        self.assertAlmostEqual(min(k), -1 / 1.3, places=3)
        self.assertLess(max(abs(b - a) for a, b in zip(k, k[1:])), 0.001)  # sin saltos

    def park(self, x, y):
        """Uniciclo ideal en el origen con la referencia detenida en (x, y, 0) durante 10 s."""
        dt, tr, p = 0.002, fc.Tracker(0.002), [0.0, 0.0, 0.0]
        docks = 0
        for _ in range(5000):
            before = tr.dock
            vl, vr = tr.command(p, (x, y, 0.0, 0.0))
            docks += bool(tr.dock and not before)
            v, w = (vl + vr) * fc.WHEEL_RADIUS / 2, (vr - vl) * fc.WHEEL_RADIUS / fc.AXLE_LENGTH
            p[0] += v * math.cos(p[2]) * dt
            p[1] += v * math.sin(p[2]) * dt
            p[2] += w * dt
        return math.hypot(p[0] - x, p[1] - y), abs(p[2]), docks

    def test_stop_removes_lateral_error(self):
        for x, y in ((0.0, 0.2), (0.0, -0.2), (0.1, 0.15), (-0.1, 0.15), (-0.2, 0.0)):
            dist, heading, docks = self.park(x, y)
            self.assertLess(dist, fc.DOCK_START)
            self.assertEqual(docks, 1)  # no oscila
            self.assertLess(heading, 0.02)

    def test_stop_ignores_small_errors(self):
        tr = fc.Tracker(0.002)
        tr.command((0.0, 0.0, 0.0), (0.0, 0.04, 0.0, 0.0))
        self.assertEqual(tr.dock, 0)

    def test_receiver_ignores_old_setpoints(self):
        r = fc.SetpointReceiver((0.0, 0.0, 0.0))
        r.receive(5, 0.05, 0.0)
        r.receive(3, 9.0, 9.0)
        self.assertEqual(r.reference()[:2], (0.05, 0.0))
        self.assertAlmostEqual(r.speed, 1.0)

    def test_receiver_speed_with_long_period(self):
        r = fc.SetpointReceiver((0.0, 0.0, 0.0), period=0.5)
        for k in range(1, 4):
            r.receive(k, 0.3 * k, 0.0)
        self.assertAlmostEqual(r.speed, 0.6)

    def circle(self, **kw):
        """Consignas cada 10 ms sobre un círculo de 1.5 m a 0.6 m/s hasta t = 1 s."""
        self.on_circle = lambda t: (1.5 * math.sin(0.4 * t), 1.5 * (1 - math.cos(0.4 * t)))
        r = fc.SetpointReceiver((0.0, 0.0, 0.0), **kw)
        for k in range(1, 101):
            r.receive(k, *self.on_circle(k * 0.01))
        return r

    def test_compensator_follows_a_turn(self):
        x, y, th, v = self.circle(predict="ct").reference(2.0)
        self.assertLess(math.dist((x, y), self.on_circle(2.0)), 0.005)
        self.assertAlmostEqual(th, 0.8, places=2)
        self.assertAlmostEqual(v, 0.6, places=2)

    def test_compensator_stops_at_max_age(self):
        r = self.circle(predict="ct", max_age=0.5)
        self.assertEqual(r.reference(9.0)[:3], r.reference(1.5)[:3])
        self.assertEqual(r.reference(9.0)[3], 0.0)

    def test_without_compensator_holds(self):
        self.assertEqual(self.circle().reference(2.0)[:2], self.on_circle(1.0))

    def test_fit_recovers_a_noisy_turn(self):
        rng = random.Random(1)
        r = fc.SetpointReceiver((0.0, 0.0, 0.0), predict="ct", fit=0.8)
        for k in range(1, 401):
            t = k * 0.01
            r.receive(k, *(1.5 * f + rng.gauss(0.0, 0.005) for f in (math.sin(0.4 * t), 1 - math.cos(0.4 * t))))
        self.assertAlmostEqual(r.speed, 0.6, delta=0.03)
        self.assertAlmostEqual(r.turn_rate, 0.4, delta=0.1)

    def test_fit_starts_at_rest(self):
        r = fc.SetpointReceiver((1.0, 2.0, 0.3), fit=0.8)
        r.receive(1, 1.003, 2.0)
        self.assertLess(r.speed, 0.05)
        self.assertEqual(r.reference()[2], 0.3)

    def test_clock_offset_shifts_the_projection(self):
        a, b = self.circle(predict="ct"), self.circle(predict="ct", clock_offset=0.1)
        self.assertAlmostEqual(math.dist(b.reference(1.4)[:2], a.reference(1.5)[:2]), 0.0)
        # Un reloj atrasado no proyecta hacia atrás
        self.assertEqual(self.circle(predict="ct", clock_offset=-0.5).reference(1.2)[:2], a.reference(1.0)[:2])

    def test_localizer(self):
        pose = (1.0, 2.0, 0.3)
        self.assertIs(fc.Localizer("a1", 0.002).measure(0, pose), pose)
        one, same, other = (fc.Localizer("a1", 0.002, 0.01, 0.01, s) for s in (3, 3, 4))
        got = [one.measure(i, pose) for i in range(5000)]
        self.assertEqual(got, [same.measure(i, pose) for i in range(5000)])
        self.assertNotEqual(got[0], other.measure(0, pose))
        self.assertEqual(len(set(got[:5])), 1)  # se renueva cada 10 ms
        self.assertAlmostEqual(math.sqrt(sum((g[0] - 1.0) ** 2 for g in got) / 5000), 0.01, delta=0.001)

    def test_wheel_saturation_keeps_curvature(self):
        vl, vr = fc.wheel_speeds(2.0, 1.0)
        self.assertAlmostEqual(max(vl, vr), fc.MAX_WHEEL_SPEED)
        w = (vr - vl) * fc.WHEEL_RADIUS / fc.AXLE_LENGTH
        v = (vr + vl) * fc.WHEEL_RADIUS / 2
        self.assertAlmostEqual(w / v, 0.5)


if __name__ == "__main__":
    unittest.main()
