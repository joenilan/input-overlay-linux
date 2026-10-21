#!/usr/bin/python3
"""Finite, user-initiated input test. Preparation reads metadata only.
The authenticated worker grants only snapshotted input ACLs, has a detached
rollback guardian, and runs the sender unprivileged with its own 30s limit.
"""
import argparse, datetime, hashlib, json, os, pwd, re, select, signal, stat
import subprocess, sys, time
from pathlib import Path

def emit(phase, **details):
    try:print('TEST '+json.dumps(dict(phase=phase, **details)), flush=True)
    except (BrokenPipeError,OSError):pass

def acl(path, fd=None):
    return subprocess.check_output(['/usr/bin/getfacl','--omit-header','--numeric','--absolute-names',str(path)],text=True,pass_fds=() if fd is None else (fd,)).strip()

def identity(path):
    s=os.lstat(path)
    if not stat.S_ISCHR(s.st_mode) or os.major(s.st_rdev)!=13 or os.minor(s.st_rdev)<64:
        raise RuntimeError('Not an evdev event node: '+str(path))
    device=(Path('/sys/dev/char')/f'{os.major(s.st_rdev)}:{os.minor(s.st_rdev)}'/'device').resolve(strict=True)
    return dict(dev=s.st_dev,ino=s.st_ino,rdev=s.st_rdev,owner=s.st_uid,group=s.st_gid,sys=str(device))

def same(device):
    try:return all(identity(device['path'])[k]==device[k] for k in ('dev','ino','rdev','owner','group','sys'))
    except OSError:return False

def receiver(config):
    host=config.get('host','');name=config.get('name','linux-gaming')
    if isinstance(host,str):host=host.strip()
    if not isinstance(host,str) or not host or len(host)>253 or not re.fullmatch(r'[a-zA-Z0-9.:-]+',host):
        raise RuntimeError('Set an OBS server in Settings before preparing a test')
    try:port=int(config.get('port',16899))
    except (TypeError,ValueError):raise RuntimeError('Invalid OBS port')
    if not 1<=port<=65535:raise RuntimeError('Invalid OBS port')
    if not isinstance(name,str) or not 3<=len(name.strip().encode()) or len(name.encode())>63 or any(ord(c)<32 or 127<=ord(c)<=159 for c in name):
        raise RuntimeError('Invalid client name')
    name=name.strip()
    protocol=config.get('protocol','legacy')
    if protocol not in ('legacy','current'):raise RuntimeError('Unknown receiver protocol')
    keyboard=config.get('keyboard',True);mouse=config.get('mouse',True)
    if type(keyboard) is not bool or type(mouse) is not bool or not (keyboard or mouse):
        raise RuntimeError('Enable keyboard or mouse before preparing a test')
    address='['+host+']' if ':' in host else host
    return dict(host=host,port=port,target=f'ws://{address}:{port}/',name=name,protocol=protocol,keyboard=keyboard,mouse=mouse)

def prepare(exe, folder):
    exe=Path(exe).resolve(strict=True);folder=Path(folder)
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    uid=os.getuid();account=pwd.getpwuid(uid)
    settings=Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'input-overlay-sender/settings.json'
    config=json.loads(settings.read_text()) if settings.exists() else {}
    destination=receiver(config)
    args=[str(exe),'--list-devices']
    if destination['keyboard']:args.append('-k')
    if destination['mouse']:args.append('-m')
    filter=config.get('filter','')
    if isinstance(filter,str):filter=filter.strip()
    if filter:
        if not isinstance(filter,str) or len(filter)>4096 or any(ord(c)<32 for c in filter):raise RuntimeError('Invalid device filter')
        args.extend(['--devices',filter])
    text=subprocess.check_output(args,text=True)
    paths=re.findall(r'^info: (/dev/input/event[0-9]+) \[(?:keyboard|mouse|keyboard\+mouse)\] ',text,re.MULTILINE)
    if not paths:raise RuntimeError('No appropriate keyboard/mouse nodes found')
    devices=[]
    for path in paths:
        device=dict(path=path,**identity(path),acl=acl(path),mode=stat.S_IMODE(os.lstat(path).st_mode))
        devices.append(device)
    plan=dict(version=2,uid=uid,gid=account.pw_gid,name=account.pw_name,exe=str(exe),exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),devices=devices,receiver=destination)
    (folder/'plan.json').write_text(json.dumps(plan,indent=2))
    (folder/'inventory.txt').write_text(text)
    emit('ready',plan=str(folder/'plan.json'),devices=paths)

