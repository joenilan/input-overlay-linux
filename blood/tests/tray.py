"""Disposable FIFO build. XTest and SNI operate on private displays and buses."""
import os
from pathlib import Path
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time

from hotplug import Device, PREFS, fixture_fds, receive
from tray_host import Host


def until(predicate):
    for _ in range(50):
        if predicate():
            return
        time.sleep(.08)
    raise AssertionError('Expected state was not reached')


def exercise(stage, out, home, server, host, theme):
    env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(home), XDG_CONFIG_HOME=str(home),
               XDG_DATA_HOME=str(home), XDG_CACHE_HOME=str(home), BLOOD_OVERLAY_MODE='live',
               BLOOD_OVERLAY_THEME=theme)
    prefs = home/'input-overlay-blood/receiver'
    prefs.parent.mkdir()
    prefs.write_text(PREFS)
    keys = Device(home, 7, 101, 'reviewed', label='Studio mechanical keyboard')
    mouse = Device(home, 8, 102, 'pointer', mouse=True, port=2, denied=True, label='Wireless precision mouse')
    window = stage/'window'
    p = subprocess.Popen([stage/'build/release'], cwd=home, env=env)

    def click(*args):
        subprocess.run([window,*map(str,args)], check=True)
        time.sleep(.24)

    def shot(name):
        time.sleep(.25)
        path = out/(theme+'-'+name+'.png')
        subprocess.run(['import', '-window', win, path], check=True)
        height = 344 if name in ('disconnected','after-edit','after-diagnostics','after-review','degraded','dashboard') else 376
        if name == 'settings':
            height = 292
        size = subprocess.check_output(['magick', 'identify', '-format', '%wx%h', path])
        assert size == f'460x{height}'.encode(), (name,size)
        if name in ('activity','permissions','sending'):
            x = 125 if name == 'permissions' else 203
            def pixel(y):
                return subprocess.check_output(['magick', path, '-format', f'%[hex:p{{{x},{y}}}]', 'info:'])
            assert pixel(71) == (b'00E5FF' if theme == 'dark' else b'006C79'), 'Missing active tab focus ring'

        # Compare the painted header, including the cached title and Diagnostics button.
        return subprocess.check_output(['magick', path, '-crop', '440x26+10+10', '+repage', '-format', '%#', 'info:'])

    def visible():
        return subprocess.check_output([window,'visible'], text=True).strip() == 'yes'

    def refs(dev):
        return fixture_fds(p.pid,dev.path)

    try:
        host.wait()
        time.sleep(.5)
        win = subprocess.check_output([window], text=True).strip()
        assert host.info('Id') == 'input-overlay-blood' and host.info('Menu') == '/Menu'
        assert 'Disconnected' in host.info('ToolTip')[3]
        assert host.labels() == {1:'Show Input Overlay',2:'Connect…',4:'Diagnostics',5:'Quit'}
        assert host.menu('AboutToShow','(i)',0) == (False,)
        assert len(host.menu('GetGroupProperties','(aias)',[2,4],[])[0]) == 2
        dim = host.info('IconPixmap')
        assert all(len(px)==w*h*4 and any(px) for w,h,px in dim)
        click('close')
        until(lambda: not visible())
        host.set_ready(False)
        until(visible)
        host.set_ready(True)
        time.sleep(.4)
        click('close')
        until(lambda: not visible())
        host.release()
        until(visible)
        host.claim()
        host.wait()
        print(theme, 'registration, icon, menu, host/watcher loss and restore passed', flush=True)
        click(350,66)  # Details
        dashboard = shot('disconnected')
        click(438,312)
        editing = shot('settings')
        assert editing != dashboard
        click(373,406)
        assert shot('after-edit') == dashboard
        click(332,33)
        assert shot('devices') not in (dashboard, editing)
        click(130,97)
        shot('permissions')
        click(211,97)
        shot('activity')
        click(352,405)
        shot('cleared')
        click(446,410)
        assert shot('after-diagnostics') == dashboard
        host.click(2)
        time.sleep(.3)
        host.click(2)  # A stale Connect must never bring up approval or send.
        assert shot('review') == editing
        click(33,262)
        click(433,407)
        shot('full-keyboard-warning')
        assert not refs(keys) and not refs(mouse)
        click('Escape')
        click(264,407)
        assert 'Disconnected' in host.info('ToolTip')[3]
        assert shot('after-review') == dashboard
        host.click(2)
        time.sleep(.3)
        click(433,407)
        click('Tab')
        click('Return')
        conn, _ = server.accept()
        with conn:
            events = queue.Queue()
            reader = threading.Thread(target=receive, args=(conn, events), daemon=True)
            reader.start()
            assert events.get(timeout=4)=='ready'
            until(lambda: refs(keys)==2)
            assert not refs(mouse)
            until(lambda: host.info('Status')=='NeedsAttention')
            assert host.info('AttentionIconPixmap') != dim and 'keyboard only' in host.info('ToolTip')[3]
            assert 3 in host.labels() and 2 not in host.labels()
            assert shot('degraded') == dashboard
            if theme == 'light':
                click(405,376)
                until(lambda: not visible())
                host.activate()
                until(visible)
                click(161,376)  # Stop and review, with a denied mouse.
                until(lambda: refs(keys)==refs(mouse)==0 and 'Confirm capture' in host.info('ToolTip')[3])
                reader.join(4)
                assert not reader.is_alive() and 'closed' in list(events.queue)
                assert shot('stopped-review') == editing
                click(264,407)
                assert 'Disconnected' in host.info('ToolTip')[3]
                host.set_ready(False)
                time.sleep(.3)
                click('close')
                assert p.wait(timeout=4)==0
                print(theme, 'degraded hide, restore, stop and review, no host fallback passed', flush=True)
                return
            host.click(4)
            shot('connected')
            mouse.path.chmod(0o600)  # Test FIFO only.
            click(380,411)
            until(lambda: refs(mouse)==2 and host.info('Status')=='Active')
            assert host.info('IconPixmap') != dim
            assert '127.0.0.1:16899' in host.info('ToolTip')[3]
            shot('refreshed')
            keys.write(1)
            assert events.get(timeout=3)==(4,1)
            time.sleep(1.2)
            click(211,97)
            shot('sending')
            click(446,410)
            shot('dashboard')
            click(405,376)
            until(lambda: not visible())
            host.activate()
            until(visible)
            click(405,376)
            until(lambda: not visible())
            keys.write(0)
            assert events.get(timeout=3)==(5,0)
            host.click(3)
            until(lambda: refs(keys)==refs(mouse)==0 and 2 in host.labels())
            reader.join(4)
            assert not reader.is_alive() and 'closed' in list(events.queue)
            assert not visible()
        host.click(1)
        until(visible)
        host.click(5)
        assert p.wait(timeout=4)==0
        print(theme, 'review, denied state, recovery, hidden streaming, activation, disconnect and quit passed', flush=True)
    finally:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=5)
        keys.close()
        mouse.close()
        assert prefs.read_text()==PREFS


if __name__ == '__main__':
    assert os.environ['PRIVATE_OVERLAY_TEST']=='1' and os.getuid()!=0
    host = Host()
    try:
        with socket.socket() as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(('127.0.0.1',16899))
            server.settimeout(5)
            server.listen()
            for theme in ('dark','light'):
                with tempfile.TemporaryDirectory() as tmp:
                    exercise(Path(sys.argv[1]),Path(sys.argv[2]),Path(tmp),server,host,theme)
    finally:
        host.stop()
