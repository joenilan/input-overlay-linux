"""Time synthetic evdev pairs from a local FIFO to an independent WebSocket decoder."""
import json
import os
from pathlib import Path
import socket
from statistics import median
import struct
import subprocess
import sys
import tempfile
import threading
import time

from hotplug import Device, fixture_fds
from receiver import frame, upgrade
from soak import snapshot


def consume(server, times, errors, ready):
    try:
        conn, _ = server.accept()
        with conn, conn.makefile('rb') as stream:
            conn.settimeout(12)
            upgrade(conn, stream)
            while True:
                op, data = frame(stream)
                end = time.monotonic_ns()
                if op == 8:
                    return
                if op == 9:
                    conn.sendall(bytes((138, len(data))) + data)
                    continue
                assert op == 2 and data[:64] == b'linux-gaming'.ljust(64, b'\0')
                assert (len(data)-64) % 41 == 0
                kinds = data[65::41]
                if not ready.is_set():
                    assert 4 not in kinds  # Initial neutral releases.
                    ready.set()
                    continue
                assert kinds == bytes((4, 5)) * (len(kinds)//2)
                times.extend([end] * (len(kinds)//2))
    except Exception as exc:
        errors.append(exc)
        ready.set()


def sample(pid, fd, log, received, errors, hz, seconds):
    # The writer runs independently of the window loop. A single atomic write
    # emits two x86-64 input_event records. Only timings and counts are retained.
    packet = b''.join(struct.pack('<qqHHi', 1, 0, 1, 17, v) for v in (1, 0))
    count = len(received)
    start_log = log.stat().st_size
    prior = snapshot([pid])[0]
    before = time.monotonic_ns()
    sent = []
    for i in range(hz * seconds):
        deadline = before + i * 1_000_000_000 // hz
        time.sleep(max(0, (deadline - time.monotonic_ns()) / 1e9))
        sent.append(time.monotonic_ns())
        assert os.write(fd, packet) == 48
    time.sleep(max(0, seconds - (time.monotonic_ns() - before) / 1e9))
    cpu = snapshot([pid])[0] - prior
    elapsed = (time.monotonic_ns() - before) / 1e9
    presents = log.read_bytes()[start_log:].count(b'present_marker')
    time.sleep(.15)
    assert not errors and len(received)-count == len(sent), (len(received)-count, len(sent), errors)
    latency = sorted((end-start)/1e6 for end, start in zip(received[count:], sent))
    print(json.dumps(dict(
        hz=hz, n=len(sent), sec=round(elapsed, 3), present=presents,
        cpu=round(cpu * 100 / os.sysconf('SC_CLK_TCK') / elapsed, 3),
        median=round(median(latency), 4) if sent else None,
        p95=round(latency[(len(sent)*95+99)//100-1], 4) if sent else None,
        maximum=round(max(latency), 4) if sent else None,
    )), flush=True)
    assert seconds-1 <= presents <= seconds+2, 'Unexpected presentation cadence'


def run(stage, home, seconds):
    window = stage/'window'
    env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(home), XDG_CONFIG_HOME=str(home),
               XDG_DATA_HOME=str(home), XDG_CACHE_HOME=str(home), BLOOD_OVERLAY_MODE='live')
    prefs = home/'input-overlay-blood/receiver'
    prefs.parent.mkdir()
    prefs.write_text('127.0.0.1|16899|linux-gaming|legacy|keys')
    keys = Device(home, 7, 101, 'reviewed')
    log = home/'trace'
    with socket.socket() as server, log.open('wb') as file:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('127.0.0.1', 16899))
        server.settimeout(7)
        server.listen()
        received, errors, ready = [], [], threading.Event()
        thread = threading.Thread(target=consume, args=(server, received, errors, ready), daemon=True)
        thread.start()
        p = subprocess.Popen([stage/'build/release'], cwd=home, env=env, stdout=file, stderr=file)
        try:
            time.sleep(2)
            for action in [('350','66'), ('60','376'), ('433','407'), ('Tab',), ('Return',)]:
                subprocess.run([window, *action], check=True)
                time.sleep(.35)
            assert ready.wait(6) and not errors, errors
            time.sleep(1.2)
            # One input descriptor and the Linux window host's duplicated watch.
            assert fixture_fds(p.pid, keys.path) == 2
            for hz in [0, 10, 100]:
                sample(p.pid, keys.fd, log, received, errors, hz, seconds)
            keys.unplug()
            deadline = time.monotonic()+3
            while fixture_fds(p.pid, keys.path) and time.monotonic()<deadline:
                time.sleep(.02)
            assert p.poll() is None and fixture_fds(p.pid, keys.path) == 0
            assert thread.is_alive() and not errors, errors
            subprocess.run([window, 'close'], check=True)
            assert p.wait(timeout=4) == 0
            thread.join(4)
            assert not thread.is_alive() and not errors, errors
        finally:
            keys.close()
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=4)


if __name__ == '__main__':
    assert os.environ['PRIVATE_OVERLAY_TEST'] == '1'
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(sys.argv[1]).resolve(), Path(tmp), int(sys.argv[2]))
