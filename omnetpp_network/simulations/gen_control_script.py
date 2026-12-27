"""Genera control_script.ini: un mensaje de 50 B cada 10 ms (consignas k = 0..2200).

TcpSessionApp envia en instantes fijos, sin esperar respuesta (lazo abierto).
"""

T0, PERIOD, N, SIZE = 2.0, 0.01, 2201, 50

script = " ".join(f"{T0 + k * PERIOD:.2f} {SIZE};" for k in range(N))
with open("control_script.ini", "w", newline="\n") as f:
    f.write(f'[General]\n*.leaderCtrl.app[*].sendScript = "{script}"\n')
