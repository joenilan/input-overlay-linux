#!/usr/bin/env bash
# Fedora user install. Never grants device access or starts a sender.
set -euo pipefail
cd "$(dirname "$0")"
dest="$HOME/.local/opt/input-overlay"
bin="$HOME/.local/bin/input-overlay"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
desktop="$data/applications/input-overlay.desktop"
icon="$data/icons/hicolor/scalable/apps/input-overlay.svg"
[[ $EUID != 0 && $(uname -m) == x86_64 ]] || { echo 'Install as a normal user on x86_64 Linux.' >&2; exit 1; }
for item in "$bin" "$desktop" "$icon"; do
    if [[ -e $item || -L $item ]]; then
        [[ $(readlink "$item" || :) == "$dest/current/${item##*/}" ]] || { echo "Already exists: $item" >&2; exit 1; }
    fi
done
sha256sum --check --quiet SHA256SUMS
mkdir -p "$dest" "$(dirname "$bin")" "$(dirname "$desktop")" "$(dirname "$icon")"
stage=$(mktemp -d "$dest/0.2.0.XXXXXXXX")
trap 'if [[ ! -L "$dest/current" || $(readlink "$dest/current") != "$stage" ]]; then rm -r -- "$stage"; fi' EXIT
zip=${1:-}
if [[ -z $zip ]]; then
    echo 'Downloading the official wgpu-native Linux runtime v29.0.1.1'
    zip="$stage/runtime.zip"
    curl -fLsS --proto '=https' --proto-redir '=https' -o "$zip" \
        https://github.com/gfx-rs/wgpu-native/releases/download/v29.0.1.1/wgpu-linux-x86_64-release.zip
fi
[[ $(sha256sum <"$zip" | cut -d' ' -f1) == 95a4d90c071005a98d03eab348beaa6b07e16eb00d1dcdb9f8348f75eb97ec5a ]] || { echo 'Unexpected runtime archive.' >&2; exit 1; }
unzip -p "$zip" lib/libwgpu_native.so > "$stage/libwgpu_native.so"
if [[ $zip == "$stage/runtime.zip" ]]; then unlink "$zip"; fi
install -m755 sender input-overlay "$stage/"
cp -r input-overlay.svg LICENSES README.md "$stage/"
ldd "$stage/sender" > "$stage/link.txt"
if grep 'not found' "$stage/link.txt"; then exit 1; fi
cat > "$stage/input-overlay.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Input Overlay (Blood)
Comment=Connect keyboard and mouse input to OBS
Exec="$bin"
Icon=input-overlay
Terminal=false
Categories=Network;
StartupNotify=false
StartupWMClass=input-overlay
DESKTOP
if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$stage/input-overlay.desktop"; fi
ln -s "$stage" "$stage/activate"
mv -Tf "$stage/activate" "$dest/current"
for item in "$bin" "$desktop" "$icon"; do
    if [[ ! -L $item ]]; then ln -s "$dest/current/${item##*/}" "$item"; fi
done
echo "Installed Input Overlay (Blood) at $bin"
