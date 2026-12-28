"""First setup, compact reconnect and identity changes in the disposable FIFO build."""
import json
import os
from pathlib import Path
import queue
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager

from hotplug import Device, PREFS, fixture_fds, receive


def run(stage, out, home, server, theme):
    env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(home), XDG_CONFIG_HOME=str(home),
               XDG_DATA_HOME=str(home), XDG_CACHE_HOME=str(home), BLOOD_OVERLAY_MODE='live',
               BLOOD_OVERLAY_THEME=theme)
    legacy = home/'input-overlay-sender/settings.json'
    prefs = home/'input-overlay-blood/receiver'
    migrated = theme == 'light'
    name = b'desk-studio' if migrated else b'linux-gaming'
    expected = '127.0.0.1|16899|desk-studio|modern|both' if migrated else PREFS
    if migrated:
        # Same endpoint, old default PC name and a mismatched plugin format.
        prefs.parent.mkdir()
        prior = PREFS.replace('legacy', 'current')
        prefs.write_text(prior)
        legacy.parent.mkdir()
        old = json.dumps(dict(host='127.0.0.1', port='16899', name=name.decode(),
                              keyboard=True, mouse=True, protocol='modern', filter=''))
        legacy.write_text(old)
    reviewed = prefs.parent/'reviewed'
    keyboard = Device(home,7,101,'synthetic-keyboard',label='Desk keyboard')
    mouse = Device(home,8,102,'synthetic-mouse',mouse=True,port=2,label='Desk mouse')
    window = stage/'window'

    def click(*action):
        subprocess.run([window,*map(str,action)],check=True)
        time.sleep(.32)

    def shot(name, height=154):
        time.sleep(.28)
        dest = out/f'{theme}-{name}.png'
        subprocess.run(['import','-window',win,dest],check=True)
        size = subprocess.check_output(['magick','identify','-format','%wx%h',dest])
        assert size == f'460x{height}'.encode(), (name,size)

    def idle():
        assert not select.select([server],[],[],.25)[0], 'unexpected automatic connection'
        assert fixture_fds(p.pid,keyboard.path)==fixture_fds(p.pid,mouse.path)==0

    @contextmanager
    def launch():
        proc = subprocess.Popen([stage/'build/release'],cwd=home,env=env)
        try:
            time.sleep(1.6)
            yield proc,subprocess.check_output([window],text=True).strip()
            click('close')
            assert proc.wait(timeout=5)==0
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)

    def session(label):
        conn,_ = server.accept()
        with conn:
            events = queue.Queue()
            worker = threading.Thread(target=receive,args=(conn,events,name,migrated),daemon=True)
            worker.start()
            assert events.get(timeout=4)=='ready'
            keyboard.write(1,0)
            assert events.get(timeout=4)==(4,1)
            assert events.get(timeout=4)==(5,0)
            mouse.write(1,0)
            assert events.get(timeout=4)==(7,256)
            assert events.get(timeout=4)==(9 if migrated else 8,0)
            shot(label)
            click(230,300)
            worker.join(4)
            assert not worker.is_alive() and 'closed' in list(events.queue)
        idle()

    try:
        with launch() as (p,win):
            idle()
            shot('initial')
            if theme=='dark':
                click(226,150)
                click('127.0.0.1')
            click(230,300)
            shot('review',348)
            idle()
            assert not reviewed.exists()
            click(350,406)  # Cancel. No reviewed scope is saved.
            idle()
            shot('cancelled')
            if migrated:
                assert prefs.read_text() == prior
            assert not reviewed.exists()
            click(230,300)
            shot('second-review',348)
            idle()
            click(414,406)
            session('connected')
            if migrated:
                print('Original PC name and modern keyboard/mouse packet format verified over loopback.',flush=True)
            assert prefs.read_text() == expected + '|v2'
            assert len(reviewed.read_text())==196 and 'synthetic' not in reviewed.read_text()
            shot('ready')
            click(230,300)
            session('reconnected')
            print(theme,'first review, cancel, explicit connect, single-click reconnect and stop passed',flush=True)
        with launch() as (p,win):
            idle()
            click(230,300)
            session('after-restart')
            if theme=='light':
                click(278,66)
                click(72,408)  # Forget devices.
                assert reviewed.read_text()==''
                click(370,406)
            else:
                keyboard.unplug()
                keyboard = Device(home,7,105,'replacement',label='Desk keyboard')
            click(230,300)
            shot('needs-review',348)
            idle()
        if theme=='light':
            assert legacy.read_text()==old
        print(theme,'relaunch, no auto-send and', 'forget' if theme=='light' else 'replacement', 'passed',flush=True)
    finally:
        keyboard.close()
        mouse.close()


if __name__=='__main__':
    assert os.environ['PRIVATE_OVERLAY_TEST']=='1' and os.getuid()!=0
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        server.bind(('127.0.0.1',16899))
        server.listen()
        server.settimeout(4)
        for theme in ['dark','light']:
            with tempfile.TemporaryDirectory() as tmp:
                run(Path(sys.argv[1]),Path(sys.argv[2]),Path(tmp),server,theme)
