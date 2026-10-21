# SPDX-License-Identifier: GPL-2.0-only
"""Production main/parser/transport; capture implementation is a compiled stub."""
import base64
import hashlib
import os
import selectors
import signal
import socket
import subprocess
import sys
import threading
import time

for mode in ('owner-pipe-closed', 'sigterm', 'receiver-disconnect', 'duration-limit'):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    listener.settimeout(3)
    close_peer = threading.Event()
    def serve():
        with listener:
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(3)
                request = bytearray()
                while not request.endswith(b'\r\n\r\n'):
                    data = connection.recv(1)
                    if not data:
                        return
                    request.extend(data)
                    assert len(request) < 16384
                key = next(line.split(b':', 1)[1].strip() for line in request.split(b'\r\n') if line.lower().startswith(b'sec-websocket-key:'))
                accept = base64.b64encode(hashlib.sha1(key + b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest())
                connection.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ' + accept + b'\r\n\r\n')
                close_peer.wait(4)
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    env = dict(os.environ, IO_CLIENT_CONTROL_STDIN='1')
    command = [sys.argv[1], '-a', f'ws://127.0.0.1:{listener.getsockname()[1]}/', '-n', 'lifecycle-synthetic', '-k']
    if mode == 'duration-limit': command.extend(['--duration', '1'])
    process = subprocess.Popen(command,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    try:
        output = bytearray()
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + 3
        while b'Synthetic capture active' not in output and time.monotonic() < deadline:
            if selector.select(0.1):
                data = os.read(process.stdout.fileno(), 4096)
                if not data:
                    break
                output.extend(data)
        selector.close()
        assert b'Synthetic capture active' in output, output.decode(errors='replace')
        if mode == 'owner-pipe-closed':
            process.stdin.close()
        elif mode == 'sigterm':
            process.send_signal(signal.SIGTERM)
        elif mode == 'receiver-disconnect':
            close_peer.set()
        result = process.wait(timeout=3)
        assert result == (1 if mode == 'receiver-disconnect' else 0), (mode, result)
        print(mode + ': clean, bounded sender termination verified')
    finally:
        close_peer.set()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=2)
        if process.stdin and not process.stdin.closed:
            process.stdin.close()
        thread.join(timeout=1)
