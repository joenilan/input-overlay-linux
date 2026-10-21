# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in private-Xvfb test of the real GUI's dev socket and tray actions.
Only --demo runs. No input streams, receiver connections or permissions.
Usage: python3 client/tests/control_ui_test.py /absolute/path/input-overlay-sender
"""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time

exe = Path(sys.argv[1]).resolve(strict=True)
preview = exe.parent / 'previews'
preview.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='input-overlay-control-ui-') as folder:
    folder = Path(folder)
    for name in ('runtime', 'config', 'cache'):
        (folder / name).mkdir(mode=0o700)
    path = folder / 'runtime/input-overlay-sender-demo-control.sock'
    env = dict(os.environ, XDG_RUNTIME_DIR=str(folder / 'runtime'),
               XDG_CONFIG_HOME=str(folder / 'config'), XDG_CACHE_HOME=str(folder / 'cache'),
               LIBGL_ALWAYS_SOFTWARE='1')
    env.pop('WAYLAND_DISPLAY', None)
    with (preview / 'control-ui.log').open('w') as log:
        process = subprocess.Popen(['xvfb-run', '-a', '-s', '-screen 0 1100x1000x24',
                                    str(exe), '--demo', '--show'], env=env, stdout=log,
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
                shot=rpc('screenshot');Image.open(shot['path']).save(preview/name);Path(shot['path']).unlink()
            assert state['status_icon']['state']=='off'
            assert state['window_size']==dict(width=400.0,height=240.0),state['window_size']
            controls={c['id'] for c in rpc('components')['controls']}
            assert controls=={'connect','tab-1','tab-3','quit'},controls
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
            rpc('settings.set',expect_ok=False,settings=changed)
            rpc('click',target='tab-1');rpc('click',target='advanced')
            rpc('click',expect_ok=False,target='keyboard')
            rpc('click',expect_ok=False,target='protocol-current')
            rpc('hide')
            until(lambda s: not s['window_open'] and s['sender']['phase'] == 'capturing')
            rpc('tray.activate')
            until(lambda s: s['window_open'])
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
            print('Private GUI control test passed: state, settings, named clicks, disabled controls, demo on/off, hide, tray reopen/toggle, console, screenshot, quit and socket cleanup. No real input/network/permission actions.')
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=3)
