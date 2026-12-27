# Co-simulación Webots + OMNeT++/INET: impacto de la red en el control de formación

Autor: John Anzola, [ORCID 0000-0001-8503-5410](https://orcid.org/0000-0001-8503-5410)

Recrea el experimento de **Anzola et al. (RIAI 2024)** con **Webots R2027a** y
**OMNeT++ 6.5.0 / INET 4.8.0** (WSL2, Ubuntu 22.04) en lugar de CoppeliaSim + NS-2.

## Estructura

- `omnetpp_network/simulations/omnetpp_v2.ini`: red 802.11b DCF y mitigaciones.
- `webots_robotics/`: mundo con 4 Pioneer 3-DX. La lógica de control está en
  `controllers/formation_supervisor/formation_core.py`.
- `cosim_bridge/`: puente (`bridge_server.py`), lectura de trazas (`net_trace.py`),
  corridas en lote (`run_webots.py`), métricas, figuras y pruebas.

## Cómo funciona

1. OMNeT++ simula la red: el líder envía a cada seguidor 50 B cada 10 ms en instantes fijos.
2. El puente reproduce esa traza paquete a paquete en Webots, con retardos, ráfagas y pérdidas.
3. La repetición `i` de la red se usa con la corrida `i` de Webots: 10 pares por escenario.

Los nodos de red no se mueven: el canal no cambia con la trayectoria de los robots.

## Escenarios

`f0`..`f9` (número de fuentes de fondo) y, para `f5` y `f9`: `_80211g`, `_hcf` (HCF sin
prioridad), `_edca` (control en AC_VO, fondo en AC_BE) y `_udp`. `ideal` no usa red.

## Ejecución

```bash
# 1. Red (WSL2): escenarios, repeticiones, procesos
wsl -d Ubuntu-22.04 -- bash -lc "cd '/mnt/c/Users/johna/OneDrive/Libertadores/2027/2. Articulos/5. delay Jitter/omnetpp_network/simulations' && bash run_v2.sh 'f0 f5 f9' '0 1 2 3 4 5 6 7 8 9' 10"
```

```powershell
# 2. Robots, 3. métricas, 4. figuras, y pruebas (desde cosim_bridge)
py -3.12 run_webots.py --scenarios f0 f5 f9 --jobs 4
py -3.12 analyze_metrics.py
py -3.12 plot_results.py
py -3.12 -m unittest test_cosim
```

## Límite de la formación

`limit_sweep.py` barre velocidad del líder, periodo de envío y duración de un corte con un
canal impuesto (latencia fija de 2 ms, sin OMNeT++). El criterio de fallo está en su
cabecera. Escribe `metrics/limits.csv`; `plot_limits.py` dibuja `plots/limits.png`.

```powershell
py -3.12 limit_sweep.py webots --jobs 6
py -3.12 limit_sweep.py analyze
py -3.12 plot_limits.py
```

### Compensador de la edad del dato

`SetpointReceiver(predict="ct")` proyecta la última consigna según su edad, con velocidad y
giro estimados de las consignas recibidas. Supone relojes sincronizados y detiene al robot
tras 3 s sin datos. Está desactivado por defecto. Los barridos `ct_*` de `limit_sweep.py` lo
usan; `net_compensated.py` lo prueba con las trazas f0 y f9, y `plot_compensator.py` dibuja
`plots/compensator.png`.

### Parada

Con la referencia detenida y un error mayor de 5 cm, `Tracker` apunta al objetivo, va hacia él
hasta 2 cm y recupera el rumbo. Antes quedaba un error lateral fijo. Vale para los dos
controladores y no se activa en la campaña principal. Los resultados anteriores están en
`metrics/*_prestop.csv`.

### Segunda ruta

Los barridos `s_*` repiten la frontera en una S (`SPath`) que invierte el giro sin recta
intermedia, con el mismo control y criterio de fallo. El líder va como mucho a 0,5 m/s, con
margen sobre la saturación de ruedas en el giro de 1,3 m (falla a 0,65 con buena red). `plot_routes.py` compara ambas rutas
en `plots/routes.png` e imprime los límites.

Para ver una corrida en la interfaz de Webots: inicia `python bridge_server.py`, define
`COSIM_SCENARIO` y `COSIM_RUN`, y abre el mundo. Sin definirlas corre el caso `ideal`.

## Figuras y tablas del artículo

`make_paper_assets.py` las genera en `manuscript_cep/` desde `metrics/` y los registros de Webots.

## Qué no incluye

Las trazas de OMNeT++ (`results_v2/`) y los registros de Webots (`logs/`, `logs_limits/`) no se
incluyen por tamaño: hay que volver a simular para obtenerlos. Los resultados procesados están en
`cosim_bridge/metrics/`.

## Licencia

MIT. Ver `LICENSE`.
