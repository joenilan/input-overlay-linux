use crate::{
    icon::{self, Status},
    model::{Phase, Settings, Snapshot},
};
use ksni::blocking::TrayMethods;
use std::sync::{
    Arc, Mutex,
    atomic::{AtomicU8, Ordering},
};
pub const SHOW: u8 = 1;
pub const TOGGLE: u8 = 2;
pub const QUIT: u8 = 4;
#[derive(Clone, PartialEq, Eq)]
struct View {
    phase: Phase,
    status: Status,
    server: String,
    source: String,
}
impl View {
    fn new(snapshot: &Snapshot, settings: &Settings, demo: bool) -> Self {
        Self {
            phase: snapshot.phase,
            status: Status::from_snapshot(snapshot, demo),
            server: format!("{}:{}", settings.host, settings.port),
            source: settings.name.clone(),
        }
    }
    fn label(&self) -> &'static str {
        match self.status {
            Status::Offline => "Disconnected",
            Status::Connecting => "Waiting for OBS",
            Status::Connected => "Connected to OBS",
            Status::Attention => "Input access needed",
            Status::Error => "Connection needs attention",
            Status::Demo => "Demo · no OBS connection",
        }
    }
}
struct Item {
    view: View,
    actions: Arc<AtomicU8>,
    token: Arc<Mutex<Option<String>>>,
}
impl ksni::Tray for Item {
    fn id(&self) -> String {
        "input-overlay-sender".into()
    }
    fn title(&self) -> String {
        format!("Input Overlay · {}", self.view.label())
    }
    fn status(&self) -> ksni::Status {
        if matches!(self.view.status, Status::Error | Status::Attention) {
            ksni::Status::NeedsAttention
        } else {
            ksni::Status::Active
        }
    }
    fn provide_xdg_activation_token(&mut self, token: String) {
        *self.token.lock().unwrap() = Some(token);
    }
    fn activate(&mut self, _: i32, _: i32) {
        self.actions.fetch_or(SHOW, Ordering::Release);
    }
    fn icon_pixmap(&self) -> Vec<ksni::Icon> {
        [16, 22, 32, 64]
            .into_iter()
            .map(|size| {
                let pixels = icon::raster(self.view.status, size);
                ksni::Icon {
                    width: size as i32,
                    height: size as i32,
                    data: pixels
                        .chunks_exact(4)
                        .flat_map(|p| [p[3], p[0], p[1], p[2]])
                        .collect(),
                }
            })
            .collect()
    }
    fn tool_tip(&self) -> ksni::ToolTip {
        ksni::ToolTip {
            title: "Input Overlay".into(),
            description: format!(
                "{} · {}\n{}",
                self.view.label(),
                self.view.server,
                self.view.source
            ),
            ..Default::default()
        }
    }
    fn attention_icon_pixmap(&self) -> Vec<ksni::Icon> {
        self.icon_pixmap()
    }
    fn menu(&self) -> Vec<ksni::MenuItem<Self>> {
        use ksni::menu::StandardItem;
        vec![
            StandardItem {
                label: self.view.label().into(),
                enabled: false,
                ..Default::default()
            }
            .into(),
            StandardItem {
                label: "Open Input Overlay".into(),
                activate: Box::new(|s: &mut Self| {
                    s.actions.fetch_or(SHOW, Ordering::Release);
                }),
                ..Default::default()
            }
            .into(),
            StandardItem {
                label: if self.view.phase == Phase::AccessNeeded {
                    "Approve input access…"
                } else if self.view.phase == Phase::SettingUp {
                    "Cancel approval"
                } else if self.view.phase.running() {
                    "Disconnect"
                } else {
                    "Connect"
                }
                .into(),
                activate: Box::new(|s: &mut Self| {
                    s.actions.fetch_or(TOGGLE, Ordering::Release);
                }),
                ..Default::default()
            }
            .into(),
            ksni::MenuItem::Separator,
            StandardItem {
                label: "Quit".into(),
                activate: Box::new(|s: &mut Self| {
                    s.actions.fetch_or(QUIT, Ordering::Release);
                }),
                ..Default::default()
            }
            .into(),
        ]
    }
}
pub struct Tray {
    view: Arc<Mutex<Option<View>>>,
    pub actions: Arc<AtomicU8>,
    pub token: Arc<Mutex<Option<String>>>,
    pub available: Arc<Mutex<Option<bool>>>,
    thread: Option<std::thread::JoinHandle<()>>,
}
impl Tray {
    pub fn new() -> Self {
        let view = Arc::new(Mutex::new(Some(View::new(
            &Snapshot::default(),
            &Settings::default(),
            false,
        ))));
        let actions = Arc::new(AtomicU8::new(0));
        let token = Arc::new(Mutex::new(None));
        let available = Arc::new(Mutex::new(None));
        let (p, a, t, ready) = (
            view.clone(),
            actions.clone(),
            token.clone(),
            available.clone(),
        );
        let thread = std::thread::spawn(move || {
            let Ok(handle) = (Item {
                view: View::new(&Snapshot::default(), &Settings::default(), false),
                actions: a,
                token: t,
            })
            .spawn() else {
                *ready.lock().unwrap() = Some(false);
                return;
            };
            *ready.lock().unwrap() = Some(true);
            let mut previous = View::new(&Snapshot::default(), &Settings::default(), false);
            loop {
                let Some(current) = p.lock().unwrap().clone() else {
                    break;
                };
                if handle.is_closed() {
                    *ready.lock().unwrap() = Some(false);
                    break;
                }
                if current != previous {
                    handle.update(|i| i.view = current.clone());
                    previous = current;
                }
                std::thread::sleep(std::time::Duration::from_millis(100));
            }
            handle.shutdown().wait();
        });
        Self {
            view,
            actions,
            token,
            available,
            thread: Some(thread),
        }
    }
    pub fn update(&self, snapshot: &Snapshot, settings: &Settings, demo: bool) {
        *self.view.lock().unwrap() = Some(View::new(snapshot, settings, demo));
    }
    pub fn take(&self) -> u8 {
        self.actions.swap(0, Ordering::AcqRel)
    }
}
impl Drop for Tray {
    fn drop(&mut self) {
        *self.view.lock().unwrap() = None;
        if let Some(t) = self.thread.take() {
            let _ = t.join();
        }
    }
}
