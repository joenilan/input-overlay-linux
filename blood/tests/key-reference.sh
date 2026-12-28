#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
original="$HOME/git/input-overlay"
mkdir -p build/keyboard
flock --close "$HOME/.cache/blood-heavy.lock" c++ -std=c++17 -O2 \
    -I"$original/client/src" -I"$original/deps"/{common,libuiohook/include,sdl3/include} \
    tests/key_reference.cpp "$original/client/src/evdev_translate.cpp" -o build/keyboard/key_reference
