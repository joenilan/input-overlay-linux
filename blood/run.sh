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

# Resolve the sibling library by name
# as a local workspace member. Check every file before the compiler sees it.
export GIT_ALLOW_PROTOCOL=file
version=$(sed -nE 's/^[[:space:]]*toolchain: "([^"]+)".*/\1/p' workspace.blood)
export BLOOD_TOOLCHAIN="$version"
[[ -n $version && $(blood --version) == "blood $version "* ]] || {
    echo "Use Blood $version for this workspace." >&2
    exit 1
}
source_dir=${BLOOD_SOURCE:-"$lab/blood-$version"}
plasma_src=${PLASMA_SOURCE:-"$HOME/git/plasma-ui/plasma"}
out="$PWD/build"
plasma="$out/plasma"
mkdir -p "$out"
stage=$(mktemp -d "$out/native.XXXXXXXX")
trap 'rm -r -- "$stage"' EXIT
verify_plasma() {
    [[ -d $1 && ! -L $1 ]] &&
        (cd "$1" && export LC_ALL=C && sha256sum -- *.blood) | diff -u plasma.sha256 -
}
# Blood requires a real directory inside the checkout for workspace members.
# Reuse an already verified snapshot even if the sibling has moved on.
if [[ ! -e "$plasma" ]]; then
    mkdir "$stage/library"
    revision=e93fcb1e61041b4df66bc96290045fc30e62cf27
    if [[ -z ${PLASMA_SOURCE:-} ]] && git -C "$plasma_src/.." cat-file -e "$revision:plasma" 2>/dev/null; then
        git -C "$plasma_src/.." archive "$revision:plasma" | tar xf - -C "$stage/library"
    else
        cp "$plasma_src"/*.blood "$stage/library/"
    fi
    if ! verify_plasma "$stage/library"; then
        echo 'Plasma differs from the reviewed 0.2.0 sources. Check PLASMA_SOURCE.' >&2
        exit 1
    fi
    mv -T "$stage/library" "$plasma"
fi
verify_plasma "$plasma"
if [[ -e "$source_dir/.git" ]]; then
    export BLOOD_PKG_OFFICIAL_REPO="$(realpath "$source_dir")"
    # Receipts include the fetch URL and revision. A frozen fetch can only
    # check them. Populate a cold cache from the local clone using the lock.
    blood pkg fetch
fi
blood --frozen pkg fetch --offline
blood --frozen --json pkg info plasma | jq -e '
    .source == {"kind":"workspace","path":"build/plasma"} and .version == "0.2.0"
    and .deps == ["ui"] and .caps == [] and .allow_ffi == false' >/dev/null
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
        [[ $file == */package.blood ]] || ln "$file" "$stage/$dir/"
    done
    # The native workspace provides its own UI member.
    sed -E 's/, source: \.Blood//; s/, allow_callbacks: \["blood_ui_live_relayout_cb"\]//' \
        "$src/package.blood" > "$stage/$dir/package.blood"
done
cat >"$stage/workspace.blood" <<WORKSPACE
Workspace { toolchain: "$version", members: ["app", "linux", "plasma", "pkg/**"] }
WORKSPACE
(
    cd "$stage"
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
