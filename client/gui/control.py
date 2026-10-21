#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Local sender diagnostics/control, using the LinX-style JSONL protocol."""
import argparse
import json
import os
from pathlib import Path
import socket

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('op', help='state, logs, devices, components, show, hide, connect, disconnect, ...')
parser.add_argument('--socket', default=str(Path(os.environ.get('XDG_RUNTIME_DIR', '/run/user/' + str(os.getuid()))) / 'input-overlay-sender-control.sock'))
parser.add_argument('--args', default='{}', help='additional JSON object fields')
args = parser.parse_args()
request = json.loads(args.args)
if not isinstance(request, dict):
    parser.error('--args must be a JSON object')
request.update(id=1, op=args.op)
with socket.socket(socket.AF_UNIX) as stream:
    stream.settimeout(6)
    stream.connect(args.socket)
    stream.sendall(json.dumps(request).encode() + b'\n')
    response = bytearray()
    while not response.endswith(b'\n'):
        chunk = stream.recv(65536)
        if not chunk:
            raise RuntimeError('App closed before replying')
        response.extend(chunk)
        if len(response) > 2 * 1024 * 1024:
            raise RuntimeError('Response exceeds bound')
print(json.dumps(json.loads(response), indent=2))
