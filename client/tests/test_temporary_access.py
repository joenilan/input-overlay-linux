"""Synthetic ACL transaction tests. Uses only this test's temporary regular files."""
import importlib.util, io, json, os, signal, stat, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('helper',Path(__file__).parents[1]/'gui/test_helper.py')
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)

class TemporaryAccess(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.folder=Path(self.tmp.name)
        self.path=self.folder/'synthetic-device';self.path.write_text('no input');self.path.chmod(0o600)
        self.fd=os.open(self.path,os.O_PATH|os.O_NOFOLLOW)
        self.device=dict(path=str(self.path),fd=self.fd,acl=h.acl(str(self.path)),mode=0o600,mask='---')
        self.t=object.__new__(h.Transaction);self.t.devices=[self.device];self.t.uid=os.getuid();self.t.modified=False;self.t.process=None;self.t.cancelled=False;self.t.folder=self.folder
        self.t.plan={'exe':'/never/run','receiver':h.receiver({'host':'127.0.0.1','port':9,'name':'synthetic-test'})}
        self.t.save=lambda name,value:(self.folder/name).write_text(json.dumps(value))
    def tearDown(self):os.close(self.fd);self.tmp.cleanup()
    def test_restore_anchored_inode_never_replacement(self):
        # Replacement at the original name must not receive original-node ACLs.
        old=self.folder/'old';self.path.rename(old);self.path.write_text('replacement');self.path.chmod(0o644)
        subprocess.run(['/usr/bin/setfacl','-m',f'u:{os.getuid()}:r--',str(old)],check=True)
        self.assertNotEqual(h.acl(str(old)),self.device['acl'])
        self.assertTrue(self.t.restore()[0]['verified'])
        self.assertEqual(h.acl(str(old)),self.device['acl']);self.assertEqual(stat.S_IMODE(self.path.stat().st_mode),0o644)
    def test_closed_stdout_does_not_break_cleanup(self):
        class Closed:
            def write(self,*_):raise BrokenPipeError()
            def flush(self):raise BrokenPipeError()
        with patch.object(h.sys,'stdout',Closed()):h.emit('restoring')
        self.assertTrue(self.t.restore()[0]['verified'])
    def transaction(self,alive,run=None):
        # Never fork, authenticate, send signals, or launch a sender in these tests.
        self.t.alive=alive
        self.t.save=lambda name,value:((self.folder/name).write_text(json.dumps(value)),(self.folder/'guardian.json').write_text(json.dumps({'verified':True})))
        real_run=h.subprocess.run;real_popen=h.subprocess.Popen;real_waitpid=h.os.waitpid;real_write=h.os.write
        def waitpid(pid,options):return (pid,0) if pid==987654 else real_waitpid(pid,options)
        def safe_popen(argv,*args,**kwargs):
            if argv[0] not in ('/usr/bin/getfacl','/usr/bin/setfacl'):raise AssertionError('capture forbidden')
            return real_popen(argv,*args,**kwargs)
        with patch.object(h.os,'setpgid'),patch.object(h.os,'fork',return_value=987654),patch.object(h.os,'write',side_effect=lambda fd,data:len(data) if bytes(data).startswith(b'{"kind":') else real_write(fd,data)),patch.object(h.os,'waitpid',side_effect=waitpid),patch.object(h.signal,'signal'),patch.object(h,'emit'),patch.object(h.subprocess,'run',side_effect=run or real_run),patch.object(h.subprocess,'Popen',side_effect=safe_popen),patch.object(h,'same',return_value=True):
            return self.t.run()
    def test_cancel_before_countdown_grants_nothing(self):
        self.t.cancelled=True
        with patch.object(self.t,'restore',side_effect=AssertionError('no mutation needed')):
            self.assertEqual(self.transaction(lambda:False),0)
        report=json.loads((self.folder/'result.json').read_text());self.assertFalse(report['modified']);self.assertTrue(report['verified']);self.assertTrue(report['cancelled'])
    def test_partial_grant_failure_restores_original_acl(self):
        calls=[];real=h.subprocess.run
        def fail_grant(argv,**kwargs):
            calls.append(argv)
            if '--modify' in argv:
                # Simulate a grant succeeding, followed by a later setup error.
                real(['/usr/bin/setfacl','-m',f'u:{os.getuid()}:r--',str(self.path)],check=True)
                raise RuntimeError('synthetic grant failure')
            return real(argv,**kwargs)
        with patch.object(h,'range',return_value=[],create=True):
            self.assertEqual(self.transaction(lambda:True,fail_grant),1)
        self.assertEqual(h.acl(str(self.path)),self.device['acl']);report=json.loads((self.folder/'result.json').read_text());self.assertTrue(report['verified']);self.assertIn('synthetic grant failure',report['error'])
        self.assertTrue(all('/proc/self/fd/' in argv[-1] for argv in calls if argv[0]=='/usr/bin/setfacl'))
    def test_guardian_fences_worker_before_emergency_rollback(self):
        order=[];self.t.worker_group=987654
        self.t.restore=lambda:order.append('restore') or [dict(verified=True)]
        with patch.object(h.os,'setsid'),patch.object(h.select,'select',return_value=([99],[],[])),patch.object(h.os,'read',side_effect=[b'{"kind":"grant"}\n',b'']),patch.object(h.os,'killpg',side_effect=lambda group,sig:order.append(('kill',group,sig))),patch.object(h.time,'sleep'),patch.object(h.os,'_exit',side_effect=SystemExit):
            with self.assertRaises(SystemExit):self.t.guardian(99)
        self.assertEqual(order,[('kill',987654,signal.SIGKILL),'restore'])
        self.assertTrue(json.loads((self.folder/'guardian.json').read_text())['verified'])
    def test_owner_eof_cancels_before_access(self):
        with patch.object(h.select,'select',return_value=([0],[],[])),patch.object(h.os,'read',return_value=b''):
            self.assertFalse(self.t.alive());self.assertTrue(self.t.cancelled)
    def test_preparation_follows_saved_receiver_version_without_capture(self):
        config=self.folder/'config';settings=config/'input-overlay-sender/settings.json'
        settings.parent.mkdir(parents=True)
        exe=self.folder/'fake-sender';exe.write_text('never executed')
        original_lstat=h.os.lstat
        def lstat(path,*args,**kwargs):
            return os.stat(exe) if str(path)=='/dev/input/event99' else original_lstat(path,*args,**kwargs)
        for i,protocol in enumerate((None,'legacy','current')):
            settings.write_text(json.dumps(dict(host='127.0.0.1',port=12345,name='synthetic-receiver',**({} if protocol is None else dict(protocol=protocol)))))
            folder=self.folder/f'plan-{i}'
            with patch.dict(h.os.environ,{'XDG_CONFIG_HOME':str(config)}),patch.object(h.subprocess,'check_output',return_value='info: /dev/input/event99 [keyboard] readable: synthetic\n') as command,patch.object(h,'identity',return_value={}),patch.object(h,'acl',return_value='synthetic'),patch.object(h.os,'lstat',side_effect=lstat),patch.object(h,'emit'):
                h.prepare(exe,folder)
            command.assert_called_once_with([str(exe),'--list-devices','-k','-m'],text=True)
            plan=json.loads((folder/'plan.json').read_text())
            self.assertEqual(plan['receiver']['protocol'],protocol or 'legacy')
            self.assertEqual(plan['receiver']['target'],'ws://127.0.0.1:12345/')
            self.assertEqual(plan['receiver']['name'],'synthetic-receiver')

    def test_invalid_destination_is_rejected_before_preparation_or_input_access(self):
        for config in ({},{'host':'ws://example/'},{'host':'localhost','port':0},{'host':'localhost','protocol':'unknown'},{'host':'localhost','keyboard':False,'mouse':False}):
            with self.assertRaises(RuntimeError):h.receiver(config)
        self.assertEqual(h.receiver({'host':'::1','name':'ipv6-test'})['target'],'ws://[::1]:16899/')

if __name__=='__main__':unittest.main()
