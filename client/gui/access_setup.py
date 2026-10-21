#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Explicit one-time read-only keyboard/mouse access. Never captures input.

--plan is unprivileged and read-only. --install/--remove require pkexec.
The installed udev callback uses a root-owned copy of io_client only in its
metadata-only --list-devices mode, keeping classification identical to capture.
"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import select
import signal
import shutil
import stat
import subprocess
import sys

LIB = Path('/usr/local/libexec')
HELPER = LIB / 'input-overlay-access.py'
CHECKER = LIB / 'input-overlay-device-check'
RULE = Path('/etc/udev/rules.d/71-input-overlay-sender.rules')
STATE = Path('/var/lib/input-overlay-sender')
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}


def run(args, **kwargs):
    return subprocess.run(args, env=ENV, check=True, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, **kwargs).stdout


def rule_text():
    return ('# Input Overlay Sender: read-only access for the configured account.\n'
            '# The helper excludes controllers and power-only nodes using kernel metadata.\n'
            'ACTION=="add|change", SUBSYSTEM=="input", KERNEL=="event[0-9]*", '
            f'RUN+="/usr/bin/python3 {HELPER} --grant $devnode"\n')


def named_entry(acl, uid):
    prefix = f'user:{uid}:'
    return next((line.split('#', 1)[0].strip() for line in acl.splitlines()
                 if line.startswith(prefix)), None)


def read_mask(acl):
    for prefix in ('mask::', 'group::'):
        for line in acl.splitlines():
            if line.startswith(prefix):
                return line[len(prefix):].split()[0]
    raise RuntimeError('Missing ACL group/mask')


def restore_args(original, applied, current, uid):
    # An unchanged ACL can be restored exactly. Preserve concurrent unrelated
    # edits by restoring only our named user entry if someone changed the ACL.
    if current == applied or current == original:
        return ['--no-mask', '--set-file=-'], original + '\n'
    entry = named_entry(original, uid)
    return (['--no-mask', '--modify', entry] if entry else
            ['--no-mask', '--remove', f'user:{uid}']), None


def save(name, value):
    temporary = STATE / (name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2))
    temporary.chmod(0o600)
    temporary.replace(STATE / name)


