#!/usr/bin/env bash
# Build under the shared Blood lock. No network access or installation.
set -euo pipefail
cd "$(dirname "$0")/.."
name=input-overlay-0.2.0-fedora44-x86_64
tc="${BLOOD_ROOT:-$HOME/.blood/toolchains/v0.0.25}"
BLOOD_CC="$PWD/packaging/cc" ./run.sh --release
readelf -d build/release | grep 'RUNPATH' | grep -F '$ORIGIN'
out=$PWD/build/packages
mkdir -p "$out"
tmp=$(mktemp -d "$out/stage.XXXXXXXX")
trap 'rm -r -- "$tmp"' EXIT
bin="$tmp/$name"
src="$tmp/input-overlay-0.2.0-source"
mkdir -p "$bin/LICENSES" "$src/blood/build" "$src/docs"
install -m755 build/release "$bin/sender"
cp packaging/{input-overlay,input-overlay.svg,install.sh,README.md} "$bin/"
cp LICENSE "$bin/LICENSES/GPL-2.0"
cp pkg/LICENSE "$bin/LICENSES/Blood-MIT"
cp packaging/Plasma-MIT "$bin/LICENSES/"
cp "$tc"/{THIRD-PARTY-NOTICES.md,UNICODE-LICENSE.txt} "$bin/LICENSES/"
cp -a app linux pkg tests packaging run.sh workspace.blood package.lock plasma.sha256 README.md LICENSE "$src/blood/"
cp -a build/plasma "$src/blood/build/"
cp ../docs/*.md "$src/docs/"
(cd "$bin"; sha256sum sender input-overlay input-overlay.svg README.md LICENSES/* > SHA256SUMS)
cd "$tmp"
for f in "$name" input-overlay-0.2.0-source; do
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -czf "$out/$f.tar.gz" "$f"
done
cd "$out"
sha256sum "$name.tar.gz" input-overlay-0.2.0-source.tar.gz > SHA256SUMS
