#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v blood >/dev/null && [[ -x $HOME/.blood/bin/blood ]]; then
    export PATH="$HOME/.blood/bin:$PATH"
fi
export BLOOD_TOOLCHAIN_AUTO=0
lab="$HOME/git/blood-lab"
if [[ -z ${BLOOD_CC:-} && -x "$lab/tools/bin/wgpu-cc" ]]; then
    export BLOOD_CC="$lab/tools/bin/wgpu-cc"
fi
unset BLOOD_OVERLAY_MODE
mode=${1:-}
case "$mode" in
    ""|--build|--release|--test|--check) ;;
    --live|--loopback) export BLOOD_OVERLAY_MODE="${mode#--}" ;;
    --headless-render) ;;
    *) echo 'Usage: ./run.sh [--live | --loopback | --build | --release | --check | --test]' >&2; exit 2 ;;
esac
if [[ $mode != --headless-render && $# -gt 1 ]]; then exit 2; fi

version=$(sed -nE 's/^[[:space:]]*toolchain: "([^"]+)".*/\1/p' workspace.blood)
export BLOOD_TOOLCHAIN="$version"
[[ -n $version && $(blood --version) == "blood $version "* ]] || {
    echo "Use Blood $version for this workspace." >&2
    exit 1
}
source_dir=${BLOOD_SOURCE:-"$lab/blood-$version"}
out="$PWD/build"
# Compiler stores are version-specific. Keep the staged host and package graphs separate.
store="${XDG_CACHE_HOME:-$HOME/.cache}/input-overlay/blood-$version/$(printf %s "$PWD" | sha256sum | cut -c1-16)"
export BLOOD_DB="$store/app"
mkdir -p "$out"
stage=$(mktemp -d "$out/native.XXXXXXXX")
trap 'rm -r -- "$stage"' EXIT
if [[ -e "$source_dir/.git" ]]; then
    export BLOOD_PKG_OFFICIAL_REPO="$(realpath "$source_dir")"
fi
# Never advance main during a build. Use the exact Git tree in package.lock.
blood --frozen pkg fetch --offline
plasma=$(blood --frozen --json pkg info plasma | jq -er '
    select(.cached and .source.path == "plasma") | .cache_path')
if [[ $mode == --check ]]; then
    blood check
    blood lint app
fi

# The native build needs a workspace UI for the Linux host. Use the same
# locked packages as blood check, with just the four client-frame overrides.
# Copy cache files into the disposable stage. Never write through a hard link.
mkdir "$stage/pkg"
cp -al linux "$stage/"
cp -al pkg/{html,http,schedule,tls,verify} "$stage/pkg/"
for name in abi color gpu motion ui ui.authority ui.doc ui.handoff ui.render_plan ui.tokens; do
    path="pkg/${name//.//}"
    src=$(blood --frozen --json pkg info "$name" | jq -er --arg path "$path" '
        select(.cached and .source.path == $path) | .cache_path')
    cp -a "$src" "$stage/$path"
done
cp --remove-destination pkg/ui/linux/{shell_linux.c,shell_linux.h,wayland_linux.c,x11_linux.c} "$stage/pkg/ui/linux/"
mkdir "$stage"/{app,plasma}
for dir in app plasma; do
    src=$dir
    if [[ $dir == plasma ]]; then src=$plasma; fi
    for file in "$src"/*.blood; do
        [[ $file == */package.blood ]] || cp "$file" "$stage/$dir/"
    done
    # The native workspace provides its own UI member.
    sed -E '/Dep \{ name: "plasma", source: \.Git/,/allow_ffi: true \}/c\
        Dep { name: "plasma", allow_ffi: true }
        s/, source: \.Blood//; s/, allow_callbacks: \["blood_ui_live_relayout_cb"\]//' \
        "$src/package.blood" > "$stage/$dir/package.blood"
done
cat >"$stage/workspace.blood" <<WORKSPACE
Workspace { toolchain: "$version", members: ["app", "linux", "plasma", "pkg/**"] }
WORKSPACE
(
    cd "$stage"
    export BLOOD_DB="$store/native"
    case "$mode" in
        --check) blood check; blood lint linux ;;
        --test) blood test app ;;
        --release) blood build desktop.main --release -o "$out/release" ;;
        *) blood build desktop.main -o "$out/input-overlay" ;;
    esac
)
rm -r -- "$stage"
trap - EXIT
case "$mode" in
    --build|--release|--check|--test) exit 0 ;;
    --headless-render) exec build/input-overlay "$@" ;;
    *) exec build/input-overlay ;;
esac
