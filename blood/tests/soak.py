"""One private Xvfb pair. Both senders stream the same synthetic sequence to localhost."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

from receiver import frame, upgrade

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/parity'


def rpc(path, op, **params):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(str(path))
        s.sendall(json.dumps(dict(id=1, op=op, **params)).encode() + b'\n')
        reply = json.loads(s.makefile('rb').readline())['result']
        assert reply['ok'], (op,reply.get('error'))
        return reply['value']


def receive(listener, counts, errors):
    try:
        conn, _ = listener.accept()
        with conn, conn.makefile('rb') as stream:
            conn.settimeout(6)
            upgrade(conn, stream)
            while True:
                op, data = frame(stream)
                if op in (0, 8):
                    return
                if op == 9:
                    conn.sendall(bytes([138, len(data)]) + data)
                if op == 2:
                    assert data[:64] == b'linux-gaming'.ljust(64,b'\0')
                    assert (len(data)-64) % 41 == 0
                    kinds = data[65::41]
                    # Both senders may include neutral releases at startup.
                    if 4 in kinds:
                        kinds = kinds[kinds.index(4):]
                        assert kinds == bytes([4,5,7,8,9,11]) * (len(kinds)//6)
                        counts[0] += len(kinds)
    except Exception as exc:
        errors.append(exc)


def snapshot(pids):
    cpu = rss = pss = 0
    for pid in pids:
        proc = Path('/proc') / str(pid)
        ticks = (proc / 'stat').read_text().rsplit(')',1)[1].split()
        cpu += int(ticks[11]) + int(ticks[12])
        for line in (proc / 'smaps_rollup').read_text().splitlines():
            if line.startswith('Rss:'):
                rss += int(line.split()[1])
            if line.startswith('Pss:'):
                pss += int(line.split()[1])
    return (cpu, rss/1024, pss/1024)


def measure(pids, seconds, counts):
    start = time.monotonic()
    prior = snapshot(pids)[0]
    before = counts[0]
    samples = []
    for tick in range(1, seconds+1):
        time.sleep(max(0, start + tick - time.monotonic()))
        cpu, rss, pss = snapshot(pids)
        samples.append([rss,pss])
    elapsed = time.monotonic() - start
    return dict(seconds=elapsed, memory_mib=samples,
                cpu_pct=100*(cpu-prior)/os.sysconf('SC_CLK_TCK')/elapsed,
                records=counts[0]-before)


def run(kind, home, original, seconds, host=None):
    env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(home),
               XDG_CONFIG_HOME=str(home/'config'), XDG_CACHE_HOME=str(home/'cache'),
               XDG_DATA_HOME=str(home), DBUS_SESSION_BUS_ADDRESS='unix:path='+str(home/'no-bus'))
    if host:
        env['DBUS_SESSION_BUS_ADDRESS'] = os.environ['DBUS_SESSION_BUS_ADDRESS']
    env.pop('BLOOD_OVERLAY_MODE',None)
    env.pop('WAYLAND_DISPLAY',None)
    rust = kind == 'original'
    compact = not rust and os.environ.get('SOAK_COMPACT') == '1'
    if rust:
        exe = home/'input-overlay-sender'
        shutil.copy2(original,exe)
        shutil.copy2(OUT/'io_client',home/'io_client')
        cmd = [exe,'--show']
    else:
        env['BLOOD_OVERLAY_MODE'] = 'loopback'
        cmd = [ROOT/'build/release']
    sock = home/'input-overlay-sender-control.sock'
    counts, errors = [0], []
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        listener.bind(('127.0.0.1',16899))
        listener.listen()
        listener.settimeout(10)
        with open(OUT/(kind+'.log'),'w') as log:
            p = subprocess.Popen(cmd,env=env,stdout=log,stderr=log)
        try:
            time.sleep(3)
            assert p.poll() is None
            if host:
                host.wait()
                if not rust:
                    assert 2 in host.labels()
            if rust:
                settings = rpc(sock,'settings')
                settings.update(host='127.0.0.1',port='16899',name='linux-gaming',protocol='legacy')
                rpc(sock,'settings.set',settings=settings)
                assert rpc(sock,'state')['window_open']
            else:
                subprocess.check_output([ROOT/'build/window'])
                if not compact:
                    # Use Details to compare the original visible-graph workload.
                    subprocess.run([ROOT/'build/window','350','66'],check=True)
            time.sleep(1)
            idle = measure([p.pid],seconds,counts)
            receiver = threading.Thread(target=receive,args=(listener,counts,errors),daemon=True)
            receiver.start()
            if rust:
                rpc(sock,'connect')
            else:
                start = ('230','300') if compact else ('60','376')
                for action in [start,('433','407'),('Tab',),('Return',)]:
                    subprocess.run([ROOT/'build/window',*action],check=True)
                    time.sleep(.35)
            for _ in range(80):
                if errors or counts[0] >= 6:
                    break
                time.sleep(.1)
            if errors:
                raise errors[0]
            assert counts[0] >= 6, 'No matching activity from '+kind
            time.sleep(2)
            pids = [p.pid]
            if rust:
                pid = rpc(sock,'state')['sender']['sender_pid']
                assert Path(f'/proc/{pid}/exe').samefile(home/'io_client')
                pids.append(pid)
            if host and not rust:
                assert 3 in host.labels() and 'Sending test data' in host.info('ToolTip')[3]
            active = measure(pids,seconds,counts)
            if rust:
                rpc(sock,'disconnect')
                rpc(sock,'quit')
            else:
                subprocess.run([ROOT/'build/window','close'],check=True)
            receiver.join(6)
            assert not receiver.is_alive()
            if errors:
                raise errors[0]
            assert active['records'] >= 48*seconds, 'Interrupted workload'
            assert p.wait(timeout=6) == 0
            return dict(sender=kind,idle=idle,active=active,tray=bool(host),compact=compact)
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=6)


if __name__ == '__main__':
    assert os.environ['PRIVATE_OVERLAY_TEST'] == '1'
    _, original, pair, seconds = sys.argv
    order = ['original','blood']
    if int(pair)%2==0:
        order.reverse()
    host = None
    if os.environ.get('SOAK_TRAY') == '1':
        from tray_host import Host
        host = Host()
    try:
        for kind in order:
            with tempfile.TemporaryDirectory() as tmp:
                result = run(kind,Path(tmp),original,int(seconds),host)
                print(json.dumps(dict(pair=int(pair),**result)), flush=True)
    finally:
        if host:
            host.stop()
