# Input Overlay Linux Sender notices

The upstream project is univrsal/input-overlay, https://github.com/univrsal/input-overlay. Existing author notices and repository history are retained. The Fedora/Wayland client modifications were made in October 2026.

- `client/src/`, `client/CMakeLists.txt`, and the native capture tests adapt upstream’s GPL-2.0 remote client. `LICENSE` at repository root supplies its license.
- `deps/common` and `deps/mongoose` retain their own author notices. Mongoose is used under its GPL-2.0 option.
- `deps/libuiohook/include/uiohook.h` supplies event declarations; the evdev build does not link the libuiohook capture implementation. Its LGPL-3.0-or-later notices are preserved in the source archive.
- SDL3 is used as a shared system library under the zlib license. Its bundled headers and notices remain in source.
- `client/gui` is a separately linked GPL-3.0-only desktop executable. Its control transport, X11 window-icon and own-window screenshot helpers adapt LinX code under GPL-3.0. The keyboard/arrow mark is original to this client.
- The patched `gpui-pre-linux` crate retains its Apache-2.0 license. The patched `ksni` crate retains the Unlicense. See `client/gui/vendor/README.md` and the licenses in each directory.
- Rust dependency versions and license declarations are recorded in Cargo.lock and the release’s third-party notices. The complete source release includes the dependency sources and license files used by the build.

No warranty is provided; consult each component’s full license. This personal fork does not claim authorship of the upstream OBS plugin.
