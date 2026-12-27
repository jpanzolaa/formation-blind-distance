# Co-simulación Webots + OMNeT++/INET: impacto de la red en el control de formación

Autor: John Petearson Anzola Anzola, [ORCID 0000-0001-8503-5410](https://orcid.org/0000-0001-8503-5410)

Recrea el experimento de **Anzola et al. (RIAI 2024)** con **Webots R2027a** y
**OMNeT++ 6.5.0 / INET 4.8.0** (WSL2, Ubuntu 22.04) en lugar de CoppeliaSim + NS-2.

## Reproducir los resultados del artículo

No hace falta Webots ni OMNeT++: los datos brutos están en `data/`. Con Python 3.12 y matplotlib:

```powershell
cd cosim_bridge
py -3.12 reproduce.py
```

Descomprime los datos (unos 800 MB), recalcula las métricas, genera las tablas y figuras y las
compara con las publicadas. También contrasta las cifras de resultados que cita el texto.

| En el artículo | Archivo en `manuscript_cep/` | Sale de |
|---|---|---|
| Tabla 2, carga de la red | `tables/baseline.tex` | `metrics/summary.csv` |
| Tabla 3, configuraciones alternativas | `tables/mitigation.tex` | `metrics/summary.csv` |
| Tabla 4, límites de tolerancia | `tables/limits.tex` | `metrics/limits.csv` |
| Tabla 5, ruido de medida | `tables/noise.tex` | `metrics/robustness.csv` |
| Fig. 1, rutas | `figures/routes.pdf` | `formation_core.py` |
| Fig. 3, red y formación | `figures/network.pdf` | `metrics/per_run.csv` |
| Fig. 4, frontera | `figures/frontier.pdf` | `metrics/limits.csv` |
| Fig. 5, ejemplo de corte | `figures/example.pdf` | registros de Webots |
| Fig. 6, distancia ciega | `figures/blind_distance.pdf` | `metrics/limits.csv` |
| Fig. 7, ruido | `figures/noise.pdf` | `metrics/robustness.csv` |
| Compensador con f0 y f9 (texto) | | `metrics/net_compensated.csv` |

La tabla 1 (parámetros) y la figura 2 (esquema) no contienen resultados.

| Datos brutos en `data/` | Contenido |
|---|---|
| `omnetpp_traces.tar.xz` | 180 corridas de red: `.vec` y `.sca` |
| `webots_network.tar.xz` | corridas de robots emparejadas con esas trazas |
| `webots_limits.tar.xz` | cortes, periodos y velocidades en las dos rutas, y compensador con f0 y f9 |
| `webots_robustness.tar.xz` | 561 casos con ruido y relojes desfasados |

Para repetir también las simulaciones, sigue las secciones siguientes. Los guiones de Webots
saltan los casos que ya tienen registro: para simularlos de nuevo, borra antes `logs/` y
`logs_limits/`. Las semillas son fijas.

## Video

[`video/Anzola_blind_distance_supplementary_video.mp4`](video/Anzola_blind_distance_supplementary_video.mp4)
(2 min 22 s) muestra Webots y OMNeT++ en funcionamiento y los resultados principales. Las secuencias
repiten casos del artículo y sus datos son idénticos a los publicados. `video/README.md` explica
cómo grabarlo y comprobarlo.

## Cómo citar

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25681682.svg)](https://doi.org/10.5281/zenodo.25681682)

La versión 1.0.0, la que usa el artículo, está archivada en Zenodo:
[10.5281/zenodo.25681682](https://doi.org/10.5281/zenodo.25681682). Para citar siempre la última
versión: [10.5281/zenodo.25681681](https://doi.org/10.5281/zenodo.25681681).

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
wsl -d Ubuntu-22.04 -- bash -lc "cd '/mnt/c/ruta/al/repositorio/omnetpp_network/simulations' && bash run_v2.sh 'f0 f5 f9' '0 1 2 3 4 5 6 7 8 9' 10"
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
giro estimados de las consignas recibidas. Supone relojes aproximadamente sincronizados y detiene al robot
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

### Ruido y relojes

`robustness.py` repite cortes y periodos con ruido en la pose que mide cada robot (`Localizer`)
y con el reloj de los seguidores desfasado (`clock_offset`). El estimador original no soporta el
ruido; `SetpointReceiver(fit=0.8)` ajusta una parábola a los últimos 0,8 s y se usa con los dos
controladores. Escribe `metrics/robustness.csv`.

```powershell
py -3.12 robustness.py webots --jobs 6
py -3.12 robustness.py analyze
```

Para ver una corrida en la interfaz de Webots: inicia `python bridge_server.py`, define
`COSIM_SCENARIO` y `COSIM_RUN`, y abre el mundo. Sin definirlas corre el caso `ideal`.

## Figuras y tablas del artículo

`make_paper_assets.py` las genera en `manuscript_cep/` desde `metrics/` y los registros de Webots.

## Qué no incluye

El texto del manuscrito. `check_paper_numbers.py` compara las cifras que cita con los datos.

## Licencia

MIT. Ver `LICENSE`.
