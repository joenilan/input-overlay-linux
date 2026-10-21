# Input Overlay Sender 0.1.0 — Fedora 44 x86_64

Source, releases and build instructions:
https://github.com/joenilan/input-overlay-linux

This is a personal project shared as-is. No auto-updater or background update checks.

## Fedora RPM

Install with `sudo dnf install ./input-overlay-sender-0.1.0-1.fc44.x86_64.rpm`, then open Input Overlay from your application menu. Dependencies are resolved by DNF. The package itself does not grant input access or start capture.

## Portable archive

Keep this folder intact and run `./input-overlay-sender --show`. System dependencies include SDL3, Python 3, polkit, acl, systemd-udev, fontconfig, libX11, libxcb, libxkbcommon-x11, freetype, vulkan-loader and libglvnd-egl. This Fedora 44 build is not a universal Linux binary.

Optional user-only menu registration from the extracted folder:

```sh
python3 desktop.py --binary "$PWD/input-overlay-sender" --icon "$PWD/input-overlay-sender.svg"
```

## Connect

Configure your OBS PC’s LAN address, input-overlay remote server port (normally 16899), client name and plugin version in Settings. Connect and approve keyboard/mouse access once if needed. In the OBS Input Overlay source’s Properties, choose your client name as Input source.

Gray icon: off. Amber: connecting/waiting. Green: connected to OBS. Red: error. Closing the window keeps it in the tray. Disconnect or Quit stops capture; an OBS restart reconnects automatically while enabled.

Read access covers selected keyboard/mouse nodes, including private keystrokes. Other processes under the same Linux account gain access too. Disconnect stops this sender; remove the access setup separately under Settings → Advanced. Traffic is unencrypted and unauthenticated: trusted LAN only. Key contents are not logged.

Keyboard/mouse only in the desktop app. Windows x64 OBS input-overlay 5.0.6 is confirmed on the owner’s setup. The 5.1.0+ format has local tests; actual 5.1.0 OBS rendering has not been confirmed. An OBS plugin upgrade can also require newer overlay presets.

## Manual update or uninstall

Quit first. Install a newer RPM manually when needed; your configuration stays under `~/.config/input-overlay-sender/`. RPM removal restores this app’s saved input-access setup if one exists. Portable users should revoke access in Settings before deleting the folder, and can remove their user menu entry and icon under `~/.local/share`.

License texts and dependency notices are in LICENSES. The matching source archive includes the client, patches and locked Rust dependency sources. The original OBS plugin and client are by univrsal/input-overlay and its contributors; this fork adds the Fedora/Wayland sender and desktop app. The native capture executable is GPL-2.0; the separate Rust GUI is GPL-3.0-only. No warranty.
