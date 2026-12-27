"""Monta el video del artículo con las grabaciones de Webots y OMNeT++ y los datos publicados.

Uso: python make_video.py GRABACIONES SALIDA.mp4 [--only segmento ...]
GRABACIONES contiene wb/<caso> (record_webots.py), gui (record_webots_gui.py) y q/f0, q/f9
(omnetpp/record_omnetpp.sh). Las cifras de pantalla salen de cosim_bridge/metrics, no están escritas a mano.
"""

import argparse
import bisect
import csv
import glob
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "cosim_bridge"))
import limit_sweep as ls  # noqa: E402
import make_paper_assets as mp  # noqa: E402
import net_trace as nt  # noqa: E402
import record_webots as rec  # noqa: E402

W, H, FPS = 1920, 1080, 25
BG, INK, SOFT, FAIL, OK = "#f4f4f2", "#1c1c1c", "#555555", "#b3261e", "#1a7f4b"
HOLD, COMP, F0, F9 = mp.HOLD, mp.COMP, "#5f6b7a", "#8a2f8f"
ROBOTS = ("#262626", "#2a78d6", "#d9730d", "#1a8f5a")
FONTS = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
REPO = "github.com/jpanzolaa/formation-blind-distance"
plt.rcParams.update({"font.size": 15, "axes.labelsize": 15, "xtick.labelsize": 14, "ytick.labelsize": 14, "axes.linewidth": 1, "axes.facecolor": "white", "figure.facecolor": BG})
_fonts = {}


def font(size, bold=False, mono=False):
    name = "DejaVuSans" + ("Mono" if mono else "") + ("-Bold" if bold else "") + ".ttf"
    return _fonts.setdefault((name, size), ImageFont.truetype(os.path.join(FONTS, name), size))


def page(title=None, sub=None):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    if title:
        d.text((24, 14), title, INK, font(36, True))
        d.text((24, 62), sub or "", SOFT, font(23))
    return im, d


def tag(d, xy, text, fill, size=22, anchor="la", ink="white"):
    b = d.textbbox(xy, text, font(size, True), anchor=anchor)
    d.rounded_rectangle((b[0] - 10, b[1] - 7, b[2] + 10, b[3] + 7), 7, fill)
    d.text(xy, text, ink, font(size, True), anchor=anchor)


