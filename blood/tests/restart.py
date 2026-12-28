"""Keep the sender running while a private OBS-style receiver restarts."""
import os
from pathlib import Path
import select
import socket
import struct
import subprocess
import sys
import tempfile
import time
import threading

from hotplug import Device, PREFS, fixture_fds
from receiver import frame, upgrade


def listen(port):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('127.0.0.1',port))
    s.listen()
    s.settimeout(6)
    return s


def read_packet(sock, stream):
    while True:
        op, payload = frame(stream)
        if op == 9:
            sock.sendall(bytes((138,len(payload))) + payload)
            continue
        assert op == 2 and payload[:64] == b'linux-gaming'.ljust(64, b'\0')
        assert (len(payload)-64) % 25 == 0 and set(payload[64::25]) == {0}
        return list(payload[77::25])


def pair(device, sock, stream, expected):
    before = time.monotonic()
    device.write(1,0)
    result = []
    while len(result) < 2:
        result.extend(read_packet(sock,stream))
    assert result == expected
    return (time.monotonic()-before)*1000


def sustained(keyboard, mouse, conn, stream):
    # Keep moving the pointer while alternating key presses and releases.
    # The receiver retains timing and type counts only, never input values.
    seconds, hz = 32, 125
    expected = seconds * 10
    emitted, observed, errors = [], [], []

    def consume():
        try:
            motions = 0
            while len(observed) < expected or motions < seconds*hz:
                for kind in read_packet(conn, stream):
                    if kind == 11:
                        motions += 1
                        continue
                    assert kind == (4 if len(observed) % 2 == 0 else 5)
                    observed.append(time.monotonic())
        except Exception as error:
            errors.append(error)

    reader = threading.Thread(target=consume, daemon=True)
    reader.start()
    motion = struct.pack('<qqHHi',1,0,2,0,1) + bytes(24)
    start = time.monotonic()
    for i in range(hz * seconds):
        time.sleep(max(0, start + i/hz - time.monotonic()))
        if i*10 >= len(emitted)*hz:
            emitted.append(time.monotonic())
            keyboard.write(len(emitted) % 2)
        assert os.write(mouse.fd,motion) == len(motion)
        if errors:
            raise errors[0]
    reader.join(2)
    assert not reader.is_alive() and not errors, errors
    assert len(observed) == len(emitted) == expected
    worst = max(end-begin for begin,end in zip(emitted,observed))
    print(f'after reconnect: {len(observed)}/{expected} keyboard transitions in {seconds}s '
          f'with {hz} Hz motion, slowest {worst*1000:.2f} ms',flush=True)
    assert worst < 1, 'keyboard stalled while mouse was active'


def test(stage, home, out):
    env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(home), XDG_CONFIG_HOME=str(home),
               XDG_DATA_HOME=str(home), XDG_CACHE_HOME=str(home), BLOOD_OVERLAY_MODE='live')
    server = listen(0)
    port = server.getsockname()[1]
    prefs = home/'input-overlay-blood/receiver'
    prefs.parent.mkdir()
    prefs.write_text(PREFS.replace('16899',str(port)).replace('legacy','modern'))
    keyboard = Device(home,7,101,'keyboard',label='Desk keyboard')
    mouse = Device(home,8,102,'mouse',mouse=True,port=2,label='Desk mouse')
    app = subprocess.Popen([stage/'build/release'],cwd=home,env=env)
    try:
        time.sleep(1.6)
        win = subprocess.check_output([stage/'window'],text=True).strip()

        def capture(label):
            time.sleep(.3)
            subprocess.run(['import','-window',win,out/f'restart-{label}.png'],check=True)

        def click(*args):
            subprocess.run([stage/'window',*map(str,args)],check=True)
        click(230,300)
        time.sleep(.45)
        click(414,406)
        ready = time.monotonic()
        for attempt, mode in enumerate(['initial','shutdown','reset','close-frame','port-down','keyboard-denied','restored']):
            if attempt:
                if mode == 'keyboard-denied':
                    keyboard.path.chmod(0)
                if mode == 'port-down':
                    time.sleep(2.2)
                server = listen(port)
                ready = time.monotonic()
            conn, _ = server.accept()
            with conn, conn.makefile('rb') as stream:
                conn.settimeout(3)
                upgrade(conn,stream)
                neutral = read_packet(conn,stream)
                assert neutral.count(5) == 19 and neutral.count(9) == 5
                delay = time.monotonic()-ready
                # The read fd exists before reset, the host may still be
                # attaching its duplicate watch when the receiver wakes.
                assert fixture_fds(app.pid,mouse.path) in (1,2)
                if mode == 'keyboard-denied':
                    assert fixture_fds(app.pid,keyboard.path)==0
                    pair(mouse,conn,stream,[7,9])
                    keyboard.path.chmod(0o600)
                    deadline=time.monotonic()+2
                    while fixture_fds(app.pid,keyboard.path)!=2:
                        assert time.monotonic() < deadline
                        time.sleep(.01)
                assert fixture_fds(app.pid,keyboard.path) in (1,2)
                k = pair(keyboard,conn,stream,[4,5])
                m = pair(mouse,conn,stream,[7,9])
                print(f'{mode} | listener to reset {delay:.3f} s | keyboard {k:.2f} ms | mouse {m:.2f} ms',flush=True)
                server.close()
                if mode == 'restored':
                    sustained(keyboard,mouse,conn,stream)
                    # An out-of-scope pair must increment only the read and
                    # filtered counts. No packet should be sent for that pair.
                    for value in (1,0):
                        raw = struct.pack('<qqHHi',1,0,1,48,value)
                        assert os.write(keyboard.fd,raw) == len(raw)
                    time.sleep(1.1)
                    click(350,66)
                    time.sleep(.3)
                    click(332,33)
                    capture('devices')
                    click(211,97)
                    capture('activity')
                    click(50,410)  # Disconnect directly from Diagnostics.
                    while True:
                        op, data = frame(stream)
                        if op == 8:
                            break
                        assert op == 9, 'unexpected data after filtered input'
                    break
                if mode == 'initial':
                    conn.shutdown(socket.SHUT_WR)
                if mode == 'shutdown':
                    conn.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0))
                if mode == 'reset':
                    conn.sendall(b'\x88\x02\x03\xe8')
                    assert frame(stream)[0]==8
            end = time.monotonic()+1.5
            while fixture_fds(app.pid,keyboard.path) or fixture_fds(app.pid,mouse.path):
                assert time.monotonic() < end
                time.sleep(.005)
        with listen(port) as listener:
            assert not select.select([listener],[],[],2.25)[0], 'reconnected after Stop'
        click('close')
        assert app.wait(timeout=4)==0
    finally:
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=4)
        server.close()
        keyboard.close()
        mouse.close()


if __name__ == '__main__':
    assert os.environ['PRIVATE_OVERLAY_TEST']=='1' and os.getuid()!=0
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(sys.argv[1]),Path(tmp),Path(sys.argv[2]))
