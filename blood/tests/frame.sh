#!/usr/bin/env bash
# Only a private, virtual KWin. Real user settings and input stay outside.
set -euo pipefail
cd "$(dirname "$0")/.."
test -x build/release
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT
mkdir -p "$tmp/config/input-overlay-blood" "$tmp/config/input-overlay-sender" build/frame
printf %s '127.0.0.1|16899|linux-gaming|current|both' > "$tmp/config/input-overlay-blood/receiver"
printf %s '{"host":"127.0.0.1","name":"desk-studio","protocol":"modern"}' > "$tmp/config/input-overlay-sender/settings.json"
# Simulate KWin proposing the previous release's saved size on launch.
restore=0
if [[ ${1:-} == --restore-size ]]; then
    restore=1
    cat > "$tmp/config/kwinrulesrc" <<'RULE'
[General]
count=1
rules=1

[1]
Description=Restore older overlay dimensions
wmclass=input-overlay
wmclassmatch=1
size=480,220
sizerule=3
RULE
fi
cc -Wall -Wextra -Werror tests/frame-click.c -lwayland-client -o build/frame-click
cat >"$tmp/bus.conf" <<BUS
<busconfig>
  <type>session</type><listen>unix:tmpdir=$tmp</listen><auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/>
  </policy>
</busconfig>
BUS
capture=$(command -v zwoop) || {
    echo 'Install Zwoop for private frame captures.' >&2
    exit 1
}
env -i FRAME_CAPTURE="$capture" PATH=/usr/bin:/bin LANG=C.UTF-8 HOME="$tmp" XDG_RUNTIME_DIR="$tmp" \
  XDG_CONFIG_HOME="$tmp/config" XDG_CACHE_HOME="$tmp/cache" XDG_DATA_HOME="$tmp/data" \
  PRIVATE_OVERLAY_TEST=1 RESTORE_SIZE_TEST="$restore" XDG_SESSION_TYPE=wayland QT_FORCE_STDERR_LOGGING=1 \
  dbus-run-session --config-file="$tmp/bus.conf" -- bash -eu <<'SESSION'
kwin_wayland --virtual --no-lockscreen --no-global-shortcuts --no-kactivities \
    --width 900 --height 700 --socket overlay-test >"$HOME/kwin.log" 2>&1 &
wm=$!
trap 'kill "$wm" 2>/dev/null || true;wait "$wm" || true' EXIT
export WAYLAND_DISPLAY=overlay-test
for i in {1..100}; do
    [[ -S "$HOME/overlay-test" ]] && break
    kill -0 "$wm"
    sleep .1
done
timeout 6 wayland-info >"$HOME/interfaces"
grep -q xdg_toplevel_icon_manager_v1 "$HOME/interfaces"
grep -q org_kde_kwin_fake_input "$HOME/interfaces"
if [[ ${FRAME_CAPTURE##*/} == zwoop ]]; then
    # Zwoop capture is a client. Start its service only inside this test bus.
    "$FRAME_CAPTURE" >"$HOME/capture.log" 2>&1 &
    grab=$!
    trap 'kill "$grab" "$wm" 2>/dev/null || true; wait "$grab" "$wm" || true' EXIT
    for i in {1..50}; do
        "$FRAME_CAPTURE" screens >/dev/null 2>&1 && break
        kill -0 "$grab" || { tail "$HOME/capture.log"; exit 1; }
        sleep .1
    done
fi
python3 -B tests/frame.py
SESSION
