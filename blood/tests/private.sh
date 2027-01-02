#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
cc tests/window.c -o build/window -lXtst -lX11
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
env -u WAYLAND_DISPLAY -u DBUS_SESSION_BUS_ADDRESS XDG_SESSION_TYPE=x11 HOME="$tmp" XDG_RUNTIME_DIR="$tmp" XDG_CONFIG_HOME="$tmp" XDG_CACHE_HOME="$tmp" PRIVATE_OVERLAY_TEST=1 xvfb-run -a -s '-noreset -screen 0 1280x1024x24' bash tests/exercise.sh
