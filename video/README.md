# Supplementary video

`Anzola_blind_distance_supplementary_video.mp4` (2 min 22 s, no sound) shows the two simulators
at work and the main results of the paper.

| Clip | What it is |
|---|---|
| Two simulators | Screen recordings of the Webots window and of Qtenv, the OMNeT++ graphical interface |
| 1, network | `f0` and `f9`, repetition 0, in Qtenv, at the same simulated time |
| 1, robots | The Webots runs driven by those two network traces |
| 2, blackout | 1.2 s without data on the S route, with and without age compensation |
| 3, noise | 0.7 s without data on the U route with 10 mm of measurement noise |
| 4, limits | Read from `cosim_bridge/metrics/limits.csv` and `robustness.csv` |

The clips repeat cases of the paper. `record_webots.py` checks that each robot log is identical,
byte by byte, to the published one, and `omnetpp/verify.sh` checks that the network gives the same
arrival times and counters with the animation on. The recording worlds only add a camera, coloured
caps, the route and discs at the ideal places, none of which has physics.

## How to rebuild it

Run `cosim_bridge/reproduce.py` first, so that the published logs and traces are unpacked. ffmpeg is needed.

```powershell
cd video
py -3.12 record_webots.py rec/wb
py -3.12 record_webots_gui.py rec/gui 230
wsl -d Ubuntu-22.04 -- bash omnetpp/verify.sh f0 f9
wsl -d Ubuntu-22.04 -- bash omnetpp/record_omnetpp.sh f0 0 rec/q/f0 330 4 0.002
wsl -d Ubuntu-22.04 -- bash omnetpp/record_omnetpp.sh f9 0 rec/q/f9 330 4 0.002
py -3.12 make_video.py rec Anzola_blind_distance_supplementary_video.mp4
```

`omnetpp/grab.cc` is a small library preloaded into Qtenv. It presses "Run" and saves the window;
it does not touch the simulation.