@contextlib.contextmanager
def locked():
    with (STATE / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def acl(anchor, fd):
    return run(['/usr/bin/getfacl', '--omit-header', '--numeric', '--absolute-names',
                anchor], pass_fds=(fd,)).strip()


@contextlib.contextmanager
def node(path):
    if not re.fullmatch(r'/dev/input/event[0-9]+', str(path)):
        raise RuntimeError('Expected one evdev event node')
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        s = os.fstat(fd)
        if not stat.S_ISCHR(s.st_mode) or os.major(s.st_rdev) != 13 or os.minor(s.st_rdev) < 64:
            raise RuntimeError('Not an evdev event node')
        identity = [s.st_dev, s.st_ino, s.st_rdev,
                    str((Path('/sys/dev/char') / f'13:{os.minor(s.st_rdev)}' / 'device').resolve(strict=True))]
        yield fd, f'/proc/self/fd/{fd}', identity
    finally:
        os.close(fd)


def grant(path):
    with locked():
        config = json.loads((STATE / 'config.json').read_text())
        if not config.get('enabled', False):
            return False
        uid = config['uid']
        with node(path) as (fd, anchor, identity):
            output = run([str(CHECKER), '--list-devices', '--devices', anchor], pass_fds=(fd,))
            if not re.search(r'^info: ' + re.escape(anchor) + r' \[(keyboard|mouse|keyboard\+mouse)\] ',
                             output, re.MULTILINE):
                return False
            original = acl(anchor, fd)
            if 'r' not in read_mask(original):
                raise RuntimeError(f'{path}: existing ACL mask blocks reading; unchanged')
            ledger_path = STATE / 'devices.json'
            ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
            key = ':'.join(map(str, identity[:3]))
            if key not in ledger or ledger[key]['identity'] != identity:
                ledger[key] = dict(path=str(path), identity=identity, original=original, applied=original)
            # Save before mutation so an interrupted grant remains reversible.
            save('devices.json', ledger)
            run(['/usr/bin/setfacl', '--no-mask', '--modify', f'user:{uid}:r--', '--', anchor],
                pass_fds=(fd,))
            ledger[key]['applied'] = acl(anchor, fd)
            save('devices.json', ledger)
            return True


def authenticated_uid():
    if os.geteuid() != 0 or not os.environ.get('PKEXEC_UID', '').isdigit():
        raise RuntimeError('Use pkexec for installation or removal')
    uid = int(os.environ['PKEXEC_UID'])
    if uid == 0:
        raise RuntimeError('Expected a normal desktop account')
    pwd.getpwuid(uid)
    return uid


def remove(uid):
    config = json.loads((STATE / 'config.json').read_text())
    if config['uid'] != uid:
        raise RuntimeError('Setup belongs to another account')
    errors = []
    with locked():
        # Fence queued udev callbacks before restoring any permissions. A callback
        # waiting for this lock must observe disabled even after we release it.
        config['enabled'] = False
        save('config.json', config)
        RULE.unlink(missing_ok=True)
        run(['/usr/bin/udevadm', 'control', '--reload-rules'])
        ledger_path = STATE / 'devices.json'
        ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
        remaining = {}
        for key, saved in ledger.items():
            try:
                with node(saved['path']) as (fd, anchor, identity):
                    if identity != saved['identity']:
                        continue  # device removed/replaced; its ACL died with its inode
                    args, stdin = restore_args(saved['original'], saved['applied'], acl(anchor, fd), uid)
                    run(['/usr/bin/setfacl', *args, '--', anchor], input=stdin, pass_fds=(fd,))
            except FileNotFoundError:
                continue
            except Exception as error:
                remaining[key] = saved
                errors.append(str(error))
        save('devices.json', remaining)
    if errors:
        raise RuntimeError('Rule disabled; retry removal: ' + '; '.join(errors))
    HELPER.unlink(missing_ok=True)
    CHECKER.unlink(missing_ok=True)
    shutil.rmtree(STATE)


def check_owner():
    if select.select([sys.stdin], [], [], 0)[0] and not os.read(sys.stdin.fileno(), 1):
        raise RuntimeError('Approval cancelled; sender owner closed')


def interrupted(*_):
    raise RuntimeError('Input access setup cancelled')


def install(sender, uid, owner_check=lambda: None):
    sender = Path(sender).resolve(strict=True)
    source = Path(__file__).resolve(strict=True)
    if sender.name != 'io_client' or not sender.is_file():
        raise RuntimeError('Expected the built io_client executable')
    if any(p.exists() or p.is_symlink() for p in (HELPER, CHECKER, RULE, STATE)):
        raise RuntimeError('Existing setup found; remove/review it before installing again')
    for tool in ('setfacl', 'getfacl', 'udevadm'):
        if not Path('/usr/bin', tool).is_file():
            raise RuntimeError('Required tool missing: ' + tool)
    owner_check()
    STATE.mkdir(mode=0o700)
    try:
        LIB.mkdir(mode=0o755, parents=True, exist_ok=True)
        # Exclusive destination creation refuses symlinks and unrelated files.
        for src, dest, mode in ((sender, CHECKER, 0o755), (source, HELPER, 0o755)):
            with src.open('rb') as incoming, dest.open('xb') as outgoing:
                shutil.copyfileobj(incoming, outgoing)
            dest.chmod(mode)
        save('config.json', dict(uid=uid, enabled=True, account=pwd.getpwuid(uid).pw_name,
                                checker_sha256=hashlib.sha256(CHECKER.read_bytes()).hexdigest()))
        owner_check()
        with RULE.open('x') as output:
            output.write(rule_text())
        RULE.chmod(0o644)
        run(['/usr/bin/udevadm', 'control', '--reload-rules'])
        count = 0
        for path in sorted(Path('/dev/input').glob('event[0-9]*')):
            owner_check()
            count += grant(path)
        owner_check()
        print(f'Input access ready: {count} keyboard/mouse interfaces; future devices handled automatically.')
    except BaseException:
        # Once rollback starts, another cancel must not interrupt restoration.
        if owner_check is check_owner:
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
        if (STATE / 'config.json').exists():
            remove(uid)
        else:
            HELPER.unlink(missing_ok=True)
            CHECKER.unlink(missing_ok=True)
            shutil.rmtree(STATE)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--controlled', action='store_true', help=argparse.SUPPRESS)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--plan', action='store_true')
    modes.add_argument('--install', metavar='IO_CLIENT')
    modes.add_argument('--remove', action='store_true')
    modes.add_argument('--grant', metavar='EVENT_NODE')
    args = parser.parse_args()
    if args.plan:
        print(f'Account: {pwd.getpwuid(os.getuid()).pw_name} (uid {os.getuid()})')
        print(f'Files: {RULE}, {HELPER}, {CHECKER}, {STATE}/')
        print('Access: read-only keyboard/mouse nodes, including hotplug; controllers and power-only nodes excluded.')
        print('Other apps under this account also gain read access. Turning off stops sending; access remains until removal.')
        print('No input-group membership, firewall changes, capture, or login startup.')
        print(rule_text(), end='')
    elif args.install:
        if args.controlled:
            signal.signal(signal.SIGTERM, interrupted)
            signal.signal(signal.SIGHUP, interrupted)
        install(args.install, authenticated_uid(), check_owner if args.controlled else lambda: None)
    elif args.remove:
        # An approved removal finishes restoring ACLs even if its window closes.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        remove(authenticated_uid())
        print('Input access setup removed.')
    else:
        if os.geteuid() != 0 or Path(__file__).resolve() != HELPER:
            raise RuntimeError('Grant is only available through the installed root-owned helper')
        grant(args.grant)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('Input access setup: ' + str(error), file=sys.stderr)
        sys.exit(1)
