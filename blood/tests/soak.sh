#!/usr/bin/env bash
# Run tests/soak-build.sh first. Give other projects the shared lock between pairs.
set -euo pipefail
cd "$(dirname "$0")/.."
original=${ORIGINAL_GUI:-"$HOME/git/input-overlay/client/build-release/input-overlay-sender"}
session=()
if [[ ${SOAK_TRAY:-0} == 1 ]]; then session=(tests/bus.sh); fi
for i in $(seq "${3:-1}" "${1:-6}"); do
    flock --close "$HOME/.cache/blood-heavy.lock" env -u WAYLAND_DISPLAY -u DBUS_SESSION_BUS_ADDRESS \
        PRIVATE_OVERLAY_TEST=1 XDG_SESSION_TYPE=x11 xvfb-run -a -s '-screen 0 1280x1024x24 -nolisten tcp' \
        "${session[@]}" python3 -B tests/soak.py "$original" "$i" "${2:-15}"
done
