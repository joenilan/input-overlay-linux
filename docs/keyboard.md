# Keyboard coverage and searchable review

## Scope and privacy

**Game controls** remain the default. **Full keyboard for this session** opts in to the other supported positions at review. The warning requires a separate confirmation. The sender never persists the expanded scope, device choice or consent. Stop, test expiry, leaving review and **Stop and review** clear the expanded scope. A network retry within the same approved session preserves it.

The sender reads Linux EV_KEY positions from the reviewed device. It does no character conversion, text input or key logging. Raw positions and timing can still disclose what someone typed. Use a trusted LAN and stop before entering private information. The [physical and OBS checklist](joe-test.md) covers both scopes.

## Reference and held state

**Measured by local comparison.** The [map](../blood/app/keymap.blood) lists every Linux position with its three receiver constants. Each row matched the output of the original C++ functions compiled from the `linux-sender` working files at HEAD `5ad7088`, including the untracked modern header. The reference recognizes 143 Linux positions. The game subset uses 19.

| Windows x64 receiver | Distinct transmitted positions | Reference behavior |
| --- | ---: | --- |
| 5.0.6 | 143 | Legacy scan codes including the extended prefixes |
| 5.1.0 | 143 | Bundled virtual key constants |
| 5.1.1–5.1.3 | 142 | Modern constants. No equivalent exists for Wake, so both encoders skip it. |

The event retains its Linux raw code in every profile. Raw positions stay distinct even where layouts change the symbol printed or typed. The map covers both Meta keys, navigation, keypad, browser, media, Japanese positions and the remaining standard keys in the reference. A change of desktop keymap never participates in matching.

The sender tracks each held position independently. It suppresses autorepeat, duplicate down events and releases without a corresponding press. Its modifier mask includes distinct left and right Shift, Control, Meta and Alt bits, followed by the five pointer buttons. Stop releases every transmitted hold even after the model clears the expanded scope. Device loss releases just the missing channel. Multiple simultaneous keyboards or pointers are still outside this implementation.

| Local reference file in client/src | SHA-256 |
| --- | --- |
| evdev_translate.cpp | `e4e3ebe7f9a1f4ce18cb4adb3a6688001133dc54dd5482ecb6d2b4e4e4ca47b8` |
| modern_keycodes.hpp | `9fc7cf9182dc9bd1c01a7c7a1ac2741e7c50e30830079efb2518591695b5e895` |
| event_packet.hpp | `89ff9a25120f3dd2306ccdc46236380b7e9d5d5b79dabe5d50f62ab9767680f6` |

## Plasma snapshot review

**Measured by source and SHA-256 comparison.** The local Plasma UI workspace still declares version 0.2.0 for Blood 0.0.23. The package manifest, activity and forms files matched the previous snapshot. The changes to controls cover wrapped text, switch and checkbox alignment and focus styling. The selection changes add indexed filtering, bounded results, focus and wheel navigation, and adjust the confirmation layout. There are no new dependencies, capabilities, native entry points or device access in these changes. The [reviewed hashes](../blood/plasma.sha256) cover the entire local package. No sibling files were written. The launcher still checks the exact file list and contents. A clean workspace requires a matching local source.

| File | Previous SHA-256 | Adopted SHA-256 |
| --- | --- | --- |
| controls.blood | `7cdc64fc9dce915d35c2b054e7240c6893cf4ee659d16ef13ca64b1c3e6879d8` | `63659c49588f13d930221cff1a1faaf7e2df2f0bb9f875ebafd9230f149ddba4` |
| selection.blood | `47e3f11cebb9998582e6302ed625b52b96fbcd97521f581e5949a34f37d2e678` | `71a9afa24c0b09207875e71cfee19d26419dfb34f74c9484190dc0da03b19792` |