def card(title, lines, seconds, size=30):
    im, d = page()
    n = len(lines)
    y = H // 2 - 60 - n * 26
    d.multiline_text((W // 2, y), title, INK, font(50, True), anchor="ma", align="center", spacing=14)
    y += 76 * (title.count("\n") + 1) + 40
    for text in lines:
        d.text((W // 2, y), text, SOFT, font(size), anchor="ma")
        y += 54
    for _ in range(int(seconds * FPS)):
        yield im


def picture(path, size, crop=None):
    im = Image.open(path).convert("RGB")
    return (im.crop(crop) if crop else im).resize(size, Image.LANCZOS)


class Strip:
    """Tira de gráficas: lo fijo se dibuja una vez y en cada fotograma solo cambian las curvas."""

    def __init__(self, height, axes):
        self.h = height
        self.fig = plt.figure(figsize=(W / 100, height / 100), dpi=100)
        self.axes = [self.fig.add_axes(r) for r in axes]
        for ax in self.axes:
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(color="#e6e6e6", lw=0.8)
        self.live = []

    def line(self, ax, *a, **k):
        self.live.append(ax.plot([], [], *a, animated=True, **k)[0])
        return self.live[-1]

    def draw(self):
        c = self.fig.canvas
        if not hasattr(self, "base"):
            c.draw()
            self.base = c.copy_from_bbox(self.fig.bbox)
        c.restore_region(self.base)
        for a in self.live:
            a.axes.draw_artist(a)
        return Image.fromarray(np.asarray(c.buffer_rgba())[:, :, :3].copy())


# ---------------------------------------------------------------- segmentos

def seg_title(src):
    yield from card("Blind distance as a design criterion for\nwireless leader–follower robot formations",
                    ["John Petearson Anzola Anzola", "Fundación Universitaria Los Libertadores, Bogotá, Colombia", "", "Supplementary video"], 5)


def seg_question(src):
    yield from card("How much network degradation can a formation take?",
                    ["Four Pioneer 3-DX robots drive in formation. The leader sends each follower",
                     "its target position over Wi-Fi, 100 times per second.", "",
                     "Delays and interruptions leave the followers with old data.",
                     "This video shows when that matters, and how compensating the age of the data helps."], 8)


def seg_tools(src):
    gui, q = (sorted(glob.glob(os.path.join(src, p))) for p in ("gui/g_*.jpg", "q/f9/q_*.jpg"))
    times = shot_times(src, "f9")
    n = 14 * FPS
    for i in range(n):
        im, d = page("Two simulators, coupled packet by packet",
                     "Screen recordings of both programs running the scenario with nine background sources (f9)")
        # Sin la barra de título (ruta local del equipo) ni la consola
        im.paste(picture(gui[25 + i * (len(gui) - 30) // n], (920, 420), (10, 38, 1645, 785)), (24, 190))
        j = min(len(q) - 1, i * len(q) // n)
        im.paste(picture(q[j], (920, 518)), (976, 190))
        tag(d, (34, 140), "Webots R2027a · the robots", "#8c1d18", 26)
        tag(d, (986, 140), "OMNeT++ 6.5 / INET 4.8 · the Wi-Fi network", "#1f4e79", 26)
        d.text((24, 624), "Rigid-body dynamics, 2 ms step. Controllers run here.", SOFT, font(22))
        d.text((976, 722), f"IEEE 802.11b. Simulated time {times[j]:.4f} s, shown in slow motion.", SOFT, font(22))
        y = 850
        for x, w, text, c in ((24, 500, "Leader sends setpoint k", "#8c1d18"), (710, 500, "Bridge", "#444444"),
                              (1396, 500, "Follower receives setpoint k", "#8c1d18")):
            d.rounded_rectangle((x, y, x + w, y + 84), 12, "white", c, 3)
            d.text((x + w / 2, y + 42), text, INK, font(27, True), anchor="mm")
        for x in (530, 1216):
            d.line((x, y + 42, x + 160, y + 42), INK, 4)
            d.polygon(((x + 174, y + 42), (x + 154, y + 31), (x + 154, y + 53)), INK)
        d.text((W // 2, 966), "Setpoint k is delivered at the exact time at which packet k arrived in OMNeT++, or never if it was lost.",
               INK, font(26), anchor="ma")
        yield im


def shot_times(src, sc):
    with open(os.path.join(src, "q", sc, "times.csv"), encoding="utf-8") as f:
        return [float(r["t"]) for r in csv.DictReader(f)]


def seg_omnet(src):
    """f0 y f9 en el mismo instante simulado, con el retardo de cada mensaje de la traza publicada."""
    T = {s: shot_times(src, s) for s in ("f0", "f9")}
    shots = {s: sorted(glob.glob(os.path.join(src, "q", s, "q_*.jpg"))) for s in T}
    t0, t1 = max(v[0] for v in T.values()), min(v[-1] for v in T.values())
    rows = {r["scenario"]: r for r in mp.rows_of("summary.csv")}
    st = Strip(330, [(0.055, 0.2, 0.925, 0.66)])
    ax, lines = st.axes[0], {}
    data = {}
    for s in T:
        tr = nt.load_trace(s, 0)
        data[s] = sorted((t + nt.T0, 1000 * (t - k * nt.TX_PERIOD)) for a in nt.AGENTS for k, t in tr[a].items()
                         if t0 <= t + nt.T0 <= t1)
    top = 1.15 * max(d for s in data for _, d in data[s])
    ax.set_xlim(0, 1000 * (t1 - t0))
    ax.set_ylim(0, top)
    ax.set_xlabel("simulated time (ms)")
    ax.set_ylabel("latency (ms)")
    ax.set_title("Latency of each setpoint on arrival at a follower (published traces)", fontsize=16, loc="left")
    for s, c, m in (("f0", F0, "s"), ("f9", F9, "o")):
        lines[s] = st.line(ax, m, color=c, ms=9)
        ax.plot([], [], m, color=c, ms=9, label={"f0": "no background traffic", "f9": "nine background sources"}[s])
    now = st.line(ax, "-", color="#999999", lw=1.5)
    ax.legend(loc="upper left", frameon=False, ncol=2, fontsize=15)
    n = 15 * FPS
    for i in range(n + 2 * FPS):
        t = t0 + (t1 - t0) * min(1, i / n)
        im, d = page("1 · What happens in the network (OMNeT++)",
                     f"The same {1000 * (t1 - t0):.0f} ms of simulated time in both cases, slowed down {n / FPS / (t1 - t0):.0f} times")
        for x, s, c, name in ((24, "f0", F0, "No background traffic (f0)"), (976, "f9", F9, "Nine background sources (f9)")):
            j = max(0, bisect.bisect_right(T[s], t) - 1)
            im.paste(picture(shots[s][j], (920, 457), (407, 142, 1580, 725)), (x, 170))
            d.rectangle((x - 2, 168, x + 921, 628), None, c, 4)
            tag(d, (x + 12, 120), name, c, 25)
            d.text((x + 918, 122), f"mean latency {float(rows[s]['e2e_ms']):.1f} ms", INK, font(25, True), anchor="ra")
        for s in data:
            g = [p for p in data[s] if p[0] <= t]
            lines[s].set_data([1000 * (p[0] - t0) for p in g], [p[1] for p in g])
        now.set_data([1000 * (t - t0)] * 2, [0, top])
        d.text((24, 645), "Red arrow: frame on its way to its receiver.  Circles: radio signal.", SOFT, font(22))
        im.paste(st.draw(), (0, H - 380))
        yield im


def pair(src, title, sub, sides, speed, tmax, outage=None, end=2.0):
    """Dos corridas de Webots en paralelo con la edad del dato y el error de cada una."""
    logs = {k: ls.read(os.path.join(src, "wb", k, "log.csv")) for k, *_ in sides}
    period = 0.01
    st = Strip(350, [(0.055, 0.2, 0.42, 0.66), (0.545, 0.2, 0.44, 0.66)])
    a1, a2 = st.axes
    curves = {}
    for k, name, c in sides:
        R = logs[k]
        t = [r["t"] for r in R]
        old = [1000 * max(r["t"] - r[f"k{j}"] * period for j in (1, 2, 3)) for r in R]
        err = [100 * max(r[f"ex{j}"] for j in (1, 2, 3)) for r in R]
        # Con un corte impuesto la edad es la misma en las dos corridas: una sola curva
        curves[k] = (t, old, err, st.line(a1, color=INK if outage else c, lw=2.4), st.line(a2, color=c, lw=2.8))
        if not outage:
            a1.plot([], [], color=c, lw=3, label=name)
        a2.plot([], [], color=c, lw=3, label=name)
    ymax = max(max(v[2]) for v in curves.values())
    for ax, lab, lim, ti in ((a1, "age (ms)", 1.12 * max(max(v[1]) for v in curves.values()), "Age of the newest data" + (", the same in both runs" if outage else " (worst follower)")),
                             (a2, "error (cm)", max(62, 1.1 * ymax), "Largest follower error")):
        ax.set_xlim(0, tmax)
        ax.set_ylim(0, lim)
        ax.set_xlabel("time (s)")
        ax.set_ylabel(lab)
        ax.set_title(ti, loc="left", fontsize=16)
        if outage:
            ax.axvspan(outage[0], outage[0] + outage[1], color="#dcdcdc", lw=0)
    if outage:
        assert max(abs(x - y) for x, y in zip(*(v[1] for v in curves.values()))) < 1e-6
    a2.legend(frameon=False, fontsize=14, loc="upper right" if not outage or outage[0] < tmax / 2 else "upper left",
              bbox_to_anchor=(1, 0.8) if not outage else None)
    a2.axhline(50, color=FAIL, ls=":", lw=2)
    a2.text(0.01 * tmax, 51, "failure threshold, 50 cm", color=FAIL, fontsize=13, va="bottom")
    n = int(tmax / speed * FPS)
    peak = {k: 0.0 for k in curves}
    for i in range(n + int(end * FPS)):
        t = min(tmax, i / FPS * speed)
        im, d = page(title, sub)
        d.text((W - 24, 22), f"t = {t:4.1f} s  (×{speed:g})", INK, font(26, mono=True), anchor="ra")
        for x, (k, name, c) in zip((24, 976), sides):
            f = os.path.join(src, "wb", k, f"v_{min(int(round(t * 25)), len(logs[k]) // 4 - 3):05d}.jpg")
            im.paste(picture(f, (920, 565), (0, 0, 1240, 762)), (x, 104))
            d.rectangle((x - 3, 101, x + 922, 671), None, c, 5)
            tag(d, (x + 16, 120), name, c, 25)
            j = min(len(logs[k]) - 1, int(round(t / 0.01)))
            e = curves[k][2][j]
            peak[k] = max([peak[k]] + curves[k][2][:j + 1][-20:])
            bad = peak[k] >= 50
            tag(d, (x + 906, 650), f"error {e:3.0f} cm · peak {peak[k]:3.0f} cm" + ("  FAILS" if bad else ""), FAIL if bad else "#2b2b2b", 24, "rb")
            if outage and outage[0] <= t < outage[0] + outage[1]:
                tag(d, (x + 460, 180), "BLACKOUT: NO DATA ARRIVES", FAIL, 30, "ma")
            if not i:
                peak[k] = 0.0
            curves[k][3].set_data(curves[k][0][:j + 1], curves[k][1][:j + 1])
            curves[k][4].set_data(curves[k][0][:j + 1], curves[k][2][:j + 1])
        d.text((24, 684), "Webots 3-D view. Coloured discs: ideal place of each follower. Black robot: leader.",
               SOFT, font(20))
        im.paste(st.draw(), (0, H - 358))
        yield im


def card_net(src):
    yield from card("1 · A congested network hardly moves the formation",
                    ["First the network in OMNeT++, with and without background traffic.",
                     "Then the robots in Webots, driven by those same recorded packets."], 4)


def seg_net(src):
    per = {r["scenario"]: r for r in mp.rows_of("summary.csv")}
    a, b = per["f0"], per["f9"]
    yield from pair(src, "1 · What happens to the robots (Webots)",
                    f"Mean of ten runs: latency from {float(a['e2e_ms']):.1f} to {float(b['e2e_ms']):.1f} ms, but formation error (RMS) "
                    f"only from {float(a['rms_cm']):.2f} to {float(b['rms_cm']):.2f} cm",
                    [("f0", "No background traffic (f0)", F0), ("f9", "Nine background sources (f9)", F9)], 1.75, 22.0)


def card_black(src):
    D = rec.EXAMPLE[2]
    yield from card("2 · What does break it: a long blackout",
                    [f"The followers receive nothing for {D:g} s while the leader reverses its turn.", "",
                     "Left: they hold the last position received.",
                     "Right: they project it to the present, using its age and the last speed and turn rate."], 6)


def seg_black(src):
    c = ls.make_case(*rec.EXAMPLE, None, "s")
    yield from pair(src, f"2 · Blackout of {rec.EXAMPLE[2]:g} s at {rec.EXAMPLE[0]:g} m/s, S route",
                    "Same blackout, same robots and gains. Only the use of the data age changes.",
                    [("s_hold", "Hold last setpoint", HOLD), ("s_ct", "Age compensation", COMP)], 1.5, c["horizon"] - 1.7,
                    c["channel"]["outages"][0])


def card_noise(src):
    yield from card("3 · With measurement noise",
                    ["Every robot now measures its own position with 10 mm of random error",
                     "(standard deviation), and both controllers use a noise-tolerant estimator."], 4.5)


def seg_noise(src):
    c = rec.noisy(None)[3]
    yield from pair(src, f"3 · Blackout of {rec.NOISY[4]:g} s at 0.6 m/s with 10 mm of noise, U route",
                    "One of the five random seeds tested. The gain is smaller than without noise, but it remains.",
                    [("noise_hold", "Hold last setpoint", HOLD), ("noise_ct", "Age compensation", COMP)], 1.75, c["horizon"] - 1.0,
                    c["channel"]["outages"][0])


def seg_limits(src):
    rows, rob = mp.rows_of("limits.csv"), mp.rows_of("robustness.csv")
    cases = mp.network_cases(rows)
    st = Strip(850, [(0.055, 0.12, 0.40, 0.74), (0.55, 0.12, 0.43, 0.74)])
    a1, a2 = st.axes
    bars, ticks = [], []
    for route in mp.ROUTES:
        for v in mp.ROUTES[route][1]:
            bars.append(tuple(mp.limits(rows, route, "outage", p, v)[0] for p in ("", "ct")))
            ticks.append(f"{route.upper()} route\n{v:g} m/s")
    x = np.arange(len(bars))
    a1.set_xlim(-0.6, len(bars) - 0.4)
    a1.set_ylim(0, 1.25 * max(b[1] for b in bars))
    a1.set_xticks(x, ticks, fontsize=13)
    a1.grid(axis="x", visible=False)
    a1.set_ylabel("longest blackout tolerated (s)")
    a1.set_title("Every case tested up to these values met the criterion", loc="left", fontsize=17)
    a2.set_xlim(0, 1.25)
    a2.set_ylim(0, 150)
    a2.axhline(50, color=FAIL, ls=":", lw=2)
    a2.text(1.24, 52, "failure threshold", color=FAIL, fontsize=13, ha="right")
    a2.set_xlabel("blind distance (m) = leader speed × peak data age")
    a2.set_ylabel("peak formation error (cm)")
    a2.set_title(f"{len(cases)} Webots cases with imposed interruptions", loc="left", fontsize=17)
    pts = []
    for p, name, c in (("", "hold last setpoint", HOLD), ("ct", "age compensation", COMP)):
        a2.axvline(mp.SAFE[p], color=c, lw=2, ls="--")
        a2.text(mp.SAFE[p] + 0.01, 146 if p else 134, f"no failure below {mp.SAFE[p]:.2f} m", color=c, fontsize=14, va="top", weight="bold")
        g = sorted((float(r["blind_dist_m"]), float(r["max_cm"])) for r in cases if r["predict"] == p)
        pts.append((g, st.line(a2, "o", color=c, ms=5, alpha=0.6)))
    a1.legend(handles=[Patch(color=HOLD, label="hold last setpoint"), Patch(color=COMP, label="age compensation")], frameon=False, fontsize=16,
              loc="upper left", ncol=2)
    drawn = [[st.line(a1, color=c, lw=26, solid_capstyle="butt") for _ in bars] for c in (HOLD, COMP)]
    labels = []
    for i, b in enumerate(bars):
        for off, val in zip((-0.2, 0.2), b):
            tx = a1.text(i + off, val + 0.05, f"{val:g}", ha="center", fontsize=15, weight="bold", animated=True, visible=False)
            st.live.append(tx)
            labels.append(tx)
    n0 = {p: mp.noise_limits(rob, "u", p, 0.01)[0] for p in ("", "ct")}
    n1 = {p: mp.noise_limits(rob, "s", p, 0.01)[0] for p in ("", "ct")}
    out = sum(y > 150 for g, _ in pts for _, y in g)
    grow = 5 * FPS
    for i in range(14 * FPS):
        f = min(1, i / grow)
        for side, off in ((0, -0.2), (1, 0.2)):
            for j, b in enumerate(bars):
                drawn[side][j].set_data([j + off] * 2, [0, f * b[side]])
        for tx in labels:
            tx.set_visible(f == 1)
        for g, line in pts:
            m = [q for q in g if q[0] <= 1.25 * f]
            line.set_data([q[0] for q in m], [q[1] for q in m])
        im, d = page("4 · Where the limits are", "How long the formation can go without data, and a single number that organises all the cases")
        im.paste(st.draw(), (0, 110))
        d.text((24, 975), f"With 10 mm of noise the longest tolerated blackout is {n0['']:g} s → {n0['ct']:g} s (U, 0.6 m/s) and "
                          f"{n1['']:g} s → {n1['ct']:g} s (S, 0.45 m/s).", INK, font(25))
        d.text((24, 1020), f"Right: {out} cases with hold lie above the vertical scale.", SOFT, font(20))
        yield im


def seg_checks(src):
    same = [k for k, c in rec.CASES.items() if open(os.path.join(src, "wb", k, "log.csv"), "rb").read() == open(c[4], "rb").read()]
    if len(same) != len(rec.CASES):
        raise SystemExit("hay grabaciones que no repiten el registro publicado")
    nets = len(glob.glob(os.path.join(nt.RESULTS_DIR, "*.vec")))
    logs = sum(len(glob.glob(os.path.join(ROOT, "cosim_bridge", d, "*.csv"))) for d in ("logs", "logs_limits"))
    items = [f"The {len(same)} Webots clips are new runs of cases reported in the paper: their logs are byte-identical to the published ones.",
             "The OMNeT++ clips are runs f0 and f9 (repetition 0): with the animation on, the arrival times are the published ones.",
             "Curves and figures on screen are read from the published data files.",
             f"The repository holds the raw data of {nets} network runs and {logs} robot runs, and one script that",
             "recomputes every result table and figure of the paper from them.", "",
             "Scope: these are simulations. The limits have not yet been validated on physical robots."]
    im, d = page()
    d.text((W // 2, 170), "Can these results be checked?", INK, font(48, True), anchor="ma")
    y = 320
    for k, text in enumerate(items):
        if text and k != 4:
            d.ellipse((150, y + 11, 164, y + 25), OK if k < 5 else FAIL)
        d.text((190, y), text, INK, font(26, k == 6))
        y += 48 if k == 3 else 78 if text else 20
    for _ in range(12 * FPS):
        yield im


def seg_end(src):
    yield from card("Code, raw data and results", [REPO, "", "John Petearson Anzola Anzola · ORCID 0000-0001-8503-5410"], 6, 34)


SEGMENTS = (seg_title, seg_question, seg_tools, card_net, seg_omnet, seg_net, card_black, seg_black, card_noise, seg_noise,
            seg_limits, seg_checks, seg_end)


def encode(job):
    i, src, out = job
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    n, last, raw = 0, None, None
    for im in SEGMENTS[i](src):
        if im is not last:
            last, raw = im, im.tobytes()
        p.stdin.write(raw)
        n += 1
    p.stdin.close()
    if p.wait():
        raise RuntimeError(SEGMENTS[i].__name__)
    return f"{SEGMENTS[i].__name__}: {n / FPS:.1f} s"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("src")
    a.add_argument("out")
    a.add_argument("--only", nargs="*", help="solo estos segmentos, sin unir")
    a = a.parse_args()
    parts = [f"{os.path.splitext(a.out)[0]}_{i:02d}.mp4" for i in range(len(SEGMENTS))]
    jobs = [(i, a.src, parts[i]) for i, s in enumerate(SEGMENTS) if not a.only or s.__name__ in a.only]
    with ProcessPoolExecutor(5) as pool:
        for line in pool.map(encode, jobs):
            print(line, flush=True)
    if a.only:
        return
    lst = a.out + ".txt"
    with open(lst, "w", encoding="utf-8") as f:
        f.writelines(f"file '{os.path.abspath(p).replace(os.sep, '/')}'\n" for p in parts)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", a.out], check=True)
    for p in (*parts, lst):
        os.remove(p)


if __name__ == "__main__":
    main()
