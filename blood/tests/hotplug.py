"""Synthetic devices, temporary preferences, private window, loopback receiver only."""
from contextlib import contextmanager
import os
from pathlib import Path
import queue
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

from receiver import frame, upgrade
from soak import snapshot

PREFS = '127.0.0.1|16899|linux-gaming|legacy|both'


class Device:
    def __init__(self, home, number, generation, unique, mouse=False, port=1, denied=False, label=None):
        root = home/'fixture'
        node = f'event{number}'
        self.path = root/'dev'/node
        self.sys = root/'sys'/node
        self.metadata = root/'sys'/'devices'/f'input{generation}'
        self.metadata.mkdir(parents=True)
        (self.metadata/'id').mkdir()
        (self.metadata/node).mkdir()
        (self.metadata/node/'device').symlink_to('..')
        (self.metadata/node/'dev').write_text('0:0\n')
        self.sys.symlink_to(f'devices/input{generation}/{node}')
        fields = {
            'name': label or ('Test mouse' if mouse else 'Clavier mécanique international with identical display name'),
            'uniq': unique, 'phys': f'usb-controller-{port}/input0',
            'id/bustype': '0003', 'id/vendor': '0123', 'id/product': 'abcd', 'id/version': '0100',
        }
        for key, value in fields.items():
            (self.metadata/key).write_text(value+'\n')
        self.path.parent.mkdir(exist_ok=True, parents=True)
        os.mkfifo(self.path)
        self.fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        if denied:
            self.path.chmod(0)
        self.mouse = mouse
        self.aliases = []
        for folder in ('by-id','by-path'):
            alias = root/'dev'/folder/f'usb-{port}-event-{"mouse" if mouse else "kbd"}'
            alias.parent.mkdir(exist_ok=True)
            alias.symlink_to('../'+node)
            self.aliases.append(alias)

    def write(self, *values):
        for value in values:
            raw = struct.pack('<qqHHi', 1, 0, 1, 272 if self.mouse else 42, value)
            assert os.write(self.fd, raw) == len(raw)

    def unplug(self):
        for link in self.aliases:
            link.unlink()
        self.sys.unlink()
        shutil.rmtree(self.metadata)
        self.path.unlink()
        self.close()

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def fixture_fds(pid, fifo):
    count = 0
    for path in Path(f'/proc/{pid}/fd').iterdir():
        try:
            if os.readlink(path).removesuffix(' (deleted)') == str(fifo):
                count += 1
        except FileNotFoundError:
            pass  # Another watch was disarmed during this snapshot.
    return count


def receive(conn, events, name=b'linux-gaming', modern=False):
    try:
        with conn.makefile('rb') as stream:
            conn.settimeout(10)
            upgrade(conn, stream)
            initial = True
            while True:
                op, data = frame(stream)
                if op == 8:
                    events.put('closed')
                    return
                if op == 9:
                    conn.sendall(bytes((138, len(data))) + data)
                    continue
                assert op == 2 and data[:64] == name.ljust(64, b'\0')
                size, kind, mask = (25, 13, 9) if modern else (41, 1, 17)
                assert (len(data)-64) % size == 0
                assert set(data[64::size]) == {0}
                if initial:
                    assert set(data[64+kind::size]) == {5,9 if modern else 8}
                    initial = False
                    events.put('ready')
                else:
                    for at in range(64, len(data), size):
                        events.put((data[at+kind], struct.unpack_from('<H', data, at+mask)[0]))
    except Exception as exc:
        events.put(exc)


