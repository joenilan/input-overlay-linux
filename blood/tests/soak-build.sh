#!/usr/bin/env bash
# Build only inside the Blood test directory. Link no real capture backend.
set -euo pipefail
cd "$(dirname "$0")/.."
orig=${1:-"$HOME/git/input-overlay"}
out=$PWD/build/parity
mkdir -p "$out"
src=$orig/client/src
deps=$orig/deps
cc -O3 -DNDEBUG -c "$src/argparse.c" -o "$out/args.o"
cc -O3 -DNDEBUG -c "$deps/mongoose/mongoose.c" -o "$out/mg.o"
c++ -O3 -DNDEBUG -std=c++17 -pthread -DIO_CLIENT_EVDEV=1 -I"$src" \
    -I"$deps"/{libuiohook/include,common,mongoose,sdl3/include} \
    "$src"/{io_client,client_util,network_helper,evdev_translate}.cpp \
    tests/soak_capture.cpp "$out"/{args,mg}.o /lib64/libSDL3.so.0 -o "$out/io_client"
cc tests/window.c -o build/window -lXtst -lX11
