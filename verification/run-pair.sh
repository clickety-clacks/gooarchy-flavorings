#!/bin/bash
set -euo pipefail
out=/evidence
work=$(mktemp -d)
cleanup() {
    rm -rf -- "$work"
    test ! -e "$work" && echo 'Comparison work removed' > "$out/cleanup.txt"
}
trap cleanup EXIT
export HOME=$work/home
mkdir -p "$HOME"
pacman -Q >"$out/packages.txt"
pacman -Q quickshell wayfire qt6-wayland qt6-declarative python-gobject grim ttf-dejavu mesa
result=0
for rev in baseline candidate; do
    src=$work/$rev
    cp -a "/inputs/$rev" "$src"
    make -s -C "$src" install "DESTDIR=$work/stage-$rev" >"$out/$rev-install.log" 2>&1
    mkdir "$work/$rev-copies"
    for widget in weather system-stats; do
        cp -a "$work/stage-$rev/usr/share/scottland/widgets/gooarchy-$widget" "$work/$rev-copies/"
    done
    dbus-run-session -- python3 /runner/observe-reader.py "$work/$rev-copies/gooarchy-weather/data.py" >"$out/$rev-reader-trace.log" 2>&1
    dbus-run-session -- bash /runner/functional-session.sh "$src" "$out/$rev" > "$out/$rev.log" 2>&1 || result=1
done
mkdir "$out/metrics"
dbus-run-session -- python3 /runner/launch-metrics.py "$work/baseline-copies" "$work/candidate-copies" "$out/metrics" >"$out/metrics.log" 2>&1 || result=1
exit "$result"