def exercise(stage, out, home, server):
    env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(home), XDG_CONFIG_HOME=str(home),
               XDG_DATA_HOME=str(home), XDG_CACHE_HOME=str(home), BLOOD_OVERLAY_MODE='live')
    prefs = home/'input-overlay-blood/receiver'
    prefs.parent.mkdir()
    prefs.write_text(PREFS)
    devices = []

    def attach(*args, **kwargs):
        dev = Device(home, *args, **kwargs)
        devices.append(dev)
        return dev

    keys = attach(7, 101, 'reviewed')
    mouse = attach(8, 102, 'pointer', mouse=True, port=2)
    events = queue.Queue()
    p = subprocess.Popen([stage/'build/release'], cwd=home, env=env)
    window = stage/'window'

    def shot(name):
        time.sleep(.2)
        subprocess.run(['import', '-window', win, out/(name+'.png')], check=True)

    def expect(want):
        actual = events.get(timeout=4)
        if isinstance(actual, Exception):
            raise actual
        assert actual == want, 'Unexpected event, mask or connection state'

    def count(device):
        return fixture_fds(p.pid, device.path)

    def wait_refs(device, wanted):
        deadline = time.monotonic()+3
        while p.poll() is None and time.monotonic()<deadline:
            if count(device) == wanted:
                return
            time.sleep(.03)
        raise AssertionError('Unexpected device or watch lifetime')

    def click(*args):
        subprocess.run([window,*map(str,args)], check=True)
        time.sleep(.3)

    def choose_keyboard():
        click(100,150)
        click("event20")
        click("Return")

    @contextmanager
    def session():
        click(433,407)
        click('Tab')
        click('Return')
        conn, _ = server.accept()
        with conn:
            reader = threading.Thread(target=receive, args=(conn,events), daemon=True)
            reader.start()
            expect('ready')
            yield
            expect('closed')
            reader.join(3)
            assert not reader.is_alive()
            assert prefs.read_text() == PREFS

    try:
        time.sleep(2)
        win = subprocess.check_output([window], text=True).strip()
        click(350,66)  # Details
        click(60,376)
        shot('review')
        with session():
            wait_refs(keys,2)
            wait_refs(mouse,2)
            # Both holds are active when the keyboard goes away. Only its hold releases.
            keys.write(1)
            expect((4,1))
            mouse.write(1)
            expect((7,257))
            keys.unplug()
            expect((5,256))
            wait_refs(keys,0)
            time.sleep(.15)
            assert count(mouse) == 2 and events.empty(), "Healthy mouse released or closed"
            mouse.write(0)
            expect((8,0))
            shot('unplugged')
            print('Disconnect released only the lost input. The mouse stayed active.', flush=True)

            # Reuse the very same name, by-id link, port and event number.
            other = attach(7, 103, 'replacement')
            other.write(1,0)
            time.sleep(1.4)
            assert count(other) == 0 and events.empty()
            shot('replacement')
            keys = attach(42, 104, 'reviewed', port=3)
            wait_refs(keys,2)
            assert count(other) == 0
            keys.write(1,0)
            expect((4,1))
            expect((5,0))
            shot('returned')
            print('Replacement ignored. Reviewed identity recovered on another node beside its namesake.', flush=True)

            keys.unplug()
            wait_refs(keys,0)
            denied = attach(19, 105, 'reviewed', port=3, denied=True)
            time.sleep(1.5)
            assert count(denied) == 0
            mouse.write(1,0)
            expect((7,256))
            expect((8,0))
            shot('denied')
            # Cover both an idle and a busy healthy channel while access is missing.
            for hz in (0, 100):
                before = snapshot([p.pid])[0]
                start = time.monotonic()
                for i in range(5 * hz):
                    time.sleep(max(0, start + i / hz - time.monotonic()))
                    mouse.write(1,0)
                    expect((7,256))
                    expect((8,0))
                time.sleep(max(0, start + 5 - time.monotonic()))
                cpu = 100 * (snapshot([p.pid])[0]-before)/os.sysconf('SC_CLK_TCK')/(time.monotonic()-start)
                assert cpu < 10, 'Busy loop during access denial'
                assert count(denied) == 0 and count(mouse) == 2 and events.empty()
                print(f'Measured CPU {cpu:.2f}% of one core with access denied and {hz} mouse pairs/s over 5 s.', flush=True)
            denied.path.chmod(0o600)
            wait_refs(denied,2)
            denied.write(1,0)
            expect((4,1))
            expect((5,0))
            print('Denial and restoration passed.', flush=True)
            # Losing the mouse must leave the held modifier alone.
            denied.write(1)
            expect((4,1))
            mouse.write(1)
            expect((7,257))
            mouse.unplug()
            expect((8,1))
            wait_refs(mouse,0)
            denied.write(0)
            expect((5,0))
            mouse = attach(9, 106, 'pointer', mouse=True, port=2)
            wait_refs(mouse,2)
            mouse.write(1,0)
            expect((7,256))
            expect((8,0))
            # An overrun is scoped to the affected stream as well.
            denied.write(1)
            expect((4,1))
            assert os.write(denied.fd, struct.pack('<qqHHi', 1, 0, 0, 3, 0)) == 24
            expect((5,0))
            wait_refs(denied,0)
            assert count(mouse) == 2
            wait_refs(denied,2)
            denied.write(1,0)
            expect((4,1))
            expect((5,0))
            print('Reverse loss and SYN_DROPPED recovery passed.', flush=True)

            # Two same-identity candidates are ambiguous. Removing one later
            # must not silently grant permission to the remaining one.
            denied.unplug()
            wait_refs(denied,0)
            clone_a = attach(20, 107, 'reviewed', port=3)
            clone_b = attach(21, 108, 'reviewed', port=4)
            time.sleep(1.5)
            assert count(clone_a) == count(clone_b) == 0
            clone_a.unplug()
            time.sleep(1.5)
            assert count(clone_b) == 0 and count(mouse) == 2 and events.empty()
            click(160,376)  # Stop and review.
        wait_refs(mouse,0)
        shot('duplicates')
        click(100,150)
        click("event21")
        shot('duplicates-filtered')
        assert count(other) == count(clone_b) == 0
        other.unplug()
        clone_b.unplug()
        weak = attach(20, 109, '')
        click(50,407)  # Refresh candidates, with no grant.
        assert count(weak) == count(mouse) == 0
        shot("refreshed")
        choose_keyboard()
        with session():
            wait_refs(weak,2)
            wait_refs(mouse,2)
            weak.write(1)
            expect((4,1))
            weak.unplug()
            expect((5,0))
            wait_refs(weak,0)
            mouse.unplug()
            wait_refs(mouse,0)
            weak = attach(20, 110, '')
            time.sleep(1.5)
            assert count(weak) == 0 and events.empty()
            shot('waiting')
            mouse = attach(11, 111, 'pointer', mouse=True, port=2)
            wait_refs(mouse,2)
            assert count(weak) == 0
            mouse.write(1,0)
            expect((7,256))
            expect((8,0))
            click(160,376)
        wait_refs(mouse,0)
        assert count(weak) == 0
        choose_keyboard()
        # A swapped device between review and the first open must stay closed.
        weak.unplug()
        weak = attach(20, 112, '')
        with session():
            wait_refs(mouse,2)
            time.sleep(1.3)
            assert count(weak) == 0 and events.empty()
            click(160,376)
        wait_refs(mouse,0)
        choose_keyboard()
        # Even the correct instance must fail closed if sysfs disagrees with stat.
        dev = weak.sys/'dev'
        dev.write_text('13:84\n')
        with session():
            wait_refs(mouse,2)
            time.sleep(1.3)
            assert count(weak) == 0 and events.empty()
            dev.write_text('0:0\n')
            wait_refs(weak,2)
            weak.write(1,0)
            expect((4,1))
            expect((5,0))
            # A scan for a missing keyboard can expose an identity collision
            # on the healthy mouse. Remember it even after the original leaves.
            twin = attach(12, 113, 'pointer', mouse=True, port=5)
            weak.unplug()
            wait_refs(weak,0)
            time.sleep(1.5)
            assert count(mouse) == 2 and count(twin) == 0
            mouse.unplug()
            wait_refs(mouse,0)
            time.sleep(1.5)
            assert count(twin) == 0, 'Forgot a collision seen while checking the other input'
            click(60,376)
        wait_refs(weak,0)
        wait_refs(mouse,0)
        print('Serial collisions on missing and healthy channels, dual loss and fresh approval for a weak ID passed.', flush=True)
        click('close')
        assert p.wait(timeout=4) == 0
        print('Review-to-open swap, sysfs mismatch, shutdown and unchanged preferences passed.', flush=True)
    finally:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=4)
        for device in devices:
            device.close()


if __name__ == '__main__':
    assert os.environ['PRIVATE_OVERLAY_TEST'] == '1' and os.getuid() != 0
    with socket.socket() as server, tempfile.TemporaryDirectory() as tmp:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('127.0.0.1',16899))
        server.settimeout(6)
        server.listen()
        exercise(Path(sys.argv[1]),Path(sys.argv[2]),Path(tmp),server)
