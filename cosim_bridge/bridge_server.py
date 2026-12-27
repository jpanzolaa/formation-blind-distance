"""Puente Webots <-> OMNeT++/INET (TCP, puerto 19999 por defecto).

Reproduce paquete a paquete la traza de red: la consigna k que Webots envía en
k*10 ms se entrega en el instante en que llegó en OMNeT++, y si allí se perdió no
se entrega nunca. El control se envía en instantes fijos, así que el tráfico no
depende del movimiento de los robots salvo por sus posiciones, que en la red son
fijas (limitación conocida).
"""

import argparse
import heapq
import json
import socket

from net_trace import AGENTS, TX_PERIOD, load_trace


def imposed_channel(period, latency, outages, n=20000):
    """Canal controlado: latencia fija y cortes [inicio, duración] que pierden todo lo enviado."""
    arrivals = {k: k * period + latency for k in range(n)
                if not any(s <= k * period + 1e-9 < s + d for s, d in outages)}
    return {a: arrivals for a in AGENTS}


class DeliveryModel:
    """Entrega cada consigna en su instante de llegada; conserva pérdidas y ráfagas."""

    def __init__(self, arrivals):
        self.arrivals = arrivals
        self.in_flight = {a: [] for a in AGENTS}

    def send(self, k, targets):
        for a in AGENTS:
            arrival = self.arrivals[a].get(k)
            if arrival is not None:
                x, y = targets[a]
                heapq.heappush(self.in_flight[a], (arrival, k, x, y))

    def deliver_before(self, t):
        """Entregas [llegada, k, x, y] pendientes con llegada anterior a t."""
        out = {}
        for a in AGENTS:
            q, pkts = self.in_flight[a], []
            while q and q[0][0] < t:
                pkts.append(list(heapq.heappop(q)))
            if pkts:
                out[a] = pkts
        return out


def handle(conn):
    """Atiende una corrida; el escenario y la repetición los fija el mensaje init."""
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    model = None
    with conn, conn.makefile("r", encoding="utf-8") as lines:
        for line in lines:
            msg = json.loads(line)
            if msg["cmd"] == "init":
                try:
                    period = msg.get("period", TX_PERIOD)
                    if msg.get("channel"):
                        arrivals = imposed_channel(period, **msg["channel"])
                    elif period == TX_PERIOD:
                        arrivals = load_trace(msg["scenario"], int(msg["run"]))
                    else:
                        raise ValueError("las trazas de red solo valen para el periodo de 10 ms")
                    model = DeliveryModel(arrivals)
                    reply = {"status": "ok"}
                except (OSError, ValueError) as e:
                    reply = {"status": "error", "detail": str(e)}
            else:
                # Todo lo que llega antes del próximo envío ya está determinado, así que
                # basta un intercambio por consigna; Webots aplica cada una en su instante.
                k = msg["k"]
                model.send(k, msg["targets"])
                reply = {"delivered": model.deliver_before((k + 1) * period)}
            conn.sendall((json.dumps(reply) + "\n").encode("utf-8"))


def listen(host="127.0.0.1", port=19999):
    srv = socket.create_server((host, port))
    srv.listen(8)
    return srv


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Puente Webots <-> OMNeT++")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=19999)
    args = parser.parse_args()
    with listen(args.host, args.port) as server:
        print(f"[Puente] Escuchando en {args.host}:{args.port} (Ctrl+C para salir)")
        while True:
            handle(server.accept()[0])
