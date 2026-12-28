#!/usr/bin/env bash
# Use the same isolated device roots and release build as the recovery fixture.
set -euo pipefail
exec "$(dirname "$0")/hotplug.sh" --latency "${1:-5}"
