use crate::model::{Phase, Settings, Snapshot};
use crate::access::{AccessProcess, Action as AccessAction};
use nix::{
    sys::signal::{Signal, kill},
    unistd::Pid,
};
use std::{
    io::Read,
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::{Arc, Mutex, mpsc},
    thread,
    time::{Duration, Instant},
};

enum Request {
    Connect(Settings),
    ApproveAccess(Settings),
    RemoveAccess,
    Disconnect,
    Refresh,
    Clear,
    Quit,
}
pub struct Supervisor {
    tx: mpsc::Sender<Request>,
    pub state: Arc<Mutex<Snapshot>>,
    thread: Option<thread::JoinHandle<()>>,
}
struct OwnedSender {
    child: Child,
}
impl OwnedSender {
    fn stop(&mut self) {
        if self.child.try_wait().ok().flatten().is_some() {
            return;
        }
        // Closing the pipe also handles GUI crashes: core exits when its owner disappears.
        self.child.stdin.take();
        let _ = kill(Pid::from_raw(self.child.id() as i32), Signal::SIGINT);
        let deadline = Instant::now() + Duration::from_secs(2);
        loop {
            if self.child.try_wait().ok().flatten().is_some() {
                return;
            }
            if Instant::now() >= deadline {
                break;
            }
            thread::sleep(Duration::from_millis(10));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
impl Drop for OwnedSender {
    fn drop(&mut self) {
        self.stop();
    }
}
fn command(path: &PathBuf, settings: &Settings) -> Result<Command, String> {
    let endpoint = settings.endpoint()?;
    let mut command = Command::new(path);
    command.args(["-a", &endpoint, "-n", settings.name.trim()]);
    command.args(["--protocol", &settings.protocol]);
    if settings.keyboard {
        command.arg("-k");
    }
    if settings.mouse {
        command.arg("-m");
    }
    if !settings.filter.trim().is_empty() {
        command.args(["--devices", settings.filter.trim()]);
    }
    command
        .env("IO_CLIENT_CONTROL_STDIN", "1")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    Ok(command)
}
fn needs_access(path: &PathBuf, settings: &Settings) -> Result<bool, String> {
    let mut command = Command::new(path);
    command.arg("--list-devices");
    if settings.keyboard { command.arg("-k"); }
    if settings.mouse { command.arg("-m"); }
    if !settings.filter.trim().is_empty() { command.args(["--devices", settings.filter.trim()]); }
    let output = command.stdin(Stdio::null()).output().map_err(|e| e.to_string())?;
    if !output.status.success() { return Err("Could not check keyboard/mouse access; see Devices.".into()); }
    Ok(String::from_utf8_lossy(&output.stdout).contains("DENIED"))
}
fn reader(input: impl Read + Send + 'static, generation: u64, tx: mpsc::SyncSender<(u64, String)>) {
    thread::spawn(move || {
        let mut line = Vec::with_capacity(1024);
        for byte in input.bytes() {
            let Ok(byte) = byte else { break };
            if byte == b'\n' {
                let _ = tx.try_send((generation, String::from_utf8_lossy(&line).into_owned()));
                line.clear();
            } else if line.len() < 1024 {
                line.push(byte);
            }
        }
        if !line.is_empty() {
            let _ = tx.try_send((generation, String::from_utf8_lossy(&line).into_owned()));
        }
    });
}
impl Supervisor {
    pub fn new(path: PathBuf, demo: bool) -> Self {
        let sibling = path.parent().unwrap_or(std::path::Path::new("."));
        let helper = sibling.join("input-overlay-access-setup.py");
        #[cfg(debug_assertions)]
        let helper = if helper.exists() { helper } else { PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("access_setup.py") };
        Self::with_access(path, demo, helper, PathBuf::from("/usr/bin/pkexec"))
    }
    fn with_access(path: PathBuf, demo: bool, helper: PathBuf, auth: PathBuf) -> Self {
        let (tx, rx) = mpsc::channel();
        let state = Arc::new(Mutex::new(Snapshot::default()));
        let shared = state.clone();
        let worker = thread::spawn(move || {
            let mut sender: Option<OwnedSender> = None;
            let mut access: Option<AccessProcess> = None;
            let mut pending_connect: Option<Settings> = None;
            let mut retry: Option<(Instant, Settings)> = None;
            let mut active_settings: Option<Settings> = None;
            let mut generation = 0u64;
            let (logs_tx, logs_rx) = mpsc::sync_channel(512);
            let mut demo_running = false;
            let mut next_devices = Instant::now();
            loop {
                if pending_connect.is_none() && retry.as_ref().is_some_and(|(at,_)| Instant::now() >= *at) {
                    pending_connect = retry.take().map(|(_,settings)| settings);
                }
                let request = if let Some(settings) = pending_connect.take() {
                    // Honor a queued cancellation/quit before an automatic connect.
                    match rx.try_recv() {
                        Ok(request) => { pending_connect = Some(settings); Ok(request) }
                        Err(mpsc::TryRecvError::Empty) => Ok(Request::Connect(settings)),
                        Err(mpsc::TryRecvError::Disconnected) => Err(mpsc::RecvTimeoutError::Disconnected),
                    }
                } else { rx.recv_timeout(Duration::from_millis(20)) };
                match request {
                    Ok(Request::Quit) | Err(mpsc::RecvTimeoutError::Disconnected) => {
                        drop(sender.take());
                        drop(access.take());
                        break;
                    }
                    Ok(Request::Clear) => shared.lock().unwrap().logs.clear(),
                    Ok(Request::Refresh) => next_devices = Instant::now(),
                    Ok(Request::Disconnect) => {
                        pending_connect = None;
                        retry = None;
                        active_settings = None;
                        if let Some(access) = &mut access { access.cancel(); }
                        generation += 1;
                        shared.lock().unwrap().phase = Phase::Stopping;
                        drop(sender.take());
                        demo_running = false;
                        let mut s = shared.lock().unwrap();
                        s.sender_pid = None;
                        s.phase = if access.is_some() { Phase::Stopping } else { Phase::Disconnected };
                        s.detail = if access.is_some() { "Cancelling input-access approval; sender is off".into() } else { "Sender stopped".into() };
                        s.log("Disconnected; sender process stopped.");
                    }
                    Ok(Request::Connect(settings)) => {
                        if sender.is_some() || access.is_some() || demo_running {
                            continue;
                        }
                        retry = None;
                        let mut cmd = match command(&path, &settings) {
                            Ok(command) => command,
                            Err(error) => {
                                let mut s = shared.lock().unwrap();
                                s.phase = Phase::Error;
                                s.detail = error.clone();
                                s.log(&error);
                                continue;
                            }
                        };
                        if !demo {
                            match needs_access(&path, &settings) {
                                Ok(true) => {
                                    let mut s = shared.lock().unwrap();
                                    s.phase = Phase::AccessNeeded;
                                    s.permission_denied = true;
                                    s.detail = "Approve keyboard/mouse access once, then the sender will turn on.".into();
                                    continue;
                                }
                                Ok(false) => {}
                                Err(error) => {
                                    let mut s = shared.lock().unwrap();
                                    s.phase = Phase::Error; s.detail = error; continue;
                                }
                            }
                        }
                        {
                            let mut s = shared.lock().unwrap();
                            s.phase = Phase::Connecting;
                            s.metrics.clear();
                            s.permission_denied = false;
                            s.detail = "Connecting to OBS…".into();
                        }
                        generation += 1;
                        if demo {
                            demo_running = true;
                            let mut s = shared.lock().unwrap();
                            s.phase = Phase::Capturing;
                            s.detail = "Demo — no input captured or transmitted".into();
                            s.log(
                                "Demo connection started; no sender process or network connection.",
                            );
                        } else {
                            match cmd.spawn() {
                                Ok(mut child) => {
                                    active_settings = Some(settings);
                                    shared.lock().unwrap().sender_pid = Some(child.id());
                                    if let Some(stdout) = child.stdout.take() {
                                        reader(stdout, generation, logs_tx.clone());
                                    }
                                    if let Some(stderr) = child.stderr.take() {
                                        reader(stderr, generation, logs_tx.clone());
                                    }
                                    sender = Some(OwnedSender { child });
                                }
                                Err(error) => {
                                    let mut s = shared.lock().unwrap();
                                    s.phase = Phase::Error;
                                    s.detail = format!("Could not start sender: {error}");
                                    let detail = s.detail.clone();
                                    s.log(&detail);
                                }
                            }
                        }
                    }
                    Ok(request @ (Request::ApproveAccess(_) | Request::RemoveAccess)) => {
                        if sender.is_some() || access.is_some() || demo_running { continue; }
                        retry = None;
                        pending_connect = None;
                        let action = match request {
                            Request::ApproveAccess(settings) => {
                                if let Err(error) = settings.endpoint() {
                                    let mut s = shared.lock().unwrap();
                                    s.phase = Phase::Error; s.detail = error; continue;
                                }
                                AccessAction::Install(settings)
                            }
                            _ => AccessAction::Remove,
                        };
                        if demo {
                            let mut s = shared.lock().unwrap();
                            s.phase = Phase::Disconnected;
                            s.detail = "Demo — input permissions are unchanged".into();
                            continue;
                        }
                        generation += 1;
                        match AccessProcess::start(&auth, &helper, &path, action) {
                            Ok(mut process) => {
                                let child = process.child.as_mut().unwrap();
                                if let Some(stdout) = child.stdout.take() { reader(stdout, generation, logs_tx.clone()); }
                                if let Some(stderr) = child.stderr.take() { reader(stderr, generation, logs_tx.clone()); }
                                access = Some(process);
                                let mut s = shared.lock().unwrap();
                                s.phase = Phase::SettingUp;
                                s.detail = "Approve the Fedora password prompt. Cancel leaves the sender off.".into();
                            }
                            Err(error) => {
                                let mut s = shared.lock().unwrap();
                                s.phase = Phase::Error;
                                s.detail = format!("Could not open input-access approval: {error}");
                            }
                        }
                    }
                    Err(mpsc::RecvTimeoutError::Timeout) => {}
                }
                for (id, line) in logs_rx.try_iter() {
                    if id == generation {
                        shared.lock().unwrap().sender_line(&line);
                    } else if access.is_some() {
                        shared.lock().unwrap().log(&line);
                    }
                }
                if let Some(process) = &mut access {
                    match process.try_finish() {
                        Ok(Some((status, action))) => {
                            let mut s = shared.lock().unwrap();
                            if let Some(action) = action {
                                if status.success() {
                                    match action {
                                        AccessAction::Install(settings) => {
                                            s.phase = Phase::Connecting;
                                            s.detail = "Input access approved. Connecting to OBS…".into();
                                            pending_connect = Some(settings);
                                        }
                                        AccessAction::Remove => {
                                            s.phase = Phase::Disconnected;
                                            s.detail = "Input access removed; sender is off".into();
                                        }
                                    }
                                } else {
                                    s.phase = if matches!(status.code(), Some(126 | 127)) { Phase::Disconnected } else { Phase::Error };
                                    s.detail = if matches!(status.code(), Some(126 | 127)) {
                                        "Approval cancelled; sender is off".into()
                                    } else { "Input access setup did not finish. See Console for details.".into() };
                                }
                            } else {
                                s.phase = Phase::Disconnected;
                                s.detail = "Approval cancelled; sender is off".into();
                            }
                            next_devices = Instant::now();
                            access.take();
                        }
                        Err(error) => {
                            let mut s = shared.lock().unwrap();
                            s.phase = Phase::Error; s.detail = format!("Input access setup failed: {error}");
                            access.take();
                        }
                        _ => {}
                    }
                }
                if let Some(owned) = sender.as_mut() {
                    if let Ok(Some(exit)) = owned.child.try_wait() {
                        generation += 1;
                        let mut s = shared.lock().unwrap();
                        s.sender_pid = None;
                        if let Some(settings) = active_settings.take().filter(|_|exit.code()==Some(1)) {
                            // Core exit 1 means connection failure/loss. It has
                            // closed all input streams; a fresh core waits for
                            // a successful handshake before reopening them and
                            // sends its neutral state to the new OBS instance.
                            retry = Some((Instant::now()+Duration::from_secs(2),settings));
                            s.phase = Phase::Reconnecting;
                            s.detail = "OBS is unavailable. Retrying automatically; Turn off cancels.".into();
                        } else {
                            s.phase = Phase::Error;
                            s.detail = format!("Sender stopped ({exit}); check receiver and input access");
                        }
                        let detail = s.detail.clone();
                        s.log(&detail);
                        sender.take();
                    }
                }
                if Instant::now() >= next_devices {
                    shared.lock().unwrap().access_configured = !demo && (
                        std::path::Path::new("/etc/udev/rules.d/71-input-overlay-sender.rules").is_file() ||
                        std::path::Path::new("/usr/local/libexec/input-overlay-access.py").is_file() ||
                        std::path::Path::new("/var/lib/input-overlay-sender").is_dir()
                    );
                    if demo {
                        shared.lock().unwrap().devices = vec![
                            "Demo keyboard · readable".into(),
                            "Demo mouse · readable".into(),
                        ];
                    } else {
                        match Command::new(&path)
                            .arg("--list-devices")
                            .stdin(Stdio::null())
                            .output()
                        {
                            Ok(output) => {
                                let text = String::from_utf8_lossy(&output.stdout);
                                let mut s = shared.lock().unwrap();
                                s.permission_denied = text.contains("DENIED");
                                s.devices = text
                                    .lines()
                                    .filter(|l| {
                                        l.contains("/dev/input/") || l.starts_with("error:")
                                    })
                                    .take(100)
                                    .map(|l| l.chars().take(512).collect())
                                    .collect();
                                if s.devices.is_empty() {
                                    s.devices.push("No appropriate devices found".into());
                                }
                            }
                            Err(error) => {
                                shared.lock().unwrap().devices =
                                    vec![format!("Sender unavailable: {error}")]
                            }
                        }
                    }
                    next_devices = Instant::now() + Duration::from_secs(2);
                }
            }
        });
        Self {
            tx,
            state,
            thread: Some(worker),
        }
    }
    pub fn snapshot(&self) -> Snapshot {
        self.state.lock().unwrap().clone()
    }
    pub fn connect(&self, settings: Settings) {
        let mut state = self.state.lock().unwrap();
        if state.phase.running() {
            return;
        }
        state.phase = Phase::Connecting;
        let _ = self.tx.send(Request::Connect(settings));
    }
    pub fn disconnect(&self) {
        let _ = self.tx.send(Request::Disconnect);
    }
    pub fn approve_and_connect(&self, settings: Settings) {
        let mut state = self.state.lock().unwrap();
        if state.phase.running() { return; }
        state.phase = Phase::SettingUp;
        let _ = self.tx.send(Request::ApproveAccess(settings));
    }
    pub fn remove_access(&self) {
        let mut state = self.state.lock().unwrap();
        if state.phase.running() { return; }
        state.phase = Phase::SettingUp;
        let _ = self.tx.send(Request::RemoveAccess);
    }
    pub fn refresh(&self) {
        let _ = self.tx.send(Request::Refresh);
    }
    pub fn clear(&self) {
        let _ = self.tx.send(Request::Clear);
    }
}
impl Drop for Supervisor {
    fn drop(&mut self) {
        let _ = self.tx.send(Request::Quit);
        if let Some(t) = self.thread.take() {
            let _ = t.join();
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn settings() -> Settings { Settings {host:"127.0.0.1".into(),name:"synthetic-test".into(),..Settings::default()} }
    struct AccessFixture {
        folder: PathBuf,
        sender: PathBuf,
        helper: PathBuf,
        auth: PathBuf,
    }
    impl AccessFixture {
        fn new(mode: &str) -> Self {
            use std::os::unix::fs::PermissionsExt;
            static NEXT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
            let folder = std::env::temp_dir().join(format!("input-overlay-access-fixture-{}-{}", std::process::id(), NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed)));
            std::fs::create_dir(&folder).unwrap();
            let sender = folder.join("io_client");
            let auth = folder.join("fake-auth");
            let helper = folder.join("access_setup.py");
            let location = serde_json::to_string(&folder.to_string_lossy()).unwrap();
            std::fs::write(&sender, format!(r#"#!/usr/bin/python3
import os,sys,pathlib
p=pathlib.Path({location})
if '--list-devices' in sys.argv:
 print('info: /dev/input/event999 [keyboard] '+('readable' if (p/'allowed').exists() else 'DENIED')+': synthetic')
 sys.exit(0)
with (p/'starts').open('a') as f:f.write(str(os.getpid())+'\n')
print('info: CAPTURING synthetic (no input APIs)',flush=True)
sys.stdin.buffer.read()
"#)).unwrap();
            std::fs::write(&auth, format!(r#"#!/usr/bin/python3
import os,sys,pathlib,signal,time,json
p=pathlib.Path({location})
assert sys.argv[1]=='/usr/bin/python3'
assert sys.argv[2]==str(p/'access_setup.py')
with (p/'auth-calls').open('a') as f:f.write(json.dumps(sys.argv[1:])+'\n')
(p/'auth-pid').write_text(str(os.getpid()))
mode={mode:?}
if mode=='cancel':sys.exit(126)
if mode=='failure':
 print('Synthetic setup error',flush=True)
 sys.exit(1)
if mode in ('late','owner-loss'):
 signal.signal(signal.SIGTERM,signal.SIG_IGN)
 (p/'waiting').touch()
 if mode=='late':
  while not (p/'release').exists():time.sleep(.01)
 else:sys.stdin.buffer.read()
if '--remove' in sys.argv:(p/'allowed').unlink(missing_ok=True)
else:
 assert '--controlled' in sys.argv
 assert sys.argv[4]==str(p/'io_client')
 (p/'allowed').touch()
"#)).unwrap();
            std::fs::write(&helper, "# Never executed; fake authentication only.").unwrap();
            for path in [&sender, &auth] { std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o700)).unwrap(); }
            Self { folder, sender, helper, auth }
        }
        fn supervisor(&self) -> Supervisor {
            Supervisor::with_access(self.sender.clone(), false, self.helper.clone(), self.auth.clone())
        }
        fn network_sender(&self) {
            let location = serde_json::to_string(&self.folder.to_string_lossy()).unwrap();
            std::fs::write(&self.sender,format!(r#"#!/usr/bin/python3
import os,sys,pathlib,select
p=pathlib.Path({location})
if '--list-devices' in sys.argv:sys.exit(0)
with (p/'starts').open('a') as f:f.write(str(os.getpid())+'\n')
if not (p/'online').exists():sys.exit(1)
print('info: Network init done.',flush=True)
print('info: CAPTURING synthetic (no input APIs)',flush=True)
while (p/'online').exists():
 if select.select([sys.stdin],[],[],.01)[0] and not os.read(0,4096):sys.exit(0)
sys.exit(1)
"#)).unwrap();
        }
        fn starts(&self) -> usize {
            std::fs::read_to_string(self.file("starts")).unwrap_or_default().lines().count()
        }
        fn file(&self, name: &str) -> PathBuf { self.folder.join(name) }
        fn await_file(&self, name: &str) {
            let end = Instant::now() + Duration::from_secs(3);
            while !self.file(name).exists() && Instant::now() < end { thread::sleep(Duration::from_millis(10)); }
            assert!(self.file(name).exists(), "missing {name}");
        }
    }
    impl Drop for AccessFixture {
        fn drop(&mut self) { let _ = std::fs::remove_dir_all(&self.folder); }
    }
    fn wait(s: &Supervisor, p: Phase) {
        let until = Instant::now() + Duration::from_secs(3);
        while Instant::now() < until {
            if s.snapshot().phase == p {
                return;
            }
            thread::sleep(Duration::from_millis(10));
        }
        panic!("unexpected supervisor state: {:?}", s.snapshot());
    }
    #[test]
    fn arguments_never_enable_controllers() {
        let c = command(&PathBuf::from("sender"), &settings()).unwrap();
        let args: Vec<_> = c.get_args().collect();
        assert!(args.contains(&std::ffi::OsStr::new("-k")));
        assert!(args.contains(&std::ffi::OsStr::new("-m")));
        assert!(!args.contains(&std::ffi::OsStr::new("-g")));
        for protocol in ["legacy", "current"] {
            let settings = Settings { protocol: protocol.into(), ..settings() };
            let command = command(&PathBuf::from("sender"), &settings).unwrap();
            let args: Vec<_> = command.get_args().collect();
            assert!(args.windows(2).any(|a| a == ["--protocol", protocol]));
        }
    }
    #[test]
    fn first_use_waits_for_approval_then_turns_on_and_reuses_access() {
        let f = AccessFixture::new("success");
        let s = f.supervisor();
        s.connect(settings());
        wait(&s, Phase::AccessNeeded);
        assert!(!f.file("auth-calls").exists());
        assert!(!f.file("starts").exists());
        s.approve_and_connect(settings());
        s.approve_and_connect(settings());
        wait(&s, Phase::Capturing);
        assert_eq!(std::fs::read_to_string(f.file("auth-calls")).unwrap().lines().count(), 1);
        s.disconnect();
        wait(&s, Phase::Disconnected);
        s.connect(settings());
        wait(&s, Phase::Capturing);
        assert_eq!(std::fs::read_to_string(f.file("auth-calls")).unwrap().lines().count(), 1);
        s.disconnect();
        wait(&s, Phase::Disconnected);
        s.remove_access();
        wait(&s, Phase::Disconnected);
        assert!(!f.file("allowed").exists());
        assert_eq!(std::fs::read_to_string(f.file("starts")).unwrap().lines().count(), 2);
    }
    #[test]
    fn rejected_or_failed_approval_never_starts_sender() {
        for (mode, phase) in [("cancel", Phase::Disconnected), ("failure", Phase::Error)] {
            let f = AccessFixture::new(mode);
            let s = f.supervisor();
            s.approve_and_connect(settings());
            wait(&s, phase);
            assert!(!f.file("starts").exists());
        }
    }
    #[test]
    fn cancelled_approval_cannot_turn_on_after_late_success() {
        let f = AccessFixture::new("late");
        let s = f.supervisor();
        s.approve_and_connect(settings());
        f.await_file("waiting");
        s.disconnect();
        wait(&s, Phase::Stopping);
        std::fs::write(f.file("release"), "").unwrap();
        f.await_file("allowed");
        wait(&s, Phase::Disconnected);
        thread::sleep(Duration::from_millis(150));
        assert_eq!(s.snapshot().phase, Phase::Disconnected);
        assert!(!f.file("starts").exists());
    }
    #[test]
    fn quit_during_approval_closes_owner_and_does_not_block() {
        let f = AccessFixture::new("owner-loss");
        let s = f.supervisor();
        s.approve_and_connect(settings());
        f.await_file("waiting");
        let started = Instant::now();
        drop(s);
        assert!(started.elapsed() < Duration::from_secs(1));
        let pid = std::fs::read_to_string(f.file("auth-pid")).unwrap();
        let proc = PathBuf::from(format!("/proc/{pid}"));
        let end = Instant::now() + Duration::from_secs(2);
        while proc.exists() && Instant::now() < end { thread::sleep(Duration::from_millis(10)); }
        assert!(!proc.exists());
        assert!(!f.file("starts").exists());
    }
    #[test]
    fn owned_child_is_reaped_on_disconnect_and_quit() {
        use std::os::unix::fs::PermissionsExt;
        let path =
            std::env::temp_dir().join(format!("input-overlay-fixture-{}", std::process::id()));
        std::fs::write(
            &path,
            r#"#!/bin/sh
if [ "$1" = --list-devices ]; then exit 0; fi
echo fixture-pid $$
echo 'info: Network init done.'
exec cat >/dev/null
"#,
        )
        .unwrap();
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o700)).unwrap();
        let s = Supervisor::new(path.clone(), false);
        for _ in 0..3 {
            s.connect(settings());
            wait(&s, Phase::Connected);
            s.disconnect();
            wait(&s, Phase::Disconnected);
            for line in s
                .snapshot()
                .logs
                .iter()
                .filter(|l| l.starts_with("fixture-pid "))
            {
                let pid = line.split_whitespace().nth(1).unwrap();
                assert!(!std::path::Path::new(&format!("/proc/{pid}")).exists());
            }
        }
        s.connect(settings());
        wait(&s, Phase::Connected);
        drop(s);
        std::fs::remove_file(path).unwrap();
    }
    #[test]
    fn exited_sender_cannot_be_resurrected_by_late_logs() {
        use std::os::unix::fs::PermissionsExt;
        let path =
            std::env::temp_dir().join(format!("input-overlay-exit-fixture-{}", std::process::id()));
        std::fs::write(
            &path,
            r#"#!/bin/sh
if [ "$1" = --list-devices ]; then exit 0; fi
echo 'info: Network init done.'
echo 'info: CAPTURING fixture'
exit 7
"#,
        )
        .unwrap();
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o700)).unwrap();
        let supervisor = Supervisor::new(path.clone(), false);
        supervisor.connect(settings());
        wait(&supervisor, Phase::Error);
        thread::sleep(Duration::from_millis(100));
        assert_eq!(supervisor.snapshot().phase, Phase::Error);
        drop(supervisor);
        std::fs::remove_file(path).unwrap();
    }
    #[test]
    fn repeated_toggles_and_invalid_receiver() {
        let s = Supervisor::new(PathBuf::from("unused"), true);
        for _ in 0..5 {
            s.connect(settings());
            wait(&s, Phase::Capturing);
            s.disconnect();
            wait(&s, Phase::Disconnected);
        }
        let mut invalid = settings();
        invalid.port = "wrong".into();
        s.connect(invalid);
        wait(&s, Phase::Error);
    }
    #[test]
    fn obs_restarts_reconnect_with_fresh_children_and_turn_off_cancels_retries() {
        let f=AccessFixture::new("success");f.network_sender();
        let s=f.supervisor();
        s.connect(settings());
        wait(&s,Phase::Reconnecting); // OBS can be closed when Turn on is pressed.
        assert!(s.snapshot().phase.running());
        std::fs::write(f.file("online"),"").unwrap();
        wait(&s,Phase::Capturing);
        for _ in 0..2 {
            let previous=s.snapshot().sender_pid.unwrap();
            std::fs::remove_file(f.file("online")).unwrap();
            wait(&s,Phase::Reconnecting);
            assert!(s.snapshot().sender_pid.is_none());
            assert!(!PathBuf::from(format!("/proc/{previous}")).exists());
            std::fs::write(f.file("online"),"").unwrap();
            wait(&s,Phase::Capturing);
            assert_ne!(s.snapshot().sender_pid,Some(previous));
        }
        std::fs::remove_file(f.file("online")).unwrap();
        wait(&s,Phase::Reconnecting);
        s.disconnect();wait(&s,Phase::Disconnected);
        let starts=f.starts();
        std::fs::write(f.file("online"),"").unwrap();
        thread::sleep(Duration::from_millis(2200));
        assert_eq!(s.snapshot().phase,Phase::Disconnected);
        assert_eq!(f.starts(),starts);
        s.connect(settings());wait(&s,Phase::Capturing);
        s.disconnect();wait(&s,Phase::Disconnected);
    }
    #[test]
    fn quit_while_waiting_for_obs_cancels_all_future_retries() {
        let f=AccessFixture::new("success");f.network_sender();
        let s=f.supervisor();s.connect(settings());
        wait(&s,Phase::Reconnecting);
        drop(s);
        let starts=f.starts();
        std::fs::write(f.file("online"),"").unwrap();
        thread::sleep(Duration::from_millis(2200));
        assert_eq!(f.starts(),starts);
        for pid in std::fs::read_to_string(f.file("starts")).unwrap().lines() {
            assert!(!PathBuf::from(format!("/proc/{pid}")).exists());
        }
    }
}
