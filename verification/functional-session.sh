#!/bin/bash
set -euo pipefail
src=$1
out=$2
mkdir -p "$out" "$HOME"
runtime=$(mktemp -d)
export XDG_RUNTIME_DIR=$runtime
export WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=1 WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
export QT_QPA_PLATFORM=wayland QT_QUICK_BACKEND=software
cat > "$runtime/wayfire.ini" <<'INI'
[core]
plugins = ipc ipc-rules stipc
xwayland = false
INI
wayfire -c "$runtime/wayfire.ini" >"$out/wayfire.log" 2>&1 &
compositor=$!
cleanup() {
    kill "$compositor" 2>/dev/null || true
    wait "$compositor" || true
    rm -rf -- "$runtime"
}
trap cleanup EXIT
for ((i=0;i<300;i++)); do
    for path in "$runtime"/wayland-*; do
        if [[ -S "$path" ]]; then export WAYLAND_DISPLAY=${path##*/}; fi
    done
    for path in "$runtime"/wayfire-*.socket; do
        if [[ -S "$path" ]]; then export WAYFIRE_SOCKET=$path; fi
    done
    if [[ -n ${WAYLAND_DISPLAY:-} && -n ${WAYFIRE_SOCKET:-} ]]; then break; fi
    kill -0 "$compositor" || { cat "$out/wayfire.log"; exit 1; }
    sleep .05
done
: "${WAYLAND_DISPLAY:?no Wayland socket}" "${WAYFIRE_SOCKET:?no Wayfire IPC socket}"
python3 /inputs/candidate/tests/e2e/widget-windows.py --root "$src" --output "$out"
