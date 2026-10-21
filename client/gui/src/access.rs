use crate::model::Settings;
use std::{
    io,
    path::Path,
    process::{Child, Command, ExitStatus, Stdio},
};

pub enum Action {
    Install(Settings),
    Remove,
}

pub struct AccessProcess {
    pub child: Option<Child>,
    action: Option<Action>,
}

impl AccessProcess {
    pub fn start(auth: &Path, helper: &Path, sender: &Path, action: Action) -> io::Result<Self> {
        let mut command = Command::new(auth);
        command.arg("/usr/bin/python3").arg(helper);
        match &action {
            Action::Install(_) => {
                command.arg("--install").arg(sender).arg("--controlled");
            }
            Action::Remove => {
                command.arg("--remove");
            }
        }
        let child = command
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()?;
        Ok(Self { child: Some(child), action: Some(action) })
    }

    pub fn cancel(&mut self) {
        let active = self.action.take().is_some(); // Late success cannot start capture after cancellation.
        if let Some(child) = &mut self.child {
            child.stdin.take(); // Controlled installer rolls back on owner loss.
            if active {
                // Cooperative once Python starts, also cancels a pending pkexec prompt.
                let _ = nix::sys::signal::kill(nix::unistd::Pid::from_raw(child.id() as i32), nix::sys::signal::Signal::SIGTERM);
            }
        }
    }

    pub fn try_finish(&mut self) -> io::Result<Option<(ExitStatus, Option<Action>)>> {
        let Some(child) = &mut self.child else { return Ok(None) };
        let Some(status) = child.try_wait()? else { return Ok(None) };
        self.child.take();
        Ok(Some((status, self.action.take())))
    }
}

impl Drop for AccessProcess {
    fn drop(&mut self) {
        self.cancel();
        if let Some(mut child) = self.child.take() {
            // A privileged installer may briefly finish rollback after its pipe
            // closes. Reap it without blocking the UI or starting another sender.
            std::thread::spawn(move || { let _ = child.wait(); });
        }
    }
}
