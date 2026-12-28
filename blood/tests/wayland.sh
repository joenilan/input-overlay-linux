#!/usr/bin/env bash
# Check a demo frame with no X display available and a private virtual compositor.
set -euo pipefail
cd "$(dirname "$0")/.."
test -x build/release
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT
cat >"$tmp/bus.conf" <<BUS
<busconfig>
  <type>session</type><listen>unix:tmpdir=$tmp</listen><auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/>
  </policy>
</busconfig>
BUS
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 HOME="$tmp" XDG_RUNTIME_DIR="$tmp" \
    XDG_CONFIG_HOME="$tmp/config" XDG_DATA_HOME="$tmp/data" XDG_CACHE_HOME="$tmp/cache" \
    TRAY_TEST="${TRAY_TEST:-0}" PRIVATE_OVERLAY_TEST=1 XDG_SESSION_TYPE=wayland QT_FORCE_STDERR_LOGGING=1 \
    dbus-run-session --config-file="$tmp/bus.conf" -- bash -eu <<'SESSION'
kwin_wayland --virtual --no-lockscreen --no-global-shortcuts --no-kactivities \
    --width 900 --height 700 --socket overlay-test >"$HOME/compositor.log" 2>&1 &
wm=$!
cleanup(){
    if [[ -n ${app:-} ]]; then
        kill "$app" 2>/dev/null || true
        wait "$app" || true
    fi
    kill "$wm" 2>/dev/null || true
    wait "$wm" || true
}
trap cleanup EXIT
export WAYLAND_DISPLAY=overlay-test
for i in {1..100}; do
    [[ -S "$HOME/$WAYLAND_DISPLAY" ]] && break
    kill -0 "$wm"
    sleep .1
done
timeout 6 wayland-info > /dev/null
if [[ $TRAY_TEST == 1 ]]; then
    python3 -B tests/wayland_tray.py || {
        grep -E 'overlay-test closing|test-close.js|ReferenceError|TypeError' "$HOME/compositor.log" | tail -5 || :
        exit 1
    }
    exit 0
fi
# Retain only the window handshake and frame submission, never input messages.
WAYLAND_DEBUG=client build/release 2> >(
    grep --line-buffered -E 'xdg_toplevel.*set_title|xdg_surface.*ack_configure|wl_surface.*(attach|commit)' > "$HOME/frame.log"
) &
app=$!
for i in {1..100}; do
    kill -0 "$app"
    if awk '/set_title\("Input Overlay"\)/ {title=1}
            /ack_configure/ && title {ready=1}
            /\.attach\(wl_buffer/ && ready {surface=$0; sub(/.*wl_surface/,"wl_surface",surface); sub(/\.attach.*/,"",surface)}
            surface && index($0,surface ".commit()") {frame=1}
            END {exit !frame}' "$HOME/frame.log"; then
        cat "$HOME/frame.log"
        exit 0
    fi
    sleep .1
done
echo 'Timed out waiting for the native surface to submit a buffer' >&2
exit 1
SESSION
