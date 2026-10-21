These published crate sources retain their original licenses and notices.
Copied unchanged from the read-only local LinX reference (`beacn-link-linux/vendor`):

- ksni 0.3.6 (Unlicense), patched for KDE `ProvideXdgActivationToken`.
- gpui-pre-linux 0.3.9 (Apache-2.0), patched to consume the tray activation token when opening/raising Wayland windows. It also includes LinX's launch-token and background-effects support.

See `https://github.com/iovxw/ksni` and `https://gpui-kit.com`. These patches are used for KDE/Wayland tray reopening; no reference application was edited. The frontend is a separate GPL-3.0-only program; the existing GPL-2.0 sender remains an independent executable.

The GPL-3.0 frontend also adapts LinX’s `app-gpui/src/window_icon.rs` for X11 `_NET_WM_ICON` updates and follows `app-core/src/icon.rs` / `tray.rs` for a shared connection palette and antialiased tray pixmaps. The keyboard/arrow geometry is original to this client. Native Wayland uses the registered user desktop entry for its launcher icon; the app header and StatusNotifierItem update live.

`gpui-component` 0.7.3 is vendored from its published crate under Apache-2.0. Its `src/window_border.rs` follows LinX’s small frame patch: a 10px radius and matching bottom-corner rounding, with corners squared when tiled. The GUI root stays transparent and paints a matching rounded surface because GPUI’s content masks are rectangular. No reference checkout or global Cargo cache was modified. `src/chrome.rs` adapts LinX’s GPL-3.0 window-control/close behavior.