**Historical snapshot.** For current bootstrap instructions see [local dependencies](../blood/README.md#local-dependencies).

The Plasma selector searches full device names and event suffixes. It shows up to four results at a time. Arrows and paging move focus. Tab moves to the first visible row. Shift+Tab returns to the filter without clearing its query. Enter selects and Escape returns to the previous choice. The overlay builds the search from a frozen inventory. Refresh closes the list, discards its query and advances the inventory revision. Stale messages cannot commit an index into a new list. A vanished selection requires a new choice. Each actual open still passes the [identity checks](hotplug.md).

## Reproduction

Run these from the Blood workspace. The scripts acquire the shared lock for builds and private runs. No live devices are used by these fixtures.

```bash
cd $HOME/git/input-overlay-blood/blood
tests/hotplug.sh --keyboard
tests/hotplug.sh
```

The [C++ comparison helper](../blood/tests/key_reference.cpp) links only the translator and packet encoder. The [keyboard fixture](../blood/tests/keyboard.py) uses isolated settings, synthetic FIFOs and a private Xvfb window. It selects the intended device among duplicate names and opts in through the UI. For each profile it exercises all 768 EV_KEY codes, including unsupported codes, duplicate transitions and repeats. It compares the concatenated WebSocket records against the C++ bytes. The only normalized fields are the local clock timestamps on startup and unplug. Synthetic input timestamps are compared directly. Device input and expected packets stay in memory.

## Measured on the reviewed build, 2026-12-26

Blood 0.0.23 and Plasma UI 0.2.0 on Fedora x86-64 passed both type checks, both lints and 39 of 39 Blood tests. The normal and release executables had identical bytes. The release SHA-256 was `52d32bf27d8369af91eb940e93872aeb2f706b3d2eb1c9abd05e4f3a3bec6e21`.

**Measured with the synthetic device build.** Each comparison ran once, with five phases per position. The phases were neutral startup, simultaneous holds, reverse-order releases, new holds and releases on unplug. Masks, event types, raw positions, receiver constants, padding and synthetic timestamps matched the reference.

| Receiver | Positions | Expected records | Matched records |
| --- | ---: | ---: | ---: |
| 5.0.6 | 143 | 715 | 715 |
| 5.1.0 | 143 | 715 | 715 |
| 5.1.1–5.1.3 | 142 | 710 | 710 |
| Total | 428 across profiles | 2,140 | 2,140 |

The private test used six synthetic candidates including two with the same name. It verified that only the selected device and its descriptor watch opened. The focused search tests covered UTF-8 names, a 12-result list, Tab, Shift+Tab, keyboard navigation, Escape and an inventory change during filtering. Both palettes passed. The original review used selection SHA-256 `b1331850f316a5a8b00542f3035c8fbae552eddd28b5b686594fb82829374dec`. A subsequent Plasma change moved the wheel target to the panel and returned focus to the filter with Shift+Tab. The sender now preserves the active search on that focus request. All eight Xvfb captures were byte-identical across those two snapshots.

**Measured on the final release and private fixtures.** The Xvfb demo and metadata-only review passed. After a forced retry, the synthetic receiver checked 17, 18 and 17 masked frames for the three profiles in order, plus pong and close. A timed run canceled once before connecting, then connected 5.01 seconds after approval, received 300 binary frames and closed after 30.00 seconds. It stayed off during the next 2.5 seconds. Virtual KWin with X11 unavailable acknowledged configuration and the app attached and committed a Wayland buffer on the same surface.

The private recovery suite passed after a device swap during filtering, an explicit refresh and selection, duplicate identifiers, permission denial, both devices disappearing, and a review-to-open swap. The sender used 0.60% of one core with a denied keyboard and an idle mouse, then 1.40% at 100 synthetic mouse pairs per second with access still denied. Both are single five-second samples in the recovery build. The earlier selector snapshot measured 0.80% and 1.00% under those conditions. Neither is the paired loopback benchmark.

**Private Xvfb captures.** The keyboard test produces light and dark search, review and warning images under `blood/build/keyboard/` with synthetic device data.

**Unverified.** The fixture establishes packet compatibility on the synthetic path. Physical evdev delivery, keyboard layout changes on a real desktop, OBS rendering and end-to-end latency still require [Joe's live test](joe-test.md). The [soak](sender-soak.md) measures the normal release in a separate workload.
