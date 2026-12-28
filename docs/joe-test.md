# Joe’s Blood overlay check

Quit older builds from the tray and stop any other sender. Use your own OBS PC on a trusted LAN. Input is unencrypted. Disconnect before typing anything private.

```bash
"$HOME/.local/bin/input-overlay"
```

1. Verify the OBS PC address. Enter it if blank. The app should start disconnected. For the same destination, check **Details** for your old sending PC name and plugin version. Use **Back** to return.
2. Click **Connect**, check the devices on first use, then click **Connect** on that review. Leave existing OBS source names alone. Test W, Shift, mouse movement and clicks. If nothing responds, check the counters in **Details**. If they stay at zero, verify the selected devices and read access. If they increase, check the plugin version on the receiving PC and that **Properties → Input source** lists your original sending PC. Refresh that list if needed. The sender cannot see the OBS render.
3. Click **Disconnect**. Check that OBS stops reacting. With the same setup, click **Connect** once. Check that input resumes without another dialog. Disconnect again. **Settings → Forget devices** should bring back review on the next connection.

## If the mouse works but the keyboard pauses

1. During an approved session, open **Details → Diagnostics → Devices**. Check **In use** next to the intended keyboard. To change the selection, disconnect, choose **Settings → Forget devices**, then **Cancel** and **Connect** to review devices again.
2. On **Activity**, wait for **Sending input** after OBS restarts. Hold W for a second, release it, then allow a second for the counters to update. Expect **Read** and **Written** each to rise by two. Check the overlay during the hold.
3. If **Read** stays flat, check the selected device and access. A rise in **Filtered** indicates a key outside the current scope or map. If **Written** rises but the overlay stays dark, check the OBS keyboard source's **Input source** and preset. A local write cannot prove delivery or rendering. Report only counter changes and status, never typed content.

## Optional timed check

Use the **Test 30 s** button for this check. It uses your existing read access. It never installs anything or grants permissions. Traffic is unencrypted and unauthenticated. Use only your own OBS PC on a trusted LAN. Avoid passwords and other private input until the sender is disconnected.

1. Stop other senders. On the OBS PC, check the operating system, exact Input Overlay plugin version and remote WebSocket port. The supported targets for this check are Windows x64 with **5.0.6**, **5.1.0** or **5.1.1–5.1.3**. Enable remote input and open your overlay scene. Turn off center-based mouse motion for a relative mouse.
2. On the gaming PC open **Settings**. Enter the receiver address, actual port and matching plugin version if needed. Choose **Apply**.
3. Open **Details**, enable the intended inputs and choose **Review devices**.
4. On **Review devices**, check the destination. Click the keyboard or mouse name, filter by name or event number, and select the intended row. Escape cancels a search. If a device is missing, reconnect it and choose **Refresh**, then select it again. Leave **Full keyboard for this session** unchecked for the first test. Click **Test 30 s**. Check the destination again in the warning and choose **Start test**. Escape returns to review. **Send input** and its confirmation start an open-ended session. The timed test waits five seconds before connecting. **Cancel test**, **Stop test** or closing the window stops it early.
5. In the OBS source's **Properties → Input source**, select the matching name once connected. Refresh the list if needed. Focus a native Wayland game on the gaming PC. Tap W, hold and release Shift, move the mouse, click its buttons and scroll both ways. Watch OBS for corresponding movement, press and release with no stuck controls or noticeable delay.
6. Expect **Test ended. Disconnected.** after the countdown and test window. The deadline includes retries and time spent waiting for hardware. Verify a new tap no longer changes OBS. Repeat the bounded test if selecting the source used up the window.

## Tray, permissions and recovery

- Before sending, open **Details → Diagnostics → Devices**. Check the full names and event numbers. Reconnect a detachable device and choose **Refresh**. If **No read access** appears, see **Permissions**. Leave the system unchanged and report the affected device category. Return with **Back**. Recheck access when reviewing the connection.
- With a KDE tray icon available and the dashboard disconnected, close the window. Expect the icon to remain. Show the window from the icon. Choose **Connect…** in the tray and confirm that setup or review opens without starting a session. Cancel to return. Without a host, close should exit and you can relaunch with the same command.
- During the timed check, open **Diagnostics → Activity**. Verify counts change and history contains only status messages. Choose **Clear history**. The timer should keep running. **Disconnect** there or in the tray must stop input. A timed run should have no **Hide to tray** action.
- Only if you choose an open-ended test on the trusted receiver, review and approve **Send input**, then choose **Hide to tray**. Check that a harmless tap still reaches OBS. Show the window and verify the destination. Hide again and choose **Disconnect** in the tray. Confirm the next tap has no effect on OBS. Choose **Quit** before starting another instance. Report if the icon or window fails to return. Closing a visible active session should always stop it.

## Full keyboard and search

1. In **Review devices**, search for a distinctive part of the name. Press Down, then Escape. Confirm your original choice is unchanged. Reopen the list and select the correct event number. If the hardware changes during search, choose **Refresh** and verify both choices again.
2. In the default game scope, test a position outside the game set such as B. It should stay dark in OBS. Stop that test. For a new timed run, check **Full keyboard for this session** and read the warning. Use only dummy input. The physical positions can disclose typing even without typed-character events.
3. With a matching OBS layout and a safe empty target, try a letter outside the game set, a digit, punctuation, function key and keypad position. Hold two keys, release one, then release the other. Each indicator should clear independently. Skip shortcuts that would trigger system actions.
4. If you already use two keyboard layouts, repeat a physical key that changes meaning between them. Expect the same physical indicator in OBS. Do not change system settings just for this test.
5. Stop while a non-game key is held. Expect the control to clear. Reopen review and verify the full-keyboard option is off. Report the receiver version, scope and visible result without sending typed content.

## Unplug and replug

Use another **Test 30 s** run with both devices enabled. Use only detachable devices and keep a way to stop. A waiting device may resume automatically until the test ends.

1. Hold Shift and unplug the keyboard. Release Shift while unplugged. Expect Shift to clear in OBS, **Sending mouse only** in Blood and continued pointer and button activity in OBS.
2. Reconnect the same keyboard. If Blood recognizes it, tap W after the next device check. Expect a fresh press and release on OBS. If it says **Review required**, choose **Stop and review**. Check the name and event number, use **Refresh** if needed, select the returning device, then choose **Test 30 s** and **Start test** again. A device without a reliable ID requires this step.
3. In another timed run, unplug the mouse with a button held. Expect the button to clear, **Sending keyboard only** and continued keyboard responses. Replug and check motion and clicks again.
4. If a same-name spare is available, swap it in during a timed run. The spare alone should produce no input before fresh approval. Stop immediately if the wrong device sends. With both attached, check that the picker distinguishes their event numbers. Skip this step if you cannot identify the devices safely.

**What to report.** Tell Rio the receiver version, profile, visible lag, wheel direction, which controls lit and released, and whether each device resumed automatically or needed review. Check that the receiver, profile and input switches stayed set after stopping. If **Access denied** appears, stop and report that status without changing permissions. No key logs or serial numbers are needed. Local counters alone cannot confirm OBS rendering.
