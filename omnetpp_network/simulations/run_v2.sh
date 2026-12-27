#!/usr/bin/env bash
# Uso: run_v2.sh "f0 f9 f9_edca" "0 1 2" 10   (configuraciones, repeticiones, procesos)
set -eo pipefail
source ~/omnetpp-6.5.0/setenv -q
source ~/inet-4.8.0/setenv -q
cd "$(dirname "${BASH_SOURCE[0]}")"
python3 gen_control_script.py
mkdir -p results_v2/log

run_one() {
    local start=$SECONDS rc=0
    inet -u Cmdenv -n ../src:. omnetpp_v2.ini -c "$1" -r "$2" \
        --cmdenv-express-mode=true > "results_v2/log/$1-$2.log" 2>&1 || rc=$?
    echo "$1 r$2 rc=$rc $((SECONDS - start))s"
    return $rc
}
export -f run_one

for c in $1; do for r in $2; do echo "$c $r"; done; done |
    xargs -P "${3:-10}" -L 1 bash -c 'run_one "$0" "$1"'
