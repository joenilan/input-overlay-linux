# Developing the Blood sender

The R&D question is whether one Blood process can handle a responsive desktop UI, Linux input devices and the OBS WebSocket protocol within a modest resource budget. Run the [offline demo](../blood/README.md#try-it) first. The existing [C++ and Rust sender](../client/README.md) remains available on `linux-sender`.

## Local working rules

Keep the work local. Joe must explicitly approve commits, pushes and publication separately. Keep build products, screenshots and logs under the ignored `blood/build/` directory. Preserve the original lab copy and use the `main` branch for changes.

Run one heavy job at a time across the Blood projects. Use the shared exclusive lock at `$HOME/.cache/blood-heavy.lock` for each build, suite and benchmark, releasing between batches. See the [commands](../blood/README.md#checks) and coordinate conflicts with Rio. Keep the loopback receiver exclusive to one test on port 16899. Never run two live senders together.

## Plasma UI

Haiwire and Jawjack are design references for the compact layout, clear control hierarchy and readable status indicators. Keep the difference between simulation, disconnected live mode and active transmission visible. The application owns input permissions, device review, validation and transport state.

The [app manifest](../blood/app/package.blood) pins Plasma UI v0.5.0 with FFI approval. The [launcher](../blood/run.sh) uses the locked Git package for both ordinary checks and the native workspace. Run `blood pkg fetch` before the first offline build. See [local build notes](../blood/README.md#local-dependencies).

Keep framework fixes in Plasma. Send component gaps to the Plasma maintainers through Rio with the version, screen, interaction and expected behavior. Never edit hard-linked build inputs or cached package sources. No publication is needed for local testing.

## Blood 0.0.30 and Plasma UI 0.5.0

The package lock selects Plasma UI v0.5.0 at `6f64ae650057f3b03f85353ac55171025f8e5723`. The locked Blood packages and vendored workspace members use v0.0.30 at `c28f09053cb2fdabfd3bd6ee6aa8222ad3614309`. The sender has its own application version.

Refresh the vendored workspace members together with the lockfile. Exclude the independent http.h3, http.tls and tls.awslc packages because the native workspace discovers all nested packages. Reapply the four Linux frame overrides to the matching host sources. Check the frame, tray and synthetic WebSocket profiles before installing.

## Blood 0.0.25 migration

**Measured on 2026-12-27 on Linux x86-64.** The verified Plasma snapshot passed 67 of 67 app tests, both checks and both lints with the default source. The private Xvfb offline demo passed. A separate empty cache populated from a local 0.0.25 checkout verified all ten dependencies offline without changing the lockfile. The current Plasma working tree passed the same 67 tests and private demo in a separate temporary workspace. The five-file snapshot was pinned for this measurement.

**Measured with one release build per compiler.** Using identical application, host, vendored package and Plasma sources, 0.0.24 and 0.0.25 produced byte-identical 1,849,856-byte executables. One five-second private Xvfb idle interval per build recorded three wakes, zero presentations and zero failed frames each. CPU was 0.00613% → 0.00561% of one core and RSS was 225,588 → 225,684 KiB. These short samples establish no sustained performance change. Live input and OBS were outside this check.

## What the checks prove

Run the [checks](../blood/README.md#checks) in order from `blood/`, using temporary settings and private displays.

| Check | Evidence |
| --- | --- |
| `./run.sh --check` and `./run.sh --test` | Package resolution, type checks, lint and automated application tests including synthetic device records |
| `./run.sh --build` then `tests/private.sh` | Xvfb window, switches, editor, changing keyboard and mouse counts, activity graph and stop action |
| `REVIEW_TEST=1 tests/private.sh` | Isolated preferences and device review, stopping before capture |
| `LOOPBACK_TEST=1 tests/private.sh` | Synthetic traffic to localhost, retry, all three wire profiles, pong and close |
| `TIMED_TEST=1 tests/private.sh` | Countdown cancellation, timed synthetic traffic, automatic close and no immediate retry |
| `./run.sh --release` then `tests/wayland.sh` | Native Wayland startup and frame submission when verified with surface configuration and buffer attachment |
| `TRAY_TEST=1 tests/wayland.sh` | Private KWin script closes only the test PID. The test requires a Wayland close event, a surface unmap, SNI activation and a new committed buffer. |
| `tests/hotplug.sh --keyboard` | [Keyboard reference comparison](keyboard.md) with the original C++ encoder, synthetic devices and private dark and light windows |
| `tests/frame.sh` | Private virtual KWin, Zwoop, and Pillow verify custom controls, drag, minimize, restore and painted heights. Run under the shared lock. |
| `tests/hotplug.sh --quick` | Private first setup, preference import, cancel, reconnect after restart, changed identity and forgotten devices with loopback and FIFOs |
| `tests/hotplug.sh --tray` | Private session bus, mock StatusNotifier watcher, Xvfb and synthetic FIFO devices. Requires Python GObject, dbus-run-session and ImageMagick. |
| `tests/hotplug.sh` | [Private device recovery](hotplug.md) with synthetic identities, alias collisions, denied access, hold releases and reapproval |
| `tests/latency.sh` | Synthetic FIFO to loopback latency, presentation count and watch cleanup in an instrumented temporary build |

Only an approved live test with the actual receiver can establish physical input, OBS rendering and latency. Confirm the destination, plugin version and devices first. The protocol is unencrypted. Never record key contents.

For the [sender comparison](sender-soak.md), use the original Rust desktop and the synthetic C++ capture fixture. The [feature audit](sender-parity.md) compares the current source trees separately.

## Reporting results

- **Measured** means observed directly. Include builds, hardware or display setup, units, sample count, timing, baseline and spread. Keep idle and active results separate.
- **Inferred** means an interpretation of the measurements. State its limits.
- **Guessed** means an untested hypothesis. Describe the check that would resolve it.

For Plasma overhead, compare the release against the saved pre-Plasma Blood executable using the [paired comparison command](../blood/README.md#checks). The lab's current release already contains Plasma. Report executable bytes separately from proportional memory (PSS), resident memory (RSS) and CPU as a percentage of one core. Retain outliers and explain any exclusions.
