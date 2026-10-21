use std::{
    fs::{File, OpenOptions},
    io::{self, Read, Write},
    os::unix::{
        fs::{FileTypeExt, OpenOptionsExt},
        net::{UnixListener, UnixStream},
    },
    path::PathBuf,
    time::Duration,
};
pub struct Instance {
    _lock: File,
    listener: UnixListener,
    path: PathBuf,
}
pub fn claim(hidden: bool, demo: bool) -> io::Result<Option<Instance>> {
    let directory = std::env::var_os("XDG_RUNTIME_DIR")
        .map(PathBuf::from)
        .ok_or_else(|| io::Error::other("XDG_RUNTIME_DIR is missing"))?;
    let stem = if demo {
        "input-overlay-sender-demo"
    } else {
        "input-overlay-sender"
    };
    let lock = OpenOptions::new()
        .create(true)
        .truncate(false)
        .write(true)
        .mode(0o600)
        .open(directory.join(format!("{stem}.lock")))?;
    let path = directory.join(format!("{stem}.sock"));
    match lock.try_lock() {
        Ok(()) => {
            if std::fs::symlink_metadata(&path).is_ok_and(|m| m.file_type().is_socket()) {
                std::fs::remove_file(&path)?;
            }
            let listener = UnixListener::bind(&path)?;
            listener.set_nonblocking(true)?;
            Ok(Some(Instance {
                _lock: lock,
                listener,
                path,
            }))
        }
        Err(std::fs::TryLockError::WouldBlock) => {
            let deadline = std::time::Instant::now() + Duration::from_secs(2);
            let mut stream = loop {
                match UnixStream::connect(&path) {
                    Ok(stream) => break stream,
                    Err(_) if std::time::Instant::now() < deadline => {
                        std::thread::sleep(Duration::from_millis(20))
                    }
                    Err(error) => return Err(error),
                }
            };
            stream.set_write_timeout(Some(Duration::from_secs(1)))?;
            let token = std::env::var("XDG_ACTIVATION_TOKEN").unwrap_or_default();
            let token: String = token
                .chars()
                .filter(|c| c.is_ascii_graphic())
                .take(256)
                .collect();
            let message = if hidden {
                "hidden\n".to_owned()
            } else {
                format!("show {token}\n")
            };
            stream.write_all(message.as_bytes())?;
            Ok(None)
        }
        Err(std::fs::TryLockError::Error(error)) => Err(error),
    }
}
impl Instance {
    pub fn requests(&self) -> Vec<Option<String>> {
        let mut requests = vec![];
        // Bound one UI tick even if another local process sends repeated requests.
        for _ in 0..8 {
            let Ok((mut stream, _)) = self.listener.accept() else {
                break;
            };
            let _ = stream.set_read_timeout(Some(Duration::from_millis(10)));
            let mut buffer = [0u8; 300];
            let n = stream.read(&mut buffer).unwrap_or(0);
            let request = String::from_utf8_lossy(&buffer[..n]);
            if let Some(token) = request.strip_prefix("show") {
                let token = token.trim();
                requests.push((!token.is_empty()).then(|| token.to_owned()));
            }
        }
        requests
    }
}
impl Drop for Instance {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.path);
    }
}
