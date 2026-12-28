#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
rust="$HOME/git/input-overlay/client/build-release/input-overlay-sender"
env -u WAYLAND_DISPLAY -u BLOOD_OVERLAY_MODE DBUS_SESSION_BUS_ADDRESS="unix:path=$tmp/no-bus" XDG_SESSION_TYPE=x11 HOME="$tmp" XDG_RUNTIME_DIR="$tmp" XDG_CONFIG_HOME="$tmp" XDG_CACHE_HOME="$tmp" xvfb-run -a -s '-screen 0 1280x1024x24' python3 - "$rust" "${1:-}" <<'PY'
from pathlib import Path
import subprocess, sys, os, time
if sys.argv[2]:
    runs = [('Before', [sys.argv[2]]), ('Plasma', ['build/release'])]
else:
    runs = [('Blood', ['build/release']), ('Rust', [sys.argv[1], '--demo', '--show'])]
for name, args in runs:
    with open('build/'+name+'.log','w') as out:
        # Each renderer starts with a fresh shader and font cache.
        cache = Path.home() / (name + '-cache')
        cache.mkdir()
        p = subprocess.Popen(args, stdout=out, stderr=out, env=dict(os.environ, XDG_CACHE_HOME=str(cache)))
        try:
            time.sleep(3)
            proc = Path('/proc') / str(p.pid)
            def cpu():
                times = (proc/'stat').read_text().rsplit(')',1)[1].split()
                return (int(times[11])+int(times[12])) / os.sysconf('SC_CLK_TCK')
            assert p.poll() is None
            start = time.monotonic()
            before = cpu()
            time.sleep(10)
            usage = (cpu() - before)*100/(time.monotonic()-start)
            mem = {line.split(':')[0]:int(line.split()[1]) for line in (proc/'smaps_rollup').read_text().splitlines()[1:] if line.startswith(('Pss:', 'Rss:'))}
            print(f"{name} idle: {usage:.2f}% of one core, RSS {mem['Rss']/1024:.1f} MiB, PSS {mem['Pss']/1024:.1f} MiB",flush=True)
            subprocess.run(['import','-window','root','-trim','+repage','build/'+name+'-idle.png'],check=True)
        finally:
            p.terminate()
            p.wait(timeout=4)
PY
