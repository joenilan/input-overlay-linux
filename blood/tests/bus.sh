#!/usr/bin/env bash
# No service directories or portal activation on the private test bus.
set -euo pipefail
[[ ${PRIVATE_OVERLAY_TEST:-} == 1 ]]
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
HOME="$tmp" XDG_RUNTIME_DIR="$tmp" XDG_CONFIG_HOME="$tmp" XDG_DATA_HOME="$tmp" XDG_CACHE_HOME="$tmp" \
    dbus-run-session --config-file="$tmp/bus.conf" -- "$@"
