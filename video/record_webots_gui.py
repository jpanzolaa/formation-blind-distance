"""Captura la ventana de Webots (solo esa ventana) mientras corre la formación con f9.

Uso: python record_webots_gui.py CARPETA [imágenes]
"""

import ctypes
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes

from PIL import Image

import record_webots as rec

u, g = ctypes.windll.user32, ctypes.windll.gdi32
u.SetProcessDPIAware()
for f, res in ((u.GetWindowDC, wintypes.HDC), (g.CreateCompatibleDC, wintypes.HDC), (g.CreateCompatibleBitmap, wintypes.HBITMAP),
               (g.SelectObject, wintypes.HGDIOBJ)):
    f.restype = res
u.GetWindowDC.argtypes = u.IsWindowVisible.argtypes = [wintypes.HWND]
u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
g.CreateCompatibleDC.argtypes = g.DeleteDC.argtypes = [wintypes.HDC]
g.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
g.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]


def main_window():
    """Ventana visible cuyo título es el del mundo grabado en Webots."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        t = ctypes.create_unicode_buffer(400)
        u.GetWindowTextW(wintypes.HWND(h), t, 400)
        if u.IsWindowVisible(h) and "formation_video" in t.value and "Webots" in t.value:
            found.append(h)
        return True

    u.EnumWindows(each, 0)
    return found[0] if found else None


def grab(h):
    r = wintypes.RECT()
    u.GetWindowRect(wintypes.HWND(h), ctypes.byref(r))
    w, hh = r.right - r.left, r.bottom - r.top
    dc = u.GetWindowDC(h)
    mem, bmp = g.CreateCompatibleDC(dc), g.CreateCompatibleBitmap(dc, w, hh)
    g.SelectObject(mem, bmp)
    u.PrintWindow(h, mem, 2)
    head = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-hh & 0xFFFFFFFF).value, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * hh * 4)
    g.GetDIBits(mem, bmp, 0, hh, buf, head, 0)
    g.DeleteDC(mem), g.DeleteObject(bmp), u.ReleaseDC(h, dc)
    return Image.frombuffer("RGB", (w, hh), buf, "raw", "BGRX", 0, 1)


def main():
    out, n = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 120
    os.makedirs(out, exist_ok=True)
    srv = rec.rw.bridge_server.listen(port=0)

    def serve():
        try:
            rec.rw.bridge_server.handle(srv.accept()[0])
        except OSError:
            pass

    threading.Thread(target=serve, daemon=True).start()
    env = dict(os.environ, COSIM_SCENARIO="f9", COSIM_RUN="0", COSIM_BRIDGE_PORT=str(srv.getsockname()[1]),
               COSIM_LOG=os.path.join(out, "log.csv"), COSIM_CASE="{}")
    p = subprocess.Popen([rec.rw.WEBOTS, "--batch", "--mode=realtime", "--port=21700", rec.world("u", gui=True)], env=env)
    try:
        t0, shots = time.time(), 0
        while shots < n and time.time() - t0 < 100:
            h = main_window()
            if h and not shots:
                u.ShowWindow(wintypes.HWND(h), 3)  # maximizada
            if h:
                grab(h).save(os.path.join(out, f"g_{shots:05d}.jpg"), quality=92)
                shots += 1
            time.sleep(0.08)
        print(shots, "capturas")
    finally:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)


if __name__ == "__main__":
    main()
