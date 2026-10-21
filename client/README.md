## Fedora Input Overlay Sender

A tray-first gaming-PC sender for the existing Windows OBS input-overlay receiver. The native Rust settings/status app supervises the compatible C++ capture/transport core; OBS is not required on the gaming PC.

### Desktop app

For a Git clone, initialize its event-header submodule with `git submodule update --init --recursive`. The full source release already includes it and its Rust dependencies.

Build from the repository root after installing CMake, Ninja, a C++ compiler, Rust/Cargo, the SDL3 runtime (the command below uses bundled headers), and [GPUI’s Linux development dependencies](https://gpui-kit.com/docs/installation/). The tested toolchain is Rust 1.99 on Fedora 44. Fetch Cargo dependencies once for a fresh clone; compilation then runs locked/offline:

```sh
cargo fetch --locked --manifest-path client/gui/Cargo.toml
cmake -S client -B client/build-fedora -G Ninja \
  -DIO_CLIENT_SDL_LIBRARY=/lib64/libSDL3.so.0 -DCMAKE_BUILD_TYPE=RelWithDebInfo
cmake --build client/build-fedora --target sender_gui -j4
```

Open `client/build-fedora/input-overlay-sender.desktop` in the file manager, or launch the `input-overlay-sender` executable beside it. The launcher opens Sender; normal tray operation needs no terminal. The Rust target builds offline from cached dependencies and a committed lockfile. On a fresh development machine, populate the Cargo dependency cache first. A normal SDL3 development package can be used instead of the explicit existing-runtime option; without either, upstream CMake fetches SDL3 3.2.22.

New installs start without a server address, with port **16899** and client name **linux-gaming**. **Set up connection** opens Settings; enter your OBS PC’s LAN address and Save. Existing saved connections are preserved. The app opens in a compact, frameless **400×240** connection surface with 10px rounded corners, a draggable header and custom minimize/close controls like LinX. A transparent 20px shadow margin surrounds it. The main view shows **Connect / Disconnect**, the OBS address and client name. Startup is **off**. Once turned on, an unavailable or restarted OBS receiver is retried every two seconds (each connection attempt has a five-second bound). Status shows **On · waiting for OBS** between attempts. Capture stops on connection loss and resumes only after a successful new handshake, with a fresh input reset. **Disconnect** or **Quit** cancels pending retries; closing the ordinary window keeps them active in the tray. Other sender errors require attention rather than retrying. Connect enables keyboard/mouse only; controller capture is disabled in the desktop app. Closing Settings leaves the app in the tray. Tray actions reopen Settings, turn on/off, and Quit. Quit/Disconnect stops and reaps the owned sender. Closing the owner's stdin pipe also stops the core after an app crash. A second launch opens the existing app instead of starting another sender. Settings opens a compact connection form. Its Advanced section holds device filters, login startup and access removal. Diagnostics contains Devices, Logs and the optional bounded Test. No instructions or diagnostic panels fill the normal connection window.

Settings and Diagnostics show connection state, appropriate input nodes and read access, and the last 200 diagnostic messages (maximum 1024 characters each), without logging key contents. Receiver validation and process supervision run outside the render thread. The optional login-startup control requires its own explicit confirmation, starts disconnected, and can remove its own entry again. Building/running the app does not enable it or grant device access.

The keyboard/arrow icon follows the shared LinX connection palette: **gray** when off, **amber** while connecting or waiting, **green** when connected to OBS, and **red** for errors. Input-access problems are amber; demo sessions are blue. The whole tray icon and window header update from the same connection snapshot. The tray tooltip includes the target server and client name. A running process alone never produces a green icon.

To register the launcher and icon with KDE for the current account only:

```sh
cmake --build client/build-fedora --target sender_desktop
```

This explicit target writes the application launcher and SVG icon under `$XDG_DATA_HOME` (default `~/.local/share`). It does not enable login startup or input capture. Ordinary builds and launches do not register anything. On native Wayland the task switcher uses this desktop identity; live connection colors appear in the tray and app header. X11 window icons update too.

### Automatic Wayland input capture

Linux defaults to evdev rather than X11-only libuiohook. All classified keyboard and relative-mouse event nodes are discovered from kernel capability metadata; joystick/controller and power-only nodes are excluded. Multiple keyboards, mice and composite interfaces are supported. Symlink aliases for one event node open once. Held key/button state is aggregated across interfaces, and removing one device releases only its state. Device identity includes its kernel generation so a reused `eventN` cannot inherit old held keys.

Discovery runs every 500 ms while connected. Hotplug, permission changes and device loss are handled without restarting. Unreadable devices produce per-device diagnostics and are retried; readable devices continue. If none are readable, status says **Input access needed** and the sender waits. No device grabbing, permissions, udev rules, firewall settings or services are changed. A dropped event stream releases its held state and is reopened at the next scan; already-held inputs are ignored until their next press.

Optional `--devices /dev/input/path1,/dev/input/path2` (also available as a settings filter) limits discovery; no filter or `--devices auto` means all appropriate devices. `--list-devices` lists only metadata and access checks: it never opens input streams or connects to OBS. Virtual keyboard/mouse nodes are included when they expose supported capabilities; the filter can exclude unwanted synthetic sources. Identical movement emitted by separate virtual/physical devices cannot generally be deduplicated semantically.

The headless core remains available for diagnostics:

```sh
./client/build-fedora/io_client --list-devices
./client/build-fedora/io_client -a ws://192.0.2.10:16899/ -n linux-gaming -k -m --protocol legacy
```

The second command **captures and transmits real input** and must only be run after confirming the live test scope and input access. Ctrl+C/SIGTERM stops capture. `-g` remains an optional headless feature for mapped SDL3 gamepads, not part of the keyboard/mouse desktop workflow. `-DIO_CLIENT_EVDEV=OFF` retains upstream's X11 backend and dependencies; XWayland hooking does not cover native Wayland games.

### Input access and the bounded test

The app cannot read keyboard/mouse nodes that the account cannot already read. Read access to these devices exposes all their keys, including passwords, to processes running as this user. Traffic to OBS is **unencrypted and unauthenticated**; use a confirmed receiver on a trusted LAN.

**Diagnostics → Test** implements a bounded test using a **temporary user read ACL on the exact currently discovered keyboard/mouse nodes**. Review the scope, allow temporary access, and click Start test. Local `pkexec` authentication is followed by a five-second countdown, up to 30 seconds of capture, and automatic restoration of the saved ACLs. Stop or closing the window cancels the test. Evidence, including restoration checks, is saved under `~/.cache/input-overlay-sender/tests/`. After rebuilding the sender, click **Refresh scope** before starting another test; the scope pins the executable's hash as well as device identities.

The test does not add the user to the broad `input` group or grant write access. New hotplugged nodes do not inherit a temporary ACL. Reliable everyday access for future devices requires a separately reviewed persistent rule or privileged broker. The bounded test is a verification tool; everyday access and optional login startup remain separate setup steps.

### One-time everyday input access

On first use, click **Connect**, review the access explanation, then click **Allow input & connect**. The app opens Fedora's local password prompt with `pkexec`. Successful approval installs access and automatically connects to the configured OBS receiver. Cancelling, closing the window during approval, or quitting leaves the sender off; a late installer success cannot restart it. Subsequent use needs only **Connect / Disconnect** while access remains available. No countdown or 30-second limit applies to normal use.

The setup grants the chosen account read-only access to classified keyboard/mouse event nodes, including future hotplugged devices. Other apps running as that account can then read those nodes too; Disconnect stops the sender, while device access remains until setup is removed. Controllers and power-only nodes are excluded using the same kernel-metadata classifier as the sender. Existing ACL masks are preserved rather than widened. Installation is user-initiated through the app's approval button; launching or building does not install it.

For developer diagnostics, `gui/access_setup.py --plan` shows the proposed installation without changing anything. The command-line equivalent of the app's setup action is:

```sh
pkexec /usr/bin/python3 "$PWD/client/gui/access_setup.py" --install "$PWD/client/build-fedora/io_client"
```

This installs `/etc/udev/rules.d/71-input-overlay-sender.rules`, root-owned helpers at `/usr/local/libexec/input-overlay-access.py` and `/usr/local/libexec/input-overlay-device-check`, and a private ACL restoration ledger under `/var/lib/input-overlay-sender/`. The device checker is a root-owned copy of the built core, invoked **only** with `--list-devices`; the setup never opens input streams or starts capture. It applies access to current devices and reloads rules for future devices. It makes no group, firewall, or login-startup changes. Installation failures restore applied access and remove the setup. Existing installations are refused rather than overwritten.

Once installed, use **Connect** and **Disconnect** in the app or tray; the 30-second test is optional. To revoke access, turn the sender off and use **Settings → Advanced → Remove input access… → Approve removal**. Removal disables the rule and restores saved ACLs on surviving devices. If another program changed an ACL meanwhile, removal restores only the configured account's original entry and preserves unrelated edits. Command-line equivalent:

```sh
pkexec /usr/bin/python3 "$PWD/client/gui/access_setup.py" --remove
```

The access setup has synthetic tests for classification decisions, read-only grants, unchanged masks, concurrent ACL edits, installation/removal, authentication, and cancellation rollback. GUI supervision tests use fake approval and sender processes to cover explicit consent, automatic connection after approval, subsequent on/off without approval, rejection/failure, cancellation with late success, removal, and quitting during approval. The owner approved the everyday access installation and confirmed Windows OBS rendering and recovery after closing/reopening OBS. Hotplug acceptance remains a separate check.

### Receiver compatibility and motion limitations

The Windows receiver remains unchanged. In this revision `wss::start()` reads `S_WSS_PORT` (default **16899**), and `/` accepts binary remote-input records. The retained `server_port = 1608` value has no listener call site here; the repository-local agent brief predates this arrangement.

In **Settings**, choose the Input Overlay version installed on the OBS PC: **5.0.6** (the app's default for the existing receiver) or **5.1.0+**. Disconnect before changing this setting, then Save and turn on again. Existing settings without a version migrate to 5.0.6. The optional bounded test uses all saved receiver settings and the selected device categories/filter too. A receiver upgrade can also require updating its overlay preset because 5.1.0 changed keyboard codes.

Both formats start with a 64-byte NUL-terminated client name and discriminator `0`. **5.0.6** uses a 40-byte uiohook event with physical scan codes and its older wheel layout/direction conventions. **5.1.0+** uses a 32-byte event with virtual-key codes and the current wheel layout. Fields are explicitly serialized little-endian with zeroed padding and no typed text. The headless `--protocol legacy` selects 5.0.6; `--protocol current` selects the newer format and is the CLI default. These profiles target Windows x64 keyboard/mouse receivers. The receiver has no version negotiation, so a successful WebSocket connection cannot select or prove the correct format automatically.

The sender also maps browser Search/Home/Back/Forward/Refresh/Favorites, Calculator, Mail, media selection/eject and five Japanese physical keys (Ro, Katakana, Hiragana, Henkan and Yen). These additions follow upstream’s evdev PR #515, with separate legacy positions for Japanese keys. Synthetic tests cover both packet layouts, press/release, repeat suppression, reconnect resets and holding the same key on two keyboards. Actual rendering still depends on the OBS preset containing those key codes; these additions are not a claim of complete international layout support.

Optional headless gamepads remain limited to the current profile: discriminator `1` plus a 128-byte **SDL3** event, with gamepad-added name metadata. Legacy SDL2 gamepad compatibility is not implemented; `--protocol legacy -g` is rejected. The desktop app captures keyboard/mouse only.

On Windows OBS, open the Input Overlay source's **Properties → Input source** and select **linux-gaming** (or your configured client name). A connection alone does not switch the overlay from local Windows input. If the name is absent, refresh the connection list after the sender has connected and sent its initial reset records. If the source is correct but nothing responds, record the installed plugin version and inspect **Help → Log Files → View Current Log** for input-overlay startup/version, listener and error lines before changing protocol encoding.

After capture stops, the sender logs only aggregate diagnostic totals: kernel events read, translated events, and WebSocket frames/records/payload bytes queued. Capture counts exclude synthetic reset/release events; transport counts include them, so a nonzero transport total alone does not prove that physical input was read. Queued data is not a receiver acknowledgment. The user must confirm actual keyboard/mouse rendering on the OBS overlay, including a native Wayland app in focus.

Evdev maps physical keys to the selected receiver's key constants without typed-text translation. Unknown keys and auto-repeat are ignored; non-US symbols can differ. Mouse motion integrates relative counts into a virtual signed 16-bit pointer, independently of the desktop's accelerated cursor. Disable OBS's center-based mouse-motion option (`use_center`). Coordinate rollover can briefly produce a reversed/large motion indication in the unchanged receiver. Absolute touchpads/tablets and exact desktop cursor positions are not supported. Buttons and vertical/horizontal wheel signs follow existing Windows overlay conventions; high-resolution wheel companion events are ignored to prevent double scroll.

### Verification

```sh
cmake --build client/build-fedora -j4
ctest --test-dir client/build-fedora --output-on-failure
RUSTC_WRAPPER= cargo test --locked --offline --manifest-path client/gui/Cargo.toml --target-dir client/build-fedora/gui-target
```

The production main/transport lifecycle is also exercised with compiled capture stubs: owner-pipe loss, SIGTERM and receiver disconnect must stop within a bound. C++ synthetic tests cover discovery/classification, alias deduplication, hotplug identity/reconciliation, key aggregation/releases, category filtering, motion/wheel translation, receiver-layout bytes and production localhost WebSocket transport. Rust tests cover receiver validation, bounded console/state, fixed keyboard/mouse arguments, repeated toggles and owned fake-child shutdown. They open no real input streams.

`input-overlay-sender --demo --smoke-test` exercises native tray/window reopen, demo connect/disconnect and quit, without spawning the sender or connecting to any receiver. `--smoke-test` requires `--demo`. The development-only `ui-test` feature supports own-window preview capture where the platform provides readback; XWayland has a fallback. Normal operation is native Wayland.

The owner confirmed live keyboard/mouse overlay rendering with Windows OBS input-overlay 5.0.6 and automatic recovery after closing/reopening OBS. A 5.1.0 receiver is validated against its format locally, with no actual 5.1.0 OBS rendering claim. Native Wayland game focus, hotplug and latency have not been separately confirmed by the owner.

### Release packaging

No auto-updater is included. Quit and install a newer release manually if needed.

```sh
cmake -S client -B client/build-release -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DIO_CLIENT_GUI_PROFILE=release \
  -DIO_CLIENT_SDL_LIBRARY=/lib64/libSDL3.so.0
CARGO_BUILD_JOBS=4 cmake --build client/build-release --target sender_gui -j4
python3 client/packaging/package.py --build-dir client/build-release
```

On Fedora, the native development packages used by this build include `gcc-c++ clang cmake ninja-build SDL3 wayland-devel libxkbcommon-x11-devel libX11-devel libxcb-devel fontconfig-devel freetype-devel openssl-devel libzstd-devel`, plus Rust/Cargo. A working Vulkan driver is required to display the GUI. `xorg-x11-server-Xvfb`, `xorg-x11-xauth`, `python3-pillow`, `glib2` (gdbus), `acl` and a session bus are used by the isolated integration tests.

The packaging script requires a clean source commit, makes a portable archive and Fedora 44 RPM, and includes full corresponding source with locked Rust dependency sources and license files. It uses `rpmbuild` (`rpm-build`), `rpm2cpio`, `cpio`, `xz`, Cargo and the available Fedora runtime libraries; it does not install the RPM or change input access. It extracts the RPM into a temporary directory to check the binary hashes against the build manifest. Output is in `dist/`. Source archives include a Cargo source replacement configuration so the Rust build can run offline. Git clones can fetch their lockfile dependencies normally.

The release RPM installs the app and its sibling helpers under `/usr/libexec/input-overlay-sender`, a launcher in `/usr/bin`, and its desktop icon. Installation grants no input access. Its uninstall script uses the existing root-owned access helper to restore the saved ACLs when removing the package. Quit the app before uninstalling. For a portable build, revoke input access in Settings before deleting its files.