def verify_plan(plan_path):
    plan=json.loads(Path(plan_path).read_text())
    if os.getuid()!=plan['uid']:raise RuntimeError('Wrong test account')
    devices=[dict(path=d['path'],verified=same(d) and acl(d['path'])==d['acl'] and stat.S_IMODE(os.lstat(d['path']).st_mode)==d['mode']) for d in plan['devices']]
    active=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:
            argv=(proc/'cmdline').read_bytes().split(b'\0')
            if proc.stat().st_uid==plan['uid'] and argv[0]==plan['exe'].encode() and b'--list-devices' not in argv:active.append(proc.name)
        except OSError:pass
    result=dict(verified=all(d['verified'] for d in devices) and not active,devices=devices,active_senders=active)
    emit('verification',**result)
    return result['verified']

class Transaction:
    def __init__(self,plan_path):
        self.plan_path=Path(plan_path).resolve(strict=True);self.folder=self.plan_path.parent
        self.plan=json.loads(self.plan_path.read_text());self.devices=self.plan['devices'];self.uid=self.plan['uid']
        if self.plan.get('version')!=2:raise RuntimeError('Refresh test scope before starting this version')
        self.plan['receiver']=receiver(self.plan['receiver'])
        if os.geteuid()!=0 or os.environ.get('PKEXEC_UID')!=str(self.uid):raise RuntimeError('Local authentication required for this account')
        account=pwd.getpwuid(self.uid)
        if account.pw_gid!=self.plan['gid'] or account.pw_name!=self.plan['name']:raise RuntimeError('Account identity changed')
        if self.folder.stat().st_uid!=self.uid or self.folder.stat().st_mode&0o077:raise RuntimeError('Test evidence directory is not private to the account')
        self.account=account;self.modified=False;self.process=None;self.cancelled=False
        if not 1<=len(self.devices)<=64 or len({d['path'] for d in self.devices})!=len(self.devices):raise RuntimeError('Invalid device scope')
        for device in self.devices:
            if not re.fullmatch('/dev/input/event[0-9]+',device['path']) or not same(device) or acl(device['path'])!=device['acl']:raise RuntimeError('Device/ACL changed; refresh test scope')
            # Recheck controller exclusion directly from immutable kernel metadata.
            words=(Path(device['sys'])/'capabilities/key').read_text().split();keys=0
            for i,word in enumerate(reversed(words)):keys|=int(word,16)<<(i*64)
            if any(keys&(1<<code) for code in range(0x120,0x140)):raise RuntimeError('Controller node excluded from this keyboard/mouse test')
            mask=next((line.split(':')[-1] for line in device['acl'].splitlines() if line.startswith('mask::')),None)
            if mask is None:mask=next(line.split(':')[-1] for line in device['acl'].splitlines() if line.startswith('group::'))
            if 'r' not in mask:raise RuntimeError('This ACL needs a separate access review; no permissions changed')
            device['mask']=mask
            fd=os.open(device['path'],os.O_PATH|os.O_NOFOLLOW|os.O_CLOEXEC)
            snapshot=os.fstat(fd)
            if any(getattr(snapshot,'st_'+field)!=device[key] for field,key in [('dev','dev'),('ino','ino'),('rdev','rdev'),('uid','owner'),('gid','group')]):
                os.close(fd);raise RuntimeError('Device changed while anchoring permissions')
            device['fd']=fd
            if acl(f'/proc/self/fd/{fd}',fd)!=device['acl']:
                raise RuntimeError('ACL changed while anchoring permissions')
        exe=Path(self.plan['exe'])
        if exe.name!='io_client' or exe.stat().st_uid not in (0,self.uid) or hashlib.sha256(exe.read_bytes()).hexdigest()!=self.plan['exe_sha256']:raise RuntimeError('Sender changed; refresh test scope')
    def save(self,name,value):
        os.seteuid(self.uid)
        try:
            with open(self.folder/name,'w') as output:json.dump(value,output,indent=2)
        finally:os.seteuid(0)
    def alive(self):
        if self.cancelled:return False
        if select.select([0],[],[],0)[0]:
            if not os.read(0,1):self.cancelled=True
        return not self.cancelled
    def verify(self):
        result=[]
        for d in self.devices:
            valid=acl(f'/proc/self/fd/{d["fd"]}',d['fd'])==d['acl'] and stat.S_IMODE(os.fstat(d['fd']).st_mode)==d['mode']
            result.append(dict(path=d['path'],verified=valid))
        return result
    def restore(self):
        result=[]
        for d in self.devices:
            item=dict(path=d['path'],verified=False)
            try:
                fd=d['fd'];anchor=f'/proc/self/fd/{fd}'
                subprocess.run(['/usr/bin/setfacl','--no-mask','--set-file=-','--',anchor],input=d['acl']+'\n',text=True,check=True,pass_fds=(fd,),timeout=2)
                item['verified']=acl(anchor,fd)==d['acl'] and stat.S_IMODE(os.fstat(fd).st_mode)==d['mode']
            except Exception as error:item['error']=str(error)
            result.append(item)
        return result
    def stop_sender(self):
        p=self.process
        if p is None:return
        if p.poll() is None:
            p.stdin.close();p.send_signal(signal.SIGINT)
            try:p.wait(timeout=3)
            except subprocess.TimeoutExpired:p.kill();p.wait(timeout=3)
        if p.stdin and not p.stdin.closed:p.stdin.close()
    def guardian(self,read_fd):
        os.setsid();modified=False;done=False;child=None;buffer=b'';deadline=time.monotonic()+50
        try:
            while time.monotonic()<deadline:
                if not select.select([read_fd],[],[],max(0,deadline-time.monotonic()))[0]:break
                data=os.read(read_fd,4096)
                if not data:break
                buffer+=data
                while b'\n' in buffer:
                    line,buffer=buffer.split(b'\n',1);message=json.loads(line)
                    if message['kind']=='grant':modified=True
                    if message['kind']=='child':child=message
                    if message['kind']=='done':done=True
                if done:break
            if not done:
                try:os.killpg(self.worker_group,signal.SIGKILL)
                except ProcessLookupError:pass
                # SIGKILL fences the worker and its ACL subprocesses before rollback.
                time.sleep(.1)
            if not done and child:
                pid=child['pid'];proc=Path('/proc')/str(pid)
                def expected():
                    try:return proc.stat().st_uid==self.uid and (proc/'stat').read_text().split()[21]==child['start'] and (proc/'cmdline').read_bytes().split(b'\0')[0]==self.plan['exe'].encode()
                    except OSError:return False
                if expected():
                    os.kill(pid,signal.SIGINT);limit=time.monotonic()+3
                    while expected() and time.monotonic()<limit:time.sleep(.02)
                    if expected():os.kill(pid,signal.SIGKILL)
            results=self.verify() if done or not modified else self.restore()
            if modified and not all(v['verified'] for v in results):results=self.restore()
            self.save('guardian.json',dict(mode='normal' if done else 'emergency',devices=results,verified=all(v['verified'] for v in results)))
        finally:os._exit(0)
    def run(self):
        # A private worker group lets the detached guardian fence every active
        # sender/ACL mutator before emergency rollback. Never targets the GUI.
        if os.getpgrp()!=os.getpid():os.setpgid(0,0)
        self.worker_group=os.getpid()
        read_fd,write_fd=os.pipe();guard=os.fork()
        if guard==0:os.close(write_fd);self.guardian(read_fd)
        os.close(read_fd)
        def notify(kind,**fields):os.write(write_fd,(json.dumps(dict(kind=kind,**fields))+'\n').encode())
        for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
            signal.signal(sig,lambda *_:setattr(self,'cancelled',True))
        report=dict(target=self.plan['receiver']['target'],name=self.plan['receiver']['name'],devices=[d['path'] for d in self.devices],started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),modified=False)
        try:
            emit('setup',message='Authenticated; access is not granted until countdown finishes')
            for seconds in range(5,0,-1):
                if not self.alive():break
                emit('countdown',seconds=seconds)
                end=time.monotonic()+1
                while time.monotonic()<end and self.alive():time.sleep(.02)
            if self.alive():
                for d in self.devices:
                    if not same(d) or acl(f'/proc/self/fd/{d["fd"]}',d['fd'])!=d['acl']:raise RuntimeError('Device access changed during countdown; refresh test scope')
                notify('grant');self.modified=True;report['modified']=True
                for d in self.devices:
                    subprocess.run(['/usr/bin/setfacl','--no-mask','--modify',f'u:{self.uid}:r--,m::{d["mask"]}','--',f'/proc/self/fd/{d["fd"]}'],check=True,pass_fds=(d['fd'],),timeout=2)
                capture_fds=[]
                try:
                    for d in self.devices:
                        capture_fds.append(os.open(f'/proc/self/fd/{d["fd"]}',os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC))
                    if not all(same(d) for d in self.devices):raise RuntimeError('Device changed before capture; test cancelled')
                except BaseException:
                    for fd in capture_fds:os.close(fd)
                    raise
                if self.alive():
                    emit('running',seconds=30)
                    env=dict(PATH='/usr/bin:/bin',HOME=self.account.pw_dir,USER=self.account.pw_name,LOGNAME=self.account.pw_name,IO_CLIENT_CONTROL_STDIN='1')
                    os.seteuid(self.uid)
                    try:log=open(self.folder/'sender.log','w')
                    finally:os.seteuid(0)
                    with log:
                        self.process=subprocess.Popen([self.plan['exe'],'-a',report['target'],'-n',report['name'],*(['-k'] if self.plan['receiver']['keyboard'] else []),*(['-m'] if self.plan['receiver']['mouse'] else []),'--protocol',self.plan['receiver']['protocol'],'--duration','30','--devices',','.join(f'/proc/self/fd/{fd}' for fd in capture_fds)],cwd=str(Path(self.plan['exe']).parent),env=env,user=self.uid,group=self.account.pw_gid,extra_groups=os.getgrouplist(self.account.pw_name,self.account.pw_gid),stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,close_fds=True,pass_fds=tuple(capture_fds))
                        for fd in capture_fds:os.close(fd)
                        capture_fds=[]
                        pid=self.process.pid;notify('child',pid=pid,start=(Path('/proc')/str(pid)/'stat').read_text().split()[21]);report['sender_pid']=pid
                        started=time.monotonic();last=30
                        while self.alive() and self.process.poll() is None:
                            remaining=max(0,30-int(time.monotonic()-started))
                            if remaining!=last:emit('running',seconds=remaining);last=remaining
                            if not remaining:break
                            if not all(same(d) for d in self.devices):raise RuntimeError('Device changed during test')
                            time.sleep(.05)
                        report['elapsed']=round(time.monotonic()-started,3)
                        self.stop_sender();report['sender_exit']=self.process.returncode
                        if self.process.returncode not in (0,None):raise RuntimeError('Sender stopped with an error; see the test diagnostics')
        except BaseException as error:report['error']=str(error);emit('failure',message=str(error))
        finally:
            emit('restoring',message='Stopping input capture and verifying original ACLs')
            try:self.stop_sender()
            except Exception as error:report['stop_error']=str(error)
            results=self.restore() if self.modified else self.verify()
            verified=all(d['verified'] for d in results) and (self.process is None or self.process.poll() is not None)
            report.update(cancelled=self.cancelled,rollback=results,verified=verified,finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
            self.save('result.json',report)
            if verified:notify('done')
            os.close(write_fd);os.waitpid(guard,0)
            guardian=json.loads((self.folder/'guardian.json').read_text());report['verified']=verified and guardian['verified'];self.save('result.json',report)
            emit('cancelled' if self.cancelled else 'complete',verified=report['verified'],error=report.get('error'),result=str(self.folder/'result.json'))
        return 0 if report['verified'] and not report.get('error') else 1

if __name__=='__main__':
    try:
        if sys.argv[1]=='--prepare':prepare(sys.argv[2],sys.argv[3])
        elif sys.argv[1]=='--run':sys.exit(Transaction(sys.argv[2]).run())
        elif sys.argv[1]=='--verify':sys.exit(0 if verify_plan(sys.argv[2]) else 1)
        else:raise RuntimeError('Unsupported helper mode')
    except Exception as error:emit('failure',message=str(error));sys.exit(1)
