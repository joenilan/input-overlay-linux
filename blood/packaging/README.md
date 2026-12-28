# Input Overlay 0.2.0 for Fedora 44 x86_64

Extract the archive. In the extracted directory, run `./install.sh` as your normal user. Open **Input Overlay (Blood)** from the app menu or run `~/.local/bin/input-overlay`. This is a Linux sender for the Input Overlay plugin on your OBS PC. It does not install an OBS plugin.

The installer downloads the official wgpu-native v29.0.1.1 Linux release ZIP from gfx-rs on GitHub and verifies its SHA-256 before extracting the runtime. For offline installation pass the absolute path to that ZIP as the first argument. Requires Bash, curl, unzip, a Vulkan driver, systemd libraries, fontconfig, FreeType, HarfBuzz, Wayland client libraries, xkbcommon, libxcb and xcb-util dependencies including xcb-randr. No root access, autostart, device permission changes or automatic connections.

1. Quit any older sender in the tray. For an offline preview use `input-overlay --demo`.
2. On a trusted LAN, enable remote input in the OBS plugin. Check the receiver address, port (usually 16899) and Windows x64 plugin version under Settings. Packet profiles cover 5.0.6, 5.1.0 and 5.1.1–5.1.3. The sending PC name belongs in the plugin's Input source selector. Keep your scene names.
3. Click **Connect** and review your devices. Hold W or Shift and move the mouse. The default keyboard scope includes WASD, Q/E, arrows, Esc, Tab, Space, Shift, Ctrl and Alt. Other keys are deliberately filtered. Details offers full keyboard for one session.
4. Disconnect before typing anything private. Input is unencrypted and unauthenticated. Only use trusted networks. The sender needs existing read access to the selected evdev devices. It supports one keyboard and one mouse at a time.

To uninstall, remove the symlinks `~/.local/bin/input-overlay`, `applications/input-overlay.desktop` and `icons/hicolor/scalable/apps/input-overlay.svg` (the latter two under XDG_DATA_HOME, normally ~/.local/share), then remove ~/.local/opt/input-overlay. Settings remain under ~/.config/input-overlay-blood or XDG_CONFIG_HOME. The classic sender is independent.

GPL-2.0-only. Adapted from univrsal/input-overlay. See LICENSES and the accompanying source archive. Blood and Plasma UI are MIT licensed. No warranty.
