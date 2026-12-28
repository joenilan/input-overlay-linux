# Input Overlay resource soak

**Measured locally on 2026-12-26.** This comparison uses the original sender and Blood with Plasma. The [earlier idle comparison](../blood/README.md#historical-plasma-integration-comparison-on-2026-12-26) used two Blood builds and answers a different question. The [parity audit](sender-parity.md) compares source features.

## Compact home screen

**Measured on 2026-12-26.** One paired spot check used Blood 0.0.23 with reviewed Plasma UI 0.2.0 and the same [original GUI and synthetic C++ sender](#what-ran) as the tray comparison. The GUI executable predates the local Rust edits. Blood release SHA-256 was `dafe83f47c2e65b1ef269addb85aacb58101a24badc05503de02ddc3d579d902` before and after. Run `SOAK_TRAY=1 SOAK_COMPACT=1 tests/soak.sh 1 15` with the fixtures below. Omit `SOAK_COMPACT` to open Details for the graph workload.

Both windows ran in turn on private Xvfb with a test tray and loopback receiver. The original ran first. Each sender spent 15 seconds idle and 15 seconds active, giving one CPU interval and 15 memory observations per state. With the graph closed, Blood used 0.07% of one core during activity and the original used 4.86%. Active median PSS was 109.68 MiB for Blood and 172.70 MiB for the original. The receiver counted 59.97 and 59.98 records per second respectively. Blood's active CPU measurement was a single kernel tick. This short run cannot establish a sustained rate or isolate the effect of the layout. Physical input and real OBS remain untested.

## Tray, diagnostics and permissions release

**Measured on 2026-12-26.** Blood 0.0.23 with the reviewed local Plasma UI 0.2.0 snapshot used a median 0.70% of one core during synthetic activity and 0.00% at idle. The original Rust GUI and synthetic C++ sender measured 5.36% active and 4.86% idle. The original GUI binary predates the uncommitted GUI edits. The [fixture details](#what-ran) apply below. The release SHA-256 was `6c900ed672a5b7f38673fb6973867ff333bdf160efac1f59c8f8934ff97ec424` before each pair and after the run.

**Method.** Six alternating pairs, 12 launches and 15 seconds per state gave six CPU intervals and 90 one-second memory observations per sender per state. Both launchers used the same private Xvfb display and isolated D-Bus session within a pair. A [test watcher](../blood/tests/tray_host.py) verified tray registration on both apps. The harness also checked the Blood menu and active tooltip. The dashboard stayed visible, with diagnostics closed. The sampler excludes the watcher, D-Bus daemon, server and receiver. There was no real panel, OBS instance or physical capture.

The table gives medians and observed ranges across runs. Each memory value uses the within-run median first. CPU resolution is about 0.067 percentage points per tick. Zero means no tick change during that interval. The change column is the median of the six within-pair differences.

| State | Value | Original | Blood | Median paired change |
| --- | --- | ---: | ---: | ---: |
| idle | PSS (MiB) | 155.85 (155.54–171.01) | 109.46 (109.02–109.83) | -46.50 |
| idle | RSS (MiB) | 259.35 (259.04–259.52) | 207.84 (207.28–208.03) | -51.50 |
| idle | CPU (% of one core) | 4.86 (4.66–5.40) | 0.00 (0.00–0.00) | -4.86 |
| active | PSS (MiB) | 156.91 (151.63–172.11) | 110.40 (109.94–111.05) | -46.53 |
| active | RSS (MiB) | 264.16 (263.86–264.34) | 211.13 (210.49–211.24) | -53.10 |
| active | CPU (% of one core) | 5.36 (4.73–5.73) | 0.70 (0.60–0.73) | -4.66 |
| active | Received records/s | 59.97 (59.92–60.35) | 59.98 (59.92–59.98) | +0.01 |

**Measured.** Blood delivered 900 validated synthetic records in every active interval, 5,400 in total. The original delivered 906 in pair two and 900 in each other pair, 5,406 in total. The receiver checked sequence and framing on loopback. The table includes every completed pair from the final release. Raw results are in the ignored local file `blood/build/tray/soak.jsonl`.

**Inferred.** The 0.70% median matches the keyboard release at this precision. The original comparison had no tray host. This comparison tests the release as a whole. It does not isolate the cost of sd-bus, open diagnostics, a hidden window or a real desktop panel.

**Separate pilots.** The initial two-second setup trial exposed session-service messages in the output. The final runner uses a private bus with no service directories. A pre-copy-edit build then completed two 15-second pairs, with active CPU medians of 0.63% for Blood and 4.86% for the original. The final run restarted at pair one after shortening the permissions text. Neither pilot contributes to the table.

## Keyboard and searchable selection release

**Measured.** On the [keyboard release](keyboard.md), Blood used 0.70% of one logical core during synthetic activity and 0.00% at idle. The original GUI plus C++ fixture used 5.13% and 4.96% respectively. The previous device recovery release measured 0.63% active. The loopback workload enables the full keyboard map for startup and uses the same repeating six-event batch as earlier comparisons. It measures steady sending with the search panel closed. It does not measure search scrolling, physical capture or OBS.

The release checksum was checked before each pair. Six alternating pairs gave 12 launches with 15 seconds per state. The sampler collected six CPU intervals and 90 one-second memory samples per state per sender. Each value below is the median of six runs followed by the minimum and maximum. Memory uses a median within each run first. CPU is the percent of one logical core, with roughly 0.067 percentage points per tick. Zero means no visible tick change. The final column reports median within-pair differences.

| State | Value | Original | Blood | Median paired change |
| --- | --- | ---: | ---: | ---: |
| idle | PSS (MiB) | 168.45 (140.79–169.64) | 109.75 (109.14–110.20) | -58.66 |
| idle | RSS (MiB) | 257.68 (255.72–257.95) | 206.67 (206.61–207.00) | -50.98 |
| idle | CPU (% of one core) | 4.96 (3.93–7.66) | 0.00 (0.00–0.00) | -4.96 |
| active | PSS (MiB) | 170.43 (141.86–170.72) | 110.60 (101.97–110.87) | -59.69 |
| active | RSS (MiB) | 262.47 (262.18–262.73) | 209.93 (209.86–210.20) | -52.54 |
| active | CPU (% of one core) | 5.13 (4.33–6.86) | 0.70 (0.60–0.80) | -4.50 |
| active | Received records/s | 59.98 (59.94–60.30) | 59.98 (59.96–59.98) | +0.00 |

**Measured.** Blood delivered 900 validated records in each interval. The original delivered 906 in the second pair and 900 in each other pair. Each stream preserved the repeating sequence. The sampler retained all intervals.

**Inferred.** Blood remains near the earlier active median. The 0.07 percentage point difference is roughly one CPU tick over a 15-second interval, and the measured ranges overlap. This comparison cannot attribute the difference specifically to the key map, the selector or host conditions.

**Separate pilot.** The earlier selector snapshot ran one 15-second pair before the final focus change. Its active CPU was 0.67% for Blood and 4.80% for the original. The runner was interrupted between pairs. The complete six-pair comparison restarted from the beginning after the focus change.

### Keyboard release in launch order

PSS and RSS are MiB. CPU is percent of one core. Received counts exclude startup releases.

| Pair | Sender | Idle PSS | Idle RSS | Idle CPU | Active PSS | Active RSS | Active CPU | Received |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | original | 169.64 | 257.82 | 3.93 | 170.72 | 262.61 | 4.53 | 900 |
| 1 | blood | 109.80 | 206.65 | 0.00 | 110.60 | 209.87 | 0.60 | 900 |
| 2 | blood | 109.27 | 206.61 | 0.00 | 110.67 | 209.86 | 0.73 | 900 |
| 2 | original | 169.42 | 257.63 | 5.06 | 170.50 | 262.41 | 5.86 | 906 |
| 3 | original | 167.48 | 255.72 | 5.13 | 170.49 | 262.44 | 5.20 | 900 |
| 3 | blood | 109.99 | 207.00 | 0.00 | 110.87 | 210.20 | 0.67 | 900 |
| 4 | blood | 109.14 | 206.69 | 0.00 | 101.97 | 209.91 | 0.60 | 900 |
| 4 | original | 140.79 | 257.40 | 4.86 | 141.86 | 262.18 | 5.06 | 900 |
| 5 | original | 169.63 | 257.72 | 4.27 | 170.37 | 262.50 | 4.33 | 900 |
| 5 | blood | 109.70 | 206.78 | 0.00 | 110.60 | 209.98 | 0.80 | 900 |
| 6 | blood | 110.20 | 206.63 | 0.00 | 110.40 | 209.94 | 0.80 | 900 |
| 6 | original | 154.48 | 257.95 | 7.66 | 155.55 | 262.73 | 6.86 | 900 |

## Device recovery release with Plasma UI 0.2.0

**Measured.** Blood used 0.63% of one logical core during synthetic activity and 0.00% at idle. The original used 4.37% and 4.13% respectively. Both delivered 900 records in every active interval. The earlier event-driven Blood median was 0.63% active. The loopback benchmark bypasses device discovery. The [separate hotplug fixture](hotplug.md) measures CPU with a denied keyboard, both with and without pointer activity.

Six alternating pairs gave 12 launches with 15 seconds each of idle and activity. Each sender contributed six CPU intervals and 90 one-second memory samples per state. The runner verified the release checksum before each pair and validated the combined order and sample counts.

Each value is the median of six runs followed by the minimum and maximum. Memory uses a median within each run first. The final column is the median paired difference, Blood minus original. CPU differences are percentage points. A zero means no visible tick change at roughly 0.067 percentage points per tick.

| State | Value | Original | Blood | Median paired change |
| --- | --- | ---: | ---: | ---: |
| idle | PSS (MiB) | 169.45 (169.14–169.77) | 109.81 (109.68–110.06) | -59.47 |
| idle | RSS (MiB) | 257.72 (257.21–257.90) | 206.70 (206.53–206.94) | -50.80 |
| idle | CPU (% of one core) | 4.13 (4.00–5.93) | 0.00 (0.00–0.00) | -4.13 |
| active | PSS (MiB) | 170.54 (170.22–170.85) | 110.72 (110.56–110.96) | -59.66 |
| active | RSS (MiB) | 262.50 (262.00–262.69) | 210.00 (209.76–210.23) | -52.36 |
| active | CPU (% of one core) | 4.37 (4.20–5.80) | 0.63 (0.53–0.67) | -3.77 |
| active | Received records/s | 59.98 (59.97–59.98) | 59.98 (59.98–59.98) | +0.01 |

**Measured separately.** Before the final identity collision fix, five complete pairs used the same protocol and the Blood executable with SHA-256 `e39e7abd6bb0cdf2388700a478689c27821bcd81208826011195c43e81671078`. Blood active CPU was 0.60% (0.53–0.80) and original active CPU was 4.27% (4.07–4.46). Blood idle CPU was 0.00% (0.00–0.00) and original idle CPU was 4.13% (3.93–4.40). A command was interrupted before the sixth pair. The final comparison above starts again at pair one on the corrected release.

### Recovery release in launch order

PSS and RSS are MiB. CPU is percent of one core. Received counts exclude startup releases.

| Pair | Sender | Idle PSS | Idle RSS | Idle CPU | Active PSS | Active RSS | Active CPU | Received |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | original | 169.77 | 257.90 | 4.33 | 170.85 | 262.69 | 4.53 | 900 |
| 1 | blood | 109.68 | 206.53 | 0.00 | 110.56 | 209.76 | 0.67 | 900 |
| 2 | blood | 109.71 | 206.74 | 0.00 | 110.63 | 210.02 | 0.53 | 900 |
| 2 | original | 169.14 | 257.21 | 4.13 | 170.22 | 262.00 | 4.20 | 900 |
| 3 | original | 169.37 | 257.69 | 4.07 | 170.44 | 262.48 | 4.53 | 900 |
| 3 | blood | 109.97 | 206.94 | 0.00 | 110.90 | 210.14 | 0.60 | 900 |
| 4 | blood | 109.92 | 206.67 | 0.00 | 110.80 | 209.97 | 0.67 | 900 |
| 4 | original | 169.42 | 257.44 | 4.13 | 170.49 | 262.22 | 4.20 | 900 |
| 5 | original | 169.49 | 257.76 | 5.93 | 170.58 | 262.61 | 5.80 | 900 |
| 5 | blood | 110.06 | 206.93 | 0.00 | 110.96 | 210.23 | 0.67 | 900 |
| 6 | blood | 109.69 | 206.53 | 0.00 | 110.57 | 209.76 | 0.60 | 900 |
| 6 | original | 169.66 | 257.75 | 4.00 | 170.73 | 262.52 | 4.20 | 900 |

## Before device recovery, event-driven release with Plasma UI 0.2.0

**Measured.** Active CPU fell from 56.74% in the previous Blood release to 0.63% in this one, a 98.9% relative reduction in the two medians. The original sender used 4.27% in the new round. Blood idle CPU was 0.00% of one logical core. A zero means no visible tick delta for that interval. CPU resolution is about 0.067 percentage points per interval.

The previous and current rounds each used six alternating pairs, 12 launches and 15 seconds per state per launch. Each sender contributed six CPU intervals and 90 one-second memory samples per state in each round. The current runner was interrupted after the first complete pair. It resumed with the second pair. Order and sample counts were verified across the combined output. All completed measurements are included.

Each column reports the median of the six run values, then minimum and maximum in parentheses. Memory uses the median within each run first. The final column reports median paired differences, Blood minus original. CPU differences are percentage points.

| State | Value | Original | Blood | Median paired change |
| --- | --- | ---: | ---: | ---: |
| idle | PSS (MiB) | 174.41 (158.93–174.54) | 115.26 (114.43–115.35) | -59.08 |
| idle | RSS (MiB) | 257.56 (257.46–257.62) | 206.82 (206.57–207.10) | -50.73 |
| idle | CPU (% of one core) | 4.13 (4.00–4.20) | 0.00 (0.00–0.07) | -4.13 |
| active | PSS (MiB) | 175.53 (175.47–175.70) | 116.14 (115.30–116.32) | -59.39 |
| active | RSS (MiB) | 262.35 (262.24–262.40) | 210.05 (209.79–210.36) | -52.29 |
| active | CPU (% of one core) | 4.27 (4.20–5.60) | 0.63 (0.60–0.67) | -3.63 |
| active | Received records/s | 59.98 (59.97–59.98) | 59.98 (59.98–59.98) | +0.00 |

**Inferred.** The [controlled experiments](active-cpu.md) identified repeated frame production as the dominant cost. This comparison includes the new Plasma controls and the rescheduled synthetic generator as well. It cannot attribute the improvement to a particular framework version.

### Pre-recovery launches in order

PSS and RSS are MiB. CPU is percent of one core. The receiver counts validated synthetic records during the active interval.

| Pair | Sender | Idle PSS | Idle RSS | Idle CPU | Active PSS | Active RSS | Active CPU | Received |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | original | 174.43 | 257.57 | 4.13 | 175.52 | 262.36 | 4.26 | 900 |
| 1 | blood | 115.21 | 206.87 | 0.00 | 116.11 | 210.07 | 0.60 | 900 |
| 2 | blood | 114.43 | 206.85 | 0.00 | 115.30 | 210.05 | 0.67 | 900 |
| 2 | original | 158.93 | 257.46 | 4.20 | 175.53 | 262.24 | 4.27 | 900 |
| 3 | original | 174.42 | 257.62 | 4.20 | 175.50 | 262.40 | 4.33 | 900 |
| 3 | blood | 115.30 | 206.66 | 0.00 | 116.18 | 209.88 | 0.67 | 900 |
| 4 | blood | 115.34 | 206.79 | 0.00 | 116.32 | 210.05 | 0.67 | 900 |
| 4 | original | 174.39 | 257.55 | 4.13 | 175.47 | 262.33 | 4.27 | 900 |
| 5 | original | 172.34 | 257.55 | 4.00 | 175.70 | 262.35 | 4.20 | 900 |
| 5 | blood | 115.19 | 206.57 | 0.07 | 116.06 | 209.79 | 0.60 | 900 |
| 6 | blood | 115.35 | 207.10 | 0.07 | 116.23 | 210.36 | 0.60 | 900 |
| 6 | original | 174.54 | 257.58 | 4.00 | 175.60 | 262.36 | 5.60 | 900 |

## Historical timer release with Plasma UI 0.1.0

**Measured in the previous round.** The same memory windows and CPU units apply.

| State | Value | Original | Blood | Median paired change |
| --- | --- | ---: | ---: | ---: |
| idle | PSS (MiB) | 174.28 (159.56–174.79) | 115.30 (114.15–115.50) | -58.84 |
| idle | RSS (MiB) | 257.62 (257.13–257.80) | 206.82 (206.64–207.18) | -50.77 |
| idle | CPU (% of one core) | 4.23 (3.87–4.53) | 0.07 (0.00–0.13) | -4.13 |
| active | PSS (MiB) | 175.36 (160.04–175.87) | 117.82 (116.76–118.12) | -57.30 |
| active | RSS (MiB) | 262.38 (261.91–262.47) | 210.75 (210.64–211.20) | -51.60 |
| active | CPU (% of one core) | 4.33 (4.00–4.93) | 56.74 (54.58–69.58) | +52.61 |
| active | Received records/s | 59.98 (59.97–59.98) | 56.78 (56.38–57.57) | -3.19 |

Blood used less memory and idle CPU in every pair. Its active CPU use was higher in every pair, including the peak of 69.58% in pair five. The original delivered 900 synthetic records in each active window. Blood delivered 846–864. These are distinct pacing loops, so lower throughput does not establish loss on the network.

### Run details in launch order

Memory columns show per-run medians in MiB. CPU is a percentage of one core. Received counts are the validated active records per interval.

| Pair | Sender | Idle PSS | Idle RSS | Idle CPU | Active PSS | Active RSS | Active CPU | Received |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | original | 174.79 | 257.80 | 3.93 | 175.87 | 262.47 | 4.40 | 900 |
| 1 | blood | 115.41 | 206.64 | 0.07 | 118.01 | 210.64 | 54.58 | 852 |
| 2 | blood | 114.15 | 206.89 | 0.07 | 117.51 | 210.76 | 55.84 | 852 |
| 2 | original | 172.68 | 257.61 | 4.53 | 160.04 | 262.39 | 4.93 | 900 |
| 3 | original | 159.56 | 257.64 | 4.20 | 160.59 | 262.37 | 4.27 | 900 |
| 3 | blood | 114.25 | 206.70 | 0.07 | 116.76 | 210.68 | 56.91 | 852 |
| 4 | blood | 115.19 | 206.75 | 0.00 | 117.62 | 210.74 | 57.64 | 864 |
| 4 | original | 174.47 | 257.59 | 4.27 | 175.56 | 262.30 | 4.40 | 900 |
| 5 | original | 174.52 | 257.68 | 3.87 | 175.59 | 262.40 | 4.00 | 900 |
| 5 | blood | 115.43 | 207.18 | 0.07 | 118.04 | 211.20 | 69.58 | 846 |
| 6 | blood | 115.50 | 207.00 | 0.13 | 118.12 | 211.03 | 56.58 | 858 |
| 6 | original | 174.08 | 257.13 | 4.27 | 175.16 | 261.91 | 4.00 | 900 |

## What ran

- **Host.** Fedora x86-64, Linux 7.3.10-200.fc44, Ryzen 9 5900X. Each pair used a private Xvfb display at 1280 × 1024, separate temporary homes and fresh caches. The shared Blood lock serialized workloads. No desktop compositor or physical devices were involved. Only the tray release uses a private D-Bus host. Earlier runs used an absent session bus.
- **Original.** The existing Rust release GUI in `client/build-release/input-overlay-sender` was copied to a private directory. This binary predates the current uncommitted changes. The C++ main, argument handling, evdev translator, queue, protocol encoder, Mongoose and transport were compiled from the current original checkout with GCC 16.2.1 at `-O3`. The [synthetic fixture](../blood/tests/soak_capture.cpp) replaces discovery and device reads, with no gamepad backend. The original GUI's demo mode alone would omit the sender process. No original checkout file was built in place.
- **Blood.** Blood 0.0.23, native Linux release. The earlier run used the Plasma UI 0.1.0 Git package at `1771878`. The event-driven runs use local Plasma UI 0.2.0 snapshots. The [current hashes](../blood/plasma.sha256) apply to both the keyboard and tray releases. The [selection review](keyboard.md) lists the changed hashes from the prior snapshot. The soak used ordinary loopback mode with the built-in synthetic event source. The tests of automatic expiry were separate.
- **Measurement boundary.** The idle window is disconnected. Activity includes the original GUI plus its owned C++ child, or the single Blood process. The harness verifies the child's executable. The receiver, display server, launcher, transient inventory subprocesses and any GPU memory outside process mappings are excluded.
- **Traffic.** Each sender targets the 5.0.6 profile on localhost. The source generates a keyboard press/release, button press/release, motion and wheel at a nominal 100 ms interval. The receiver checks the masked 41-byte records and event sequence. It counts only activity after warmup, excluding neutral releases. The original uses absolute scheduled times. The old Blood release scheduled relative to each service tick. The new release advances from the prior scheduled time, skipping missed intervals. Reported rates describe observed synthetic output, not physical input loss.
- **Protocol.** Each pair runs the senders sequentially and alternates which runs first. Each process settles for four seconds before idle sampling and at least two seconds after traffic starts. Linux `smaps_rollup` supplies proportional set size (PSS, shared pages apportioned) and resident set size (RSS, shared pages counted in each process). CPU uses user plus system tick deltas over monotonic elapsed time. A short pilot is excluded. No measured outlier is discarded.

## Reproduce locally

Run in the Blood workspace with the original checkout and its release GUI available. Use the existing local toolchains. Keep the loopback port free and leave the GUI visible inside its private display. The last command validates the expected pair order and sample counts.

```bash
cd $HOME/git/input-overlay-blood/blood
flock --close "$HOME/.cache/blood-heavy.lock" ./run.sh --release
flock --close "$HOME/.cache/blood-heavy.lock" tests/soak-build.sh
SOAK_TRAY=1 tests/soak.sh 6 15 >build/parity/repeat.jsonl
python3 tests/soak-report.py build/parity/repeat.jsonl 6 15
```

The tray run requires dbus-run-session and Python GObject. Omit `SOAK_TRAY=1` for the earlier setup. The [runner](../blood/tests/soak.sh) acquires the lock itself for each pair. Its optional third argument sets the first pair number when resuming after a completed pair. Append to the prior output only after checking the last recorded pair. The [sampler](../blood/tests/soak.py) records numeric data only. The [summary script](../blood/tests/soak-report.py) accepts a JSONL file, pair count and sampling seconds per state.

| Executable | SHA-256 for this run |
| --- | --- |
| Original Rust GUI | `16807023909552ed7885765b82ced0d1c3ccb7b5edd6a55f737ce9e9c829f876` |
| C++ test sender | `5606f6a8302db7c9787c6f5ae1aedee651b9c3cb1afe8fc5da9d419ffd7e69d3` |
| Blood with expanded keyboard and Plasma search | `52d32bf27d8369af91eb940e93872aeb2f706b3d2eb1c9abd05e4f3a3bec6e21` |
| Blood with device recovery and Plasma 0.2.0 | `b1c76a03ae0997f0a9804aa91d7a48cd4e3fc1cc955aa3ad2752d738ee8b1f23` |
| Blood before device recovery with Plasma 0.2.0 | `5f716ee477374be1861cdc38259054b3c1bd60b5ab0b10fd1a3caadec6756135` |
| Earlier Blood release with Plasma 0.1.0 | `830dcaae79b6c21ccb0c5b7267692dcf0870bc67411d959531db8fc4d9546b5a` |

**Limits.** This is a comparison of two particular applications and their different rendering and scheduling behavior. It cannot isolate language cost, establish a long-term leak rate or predict native Wayland gaming performance, OBS latency or actual device throughput.
