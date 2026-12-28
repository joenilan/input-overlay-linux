# Device identity and hotplug recovery

Blood 0.0.23 and the locally verified Plasma UI 0.2.0 package on the `blood` branch. The sender accepts one reviewed keyboard and one reviewed relative pointer. A session can continue with either or both unavailable. Receiver settings, profile and enabled categories are unchanged. Device choices and consent live only in the process.

## What can resume

| Observation | Behavior during an approved session |
| --- | --- |
| The reviewed Linux device is still present | A retry may reopen it after generation and metadata checks, even without a serial. |
| A reviewed device returns with a new event number or on another USB port | Only a single matching hardware identity in the same input category can resume automatically. |
| Another device reuses the name, event number or port | Those properties alone never authorize a new instance. The reviewed device can still return while a namesake is present. |
| The new instance lacks a usable unique ID or the identity was ambiguous | Keep it closed. **Stop and review** ends transmission and returns to the full-name Plasma picker. Use **Refresh** and approve again. |
| Open fails with a permission error | Show **Access denied**, keep the other input working and check again. The app changes no permissions. |
| A device disappears or reports an overrun | Release its holds, close its watch and descriptor, and discard any partial movement from a lost mouse. Preserve the other input's holds, the socket and any test deadline. |

**Stop test**, **Disconnect** and closing the window end automatic recovery. **Waiting for input devices** is still an approved session. Stop before typing private information. The [physical test](joe-test.md) needs Joe and his actual receiver.

## How the checks work

[Identity](../blood/app/identity.blood) accepts only numeric event nodes behind keyboard or mouse aliases in `by-id` or `by-path`. It collapses aliases before presenting the full name and event suffix. The identity has two parts.

- The exact instance includes the device path, filesystem device and inode, kernel device number and sysfs symlink target. The Linux character device number must agree with sysfs. Opening uses no-follow, nonblocking, read-only flags. The sender checks the opened descriptor and reads the current identity again before accepting input.
- The hardware match uses bus, vendor, product, version, the kernel's unique ID and the interface suffix of the physical path. Empty IDs, zero IDs and common unknown markers cannot carry approval across generations. A detected collision restricts automatic recovery to the reviewed instance for that selection. The sender does not log, display or save the unique ID.

[Recovery](../blood/app/devices.blood) scans at the WebSocket upgrade and approximately once a second while a selected input is unavailable. It only tries to open missing channels. Healthy capture stays on descriptor watches. The [scheduler](../blood/app/schedule.blood) keeps the earliest applicable deadline, including the timed stop. [Release packets](../blood/app/wire.blood) preserve modifiers and buttons still held on the other channel. Events during absence are unavailable. A returned device starts with no assumed holds.

**Limits.** Kernel metadata cannot distinguish a device that copies every identifier of an absent one. An undetected duplicate or a receiver sharing one identity between physical units has the same limitation. Devices without the expected Linux aliases are outside discovery. This implementation does not aggregate several keyboards or several mice, re-create lost motion or grant device access.

## Test design

**Predictions made before implementation.** The previous sender should end the session on the first input failure. Its link check should miss replacement behind an unchanged event number. Recovery should preserve healthy input, follow a unique reviewed device, reject a different identity and require review for a new instance without a unique ID.

**Measured on the earlier release.** The private test against the earlier sender failed on the first disconnect sequence. It released the other button and ended capture. An initial assertion could mistake that extra release for fresh mouse input. The strengthened test checks that both mouse descriptors stay open and no unsolicited release arrives before a new mouse transition. The earlier run stopped before it could establish a replacement opening. The old link-check weakness is inferred from source.

The [test runner](../blood/tests/hotplug.sh) creates a disposable build with synthetic device and sysfs roots. It changes the file type check from character device to FIFO and uses the same verified local Plasma snapshot as the main launcher. A private Xvfb window, temporary home, non-root fixture owner, synthetic Linux records and independent localhost WebSocket decoder exercise the normal review and consent flow. The [test](../blood/tests/hotplug.py) observes descriptor lifetimes, masked records, release masks, preferences, window captures and connection closure. No real device input or remote receiver is used. The latency variant also instruments frame presentation in the copy.

```bash
cd $HOME/git/input-overlay-blood/blood
tests/hotplug.sh
tests/latency.sh 5
```

