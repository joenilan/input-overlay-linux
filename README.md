# Input Overlay Linux Sender

<img src="client/gui/input-overlay-sender.svg" width="48" alt="Keyboard with an outbound arrow">

A small tray client that sends a Linux gaming PC’s keyboard and mouse input to **Input Overlay in OBS on another PC**. It works with native Wayland apps using evdev, reconnects when OBS restarts, and stays in the tray when you close its window.

![Linux sender with rounded window and custom controls](client/gui/preview.png)

This is a personal project, shared as-is. The supported binary targets **Fedora 44 x86_64**; other Linux systems can build from source. No auto-updater, background update checks, or maintenance schedule.

## Install

Get the Fedora RPM from [Releases](https://github.com/joenilan/input-overlay-linux/releases).

```sh
sudo dnf install ./input-overlay-sender-0.1.1-1.fc44.x86_64.rpm
```

Open **Input Overlay** from your application menu. Installing the package does not enable capture, login startup, or input permissions.

A portable `.tar.xz` is also available: extract it and run `./input-overlay-sender --show` in that folder. Keep its helpers alongside the executable. Runtime libraries are supplied by Fedora; this is not a universal AppImage.

## Connect

1. On the streaming PC, install the upstream [Input Overlay OBS plugin](https://github.com/univrsal/input-overlay/releases) and enable its remote-input WebSocket server.
2. In this client, choose **Set up connection** and enter the OBS PC’s LAN address, server port (normally `16899`), client name, and plugin version. Save.
3. Click **Connect**. If needed, use **Allow input & connect** and approve Fedora’s password prompt once.
4. In the OBS Input Overlay source’s **Properties → Input source**, select your client name, such as `linux-gaming`.

The tray icon is **gray** when off, **amber** while waiting/connecting, **green** when connected, and **red** on error. Hover it to see the OBS server and client name. Closing the window leaves the connection running; **Disconnect** or **Quit** stops it. An unavailable OBS instance is retried automatically.

Settings → Advanced contains optional login startup, device filters and access removal. Diagnostics contains device metadata, logs without key contents, and an optional bounded test that uses the saved connection settings.

## Input access and privacy

The sender reads all selected keyboard/mouse devices, including input to native Wayland windows. **Passwords and other private keystrokes can be captured while connected.** Connect only when you intend to show input on stream.

The one-time approval grants this Linux account read access to classified keyboard/mouse nodes, including hotplugged devices. Other processes under the same account gain this access too. Disconnect stops this sender; it does not remove the account’s access. Revoke it in **Settings → Advanced → Remove input access…**. Controllers and power-only interfaces are excluded.

Traffic uses the upstream protocol, which is **unencrypted and unauthenticated**. Use it only on a trusted LAN. The app does not log key contents or automatically change firewall settings. Capture starts only after connecting to the configured server. The developer control socket is local and restricted to the same Linux user; see [developer documentation](client/gui/README.md).

## Compatibility

- Keyboard and relative mouse input, multiple devices, hotplug discovery, buttons, movement and wheel.
- Windows x64 OBS Input Overlay **5.0.6** and **5.1.0+** wire-format profiles. Select the version installed on the OBS PC.
- The owner confirmed 5.0.6 rendering and recovery after closing/reopening OBS. The 5.1.0 format is covered by local receiver/transport tests; no real 5.1.0 OBS rendering claim.
- Upgrading OBS Input Overlay to 5.1.0 can require updating overlay presets because its keyboard codes changed.
- Desktop gamepad capture, absolute tablets/touchpads, and exact desktop cursor coordinates are outside this client’s supported workflow. Disable center-based mouse motion in OBS.

## Build and manual updates

See [client/README.md](client/README.md) for build dependencies, release commands, tests and protocol details. Releases include matching source and SHA-256 checksums. To update, quit the app and install a newer RPM manually. Settings are kept in `~/.config/input-overlay-sender/settings.json`; no updater is required.

Quit before uninstalling. The RPM’s removal step revokes this app’s one-time input-access setup if present. Portable users should revoke input access through Settings before deleting the extracted files.

## Credits and licenses

This repository is a fork of [univrsal/input-overlay](https://github.com/univrsal/input-overlay). The original OBS plugin and remote-client work belong to their upstream authors; this fork adds the Fedora evdev sender and desktop client. The original project README is preserved in [README.upstream.md](README.upstream.md).

The capture core remains under [GPL-2.0](LICENSE). The separate Rust desktop executable is [GPL-3.0-only](client/gui/LICENSE), with notices for adapted LinX code and vendored components. Both executables and their corresponding source are distributed together; see [client/NOTICE.md](client/NOTICE.md).
