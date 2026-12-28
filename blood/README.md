# Input Overlay in Blood

[Install or remove the Fedora sender](packaging/README.md) · [Test with OBS](../docs/joe-test.md)

This local R&D project tests how a single Blood process handles a desktop UI, device input and OBS transport. It consumes Plasma UI on the `blood` branch. The [C++ and Rust sender](../client/README.md) is maintained separately on `linux-sender`. See the [development guide](../docs/blood-development.md) for the design references, package boundary and measurement rules.

The gaming PC runs one Blood program with a Plasma UI 0.2.0 frontend. It owns the UI, Linux device selection and input handling, event translation, OBS packet encoding, WebSocket connection, retry and settings. No Rust app or io_client process runs alongside it. The shell launcher builds and starts the executable. Blood's UI library uses native system libraries and the lab's Rust-based wgpu-native graphics backend. The other PC still runs the normal OBS Input Overlay plugin.

[Feature audit](../docs/sender-parity.md) · [Keyboard and search](../docs/keyboard.md) · [Device recovery](../docs/hotplug.md) · [Paired resource soak](../docs/sender-soak.md) · [CPU and latency experiments](../docs/active-cpu.md) · [Joe’s first OBS test](../docs/joe-test.md)

## Local dependencies

Use Blood 0.0.25, Bash, Git, jq, Clang, wgpu-native v29, Vulkan and the libsystemd development files (sd-bus). The launcher checks `PATH` first and falls back to `$HOME/.blood/bin`. It selects the [workspace](workspace.blood) version for child processes even when the shell selects another installed version. The launcher uses the lab's local `$HOME/git/blood-lab/tools/bin/wgpu-cc` when present. Set `BLOOD_CC` to override it.

The frozen build needs the packages in [package.lock](package.lock) from Blood tag `v0.0.25` at `427981f4d5a5`. It uses the offline package cache or a local Blood Git checkout at `$HOME/git/blood-lab/blood-0.0.25` (override with `BLOOD_SOURCE`). With a local clone the launcher runs `blood pkg fetch` against that clone and then verifies the lock offline. Without one, first populate the cache with `blood pkg fetch` using the default source. Blood records the fetch URL and commit even when package hashes match. Keep the same source for subsequent runs. The launcher only permits local Git transport.