Both scripts acquire the shared Blood lock internally. For the release build, static checks and other private tests see [the application commands](../blood/README.md#checks).

## Local measurements on 2026-12-26

### Corrected release

**Measured on Fedora x86-64, Ryzen 9 5900X.** Both type checks and lints passed. The Blood runner passed 32 of 32 tests. One complete private integration run confirmed the following behavior against a loopback 5.0.6 decoder.

- Loss with both controls held released only the missing input. Both keyboard-first and pointer-first cases preserved the other hold and its modifier mask. The healthy device remained active. A synthetic SYN_DROPPED caused release and recovery.
- The replacement had the same name, event number, port and alias as the reviewed keyboard. It stayed closed. The reviewed identity resumed on a new port and event number next to that replacement. Both picker entries showed the complete UTF-8 name and different event numbers.
- Removing read permission before a returning device appeared kept its descriptor closed. The other channel still transmitted. Restoring owner access let the selected device resume. These permissions applied only to an owned fixture FIFO.
- Both inputs could disappear. A new generation without a unique ID needed fresh approval. The sender also rejected a swap between review and opening, a mismatched sysfs device number, and conflicting identities on either a waiting or a healthy channel. Closing the session removed input descriptors and their watches. The temporary receiver file matched its original contents after each session.

**Measured regression and correction.** A scan looking for a missing keyboard found two mice claiming the same identity. The first implementation forgot the collision because the reviewed mouse was still healthy. When that mouse was removed, the test found an open descriptor on its twin. The corrected sender remembers collisions on every selected channel before opening any device. The same test then verified the twin stayed closed. The current implementation only knows about collisions it has observed.

**Measured CPU with recovery active.** The final fixture measured one five-second interval per condition with the reviewed keyboard denied access. Sender CPU was 0.60% of one logical core with the mouse idle and 0.80% at 100 mouse press/release pairs per second. The decoder verified all 500 active pairs. Before the additional collision check the interrupted trial measured 0.40% and 1.20% respectively, and the run that exposed the collision measured 0.80% and 1.00%. These short samples test the missing-device path directly. The [six-pair comparison](sender-soak.md) uses the uninstrumented release with synthetic loopback activity.

### Latency before the additional collision check

**Measured on the same host.** The latency build ran one five-second interval at each rate in a single private Xvfb session with a synthetic keyboard and a loopback 5.0.6 receiver. Each pair is one press and release. Latency starts just before the FIFO write and ends after the receiver unmasks the frame. CPU is sender time as a percentage of one logical core. Each interval presented five frames. The watch and its original descriptor both closed on unplug while the session stayed connected.

| Pairs/s | Pairs received | CPU | Median ms | p95 ms | Maximum ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 0.60% | — | — | — |
| 10 | 50 | 0.80% | 0.138 | 0.154 | 0.172 |
| 100 | 500 | 0.80% | 0.059 | 0.084 | 3.062 |

The [earlier event-driven fixture](active-cpu.md) measured 1.00% CPU and 0.108 ms p95 at 100 pairs/s in one five-second interval. The earlier fixture injected a FIFO into loopback mode. This one uses the live code path with private device roots. The two short trials do not establish a change in latency. Neither measures hardware or OBS.

### Other checks on the corrected release

**Measured.** The regular and release builds were byte-identical. The private Xvfb demo passed. A separate review read local metadata and showed three keyboard and three pointer choices without authorizing capture. In the synthetic retry suite the independent receiver verified 17, 18 and 17 masked binary frames for Windows x64 profiles 5.0.6, 5.1.0 and 5.1.1–5.1.3, respectively. Each profile passed pong and close checks. The separate countdown test canceled once before connecting, then connected 5.02 seconds after approval, received 300 binary frames and closed 30.00 seconds later. It stayed off for the next 2.5 seconds. A virtual KWin run without X11 verified that the release acknowledged configuration, attached a Wayland buffer and committed that surface.

**Build note.** The sibling Plasma source changed during testing. The fixture's checksum check rejected its changed selection source. The disposable build now reuses the main build's verified snapshot and verifies its own copy against the same manifest. The staged manifest and dependency version are unchanged. A fresh workspace still needs the matching source. No live hardware events or actual OBS frames were verified.
