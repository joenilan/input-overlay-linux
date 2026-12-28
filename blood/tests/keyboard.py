"""Compare synthetic, unlogged EV_KEY streams with the actual C++ packet writer."""
import os
from pathlib import Path
import select
import socket
import struct
import subprocess
import sys
import tempfile
import time

from hotplug import Device, fixture_fds
from receiver import frame, upgrade


def batch(device, sequence):
    # Limit each atomic nonblocking FIFO write to 64 input_event records.
    records = b''.join(struct.pack('<qqHHi', 1, 0, 1, code, value) for code, value in sequence)
    for start in range(0, len(records), 1536):
        part = records[start:start+1536]
        assert select.select([], [device.fd], [], 4)[1]
        assert os.write(device.fd, part) == len(part)


def compare(conn, stream, expected, profile, generated=False):
    width = (41, 33, 25)[profile]
    time_offset = 1 if profile == 2 else 9
    actual = bytearray()
    while len(actual) < len(expected):
        opcode, payload = frame(stream)
        if opcode == 9:
            conn.sendall(bytes((138, len(payload)))+payload)
            continue
        assert opcode == 2 and payload[:64] == b'linux-gaming'.ljust(64, b'\0')
        assert (len(payload)-64) % width == 0
        actual.extend(payload[64:])
    if generated:
        # Only startup and unplug timestamps depend on the sender's own clock.
        for pos in range(time_offset, len(actual), width):
            actual[pos:pos+8] = bytes(8)
    assert actual == expected, 'Synthetic record mismatch against C++'


def exercise(stage, out, server, home, profile, theme):
    expected = subprocess.check_output([out/'key_reference', str(profile)])
    positions = (143, 143, 142)[profile]
    size = positions * (41, 33, 25)[profile]
    assert len(expected) == size * 5
    protocol = ('legacy', 'current', 'modern')[profile]
    prefs = home/'input-overlay-blood/receiver'
    prefs.parent.mkdir()
    config = f'127.0.0.1|16899|linux-gaming|{protocol}|keys'
    prefs.write_text(config)
    devices = [Device(home, i+40, i+100, f'fixture-{i}', port=i+1, label=label)
               for i, label in enumerate(('Studio keyboard', 'Travel keyboard', 'Studio keyboard',
                                          'Clavier mécanique', 'Compact keyboard', 'Number pad'))]
    target = devices[2]
    env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(home), XDG_CONFIG_HOME=str(home),
               XDG_DATA_HOME=str(home), XDG_CACHE_HOME=str(home), BLOOD_OVERLAY_MODE='live',
               BLOOD_OVERLAY_THEME=theme)
    window = stage/'window'
    p = subprocess.Popen([stage/'build/release'], cwd=home, env=env)

    def action(*args):
        subprocess.run([window, *map(str,args)], check=True)
        time.sleep(.25)

    def shot(name):
        if profile != 2:
            subprocess.run(['import', '-window', win, out/f'{theme}-{name}.png'], check=True)

    try:
        time.sleep(2)
        win = subprocess.check_output([window], text=True).strip()
        action(350,66)  # Details
        action(60,376)
        shot('review')
        action(110,150)
        action('keyboard')
        shot('search')
        action('Escape')
        action(110,150)
        action('event42')
        action('Return')
        # Focus returns to the selected trigger. Enable full keyboard explicitly.
        action('Tab')
        action('Return')
        shot('full')
        assert all(fixture_fds(p.pid, d.path) == 0 for d in devices)
        action(433,407)
        shot('warning')
        action('Tab')
        action('Return')
        conn, _ = server.accept()
        with conn, conn.makefile('rb') as stream:
            conn.settimeout(6)
            upgrade(conn,stream)
            compare(conn,stream,expected[:size],profile,True)
            time.sleep(.1)
            assert all(fixture_fds(p.pid,d.path) == (2 if d is target else 0) for d in devices)
            batch(target, ((code, value) for code in range(768) for value in (0,1,1,2)))
            compare(conn,stream,expected[size:2*size],profile)
            batch(target, ((code, 0) for code in reversed(range(768)) for _ in range(2)))
            compare(conn,stream,expected[2*size:3*size],profile)
            batch(target, ((code, 1) for code in range(768)))
            compare(conn,stream,expected[3*size:4*size],profile)
            target.unplug()
            compare(conn,stream,expected[4*size:],profile,True)
            action(60,376)
            assert frame(stream)[0] == 8
        assert prefs.read_text() == config
        action('close')
        assert p.wait(timeout=4) == 0
        print(f'{protocol} {theme}: {positions} positions, {positions*5} reference records matched', flush=True)
    finally:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=4)
        for device in devices:
            device.close()


if __name__ == '__main__':
    assert os.environ['PRIVATE_OVERLAY_TEST'] == '1' and os.getuid() != 0
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('127.0.0.1',16899))
        server.settimeout(6)
        server.listen()
        for profile, theme in enumerate(('dark', 'light', 'dark')):
            with tempfile.TemporaryDirectory() as tmp:
                exercise(Path(sys.argv[1]),Path(sys.argv[2]),server,Path(tmp),profile,theme)
