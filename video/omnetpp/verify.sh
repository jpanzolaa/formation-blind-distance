#!/usr/bin/env bash
# Comprueba que la red con los visualizadores activados da las mismas llegadas y contadores que la publicada.
set -e
cd "$(dirname "${BASH_SOURCE[0]}")/../../omnetpp_network/simulations"
source ~/omnetpp-6.5.0/setenv -q; source ~/inet-4.8.0/setenv -q
tmp="$(mktemp -d)"
for c in "$@"; do inet -u Cmdenv -n ../src:. ../../video/omnetpp/video.ini -c "$c" -r 0 --cmdenv-express-mode=true --result-dir="$tmp" > "$tmp/$c.log" 2>&1 & done; wait
data() { grep -E '^([0-9]|scalar|vector)' "$1" | tr -d '\r'; }
for c in "$@"; do for e in vec sca; do cmp <(data "$tmp/$c-#0.$e") <(data "results_v2/$c-#0.$e") && echo "$c $e: idéntico al publicado"; done; done
