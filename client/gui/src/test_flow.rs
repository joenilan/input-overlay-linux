use nix::{
    sys::signal::{Signal, kill},
    unistd::Pid,
};
use serde_json::Value;
use std::{
    io::{BufRead, BufReader},
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::{Arc, Mutex, mpsc},
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

#[derive(Clone, Debug, PartialEq, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub enum TestPhase {
    Preparing,
    Ready,
    Authentication,
    Countdown(u32),
    Running(u32),
    Restoring,
    Complete,
    Cancelled,
    Error,
}
impl TestPhase {
    pub fn busy(&self) -> bool {
        matches!(
            self,
            Self::Authentication | Self::Countdown(_) | Self::Running(_) | Self::Restoring
        )
    }
    pub fn label(&self) -> String {
        match self {
            Self::Preparing => "Checking test devices…".into(),
            Self::Ready => "Ready — waiting for you".into(),
            Self::Authentication => "Waiting for local authentication".into(),
            Self::Countdown(n) => format!("Capture starts in {n}…"),
            Self::Running(n) => format!("TEST RUNNING · {n} seconds remaining"),
            Self::Restoring => "Stopping and restoring input access…".into(),
            Self::Complete => "Test finished · permissions restored".into(),
            Self::Cancelled => "Test cancelled · permissions verified".into(),
            Self::Error => "Test needs attention".into(),
        }
    }
}
#[derive(Clone, Debug, serde::Serialize)]
pub struct TestSnapshot {
    pub phase: TestPhase,
    pub devices: Vec<String>,
    pub detail: String,
    pub verified: bool,
    pub result: Option<String>,
}
impl Default for TestSnapshot {
    fn default() -> Self {
        Self {
            phase: TestPhase::Preparing,
            devices: vec![],
            detail: "No input is being captured. Device metadata only.".into(),
            verified: false,
            result: None,
        }
    }
}
enum Request {
    Prepare,
    Start,
    Cancel,
    Quit,
}
pub struct TestFlow {
    tx: mpsc::Sender<Request>,
    state: Arc<Mutex<TestSnapshot>>,
    thread: Option<thread::JoinHandle<()>>,
}
fn json_line(line: &str) -> Option<Value> {
    line.strip_prefix("TEST ")
        .and_then(|s| serde_json::from_str(s).ok())
}
fn check(helper: &PathBuf, plan: &PathBuf) -> bool {
    Command::new("/usr/bin/python3")
        .arg(helper)
        .arg("--verify")
        .arg(plan)
        .stdin(Stdio::null())
        .output()
        .is_ok_and(|o| o.status.success())
}
fn cancel(child: &mut Child) {
    child.stdin.take();
    let _ = kill(Pid::from_raw(child.id() as i32), Signal::SIGTERM);
}
fn message(s: &mut TestSnapshot, event: &Value) {
    match event["phase"].as_str().unwrap_or("") {
        "setup" => {
            s.detail =
                "Authenticated. Countdown runs before any temporary access is granted.".into();
        }
        "countdown" => {
            s.phase = TestPhase::Countdown(event["seconds"].as_u64().unwrap_or(5) as u32);
            s.detail = "Get ready. Watch the Windows OBS overlay; use only test input.".into();
        }
        "running" => {
            s.phase = TestPhase::Running(event["seconds"].as_u64().unwrap_or(0) as u32);
            s.detail =
                "Press test keys, click buttons, move the mouse and scroll while watching OBS."
                    .into();
        }
        "restoring" => {
            s.phase = TestPhase::Restoring;
            s.detail="Capture is stopping. Verifying the original permissions before declaring completion.".into();
        }
        "failure" => {
            s.detail = event["message"]
                .as_str()
                .unwrap_or("Test setup failed")
                .chars()
                .take(1024)
                .collect();
        }
        _ => {}
    }
}
impl TestFlow {
    pub fn new(sender: PathBuf, helper: PathBuf, demo: bool) -> Self {
        Self::with_auth(sender, helper, demo, PathBuf::from("/usr/bin/pkexec"))
    }
    fn with_auth(sender: PathBuf, helper: PathBuf, demo: bool, auth: PathBuf) -> Self {
        let (tx, rx) = mpsc::channel();
        let state = Arc::new(Mutex::new(TestSnapshot::default()));
        let shared = state.clone();
        let worker = thread::spawn(move || {
            let mut child: Option<Child> = None;
            let mut plan: Option<PathBuf> = None;
            let mut cancelled = false;
            let (lines_tx, lines_rx) = mpsc::sync_channel(128);
            let mut generation = 0u64;
            let mut cleanup_pending = false;
            let mut next_check = Instant::now();
            let mut prepare = true;
            loop {
                if prepare && child.is_none() && !cleanup_pending {
                    if demo {
                        let mut s = shared.lock().unwrap();
                        s.phase = TestPhase::Ready;
                        s.devices = vec!["DEMO · no device access".into()];
                        s.detail = "Demo only. No authentication or capture.".into();
                        prepare = false;
                        continue;
                    }
                    *shared.lock().unwrap() = TestSnapshot::default();
                    let base = std::env::var_os("XDG_CACHE_HOME")
                        .map(PathBuf::from)
                        .unwrap_or_else(|| {
                            PathBuf::from(std::env::var_os("HOME").unwrap_or_default())
                                .join(".cache")
                        });
                    let folder = base.join("input-overlay-sender/tests").join(format!(
                        "{}-{}",
                        std::process::id(),
                        SystemTime::now()
                            .duration_since(UNIX_EPOCH)
                            .unwrap()
                            .as_nanos()
                    ));
                    match Command::new("/usr/bin/python3")
                        .arg(&helper)
                        .arg("--prepare")
                        .arg(&sender)
                        .arg(&folder)
                        .stdin(Stdio::null())
                        .output()
                    {
                        Ok(output) => {
                            let event = String::from_utf8_lossy(&output.stdout)
                                .lines()
                                .filter_map(json_line)
                                .last();
                            let mut s = shared.lock().unwrap();
                            if output.status.success() {
                                if let Some(event) = event {
                                    plan = event["plan"].as_str().map(PathBuf::from);
                                    s.devices = event["devices"]
                                        .as_array()
                                        .map(|v| {
                                            v.iter()
                                                .filter_map(|x| x.as_str().map(str::to_owned))
                                                .collect()
                                        })
                                        .unwrap_or_default();
                                    s.phase = if plan.is_some() && !s.devices.is_empty() {
                                        TestPhase::Ready
                                    } else {
                                        TestPhase::Error
                                    };
                                    s.detail="Nothing is capturing. Confirm the exact temporary access below, then click Start test when OBS is visible.".into();
                                }
                            } else {
                                s.phase = TestPhase::Error;
                                s.detail = event
                                    .and_then(|e| e["message"].as_str().map(str::to_owned))
                                    .unwrap_or_else(|| {
                                        String::from_utf8_lossy(&output.stderr)
                                            .chars()
                                            .take(1024)
                                            .collect()
                                    });
                            }
                        }
                        Err(error) => {
                            let mut s = shared.lock().unwrap();
                            s.phase = TestPhase::Error;
                            s.detail = format!("Could not prepare the test: {error}");
                        }
                    }
                    prepare = false;
                }
                match rx.recv_timeout(Duration::from_millis(30)) {
                    Ok(Request::Prepare) => {
                        if child.is_none() && !cleanup_pending {
                            prepare = true;
                        }
                    }
                    Ok(Request::Start) => {
                        if demo
                            || cleanup_pending
                            || child.is_some()
                            || shared.lock().unwrap().phase != TestPhase::Authentication
                        {
                            continue;
                        }
                        let Some(path) = &plan else { continue };
                        cancelled = false;
                        generation += 1;
                        let mut command = Command::new(&auth);
                        command
                            .arg("/usr/bin/python3")
                            .arg(&helper)
                            .arg("--run")
                            .arg(path)
                            .stdin(Stdio::piped())
                            .stdout(Stdio::piped())
                            .stderr(Stdio::piped());
                        match command.spawn() {
                            Ok(mut process) => {
                                for stream in [
                                    process
                                        .stdout
                                        .take()
                                        .map(|s| Box::new(s) as Box<dyn std::io::Read + Send>),
                                    process
                                        .stderr
                                        .take()
                                        .map(|s| Box::new(s) as Box<dyn std::io::Read + Send>),
                                ]
                                .into_iter()
                                .flatten()
                                {
                                    let tx = lines_tx.clone();
                                    let run = generation;
                                    thread::spawn(move || {
                                        for line in
                                            BufReader::new(stream).lines().map_while(Result::ok)
                                        {
                                            let _ = tx.try_send((
                                                run,
                                                line.chars().take(4096).collect::<String>(),
                                            ));
                                        }
                                    });
                                }
                                child = Some(process);
                                let mut s = shared.lock().unwrap();
                                s.phase = TestPhase::Authentication;
                                s.detail="Complete the system authentication prompt. Capture has not started; a visible 5-second countdown follows.".into();
                                s.verified = false;
                            }
                            Err(error) => {
                                let mut s = shared.lock().unwrap();
                                s.phase = TestPhase::Error;
                                s.detail =
                                    format!("Could not request local authentication: {error}");
                            }
                        }
                    }
                    Ok(Request::Cancel) => {
                        cancelled = true;
                        if let Some(p) = child.as_mut() {
                            cancel(p);
                            let mut s = shared.lock().unwrap();
                            s.phase = TestPhase::Restoring;
                            s.detail="Cancel requested. Waiting for the authenticated helper to verify cleanup; dismiss its authentication dialog if still open.".into();
                        }
                    }
                    Ok(Request::Quit) | Err(mpsc::RecvTimeoutError::Disconnected) => {
                        if let Some(mut p) = child.take() {
                            cancel(&mut p);
                            let end = Instant::now() + Duration::from_secs(55);
                            while p.try_wait().ok().flatten().is_none() && Instant::now() < end {
                                thread::sleep(Duration::from_millis(30));
                            }
                        }
                        break;
                    }
                    Err(mpsc::RecvTimeoutError::Timeout) => {}
                }
                for (run, line) in lines_rx.try_iter() {
                    if run != generation || child.is_none() {
                        continue;
                    }
                    if let Some(event) = json_line(&line) {
                        if !cancelled || event["phase"] == "restoring" {
                            message(&mut shared.lock().unwrap(), &event);
                        }
                    }
                }
                if cleanup_pending && child.is_none() && Instant::now() >= next_check {
                    next_check = Instant::now() + Duration::from_secs(1);
                    if plan.as_ref().is_some_and(|p| check(&helper, p)) {
                        cleanup_pending = false;
                        let mut s = shared.lock().unwrap();
                        s.verified = true;
                        s.phase = TestPhase::Error;
                        s.detail="Original permissions and stopped sender now verified. Review test evidence before refreshing.".into();
                    }
                }
                if let Some(p) = child.as_mut() {
                    if let Ok(Some(status)) = p.try_wait() {
                        child.take();
                        generation += 1;
                        let path = plan.as_ref().unwrap();
                        let result_path = path.parent().unwrap().join("result.json");
                        let report = std::fs::read(&result_path)
                            .ok()
                            .and_then(|bytes| serde_json::from_slice::<Value>(&bytes).ok());
                        let verified = check(&helper, path);
                        cleanup_pending = !verified;
                        let mut s = shared.lock().unwrap();
                        s.verified = verified;
                        s.result = Some(result_path.to_string_lossy().into_owned());
                        if verified && cancelled {
                            s.phase = TestPhase::Cancelled;
                            s.detail="Stopped. Original input ACLs and no remaining sender independently verified.".into();
                        } else if verified
                            && status.success()
                            && report
                                .as_ref()
                                .is_some_and(|r| r["verified"] == true && r.get("error").is_none())
                        {
                            s.phase = TestPhase::Complete;
                            s.detail="30-second test ended. Capture stopped and original ACLs verified. Did the OBS overlay respond?".into();
                        } else {
                            s.phase = if verified {
                                TestPhase::Error
                            } else {
                                TestPhase::Restoring
                            };
                            s.detail = format!(
                                "{} {}",
                                report
                                    .as_ref()
                                    .and_then(|r| r["error"].as_str())
                                    .unwrap_or("Authentication or test setup did not complete."),
                                if verified {
                                    "Original permissions and stopped sender verified."
                                } else {
                                    "Cleanup is not yet verified; do not start another test. See test evidence."
                                }
                            );
                        }
                    }
                }
            }
        });
        Self {
            tx,
            state,
            thread: Some(worker),
        }
    }
    pub fn snapshot(&self) -> TestSnapshot {
        self.state.lock().unwrap().clone()
    }
    pub fn prepare(&self) {
        let _ = self.tx.send(Request::Prepare);
    }
    pub fn start(&self) {
        let mut s = self.state.lock().unwrap();
        if s.phase != TestPhase::Ready {
            return;
        }
        s.phase = TestPhase::Authentication;
        s.detail = "Requesting local authentication; capture has not started.".into();
        let _ = self.tx.send(Request::Start);
    }
    pub fn cancel(&self) {
        let _ = self.tx.send(Request::Cancel);
    }
}
impl Drop for TestFlow {
    fn drop(&mut self) {
        let _ = self.tx.send(Request::Quit);
        if let Some(worker) = self.thread.take() {
            let _ = worker.join();
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn states_do_not_capture_until_start() {
        assert!(!TestPhase::Ready.busy());
        assert!(TestPhase::Authentication.busy());
        assert!(TestPhase::Countdown(5).busy());
        assert!(TestPhase::Running(30).busy());
    }
    #[test]
    fn explicit_countdown_and_cleanup_messages() {
        let mut s = TestSnapshot::default();
        message(
            &mut s,
            &serde_json::json!({"phase":"countdown","seconds":5}),
        );
        assert_eq!(s.phase, TestPhase::Countdown(5));
        message(&mut s, &serde_json::json!({"phase":"running","seconds":30}));
        assert_eq!(s.phase, TestPhase::Running(30));
        message(&mut s, &serde_json::json!({"phase":"restoring"}));
        assert_eq!(s.phase, TestPhase::Restoring);
        assert!(!s.verified);
    }
}

#[cfg(test)]
mod lifecycle_tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    fn until(flow: &TestFlow, predicate: impl Fn(&TestSnapshot) -> bool) {
        let end = Instant::now() + Duration::from_secs(3);
        while Instant::now() < end {
            if predicate(&flow.snapshot()) {
                return;
            }
            thread::sleep(Duration::from_millis(10));
        }
        panic!("state: {:?}", flow.snapshot());
    }
    #[test]
    fn preparation_waits_for_start_then_cancel_verifies_cleanup() {
        let folder = std::env::temp_dir().join(format!("overlay-testflow-{}", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        let helper = folder.join("fake-helper.py");
        let plan = folder.join("plan.json");
        std::fs::write(&plan, "{}").unwrap();
        std::fs::write(&helper,format!("import sys,json\nif sys.argv[1]=='--prepare':print('TEST '+json.dumps(dict(phase='ready',plan={:?},devices=['synthetic-only'])))\n",plan.to_string_lossy())).unwrap();
        let auth = folder.join("fake-auth");
        std::fs::write(&auth,"#!/usr/bin/python3\nimport signal,sys,time\nsignal.signal(signal.SIGTERM,lambda *_:sys.exit(0))\nprint('TEST {\"phase\":\"countdown\",\"seconds\":5}',flush=True)\nwhile sys.stdin.buffer.read(1):pass\n").unwrap();
        std::fs::set_permissions(&auth, std::fs::Permissions::from_mode(0o700)).unwrap();
        let flow = TestFlow::with_auth(folder.join("never-capture"), helper, false, auth);
        until(&flow, |s| s.phase == TestPhase::Ready);
        thread::sleep(Duration::from_millis(80));
        assert_eq!(flow.snapshot().phase, TestPhase::Ready);
        flow.start();
        until(&flow, |s| s.phase == TestPhase::Countdown(5));
        flow.start();
        flow.cancel();
        until(&flow, |s| s.phase == TestPhase::Cancelled);
        assert!(flow.snapshot().verified);
        thread::sleep(Duration::from_millis(80));
        assert_eq!(flow.snapshot().phase, TestPhase::Cancelled);
        drop(flow);
        std::fs::remove_dir_all(folder).unwrap();
    }
}
