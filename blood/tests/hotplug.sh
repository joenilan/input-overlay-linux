#!/usr/bin/env bash
# Substitute private sysfs roots and FIFOs only in a disposable release build.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/hotplug
stage=$(mktemp -d "$PWD/build/hotplug/stage.XXXXXXXX")
trap 'rm -r -- "$stage"' EXIT
case ${1:-} in
    '') test_case=hotplug; argument="$PWD/build/hotplug" ;;
    --keyboard) test_case=keyboard; argument="$PWD/build/keyboard"; tests/key-reference.sh ;;
    --restart) test_case=restart; argument="$PWD/build/hotplug" ;;
    --quick) test_case=quick; argument="$PWD/build/quick"; mkdir -p "$argument" ;;
    --tray) test_case=tray; argument="$PWD/build/tray"; mkdir -p "$argument" ;;
    --latency) test_case=latency; argument=${2:-5} ;;
    *) echo "usage: $0 [--keyboard | --restart | --quick | --tray | --latency seconds]" >&2; exit 2 ;;
esac
# Follow the main build's reviewed snapshot if the sibling has moved on.
# The disposable launcher verifies its own copy against plasma.sha256.
if [[ -d build/plasma && ! -L build/plasma ]]; then
    export PLASMA_SOURCE="$PWD/build/plasma"
fi
cp -a app linux pkg package.lock plasma.sha256 workspace.blood run.sh "$stage/"
(
    cd "$stage"
    python3 - "$test_case" <<'PY'
from pathlib import Path
import sys

def replace(path, before, after):
    source = Path(path)
    code = source.read_text()
    assert code.count(before) == 1, (path, before)
    source.write_text(code.replace(before, after))

for original, fixture in [('/dev/input', 'fixture/dev'), ('/sys/class/input', 'fixture/sys'),
                          ('const NODE_TYPE: u16 = 0x2000', 'const NODE_TYPE: u16 = 0x1000')]:
    replace('app/identity.blood', original, fixture)
    assert not any(original in p.read_text() for p in Path('app').glob('*.blood'))
if sys.argv[1] == 'latency':
    replace('pkg/ui/linux/shell_linux.c', '// Full CAP_TRIS requires',
            'fputs("present_marker\\n", stderr);\n    // Full CAP_TRIS requires')
PY
    flock --close "$HOME/.cache/blood-heavy.lock" ./run.sh --release >&2
)
session=()
if [[ $test_case == tray ]]; then session=(tests/bus.sh); fi
cc tests/window.c -o "$stage/window" -lXtst -lX11
flock --close "$HOME/.cache/blood-heavy.lock" env -u WAYLAND_DISPLAY -u DBUS_SESSION_BUS_ADDRESS \
    PRIVATE_OVERLAY_TEST=1 XDG_SESSION_TYPE=x11 xvfb-run -a -s '-screen 0 1280x1024x24 -nolisten tcp' \
    "${session[@]}" python3 -B "tests/$test_case.py" "$stage" "$argument"
