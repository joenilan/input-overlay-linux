use serde::{Deserialize, Serialize};
use std::{collections::VecDeque, path::PathBuf};

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct Settings {
    pub host: String,
    pub port: String,
    pub name: String,
    pub filter: String,
    pub keyboard: bool,
    pub mouse: bool,
    pub protocol: String,
}
impl Default for Settings {
    fn default() -> Self {
        Self {
            host: String::new(),
            port: "16899".into(),
            name: "linux-gaming".into(),
            filter: String::new(),
            keyboard: true,
            mouse: true,
            protocol: "legacy".into(),
        }
    }
}
impl Settings {
    pub fn endpoint(&self) -> Result<String, String> {
        if !["legacy", "current"].contains(&self.protocol.as_str()) {
            return Err("Choose OBS plugin 5.0.6 or 5.1.0+.".into());
        }
        let host = self.host.trim();
        if host.is_empty()
            || host.len() > 253
            || host
                .chars()
                .any(|c| !(c.is_ascii_alphanumeric() || ".-:".contains(c)))
        {
            return Err("Enter a receiver IP address or hostname, without a URL or path.".into());
        }
        let port: u16 = self
            .port
            .trim()
            .parse()
            .map_err(|_| "Enter a port between 1 and 65535.")?;
        if port == 0 {
            return Err("Port must be between 1 and 65535.".into());
        }
        if self.name.trim().len() < 3
            || self.name.len() > 63
            || self.name.chars().any(char::is_control)
        {
            return Err("Client name must contain 3–63 bytes and no control characters.".into());
        }
        if !self.keyboard && !self.mouse {
            return Err("Enable keyboard or mouse capture.".into());
        }
        if self.filter.len() > 4096 || self.filter.chars().any(char::is_control) {
            return Err("Device filter is too long or contains a control character.".into());
        }
        let host = if host.contains(':') {
            format!("[{host}]")
        } else {
            host.to_owned()
        };
        Ok(format!("ws://{host}:{port}/"))
    }
    pub fn path() -> PathBuf {
        std::env::var_os("XDG_CONFIG_HOME")
            .map(PathBuf::from)
            .or_else(|| std::env::var_os("HOME").map(|v| PathBuf::from(v).join(".config")))
            .unwrap_or_else(|| PathBuf::from("."))
            .join("input-overlay-sender/settings.json")
    }
    pub fn load() -> Self {
        std::fs::read(Self::path())
            .ok()
            .and_then(|v| serde_json::from_slice(&v).ok())
            .unwrap_or_default()
    }
    pub fn save(&self) -> Result<(), String> {
        self.endpoint()?;
        let path = Self::path();
        std::fs::create_dir_all(path.parent().unwrap()).map_err(|e| e.to_string())?;
        let temporary = path.with_extension("json.tmp");
        std::fs::write(&temporary, serde_json::to_vec_pretty(self).unwrap())
            .map_err(|e| e.to_string())?;
        std::fs::rename(temporary, path).map_err(|e| e.to_string())
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Phase {
    Disconnected,
    AccessNeeded,
    SettingUp,
    Connecting,
    Reconnecting,
    Connected,
    Waiting,
    Capturing,
    Stopping,
    Error,
}
impl Phase {
    pub fn label(self) -> &'static str {
        match self {
            Self::Disconnected => "Off",
            Self::AccessNeeded => "Input access needed",
            Self::SettingUp => "Approving input access…",
            Self::Connecting => "Connecting",
            Self::Reconnecting => "On · waiting for OBS",
            Self::Connected => "Connected",
            Self::Waiting => "Input access needed",
            Self::Capturing => "On · sending input",
            Self::Stopping => "Stopping",
            Self::Error => "Needs attention",
        }
    }
    pub fn running(self) -> bool {
        matches!(
            self,
            Self::SettingUp | Self::Connecting | Self::Reconnecting | Self::Connected | Self::Waiting | Self::Capturing | Self::Stopping
        )
    }
}
#[derive(Clone, Debug, Serialize)]
pub struct Snapshot {
    pub phase: Phase,
    pub logs: VecDeque<String>,
    pub devices: Vec<String>,
    pub permission_denied: bool,
    pub access_configured: bool,
    pub sender_pid: Option<u32>,
    pub metrics: serde_json::Map<String, serde_json::Value>,
    pub detail: String,
}
impl Default for Snapshot {
    fn default() -> Self {
        Self {
            phase: Phase::Disconnected,
            logs: VecDeque::new(),
            devices: vec![],
            permission_denied: false,
            access_configured: false,
            sender_pid: None,
            metrics: Default::default(),
            detail: "Ready when you are".into(),
        }
    }
}
impl Snapshot {
    pub fn log(&mut self, line: &str) {
        let line: String = line
            .chars()
            .filter(|c| !c.is_control())
            .take(1024)
            .collect();
        if self.logs.len() == 200 {
            self.logs.pop_front();
        }
        self.logs.push_back(line);
    }
    pub fn sender_line(&mut self, line: &str) {
        if let Some(metrics) = line.strip_prefix("metric: ") {
            if let Ok(serde_json::Value::Object(values)) = serde_json::from_str(metrics) {
                const FIELDS: &[&str] = &["capture_kernel_events","capture_translated_events","capture_keyboard_events","capture_button_events","capture_motion_events","capture_wheel_events","capture_devices","capture_report_ms","transport_frames_queued","transport_records_queued","transport_payload_bytes_queued","transport_pending_bytes","transport_report_ms"];
                self.metrics.extend(values.into_iter().filter(|(key,value)| FIELDS.contains(&key.as_str()) && value.as_u64().is_some()));
            }
            return; // aggregate metrics are state, not console spam
        }
        if line.contains("Network init done") {
            self.phase = Phase::Connected;
            self.detail = "Receiver connected".into();
        }
        if line.contains("CAPTURING ") {
            self.phase = Phase::Capturing;
            self.detail = "Sending enabled keyboard/mouse devices".into();
        }
        if line.contains("WAITING:") {
            self.phase = Phase::Waiting;
            self.detail = "Receiver connected; no readable input devices".into();
        }
        if line.contains("Cannot read ") {
            self.permission_denied = true;
            self.detail = "Some devices need read access; see Devices".into();
        }
        self.log(line);
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn receiver_profiles_and_existing_settings_migration() {
        let mut settings: Settings = serde_json::from_str(r#"{"host":"192.0.2.10","name":"existing-client"}"#).unwrap();
        assert_eq!(settings.protocol, "legacy");
        assert_eq!(settings.host,"192.0.2.10");
        assert_eq!(settings.name,"existing-client");
        assert!(settings.endpoint().is_ok());
        settings.protocol = "current".into();
        assert!(settings.endpoint().is_ok());
        settings.protocol = "unknown".into();
        assert!(settings.endpoint().is_err());
    }
    #[test]
    fn defaults_and_invalid_receivers() {
        assert!(Settings::default().endpoint().is_err());
        let configured=Settings {host:"127.0.0.1".into(),..Settings::default()};
        assert_eq!(configured.endpoint().unwrap(),"ws://127.0.0.1:16899/");
        for host in ["", "ws://host/", "host\nother", "host; command"] {
            let mut s = Settings::default();
            s.host = host.into();
            assert!(s.endpoint().is_err());
        }
        for port in ["0", "65536", "text"] {
            let mut s = configured.clone();
            s.port = port.into();
            assert!(s.endpoint().is_err());
        }
    }
    #[test]
    fn logs_are_bounded_and_states_are_clear() {
        let mut s = Snapshot::default();
        for _ in 0..500 {
            s.log(&"x".repeat(5000));
        }
        assert_eq!(s.logs.len(), 200);
        assert_eq!(s.logs[0].len(), 1024);
        s.sender_line("info: Network init done.");
        assert_eq!(s.phase, Phase::Connected);
        s.sender_line("info: WAITING: no readable devices");
        assert_eq!(s.phase, Phase::Waiting);
        s.sender_line("info: CAPTURING event7");
        assert_eq!(s.phase, Phase::Capturing);
    }
    #[test]
    fn activity_is_bounded_numeric_metadata_and_cannot_expose_key_contents() {
        let mut s = Snapshot::default();
        s.sender_line("metric: {\"capture_kernel_events\":4,\"capture_report_ms\":17,\"text\":\"private\",\"keycode\":65,\"transport_pending_bytes\":\"invalid\"}");
        assert_eq!(s.metrics.len(), 2);
        assert_eq!(s.metrics["capture_kernel_events"], 4);
        assert!(s.logs.is_empty());
        assert_eq!(s.phase, Phase::Disconnected);
    }
}
