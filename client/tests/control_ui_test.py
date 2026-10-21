# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in private-Xvfb test of the real GUI's dev socket and tray actions.
Only --demo runs. No input streams, receiver connections or permissions.
Usage: python3 client/tests/control_ui_test.py /absolute/path/input-overlay-sender
"""
import json
import os
from pathlib import Path
import signal
import shutil
import socket
import subprocess
import sys
import tempfile
import time

exe = Path(sys.argv[1]).resolve(strict=True)
if len(sys.argv)>2 and sys.argv[2]=='--composited-session':
    # This branch runs only inside our Xvfb display and private session bus.
    compositor=subprocess.Popen(['kwin_x11','--replace','--no-kactivities'],stdout=sys.stdout,stderr=sys.stderr)
    try:
        time.sleep(1)
        assert compositor.poll() is None, 'Private compositor failed to start'
        raise SystemExit(subprocess.call([str(exe),'--demo','--show']))
    finally:
        compositor.terminate()
        try: compositor.wait(timeout=3)
        except subprocess.TimeoutExpired:
            compositor.kill();compositor.wait(timeout=3)
preview = exe.parent / 'previews'
preview.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='input-overlay-control-ui-') as folder:
    folder = Path(folder)
    for name in ('runtime', 'config', 'cache'):
        (folder / name).mkdir(mode=0o700)
    # No service activation: private UI tests must not start desktop portals,
    # document mounts or unrelated apps from system D-Bus service files.
    bus_config=folder/'bus.conf'
    bus_config.write_text('<busconfig><type>session</type><listen>unix:tmpdir='+str(folder/'runtime')+'</listen><auth>EXTERNAL</auth><policy context="default"><allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/></policy></busconfig>')
    path = folder / 'runtime/input-overlay-sender-demo-control.sock'
    env = dict(os.environ, XDG_RUNTIME_DIR=str(folder / 'runtime'),
               XDG_CONFIG_HOME=str(folder / 'config'), XDG_CACHE_HOME=str(folder / 'cache'),
               LIBGL_ALWAYS_SOFTWARE='1')
    env.pop('WAYLAND_DISPLAY', None)
    with (preview / 'control-ui.log').open('w') as log:
        composited=bool(shutil.which('kwin_x11'))
        command=['xvfb-run','-a','-s','-screen 0 1100x1000x24']
        command+=['dbus-run-session','--config-file',str(bus_config),'--',sys.executable,str(Path(__file__).resolve()),str(exe),'--composited-session'] if composited else [str(exe),'--demo','--show']
        process = subprocess.Popen(command, env=env, stdout=log,
                                   stderr=subprocess.STDOUT, start_new_session=True)

        def rpc(op, expect_ok=True, **fields):
            with socket.socket(socket.AF_UNIX) as stream:
                stream.settimeout(6)
                stream.connect(str(path))
                stream.sendall(json.dumps(dict(id=17, op=op, **fields)).encode() + b'\n')
                data = bytearray()
                while not data.endswith(b'\n'):
                    chunk = stream.recv(65536)
                    assert chunk, 'App closed without replying'
                    data.extend(chunk)
                response = json.loads(data)
            assert response['id'] == 17, response
            result = response['result']
            assert result['ok'] == expect_ok, result
            if op in ('click','tab','resize','show','tray.activate'):
                time.sleep(.15)  # Native configure/present follows UI dispatch.
            return result.get('value') if expect_ok else result['error']

        def until(predicate):
            end = time.monotonic() + 6
            while time.monotonic() < end:
                state = rpc('state')
                if predicate(state):
                    return state
                time.sleep(.05)
            raise AssertionError(state)

        try:
            end = time.monotonic() + 12
            while not path.exists() and process.poll() is None and time.monotonic() < end:
                time.sleep(.05)
            assert path.exists(), 'Control socket not created'
            assert path.stat().st_mode & 0o777 == 0o600
            state = until(lambda s: s['window_open'])
            assert state['demo'] and state['sender']['phase'] == 'disconnected'
            assert state['sender']['sender_pid'] is None and not state['capture_contents_available']
            fresh = rpc('settings')
            assert fresh['host']=='' and fresh['protocol']=='legacy'
            rpc('click',target='connect')
            until(lambda s:s['tab']==1 and s['sender']['phase']=='disconnected')
            original=dict(fresh,host='127.0.0.1')
            rpc('settings.set',settings=original)
            rpc('tab',index=0)
            state=rpc('state')
            changed = dict(original, name='synthetic-demo')
            rpc('settings.set', settings=changed)
            assert rpc('settings')['name'] == 'synthetic-demo'
            rpc('settings.set', settings=original)
            from PIL import Image
            def screenshot(name):
                time.sleep(.2)  # Let the compositor present a page/size transition.
                shot=rpc('screenshot');Image.open(shot['path']).save(preview/name);Path(shot['path']).unlink()
            assert state['status_icon']['state']=='off'
            assert state['window_size']==dict(width=440.0,height=280.0),state['window_size']
            if composited:
                assert state['window_frame']==dict(client_decorated=True,inset=20.0),state['window_frame']
            controls={c['id'] for c in rpc('components')['controls']}
            assert controls=={'connect','tab-1','tab-3','quit','minimize-window','close-window'},controls
            screenshot('compact-off.png')
            rpc('click',target='tab-1')
            until(lambda s:s['tab']==1)
            rpc('click',target='protocol-current');rpc('click',target='save')
            until(lambda s:s['tab']==0 and s['settings']['protocol']=='current' and s['test']['phase']=='ready')
            rpc('click',target='tab-1')
            rpc('click',target='protocol-legacy');rpc('click',target='save')
            until(lambda s:s['tab']==0 and s['settings']['protocol']=='legacy' and s['test']['phase']=='ready')
            rpc('click',target='tab-1')
            screenshot('receiver-versions.png')
            # Cancel an unsaved protocol edit and verify it is discarded.
            rpc('click',target='protocol-current');rpc('click',target='cancel-settings')
            assert rpc('settings')['protocol']=='legacy'
            rpc('click',target='connect')
            until(lambda s:s['sender']['phase']=='capturing' and s['status_icon']['state']=='demo')
            screenshot('compact-demo.png')
            # The custom close button preserves a live sender in the tray.
            # With no tray host it minimizes instead of hiding the only controls.
            available=rpc('state')['tray_available']
            rpc('click',target='close-window')
            if available:
                until(lambda s:not s['window_open'] and s['sender']['phase']=='capturing')
            else:
                assert rpc('state')['sender']['phase']=='capturing'
            rpc('show')
            until(lambda s:s['window_open'])
            rpc('click',target='minimize-window')
            assert rpc('state')['sender']['phase']=='capturing'
            rpc('show')
            rpc('settings.set',expect_ok=False,settings=changed)
            rpc('click',target='tab-1');rpc('click',target='advanced')
            rpc('click',expect_ok=False,target='keyboard')
            rpc('click',expect_ok=False,target='protocol-current')
            if rpc('state')['tray_available']:
                rpc('hide')
                until(lambda s: not s['window_open'] and s['sender']['phase'] == 'capturing')
            rpc('tray.activate')
            until(lambda s: s['window_open'])
            rpc('tab',index=0)
            rpc('tray.toggle')
            until(lambda s: s['sender']['phase'] == 'disconnected')
            rpc('click', target='tab-3')
            until(lambda s: s['tab'] == 3)
            assert rpc('logs')['logs']
            rpc('devices')
            rpc('resize', width=480, height=400)
            shot = rpc('screenshot')
            from PIL import Image
            Image.open(shot['path']).save(preview / 'control-console.png')
            rpc('quit')
            assert process.wait(timeout=6) == 0
            assert not path.exists(), 'Socket was not cleaned up'
            assert not (folder / 'config/input-overlay-sender/settings.json').exists()
            print('Private GUI control test passed: client frame, settings, named clicks, disabled controls, demo on/off, custom minimize/close, tray actions, console, screenshot, quit and socket cleanup. No real input/network/permission actions.')
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=3)
