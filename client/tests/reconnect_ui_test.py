# SPDX-License-Identifier: GPL-3.0-only
"""Private GUI + production WebSocket core, with a compiled no-input capture stub.
Usage: python3 client/tests/reconnect_ui_test.py GUI SENDER_LIFECYCLE_STUB
No real input capture, permissions, or connection to the configured OBS PC.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

exe=Path(sys.argv[1]).resolve(strict=True)
stub=Path(sys.argv[2]).resolve(strict=True)
preview=exe.parent/'previews';preview.mkdir(exist_ok=True)

class Receiver:
    def __init__(self,port=0):
        self.listener=socket.socket();self.listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        self.listener.bind(('127.0.0.1',port));self.listener.listen(4);self.listener.settimeout(.1)
        self.port=self.listener.getsockname()[1];self.stop=threading.Event();self.connected=threading.Event();self.errors=[]
        self.thread=threading.Thread(target=self.serve);self.thread.start()
    def serve(self):
        try:
            while not self.stop.is_set():
                try:stream,_=self.listener.accept()
                except socket.timeout:continue
                with stream:
                    stream.settimeout(.1);request=b'';deadline=time.monotonic()+2
                    while b'\r\n\r\n' not in request and not self.stop.is_set() and time.monotonic()<deadline:
                        try:chunk=stream.recv(4096)
                        except socket.timeout:continue
                        if not chunk:break
                        request+=chunk
                        assert len(request)<16384
                    if self.stop.is_set():break
                    key=next(line.split(b':',1)[1].strip() for line in request.split(b'\r\n') if line.lower().startswith(b'sec-websocket-key:'))
                    accept=base64.b64encode(hashlib.sha1(key+b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest())
                    stream.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: '+accept+b'\r\n\r\n')
                    self.connected.set()
                    while not self.stop.is_set():
                        try:
                            if not stream.recv(4096):break
                        except socket.timeout:pass
        except BaseException as error:self.errors.append(repr(error))
        finally:self.listener.close()
    def close(self):
        self.stop.set();self.thread.join(timeout=3)
        assert not self.thread.is_alive(), 'Receiver did not close'
        assert not self.errors,self.errors

with tempfile.TemporaryDirectory(prefix='input-overlay-reconnect-') as folder:
    folder=Path(folder)
    for name in ('runtime','config','cache','bin'):(folder/name).mkdir(mode=0o700)
    # The GUI resolves its sender beside its executable. Copy into this test's
    # directory, never replace the owner's real sender. Metadata is synthetic;
    # only the compiled stub can run after its connection succeeds.
    shutil.copy2(exe,folder/'bin/input-overlay-sender')
    wrapper=folder/'bin/io_client'
    wrapper.write_text('#!/usr/bin/python3\nimport os,sys\nif "--list-devices" in sys.argv:\n print("info: /dev/input/event999 [keyboard] readable: synthetic")\n sys.exit(0)\nos.execv('+repr(str(stub))+',[ '+repr(str(stub))+']+sys.argv[1:])\n')
    wrapper.chmod(0o700)
    env=dict(os.environ,XDG_RUNTIME_DIR=str(folder/'runtime'),XDG_CONFIG_HOME=str(folder/'config'),XDG_CACHE_HOME=str(folder/'cache'),LIBGL_ALWAYS_SOFTWARE='1')
    env.pop('WAYLAND_DISPLAY',None)
    path=folder/'runtime/input-overlay-sender-control.sock'
    with (preview/'reconnect-ui.log').open('w') as log:
        process=subprocess.Popen(['xvfb-run','-a','-s','-screen 0 1100x1000x24',str(folder/'bin/input-overlay-sender'),'--show'],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        receiver=None
        def rpc(op,**fields):
            with socket.socket(socket.AF_UNIX) as stream:
                stream.settimeout(6);stream.connect(str(path));stream.sendall(json.dumps(dict(id=8,op=op,**fields)).encode()+b'\n');data=b''
                while not data.endswith(b'\n'):
                    chunk=stream.recv(65536);assert chunk,'GUI closed';data+=chunk
            result=json.loads(data)['result'];assert result['ok'],result
            return result['value']
        def tray_property(name):
            pid=rpc('state')['pid']
            return subprocess.check_output(['gdbus','call','--session','--dest',f'org.kde.StatusNotifierItem-{pid}-1','--object-path','/StatusNotifierItem','--method','org.freedesktop.DBus.Properties.Get','org.kde.StatusNotifierItem',name],stderr=subprocess.DEVNULL)
        def screenshot(name):
            from PIL import Image
            shot=rpc('screenshot');Image.open(shot['path']).save(preview/name);Path(shot['path']).unlink()
        def until(predicate,seconds=10):
            end=time.monotonic()+seconds
            while time.monotonic()<end:
                state=rpc('state')
                if predicate(state):return state
                time.sleep(.05)
            raise AssertionError(state)
        try:
            end=time.monotonic()+12
            while not path.exists() and process.poll() is None and time.monotonic()<end:time.sleep(.05)
            assert path.exists(),'GUI did not open control socket'
            until(lambda s:s['window_open'] and s['tray_available'])
            off_icon=tray_property('IconPixmap')
            receiver=Receiver();port=receiver.port
            settings=dict(rpc('settings'),host='127.0.0.1',port=str(port),name='synthetic-reconnect')
            rpc('settings.set',settings=settings)
            rpc('click',target='connect')
            state=until(lambda s:s['sender']['phase']=='connected')
            first=state['sender']['sender_pid'];assert first and receiver.connected.wait(1)
            until(lambda s:s['status_icon']['state']=='connected')
            time.sleep(.3)
            connected_icon=tray_property('IconPixmap')
            assert connected_icon!=off_icon,'Tray icon did not turn green'
            assert b'Connected to OBS' in tray_property('ToolTip')
            screenshot('compact-connected.png')
            for cycle in range(2):
                receiver.close();receiver=None
                until(lambda s:s['sender']['phase']=='reconnecting')
                assert not Path('/proc',str(first)).exists(),'Disconnected core remains'
                if cycle==0:
                    # Remain closed across multiple failed attempts; no capture
                    # stub starts while the receiver is offline.
                    rpc('click',target='close-window');time.sleep(4.5)
                    until(lambda s:s['sender']['phase']=='reconnecting' and not s['window_open'])
                    rpc('tray.activate');until(lambda s:s['window_open'])
                    components=rpc('components')['controls']
                    assert any(c['id']=='connect' and c['disabled'] is not True for c in components)
                    waiting_icon=tray_property('IconPixmap')
                    assert waiting_icon!=connected_icon and waiting_icon!=off_icon,'Tray icon did not change for reconnect'
                    assert b'Waiting for OBS' in tray_property('ToolTip')
                    screenshot('waiting-for-obs.png')
                receiver=Receiver(port)
                state=until(lambda s:s['sender']['phase']=='connected')
                assert state['sender']['sender_pid']!=first
                first=state['sender']['sender_pid'];assert receiver.connected.wait(1)
            receiver.close();receiver=None
            until(lambda s:s['sender']['phase']=='reconnecting')
            rpc('click',target='connect') # Turn off while waiting.
            until(lambda s:s['sender']['phase']=='disconnected')
            receiver=Receiver(port)
            time.sleep(2.5)
            assert not receiver.connected.is_set(),'Turn off allowed a late reconnect'
            assert rpc('state')['sender']['sender_pid'] is None
            rpc('click',target='connect')
            until(lambda s:s['sender']['phase']=='connected')
            receiver.close();receiver=None
            until(lambda s:s['sender']['phase']=='reconnecting')
            rpc('quit');assert process.wait(timeout=6)==0
            receiver=Receiver(port);time.sleep(2.5)
            assert not receiver.connected.is_set(),'Quit allowed a late reconnect'
            assert not path.exists()
            print('Private reconnect GUI test passed: production WebSocket disconnect/reopen twice, repeated offline attempts, close-to-tray, tray reopen, enabled Turn off, cancellation, manual restart and Quit. Compiled capture stub only; no input or permissions.')
        finally:
            if receiver:receiver.close()
            if process.poll() is None:
                os.killpg(process.pid,signal.SIGTERM)
                try:process.wait(timeout=3)
                except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=3)
