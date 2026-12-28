# Blood sender parity audit

**Measured by source inspection on 2026-12-26.** The baseline is Joe's working tree at `$HOME/git/input-overlay`, branch `linux-sender`, HEAD `5ad7088`, including 18 modified and two untracked files. In particular the new modern key map, receiver profile and fixed window behavior count. The copy of `client/` on the Blood branch predates those edits. This audit covers the Linux sender, its desktop helper, headless mode, operator tools and distribution. The OBS plugin and preset editor run separately.

**Measured row count after this change.** Of 62 capability rows, 34 are present, 14 partial and 14 missing. Each row counts once. This inventory gives no weight to usage or importance, so the totals do not measure readiness for a stream.

**How to read the tables.** Present indicates a matching capability for the described scope. Partial identifies a narrower implementation or a different operating contract. Missing means no equivalent in Blood. These are source findings, with runtime evidence identified separately. Original file paths start in `client/`. The abbreviations `gui/` and `src/` refer to `client/gui/src/` and `client/src/`. Blood file names start in [blood/app](../blood/app) and omit the `.blood` extension unless stated.

**Inferred priority before the first live test.** The most valuable gap was the absence of a time limit before asking Joe to send real input. A bounded test adds a clear exit even if the receiver never connects. It needs no system changes and can be validated entirely against localhost. The first parity pass added that feature. [Joe's test checklist](joe-test.md) covers the remaining physical check.

## Connection and preferences

| Original capability | Blood | Evidence and limits |
| --- | --- | --- |
| Start disconnected with no saved consent | Partial | No automatic connection. Blood remembers the last compact review as hashes for the specific destination and game input scope. Starting still requires a click. Full keyboard and tests always need separate confirmation. |
| Edit, apply, cancel and validate receiver | Present | `gui/ui.rs` and `model.update` use drafts. The Blood editor rejects invalid settings and locks during sending. |
| IP, hostname and port | Partial | `gui/model.rs::endpoint` accepts names and IPv6. `Settings.issue` permits private or loopback IPv4 only. Both accept ports 1–65535 and default to 16899. |
| Sending PC name in the plugin input list | Partial | `gui/model.rs` accepts 3–63 bytes excluding controls. Blood permits 1–24 ASCII letters, digits, dashes or underscores. Default is linux-gaming. |
| Saved receiver, profile and device categories | Present | Atomic writes in both apps. Blood keeps separate preferences and device review records. |
| Read original settings, including older defaults | Partial | Blood can prefill the supported endpoint, client name, profile and input categories from original JSON. Older Blood settings with a default or matching name recover the original name and profile for the same IP and port. New saves take precedence. The old path filter is never used to authorize devices. |
| Independent keyboard and mouse settings with at least one enabled | Present | `gui/ui.rs`, `gui/model.rs`, `model.update` and `model_tests` enforce the selection. |
| Connect, disconnect and target visibility | Present | The compact window shows the destination and state, with a single connect or disconnect action. [Device review](../blood/app/connect.blood) is reused only for matching readable input devices. |
| Remote readiness and automatic retry | Present | Original supervisor restarts after a dropped connection. Blood performs a nonblocking upgrade before opening devices, retries after two seconds and honors Stop. The [receiver restart test](../blood/tests/restart.py) checks repeated reconnection, fresh neutral state, keyboard and mouse input, and stopping retries. |
| Responsive UI during connection and capture | Partial | Original uses a worker and a supervised executable. Blood uses bounded nonblocking I/O on the UI loop. Discovery and device opens still run there. Real-game latency is unmeasured. |
| Stop on owner exit and release resources | Present | `gui/supervisor.rs::OwnedSender` uses stdin and signals. `App.close` and `Link.stop` release the in-process resources. Final release packets are best effort. |
| Independent child process supervision and crash isolation | Missing | The single Blood process has no separately restartable sender or child PID. |

## Device handling and translation

| Original capability | Blood | Evidence and limits |
| --- | --- | --- |
| Native Linux evdev input without exclusive grabs | Present | `src/uiohook_helper_evdev.cpp` and `identity.open_device` open read-only descriptors. Blood decodes Linux x86-64 input records. Physical operation is pending. |
| Kernel capability classification and controller/power exclusions | Partial | `src/evdev_devices.cpp::classify` reads capability masks. Blood uses by-id and by-path keyboard/mouse suffixes. This misses some internal and virtual interfaces. |
| Multiple keyboards, mice and composite interfaces | Partial | Original opens each eligible interface. Blood distinguishes same-name devices by event number in the Plasma picker. It accepts one reviewed device per category at a time. |
| Device path allowlist and automatic mode | Partial | Original `--devices` and GUI filter support comma-separated paths or auto. Blood offers per-session selection. |
| Deduplicate aliases and verify kernel generation at open | Present | Original `select` and `open_verified` verify identity. Blood `identity.inventory` collapses aliases. `verify_open` checks the open descriptor against the reviewed generation, kernel device number, sysfs target and hardware metadata. |
| Shared held-state accounting across devices | Missing | `src/evdev_translate.cpp::translator::key` counts holds across multiple devices of one kind. Blood keeps independent keyboard and pointer holds in one array, without same-kind aggregation. |
| Hotplug and permission rescans during capture | Present | Original rescans every 500 ms. Blood `Link.reconcile` rescans every second while an approved input is unavailable. A different or ambiguous identity needs review. Only selected inputs can return automatically. |
| Continue with readable devices and wait for access | Present | Both can keep sending with a subset. `Link.step` and `Input.release_device` release only the failed channel. `view.dashboard` identifies the remaining channel and why the other stopped. |
| Dropped event stream protection | Present | Both detect SYN_DROPPED, release that stream and attempt a verified reopen. Blood discards the rest of the affected batch and waits for fresh transitions. |
| Nonblocking reads, repeat suppression and startup state | Present | `devices.drain`, `Input.decode` and `Input.event` reject repeats, duplicate transitions and releases without a press. The synthetic descriptor test exercises the reader. |
| Keyboard positions across all profiles | Present | [Full keyboard](keyboard.md) covers all 143 reference positions. Both encoders omit Wake for 5.1.1–5.1.3. The default game scope remains 19 positions. |
| Common game keys and modifiers | Present | Both cover WASD, Q/E, arrows, Escape, Tab, Space, left/right Shift, Ctrl and Alt. `Input.mask` encodes these modifier bits. |
| Other letters, digits, punctuation, function keys, numpad, extra navigation keys, Meta, media, browser and Japanese mappings | Present | The opt-in [position map](../blood/app/keymap.blood) follows the original translator, including the untracked modern table. Both Meta keys contribute separate modifier bits. |
| Five mouse buttons and held mask | Present | `translator::key` and `Input.event` use left, right, middle, side and extra, with press and release. |
| Relative X/Y motion and SYN batching | Present | Both accumulate a wrapping 16-bit virtual pointer and emit on SYN_REPORT. Neither tracks compositor acceleration or absolute tablets. |
| Vertical and horizontal wheel | Present | Both translate the ordinary wheel axes and skip high-resolution duplicate events. `Input.record` handles legacy sign and profile-specific offsets. |
| No typed-character events | Present | `src/event_packet.hpp` and `wire` encode positions only. Input can still reveal private activity. |
| Neutral startup, reconnect resets and stop releases | Present | Both clear positions in scope. Blood releases every transmitted hold on stop even after scope reset. Device loss preserves the other channel’s holds. |

## Wire, permissions and safety

| Original capability | Blood | Evidence and limits |
| --- | --- | --- |
| Binary WebSocket, client header and event discriminator | Present | `src/network_helper.cpp`, `src/event_packet.hpp`, `wire.header` and `Link.send` use a 64-byte zero-padded name and type 0 for keyboard/mouse. No encryption or authentication. |
| Windows x64 5.0.6 profile | Present | Legacy 40-byte payload, physical positions and legacy wheel layout. The independent [receiver](../blood/tests/receiver.py) checks masked records and a representative key. |
| Windows x64 5.1.0 profile | Present | Current 32-byte payload with virtual-key constants. Same synthetic test boundary. |
| Windows x64 5.1.1 through 5.1.3 profile | Present | Modern 24-byte payload with reordered fields, IDs and key map. See `append_modern` and `Input.record`. This includes the original pending profile changes. |
| Ping, pong, peer closure and queue bounds | Present | Original uses Mongoose and a send backlog guard. Blood uses the HTTP package, explicit pings, receive timeout and bounded transmit buffer. Loopback checks pong and close. Overload recovery differs. |
| Device read-access inspection and diagnostics | Present | Original metadata reports unreadable paths. Blood checks effective read access before approval, shows that snapshot in review and Diagnostics, and handles actual open failures separately. Scope is the supported event links. |
| Persistent access setup, approval, removal and ACL preservation | Missing | Original `gui/access.rs` plus `client/gui/access_setup.py` handle privileged setup and revocation. Blood relies on existing permissions. |
| Temporary authenticated access, scope pinning, guardian and rollback evidence | Missing | Original `client/gui/test_helper.py` and `gui/test_flow.rs` handle grants and restoration. Blood never grants access or creates a rollback ledger. |
| Reviewed countdown, cancel, stop and automatic test end | Present | **Added here.** `Model.advance_test` uses a five-second countdown and one 30-second monotonic budget including retries. `supervise` checks expiry before transport work. The test uses existing device access only. |
| Refresh and bind test scope to helper, executable and device identities | Partial | Original independently checks hashes and pinned descriptors. Blood refreshes on request and verifies reviewed identities on open and retry. No separate helper or executable hash binding. |
| Test completion and retained evidence | Partial | Original writes an evidence directory. Blood displays completion and last counts in the window. A bounded in-memory status log is available. There is no evidence directory. |

## Desktop, diagnostics and distribution

| Original capability | Blood | Evidence and limits |
| --- | --- | --- |
| Native Wayland and X11 windows | Present | Original GPUI host and `window_size_wayland_test.py` versus [Blood host](../blood/linux/main.blood), virtual KWin and private Xvfb. Window verification does not exercise physical input. |
| Frameless compact window, drag region, rounded shadow and page-specific fixed sizing | Partial | The custom frame has a draggable title, minimize and close. The 460 × 154 home window expands to 292 px high for Settings, 344 for Details, 348 for quick review and 376 for advanced review or Diagnostics. Rounded shadows remain open. |
| Connected, connecting, waiting, disconnected and error status | Present | Original `gui/icon.rs` and `gui/model.rs` distinguish access state. Blood `status` and `tray_color` expose phase, degraded input and retries in the window and StatusNotifier item. A usable host is required for the latter. |
| Native application icon, desktop ID and launcher | Missing | Original `gui/window_icon.rs`, `gui/main.rs` and CMake `sender_desktop`. Blood draws a mark inside the window only. |
| StatusNotifier tray icon, tooltip, activation token, show, connect, disconnect, quit | Partial | Original `gui/tray.rs` passes an activation token. [Linux bridge](../blood/linux/tray.c) implements StatusNotifierItem and DBusMenu, including Show, Connect, Diagnostics, Disconnect and Quit. Live Connect opens review. The Blood host has no activation-token API to focus an already visible window. |
| Close to tray, minimize fallback and background operation | Partial | Original `gui/main.rs` preserves a session. With a registered host, a disconnected dashboard closes to the tray. Continuous sending requires explicit **Hide to tray**. Active close exits and stops. No minimize fallback. A lost host restores the window. |
| Single instance and forwarding a launch to an existing window | Missing | Original `gui/instance.rs::claim` uses a lock and local socket. Start only one live sender manually. |
| Confirmed login startup and removal | Missing | Original `gui/main.rs` writes or removes a desktop autostart entry. Blood has no registration step. |
| Live activity monitoring | Partial | Original `gui/model.rs::sender_line` tracks capture and transport. Blood samples translated keyboard and mouse totals, rate, raw records, keyboard read/filter/write counts, button, motion and wheel counts and pending WebSocket bytes. It lacks cumulative queued frame and payload totals. |
| Log viewer, 200-line history and Clear | Present | Original `gui/ui.rs` and `gui/model.rs` implement a console. [Diagnostics](../blood/app/diagnostics.blood) keeps up to 200 status transitions and inspection results in memory with **Clear history**. No raw sender output, key contents or device identifiers. |
| Diagnostics device inventory with refresh and access state | Present | Original `gui/supervisor.rs` periodically queries metadata. **Diagnostics → Devices** checks supported event links on entry and explicit refresh. This snapshot never updates review or replaces live devices. **Permissions** explains recovery. |
| Local developer control API | Missing | Original `gui/control.rs` and `gui/control_ui.rs` offer same-user JSON state, settings, component inspection, app actions, input approval flow and custom socket path. No Blood control socket. |
| Programmatic own-window screenshot | Missing | Original `gui/frame.rs` and control API implement readback. Blood tests capture a private display externally. |
| Offline demo and UI smoke checks | Present | Rust supports `--demo --smoke-test`. Blood defaults to simulation and [private tests](../blood/tests/exercise.sh) check actions, counters and graph. Different entry points. |
| Synthetic transport and recovery checks | Present | Original `tests/lifecycle_test.py`, `reconnect_ui_test.py` and `sender_tests.cpp`. Blood uses a masked loopback receiver, synthetic devices, model tests and a [private test tray](../blood/tests/tray.py). Privileged helper flows are outside this implementation. |
| Headless keyboard/mouse CLI and explicit target, name, filter, categories and profile | Missing | Original `src/client_util.cpp::parse_arguments` and `src/io_client.cpp` implement command-line sending. Blood uses a window for all sessions. |
| Headless list-devices, verbose, duration and owner-stdin controls | Missing | Original `--list-devices`, `-v`, `--duration` and `IO_CLIENT_CONTROL_STDIN`. Blood's GUI test is a fixed duration. |
| Optional headless SDL3 gamepad, hotplug and gamepad metadata | Missing | Original `src/gamepad_helper.cpp` and `network_helper.cpp` cover current and modern profiles only. Neither desktop UI offers gamepad capture. |
| Optional X11-only capture backend | Missing | Original CMake `IO_CLIENT_EVDEV=OFF` builds libuiohook. The Blood X11 window backend does not change its input source. |
| Fedora RPM, portable archive, checksums, source bundle and uninstall flow | Missing | Original `client/packaging/` supplies these. Blood builds a local executable that still loads the lab's wgpu-native library. |
| Manual builds without automatic updates | Present | Original CMake targets and [Blood launcher](../blood/run.sh) support local builds. Neither app updates itself in the background. |

## Verification boundary

**Measured in private tests.** The tray release runs StatusNotifierItem and DBusMenu in process on the Linux window thread. The [test watcher](../blood/tests/tray_host.py) exercises menu properties, icons, activation and loss of either the host or watcher. [Xvfb](../blood/tests/tray.py) exercises a live-mode build with temporary FIFO devices and an isolated loopback receiver. The checks cover review, a denied mouse alongside a working keyboard, restoration of access to the test FIFO, sending while hidden, disconnection and quit. [Virtual KWin](../blood/tests/wayland_tray.py) verifies an idle window closes to the tray and remaps with a new committed frame. These checks use a private bus. Joe's actual panel, device ACLs and OBS remain unverified. See [Joe's checklist](joe-test.md#tray-permissions-and-recovery).

**Measured.** Static inspection covered the original working files, including the uncommitted `modern_keycodes.hpp` and `window_size_wayland_test.py`. The [keyboard comparison](keyboard.md) checks the expanded map against the compiled reference. The [recovery tests](hotplug.md) cover device identity and reapproval.

**Measured in the earlier timer release.** Blood 0.0.23 and pinned Plasma UI 0.1.0 passed both checks, both lints, the original 13 application tests and four new timer tests. A private synthetic receiver saw the timed connection 5.18 seconds after arming and its close 29.92 seconds later in one run. The countdown was also canceled once with no connection, and the receiver saw no reconnect for 2.5 seconds after automatic closure. The ordinary retry test verified 16, 17 and 16 masked binary frames for profiles 5.0.6, 5.1.0 and 5.1.1–5.1.3 respectively, plus pong and close for each. The private demo and metadata-only review passed. In one [virtual KWin run](../blood/tests/wayland.sh) with X11 unavailable, the release acknowledged configuration, attached a window buffer and committed the same Wayland surface. The [resource comparison](sender-soak.md) uses a different workload from this time-limit test.

**Unverified.** Neither real evdev capture nor OBS rendering was tested here. The original sender's owner-reported results do not transfer to Blood. The [hotplug checks](hotplug.md) use synthetic identities. Fresh review is required when a new generation lacks an unambiguous match. The timer uses monotonic event-loop checks, with no independent watchdog or temporary permission grant.

## Plasma UI 0.2.0 follow-up

**Measured in source and private tests.** The [local workspace dependency](../blood/README.md#local-dependencies) now supplies all four requested controls. The [scene tests](../blood/app/controls_tests.blood) cover focused arrow navigation, disabled switch values and counts, wrapped UTF-8 device names and approval gating. The [CPU experiment](active-cpu.md) separates the I/O and UI changes.

| Need | Current consumer behavior |
| --- | --- |
| Three exclusive versions | `segments` selects a validated profile. Left and Right wrap and move focus. |
| Disabled switch rows | `setting_row` keeps the checked state and counters during a session. The model also rejects edits. |
| Device lookup | Plasma `search_select` filters full names and event suffixes. Inventory revisions reject stale events. The sender verifies device identity on open. |
| Review and consent | `notice` and `confirmation` use warning colors. Cancel gets focus first. Escape restores the opener. Approval focuses the new stop action. The timed and continuous actions remain separate. |

**Measured on the event-driven release.** Both checks and lints passed. All 24 application tests passed, including the original scenarios updated to require confirmation, three scheduling tests and four control tests. In private Xvfb the demo and metadata-only review passed. After a forced failed connection, the loopback test checked 17, 18 and 17 masked frames for the three profiles in order, plus pong and close. A separate timed test canceled once without connecting, then connected 5.02 seconds after arming. It received 300 binary frames and closed after 30.00 seconds, with no reconnect during the next 2.5 seconds. The virtual KWin release window acknowledged configuration and attached and committed a buffer on the same Wayland surface. These checks used no live OBS receiver.
