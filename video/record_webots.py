"""Graba en Webots los casos del video y comprueba que repiten los datos del artículo.

Uso: python record_webots.py CARPETA [caso ...]. Cada caso deja CARPETA/<caso>/v_*.jpg y log.csv,
que debe ser idéntico byte a byte al registro publicado del mismo caso.
"""

import filecmp
import math
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "cosim_bridge"))
import limit_sweep as ls  # noqa: E402
import robustness as rb  # noqa: E402
import run_webots as rw  # noqa: E402
from video_hook import BACK, look_at  # noqa: E402  (limit_sweep añade la carpeta del controlador)

COLORS = {"a0": "0.15 0.15 0.15", "a1": "0.16 0.47 0.84", "a2": "0.92 0.45 0.05", "a3": "0.10 0.56 0.35"}
EXAMPLE = (0.45, 0.01, 1.2, 0.6, 0.0)
NOISY = ("fit", 0.01, 0.0, 0.01, 0.7, 0.28, 0.0, 0)


def limit(p):
    c = (*EXAMPLE, p, "s")
    return "s", ls.name(*c), 0, ls.make_case(*c), ls.log_of(c)


def noisy(p):
    c = ("u", p, *NOISY)
    return "u", rb.name(c), 0, rb.build(c), rb.log_of(c)


# caso: (ruta, escenario, corrida, COSIM_CASE, registro publicado)
CASES = {"f0": ("u", "f0", 0, {}, rw.log_path("f0", 0)), "f9": ("u", "f9", 0, {}, rw.log_path("f9", 0)),
         "s_hold": limit(None), "s_ct": limit("ct"), "noise_hold": noisy(None), "noise_ct": noisy("ct")}


def strip(points, width=0.05):
    """Ruta del líder como banda plana (solo visual)."""
    pts = points[::25] + [points[-1]]
    coord, faces = [], []
    for j, (x, y, th, _) in enumerate(pts):
        nx, ny = -math.sin(th) * width / 2, math.cos(th) * width / 2
        coord += [f"{x + nx:.4f} {y + ny:.4f} 0.002", f"{x - nx:.4f} {y - ny:.4f} 0.002"]
        if j:
            faces.append(f"{2 * j - 2} {2 * j - 1} {2 * j + 1} {2 * j} -1")
    return f"IndexedFaceSet {{ coord Coordinate {{ point [ {', '.join(coord)} ] }} coordIndex [ {' '.join(faces)} ] }}"


def shape(geometry, color, extra=""):
    return (f"Shape {{ appearance PBRAppearance {{ baseColor {color} roughness 1 metalness 0 {extra} }} "
            f"geometry {geometry} castShadows FALSE }}")


def world(route, gui=False):
    """El mundo del experimento más elementos sin física: cámara, tapas de color, ruta y objetivos.

    Con gui, solo tapas y ruta, y el punto de vista de la cámara, para capturar la ventana de Webots.
    """
    with open(rw.WORLD, encoding="utf-8") as f:
        s = f.read()
    if gui:
        view = (f"orientation {' '.join(f'{c:.5f}' for c in look_at([-c for c in BACK]))}\n"
                f"  position {' '.join(f'{0.75 * c:.3f}' for c in BACK)}")
        s, k = re.subn(r"orientation -0\.35.*\n  position .*", view, s)
        assert k == 1
    else:
        s = s.replace('      name "cmd_emitter"\n      channel 1\n    }\n', '      name "cmd_emitter"\n      channel 1\n    }\n'
                      '    Camera { name "video_cam" fieldOfView 0.85 width 1240 height 800 antiAliasing TRUE }\n')
    for n, c in COLORS.items():
        cap = f"Pose {{ translation 0 0 0.19 children [ {shape('Cylinder { height 0.07 radius 0.13 }', c)} ] }}"
        s, k = re.subn(rf'(name "{n}"\n.*?extensionSlot \[\n)', lambda m: m.group(1) + "    " + cap + "\n", s, count=1, flags=re.S)
        assert k == 1
    path = ls.fc.PATHS[route](ls.DT, speed=0.5).points
    s += f"\nPose {{ children [ {shape(strip(path), '0.35 0.35 0.35')} ] }}\n"
    for n in () if gui else ("a1", "a2", "a3"):
        disc = shape("Cylinder { height 0.004 radius 0.30 subdivision 48 }", COLORS[n], "transparency 0.45")
        s += f"DEF RING_{n.upper()} Pose {{ translation 0 0 0.004 children [ {disc} ] }}\n"
    out = os.path.join(os.path.dirname(rw.WORLD), f"formation_video_{'gui' if gui else route}.wbt")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    return out


def record(folder, name, port):
    route, scenario, run, case, published = CASES[name]
    out = os.path.join(os.path.abspath(folder), name)
    os.makedirs(out, exist_ok=True)
    os.environ["COSIM_VIDEO"] = out
    rw.WORLD = world(route)
    log = os.path.join(out, "log.csv")
    ok = rw.run_webots(scenario, run, 900, log, case, webots_port=port, rendering=True)
    same = ok and filecmp.cmp(log, published, shallow=False)
    print(f"{name}: registro {'IDÉNTICO al publicado' if same else 'DISTINTO'} ({os.path.basename(published)})", flush=True)
    return same


if __name__ == "__main__":
    names = sys.argv[2:] or list(CASES)
    raise SystemExit(0 if all([record(sys.argv[1], n, 21500 + 20 * list(CASES).index(n)) for n in names]) else 1)
