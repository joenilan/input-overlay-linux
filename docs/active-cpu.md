# Active CPU and input latency

**Measured locally on 2026-12-26.** The old release used 56.74% of a core in the six-pair [sender soak](sender-soak.md), compared with 4.33% for the original GUI plus sender. The experiments below isolate the Blood implementation. The paired soak uses uninstrumented executables and a different workload.

## Predictions before profiling

**Inferred from the original code.** A 5 ms `Cmds.after` dispatched an ordinary UI message. The [window driver](../blood/pkg/ui/window/run.blood) requests a draw after every such message. The chart and counters were sampled once per second. If redraw dominates, increasing the timer interval should lower CPU and worsen latency. Keeping the short wait and removing recurrent redraws should save substantially more CPU. Varying input frequency under the same timer should move CPU less than changing the draw policy.

## Method

**Measured configurations.** Blood 0.0.23 on Fedora x86-64 with a Ryzen 9 5900X, one test-owned window and a fresh home per private Xvfb launch. All runs held the shared Blood lock. Each variant used a disposable release build. The first six used Plasma UI 0.1.0 at `1771878`. The last used the [reviewed 0.2.0 files](../blood/plasma.sha256). The application's wire protocol was the 5.0.6 profile on localhost. Each build replaced the built-in loopback generator with a private FIFO carrying synthetic Linux input records. This exercised nonblocking reads, decoding, WebSocket writes and an independent masked-frame decoder. No physical device was read.

One launch per variant ran three consecutive five-second windows at 0, 10 and 100 press/release pairs per second. Counts were 0, 50 and 500 pairs respectively. The writer used an absolute clock independent of the UI. Pair latency starts immediately before the atomic write and ends after the receiver reads and unmasks the containing frame. Multiple pairs in a frame share an end time. The harness checks order, type and count. No input contents are logged.

CPU is sender process user and system ticks divided by elapsed monotonic time, expressed as a percentage of one core. Resolution is about 0.2 percentage points per window. Presentation counts measure calls to the Linux host's `blood_ui_present_frame` in that window. They include marker overhead and cannot establish how many frames reached a physical display. The display server, synthetic source and receiver are outside the process measurement.

- **Timer** retained the original UI callback and scheduling path. Only the requested timer interval changed. The display tick can delay callbacks beyond that interval.
- **Poll** removed the UI timer and serviced the same link after a fixed-timeout window poll. The UI remained open and interactive, with no periodic invalidation.
- **Force** used the same 5 ms poll as Poll and invalidated the scene every pass. This isolates rendering work within the same loop.
- **Watch** used one-shot read readiness and chart deadlines. Both the built-in generator and its deadline were disabled in the FIFO build. A preliminary fixture disabled only the producer. Its expired deadline forced nonblocking polls and produced 98.89–99.52% CPU in three windows. That invalid fixture is excluded. The application enables both halves in normal loopback mode.

## Controlled results

**Measured.** Each table cell gives CPU percentage followed by the count of presentation calls in that window. These short single-launch controls separate large effects. Use the paired results for the release comparison.

| Variant | No input | 10 pairs/s | 100 pairs/s |
| --- | ---: | ---: | ---: |
| Timer 5 ms | 57.15% / 558 | 55.33% / 558 | 54.75% / 560 |
| Timer 20 ms | 20.37% / 185 | 20.17% / 185 | 19.97% / 186 |
| Poll 5 ms | 0.20% / 0 | 0.40% / 0 | 0.40% / 0 |
| Poll 20 ms | 0.20% / 0 | 0.20% / 0 | 0.40% / 0 |
| Force 5 ms | 47.36% / 483 | 48.15% / 511 | 48.36% / 511 |
| Watch 0.1.0 | 0.40% / 5 | 0.60% / 5 | 1.00% / 5 |
| Watch 0.2.0 | 0.60% / 5 | 0.60% / 5 | 1.00% / 5 |

**Measured latency in milliseconds.** Each cell contains the median, nearest-rank 95th percentile and maximum. All expected synthetic pairs reached the receiver.

| Variant | 50 pairs at 10/s | 500 pairs at 100/s |
| --- | ---: | ---: |
| Timer 5 ms | 4.353 / 8.854 / 9.126 | 4.421 / 8.561 / 9.393 |
| Timer 20 ms | 12.050 / 26.486 / 27.655 | 14.108 / 25.766 / 29.319 |
| Poll 5 ms | 2.590 / 5.012 / 5.138 | 2.616 / 4.835 / 5.108 |
| Poll 20 ms | 9.080 / 20.043 / 20.476 | 10.449 / 19.239 / 25.026 |
| Force 5 ms | 5.640 / 9.475 / 9.658 | 4.592 / 9.443 / 10.172 |
| Watch 0.1.0 | 0.135 / 0.185 / 0.195 | 0.066 / 0.105 / 4.556 |
| Watch 0.2.0 | 0.125 / 0.158 / 0.186 | 0.071 / 0.108 / 2.348 |

**Inferred.** Rebuilding and presenting the UI dominated. The fixed 5 ms poll with no redraw used 0.40% under high activity. Forcing redraw in that same poll loop raised it to 48.36%. With zero input the old timer still submitted 558 frames. A longer timer reduced CPU, but pushed high-rate p95 to 25.766 ms. The experiment isolates the combined rendering path. It does not apportion the cost among layout, encoding, graphics driver and GPU.

## Change and limits

The [window](../blood/linux/main.blood) now dispatches UI events to the model and services the link outside UI callbacks. The [scheduler](../blood/app/schedule.blood) rearms Linux descriptor watches after servicing the socket and devices. It chooses the nearest deadline for synthetic activity, sampling, ping, retry, handshake or timed stop. Connects, queued writes and unavailable watches use a 5 ms fallback because the window API signals reads. Visible state changes invalidate the scene. Synthetic deadlines advance on the original schedule and skip missed slots. Stop, disconnect and error paths dispose of the watches and their duplicated descriptors.

**Measured before hotplug recovery.** The migrated FIFO fixture found both the input descriptor and the host's duplicate. Closing the last writer woke the sender and closed the connection. Both descriptors disappeared while the app window remained open.

The [current fixture](../blood/tests/latency.sh) builds and removes a temporary copy and acquires the lock internally. It replaces device roots and the file-type check in the copy, uses the normal live path with synthetic FIFOs and counts presentations. Unplugging now releases both device descriptors while the WebSocket stays connected. See the [recovery results](hotplug.md) for the current measurements. Run from the application directory.

```bash
cd $HOME/git/input-overlay-blood/blood
tests/latency.sh 5
```

This measures an instrumented, local Linux input path. Real hardware, a busy game, the LAN, OBS processing and end-to-end stream latency require [Joe's live test](joe-test.md).
