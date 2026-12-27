#!/usr/bin/env bash
# Graba la ventana de Qtenv (interfaz gráfica de OMNeT++) con un escenario del artículo.
# Uso: record_omnetpp.sh ESCENARIO REPETICION DESTINO [imágenes] [desde_s] [s simulados por s de animación]
set -eo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dest="$(mkdir -p "$3" && cd "$3" && pwd)"
source ~/omnetpp-6.5.0/setenv -q
source ~/inet-4.8.0/setenv -q
tmp="$(mktemp -d)"
qt=/usr/include/x86_64-linux-gnu/qt6
g++ -DQT_NO_KEYWORDS -O1 -fPIC -shared -std=c++17 -I"$qt" -I"$qt/QtCore" -I"$qt/QtGui" -I"$qt/QtWidgets" -I ~/omnetpp-6.5.0/include \
    "$here/grab.cc" -o "$tmp/libgrab.so" -lQt6Widgets -lQt6Gui -lQt6Core
cd "$here/../../omnetpp_network/simulations"
[ -f control_script.ini ] || python3 gen_control_script.py
mkdir "$tmp/shots" "$tmp/home"
# Preferencias propias de Qtenv: sin las flechas de mensajes internos, que tapan la red
printf '[General]\nanimation_enabled=false\n' > "$tmp/home/.qtenvrc"
speed="${6:-0.0005}"
inet="$HOME/inet-4.8.0"
HOME="$tmp/home" QT_QPA_PLATFORM=offscreen LD_PRELOAD="$tmp/libgrab.so" GRAB_DIR="$tmp/shots" GRAB_N="${4:-150}" GRAB_FROM="${5:-4}" \
    opp_run -l "$inet/src/INET" -u Qtenv -n "../src:.:$inet/src" --image-path="$inet/images" \
    -f "$here/video.ini" -c "$1" -r "$2" --result-dir="$tmp/res" \
    --*.visualizer.sceneVisualizer.animationSpeed="$speed" \
    --*.visualizer.mediumVisualizer.signalPropagationAnimationSpeed="$speed" \
    --*.visualizer.mediumVisualizer.signalTransmissionAnimationSpeed="$speed" > "$tmp/log.txt" 2>&1 || { tail -20 "$tmp/log.txt"; exit 1; }
grep grab: "$tmp/log.txt" || true
(echo "imagen,t"; grep ^imagen, "$tmp/log.txt" | cut -d, -f2-) > "$dest/times.csv"
cp "$tmp"/shots/*.jpg "$dest/"
echo "$1 r$2: $(ls "$dest"/*.jpg | wc -l) imágenes"