The build uses Plasma UI 0.2.0 at `e93fcb1e61041b4df66bc96290045fc30e62cf27`. The source distribution includes the exact snapshot. From a Git checkout, provide the [Plasma repository](https://github.com/zomlit/plasma-ui) at `$HOME/git/plasma-ui` with that revision locally available, or set `PLASMA_SOURCE` to the matching package directory. The launcher verifies all files against [plasma.sha256](plasma.sha256) before use. For an older build, move the previous `build/plasma` aside first.

Run `packaging/package.sh` from this workspace for a Fedora archive with a relative runtime path and a separate source archive. Use the normal Blood toolchain layout or set `BLOOD_ROOT` and `WGPU_ROOT` to the compiler and runtime directories. The install script accepts the verified runtime ZIP as an offline argument.

Blood requires a real workspace directory for a path dependency. The [workspace](workspace.blood) includes `build/plasma` and the app resolves it by name. Blood still verifies the external UI dependencies against [package.lock](package.lock). Run `./run.sh --check` before direct package commands on a fresh checkout. For the native Linux build the launcher copies the locked UI and its dependencies into a disposable workspace. The four Linux host files in `pkg/ui/linux` that supply the custom frame override their upstream counterparts there. Those files follow the 0.0.25 host and preserve its separate left, right and middle button events. Neither the package cache nor the sibling checkout is modified.

## Try it

After a release build, launch the local demo directly from any directory with this one command.

    env -u BLOOD_OVERLAY_MODE "$HOME/git/input-overlay-blood/blood/build/release"

Choose **Start demo**. **Details** shows the event counters and activity graph. **Back** returns to the compact view. Choose **Stop demo** to unlock settings.

From the root of the `blood` branch checkout, enter the Blood workspace. Run the remaining commands from there.

    cd blood
    ./run.sh

Set `BLOOD_OVERLAY_THEME=light` for the light palette. Dark is the default.

Demo mode uses synthetic activity. Stop demo to edit the profile or switch off a device. No network, devices or saved preferences are used.

    ./run.sh --live

The app draws its own header. Drag the mark or title to move the window. **−** minimizes it. **×** stops an active session and exits. Closing while disconnected hides to the tray when a host is available. The same icon appears in the window switcher on supporting desktops.

### Connect to your OBS PC

The app starts disconnected. Check the OBS PC address, or enter it once if blank. Choose **Connect**. The first time, check the keyboard and mouse and choose **Connect** on the review screen. Use **Disconnect** to stop. The next click on **Connect** uses the same reviewed devices if they are still identifiable and readable. Nothing starts automatically.

- **Settings** changes the destination, port, sending PC name or plugin version. The PC name identifies this sender in **Input Overlay → Properties → Input source**. Keep your OBS scene source names. New setups default to port 16899, PC name `linux-gaming` and version 5.0.6. Match the version to the plugin on the OBS PC. **Forget devices** clears the remembered selection immediately.
- **Details** opens the chart, input switches and diagnostics. Switch off a missing category here. **Review devices** opens the full picker, optional full keyboard and timed test. A test never creates a remembered selection.

**Details → Diagnostics** can help isolate a missing keyboard after an OBS restart. **Devices** marks the exact open instance **In use**. **Activity** samples per-connection totals once a second. **Read** counts keyboard press and release records, excluding auto-repeat. **Filtered** counts records outside the chosen scope or supported map. **Written** counts translated transitions through the last time the local socket send queue in the app drained. It cannot confirm OBS rendering. Startup resets and generated releases never count as user input. Only aggregate counts appear, without key names or contents.

### Optional detailed controls

- Game controls are the default. **Full keyboard for this session** expands the scope to all positions supported by your receiver profile. This can reveal typing. Use only on a trusted LAN and disconnect before entering anything private. The expanded scope is never saved.
- **Test 30 s** followed by **Start test** starts a five-second countdown with no connection or device reads. **Cancel test** cancels it. Once the countdown ends, connection attempts and retries share one 30-second budget. **Stop test** stops early. The window returns to Disconnected at expiry, including when the receiver is unavailable.
- **Send input** followed by the matching warning action keeps the session open until you disconnect or close the window. Both modes use existing permissions. Network failures trigger retries after about two seconds.

**Only use a trusted LAN. Input is unencrypted and unauthenticated. Stop before typing private information.** A disconnected or denied device can resume sending during an approved session. Disconnect or close the window to stop. No privilege, ACL or service changes are made.

If a device disappears, loses read access or reports a kernel overrun, the sender releases its held controls. The other device stays active. Missing inputs are checked once per second. A returning device can follow a changed event number when its model, unique ID and interface match unambiguously. A name, port or event number alone cannot authorize a new device.

**Review required** means the sender cannot safely select the new device. Choose **Stop and review**, then **Refresh** if needed. Verify the full names and event numbers and confirm again. **Access denied** means existing permissions prevented opening that device. See [device identity and recovery](../docs/hotplug.md) for limitations.

Blood stores its receiver under `$XDG_CONFIG_HOME/input-overlay-blood/receiver` (default `~/.config/input-overlay-blood/receiver`). If no Blood settings exist, it can prefill compatible receiver settings from the original sender's `input-overlay-sender/settings.json`. It never writes to the original file or treats the old filter as a device review.

Earlier Blood builds saved a separate name and plugin format. If an older record points at the same host and port as the original sender, Blood now takes the original name and format when the Blood name is still `linux-gaming` or already matches. The selected inputs stay unchanged. The first **Apply** or compact device confirmation saves a versioned record that takes precedence from then on. A changed setup requires device review. Canceling the review leaves the files alone.

The separate `reviewed` file holds hashes of the destination, scope and device identifiers. It contains no raw device serials or input events. A device without a stable identifier needs review again after a reboot or replacement. Duplicate identities require manual review. A new address, changed scope or unreadable device also brings back review. This matching prevents accidental changes. It cannot authenticate hardware or the network endpoint.

## Tray and diagnostics

The Linux tray appears when a StatusNotifier watcher accepts the app. On a desktop with a registered host, closing the disconnected dashboard hides it. Click the icon or choose **Show Input Overlay** to return. Choose **Quit** to exit. With no host, closing exits. **Connect…** opens setup or review in live mode. It cannot approve capture. The tray shows the destination during a session. An amber icon calls attention to a retry, missing device or denied access.

Closing an active window stops capture. For an open-ended session, **Hide to tray** explicitly keeps it running. Use **Disconnect** in the menu to stop while hidden. A timed test cannot be hidden. A lost tray host brings the hidden window back. The operating system can still group icons or decline to focus the window.

Open **Details → Diagnostics → Devices** to check the names, event numbers and read access of supported devices. **Refresh** updates a separate snapshot without opening input streams or changing approved selections. The review page shows read access at discovery. Recheck there after a change. **Permissions** explains recovery without changing your system. A failed preflight may also indicate a device was removed. Only the actual open and identity check after approval establish capture.

**Activity** shows sampled totals, mouse actions, pending WebSocket bytes and the latest 200 status changes, newest first. **Clear history** clears only that in-memory history. Counts are local observations. No key contents, hardware identifiers or raw error strings go into history. Demo and loopback skip device inspection.

## Scope

- Linux x86-64, one keyboard and one relative mouse from `/dev/input/by-id` or `/dev/input/by-path`. The account must already have read access. The device list prefers dedicated mice over keyboard mouse interfaces. Verify the selection.
- The default game set includes WASD, Q/E, arrows, Esc, Tab, Space and both Shift, Ctrl and Alt keys. The expanded map covers all 143 reference positions. The modern receiver omits Wake. Both modes ignore typed characters and repeats. Mouse support includes five buttons, motion and both scroll axes. Coordinates wrap at 16 bits.
- Windows x64 OBS Input Overlay formats 5.0.6, 5.1.0 and 5.1.1 through 5.1.3. Counters show translated events. They cannot confirm rendering.
- This prototype has no login startup, permission installer, single-instance coordination or simultaneous multi-keyboard or multi-mouse aggregation. Keep the original sender for those features.
- A private virtual KWin test verified native Wayland window creation and frame submission. The interactive checks used Xvfb and synthetic input. Physical capture, rendering on the OBS PC and gaming latency still need a live test.

## Source map

| File | Responsibility |
| --- | --- |
| linux/main.blood | Linux window, tray readiness and UI event loop |
| linux/window.c | App icon, title drag area and X11 decorations. The local Linux host forwards creation and native window actions. |
| linux/tray.c | In-process sd-bus StatusNotifierItem and DBusMenu transport |
| app/diagnostics.blood | Activity history, permissions guidance, inventory and tray policy |
| app/connect.blood | Compact connection flow and receiver-bound device review |
| app/main.blood | Window actions, sender servicing and invalidation |
| app/schedule.blood | Descriptor watches, timer deadlines and fallback polling |
| app/model.blood | State, validation and simulation |
| app/preferences.blood | Separate live preferences |
| app/view.blood | Dashboard, editor and device review |
| app/identity.blood | Alias deduplication, kernel and hardware identity, verified opens |
| app/devices.blood | Reviewed selections, recovery, nonblocking reads and synthetic records |
| app/picker.blood | Search, selection revision and focus state |
| app/keymap.blood | Linux physical positions and three receiver code sets |
| app/wire.blood | Scope filtering, hold and modifier state, three wire formats |
| app/sender.blood | TCP, WebSocket, reconnection and shutdown |

The program includes a port of GPL-2.0-only input-overlay translation and packet logic. See LICENSE and app/wire.blood. Vendored Blood packages retain their MIT license in `pkg/LICENSE`. The HTTP, HTML, schedule, TLS and verify sources are based on 0.0.23 with local compatibility changes. The Linux build uses the locked 0.0.25 packages for UI and ABI. It takes only `shell_linux.c`, `shell_linux.h`, `wayland_linux.c` and `x11_linux.c` from the old desktop subset, ported to 0.0.24 and unchanged for 0.0.25. The window dispatches events to the model. The outer loop owns the linear descriptors. The WebSocket client comes from `pkg/http`.

## Checks

    lock="$HOME/.cache/blood-heavy.lock"
    flock --close "$lock" ./run.sh --check
    flock --close "$lock" ./run.sh --test
    flock --close "$lock" ./run.sh --build
    flock --close "$lock" tests/private.sh
    flock --close "$lock" env REVIEW_TEST=1 tests/private.sh
    flock --close "$lock" env LOOPBACK_TEST=1 tests/private.sh
    flock --close "$lock" env TIMED_TEST=1 tests/private.sh
    flock --close "$lock" ./run.sh --release
    flock --close "$lock" tests/wayland.sh
    flock --close "$lock" env TRAY_TEST=1 tests/wayland.sh
    tests/hotplug.sh
    tests/hotplug.sh --keyboard
    flock --close "$lock" tests/frame.sh
    flock --close "$lock" tests/frame.sh --restore-size
    tests/hotplug.sh --quick
    tests/hotplug.sh --restart
    tests/hotplug.sh --tray
    tests/latency.sh

The restart fixture keeps one sender open through receiver shutdown, reset, WebSocket close, temporary listener loss, keyboard access recovery and sustained simultaneous input. It uses a private receiver on an ephemeral loopback port.

The hotplug and latency fixtures acquire the shared lock internally. They use isolated device trees and synthetic FIFOs in temporary builds. If the sibling package has changed, both reuse the main build’s existing Plasma snapshot and verify its checksums again. For manual inspection, use the same provenance settings for every Blood invocation.

    . "$HOME/git/blood-lab/env.sh"
    export BLOOD_TOOLCHAIN=0.0.25
    blood --frozen pkg fetch --offline
    blood pkg info plasma
    flock --close "$lock" blood check
    flock --close "$lock" blood lint app

The private tests use Xvfb, XTest, ImageMagick 7 and Python 3. The custom frame test runs on its own virtual KWin with Spectacle and Pillow. It uses a private Wayland pointer and never connects to the OBS PC. With `--restore-size`, a temporary KWin rule proposes the former 480 × 220 size at startup and tray restore. Both captures must measure 460 × 154. The window icon bindings in `linux/protocols/` are unmodified `wayland-scanner` output from xdg-toplevel-icon-v1, using `client-header` and `private-code`. The demo test checks the rendered activity bar and both event counters. The loopback receiver needs port 16899 free on localhost. Run only one copy of that test at a time.

To compare two Blood releases locally, run the following command after building the release. The baseline is the archived binary from before Plasma integration. The lab's current release already includes Plasma.

    flock --close "$lock" tests/compare.sh "$HOME/git/blood-lab/projects/input-overlay/build/pre-plasma/release"

The first private Xvfb test exercises the offline demo. The second saves settings in a temporary home, reads device metadata and closes at the review page without starting capture. The third forces a failed connection and checks retry, all three masked packet profiles, pong and close against an independent local Python receiver. The fourth checks countdown cancellation and automatic disconnection over loopback. The Wayland check launches the release in a virtual KWin session with a private D-Bus and no X11 display. It requires kwin_wayland, wayland-info and dbus-run-session. The C XTest driver and Python receiver are test tools only. To use a separate test receiver, ./run.sh --loopback sends synthetic events only to 127.0.0.1 after confirmation.

Running the comparison script without an argument selects the original Rust sender instead.

## Historical Plasma integration comparison on 2026-12-26

**Measured before the timed test was added.** See the [paired sender soak](../docs/sender-soak.md) for the current release comparison.

Both builds used Blood 0.0.23 on Linux x86-64. Each of three paired Xvfb runs used disconnected windows with fresh graphics caches, three seconds to settle and ten seconds of idle sampling. Memory and CPU figures are medians.

| Metric | Before Plasma | Plasma UI 0.1.0 |
| --- | ---: | ---: |
| Executable, bytes | 1,690,136 | 1,698,328 |
| Proportional memory (PSS), MiB | 143.2 | 143.5 |
| Resident memory (RSS), MiB | 208.1 | 207.1 |
| CPU, percent of one core | 0.00 | 0.10 |

The binary grew by 8 KiB. Individual PSS samples were 145.6, 143.2 and 111.5 MiB before Plasma and 145.0, 143.4 and 143.5 MiB with Plasma. The low third baseline sample and short CPU windows limit comparisons. These measurements cover idle windows only.

## Active I/O and Plasma UI 0.2.0

The window waits on the socket, keyboard and mouse with one-shot Linux descriptor watches. It wakes for input, UI events or the earliest deadline. Unavailable watches, pending writes and nonblocking connects keep a short fallback. The sender samples the visible chart once per second. Status changes and user actions update the view immediately.

Plasma supplies three exclusive plugin segments, disabled setting rows with counters, searchable device menus and the warning confirmation. Cancel receives focus first. Escape returns to review. Approval focuses the stop action. The app owns validation, consent, discovery, transport and the chart. It verifies the kernel device and sysfs identity around each open, including network retries. Identity is local metadata and cannot authenticate hardware that reports false identifiers.
