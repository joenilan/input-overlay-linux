mod frame;
mod icon;
mod window_icon;
mod ui;
mod control;
mod control_ui;
mod instance;
mod access;
mod model;
mod supervisor;
mod test_flow;
mod tray;
use test_flow::{TestFlow, TestPhase};

use gpui_kit::component::{
    Disableable, Selectable, Sizable, Theme, ThemeMode, TitleBar,
    button::{Button, ButtonVariants},
    input::{Input, InputState},
    switch::Switch,
};
use gpui_kit::prelude::FluentBuilder;
use gpui_kit::*;
use model::{Phase, Settings};
use std::{
    path::PathBuf,
    time::{Duration, Instant},
};
use supervisor::Supervisor;

struct Core {
    _instance: instance::Instance,
    control: Option<control::Control>,
    view: Option<Entity<SettingsView>>,
    worker: Option<Supervisor>,
    test: Option<TestFlow>,
    tray: Option<tray::Tray>,
    settings: Settings,
    window: Option<AnyWindowHandle>,
    started: Instant,
    demo: bool,
}
impl Global for Core {}
impl Core {
    fn stop(&mut self) {
        self.control.take();
        self.test.take();
        self.worker.take();
        self.tray.take();
    }
    fn toggle(&self) {
        if self
            .test
            .as_ref()
            .is_some_and(|t| t.snapshot().phase.busy())
        {
            return;
        }
        if let Some(worker) = &self.worker {
            if worker.snapshot().phase.running() {
                worker.disconnect()
            } else {
                worker.connect(self.settings.clone())
            }
        }
    }
}
fn theme(cx: &mut App) {
    Theme::change(ThemeMode::Dark, None, cx);
    Theme::update(cx, |t| {
        t.font_family = "Segoe UI".into();
        t.font_size = px(14.);
        t.radius = px(6.);
        t.radius_lg = px(10.);
        t.background = rgb(0x0A0B0D).into();
        t.foreground = rgb(0xECEEF1).into();
        t.border = rgb(0x222428).into();
        t.title_bar = rgb(0x141518).into();
        t.title_bar_border = rgb(0x222428).into();
        t.muted = rgb(0x0F1012).into();
        t.muted_foreground = rgb(0xA4A9B1).into();
        t.button = rgb(0x1F2024).into();
        t.button_hover = rgb(0x27292D).into();
        t.button_foreground = rgb(0xECEEF1).into();
        t.primary = rgb(0xA99CF4).into();
        t.primary_foreground = rgb(0x16121F).into();
        t.button_primary = rgb(0xA99CF4).into();
        t.button_primary_foreground = rgb(0x16121F).into();
        t.primary_hover = rgb(0xB8ADF7).into();
        t.primary_active = rgb(0x9585DC).into();
        t.button_primary_hover = rgb(0xB8ADF7).into();
        t.button_primary_active = rgb(0x9585DC).into();
        t.tokens = (&t.colors).into();
    });
}
struct SettingsView {
    host: Entity<InputState>,
    port: Entity<InputState>,
    name: Entity<InputState>,
    filter: Entity<InputState>,
    keyboard: bool,
    mouse: bool,
    protocol: String,
    advanced: bool,
    native_icon: Option<icon::Status>,
    access_expanded: bool,
    tab: usize,
    message: String,
    confirm_login: bool,
    confirm_remove_access: bool,
    test_consent: bool,
}
impl SettingsView {
    fn new(window: &mut Window, cx: &mut Context<Self>) -> Self {
        let s = cx.global::<Core>().settings.clone();
        let host = cx.new(|cx| {
            InputState::new(window, cx)
                .default_value(s.host)
                .placeholder("Receiver IP or hostname")
        });
        let port = cx.new(|cx| {
            InputState::new(window, cx)
                .default_value(s.port)
                .placeholder("16899")
        });
        let name = cx.new(|cx| {
            InputState::new(window, cx)
                .default_value(s.name)
                .placeholder("linux-gaming")
        });
        let filter = cx.new(|cx| {
            InputState::new(window, cx)
                .default_value(s.filter)
                .placeholder("Automatic · all keyboards and mice")
        });
        Self {
            host,
            port,
            name,
            filter,
            keyboard: s.keyboard,
            mouse: s.mouse,
            protocol: s.protocol,
            advanced: false,
            native_icon: None,
            access_expanded: false,
            tab: 0,
            message: String::new(),
            confirm_login: false,
            confirm_remove_access: false,
            test_consent: false,
        }
    }
    fn settings(&self, cx: &App) -> Settings {
        Settings {
            host: self.host.read(cx).value().to_string(),
            port: self.port.read(cx).value().to_string(),
            name: self.name.read(cx).value().to_string(),
            filter: self.filter.read(cx).value().to_string(),
            keyboard: self.keyboard,
            mouse: self.mouse,
            protocol: self.protocol.clone(),
        }
    }
    fn apply(&mut self, connect: bool, cx: &mut Context<Self>) {
        if cx
                .global::<Core>()
                .test
                .as_ref()
                .unwrap()
                .snapshot()
                .phase
                .busy()
        {
            return;
        }
        let settings = self.settings(cx);
        if let Err(error) = settings.endpoint() {
            self.message = error;
            cx.notify();
            return;
        }
        if !cx.global::<Core>().demo {
            if let Err(error) = settings.save() {
                self.message = format!("Could not save settings: {error}");
                cx.notify();
                return;
            }
        }
        let changed_settings = cx.global::<Core>().settings != settings;
        cx.global_mut::<Core>().settings = settings.clone();
        if changed_settings { cx.global::<Core>().test.as_ref().unwrap().prepare(); }
        self.message = "Settings saved".into();
        if connect {
            let worker = cx.global::<Core>().worker.as_ref().unwrap();
            if worker.snapshot().phase == Phase::AccessNeeded {
                worker.approve_and_connect(settings);
            } else {
                worker.connect(settings);
            }
            self.message.clear();
        }
        cx.notify();
    }
}
fn label(text: &str) -> Div {
    div()
        .text_size(px(12.))
        .text_color(rgb(0xA4A9B1))
        .child(text.to_string())
}

fn autostart_path() -> PathBuf {
    Settings::path()
        .parent()
        .unwrap()
        .parent()
        .unwrap()
        .join("autostart/input-overlay-sender.desktop")
}
fn autostart() -> Result<(), String> {
    if autostart_path().exists() {
        std::fs::remove_file(autostart_path()).map_err(|e| e.to_string())?;
        return Ok(());
    }
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let base = Settings::path()
        .parent()
        .unwrap()
        .parent()
        .unwrap()
        .join("autostart");
    std::fs::create_dir_all(&base).map_err(|e| e.to_string())?;
    let exe = exe
        .to_string_lossy()
        .replace('\\', "\\\\")
        .replace('"', "\\\"")
        .replace('%', "%%");
    std::fs::write(base.join("input-overlay-sender.desktop"),format!("[Desktop Entry]\nType=Application\nName=Input Overlay Sender\nExec=\"{exe}\" --tray\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")).map_err(|e|e.to_string())
}
fn open_settings(cx: &mut App) {
    if let Some(handle) = cx.global::<Core>().window {
        if cx.windows().contains(&handle) {
            cx.activate(true);
            let _ = handle.update(cx, |_, w, _| w.activate_window());
            return;
        }
    }
    let handle = gpui_kit::open_window(
        WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                None,
                size(px(400.), px(240.)),
                cx,
            ))),
            window_min_size: Some(size(px(360.), px(240.))),
            app_id: Some("io.github.input_overlay.sender".into()),
            ..TitleBar::window_options()
        },
        cx,
        |w, cx| {
            w.on_window_should_close(cx, |w, cx| {
                if let Some(worker) = &cx.global::<Core>().worker {
                    if matches!(worker.snapshot().phase, Phase::AccessNeeded | Phase::SettingUp) {
                        worker.disconnect();
                    }
                }
                if let Some(test) = &cx.global::<Core>().test {
                    test.cancel();
                }
                let available = cx
                    .global::<Core>()
                    .tray
                    .as_ref()
                    .and_then(|t| *t.available.lock().unwrap())
                    == Some(true);
                if available {
                    true
                } else {
                    w.minimize_window();
                    false
                }
            });
            cx.new(|cx| SettingsView::new(w, cx))
        },
    );
    match handle {
        Ok((handle, view)) => {
            cx.global_mut::<Core>().view = Some(view);
            cx.global_mut::<Core>().window = Some(handle);
            cx.activate(true);
        }
        Err(error) => {
            eprintln!("Could not open settings window: {error}");
            cx.global_mut::<Core>().stop();
            cx.quit();
        }
    }
}
fn sender_path() -> PathBuf {
    let exe = std::env::current_exe().unwrap_or_default();
    let sibling = exe
        .parent()
        .unwrap_or(std::path::Path::new("."))
        .join("io_client");
    if sibling.exists() {
        return sibling;
    }
    #[cfg(debug_assertions)]
    { PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../build-fedora/io_client") }
    #[cfg(not(debug_assertions))]
    { sibling }
}
fn helper_path() -> PathBuf {
    let exe = std::env::current_exe().unwrap_or_default();
    let sibling = exe
        .parent()
        .unwrap_or(std::path::Path::new("."))
        .join("input-overlay-test-helper.py");
    #[cfg(debug_assertions)]
    if !sibling.exists() { return PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("test_helper.py"); }
    sibling
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    if args.iter().any(|a| a=="--version") {
        println!("Input Overlay Sender {}",env!("CARGO_PKG_VERSION"));
        return;
    }
    let demo = args.iter().any(|a| a == "--demo");
    let smoke = args.iter().any(|a| a == "--smoke-test");
    if smoke && !demo {
        eprintln!("--smoke-test requires --demo; no capture will start");
        std::process::exit(2);
    }
    let show = args.iter().any(|a| a == "--show") || smoke;
    let instance = match instance::claim(!show, demo) {
        Ok(Some(instance)) => instance,
        Ok(None) => return,
        Err(error) => {
            eprintln!("Could not claim application instance: {error}");
            return;
        }
    };
    let control_path = args.iter().position(|a| a == "--control-socket")
        .and_then(|index| args.get(index + 1)).map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(std::env::var_os("XDG_RUNTIME_DIR").unwrap())
            .join(if demo { "input-overlay-sender-demo-control.sock" } else { "input-overlay-sender-control.sock" }));
    if let Err(error) = control::recover_stale(&control_path).and_then(|_| control::configure(&control_path)) {
        eprintln!("Could not configure private developer socket: {error}");
        return;
    }
    gpui_kit::application()
        .with_assets(icon::Assets)
        .run(move |cx| {
            gpui_kit::init(cx);
            theme(cx);
            cx.set_quit_mode(QuitMode::Explicit);
            cx.set_app_identity("io.github.input_overlay.sender", "Input Overlay Sender");
            let control = match control::Control::from_configuration() {
                Ok(control) => control,
                Err(error) => { eprintln!("Could not start developer socket: {error}"); cx.quit(); return; }
            };
            cx.set_global(Core {
                _instance: instance,
                control: Some(control),
                view: None,
                worker: Some(Supervisor::new(sender_path(), demo)),
                test: Some(TestFlow::new(sender_path(), helper_path(), demo)),
                tray: Some(tray::Tray::new()),
                settings: Settings::load(),
                window: None,
                started: Instant::now(),
                demo,
            });
            cx.on_app_quit(|cx| {
                cx.global_mut::<Core>().stop();
                async {}
            })
            .detach();
            if show {
                open_settings(cx);
            }
            cx.spawn(async move |cx| {
                let mut tick = 0;
                loop {
                    cx.background_executor()
                        .timer(Duration::from_millis(100))
                        .await;
                    let quit = cx.update(|cx| {
                        tick += 1;
                        for _ in 0..8 {
                            let request = cx.global::<Core>().control.as_ref().and_then(|c| c.take());
                            let Some(request) = request else { break };
                            if control_ui::dispatch(request, cx) { return true; }
                        }
                        for token in cx.global::<Core>()._instance.requests() {
                            if let Some(token) = token {
                                gpui_linux::set_pending_activation_token(token);
                            }
                            open_settings(cx);
                        }
                        let core = cx.global::<Core>();
                        let snapshot = core.worker.as_ref().unwrap().snapshot();
                        let phase = snapshot.phase;
                        let tray = core.tray.as_ref().unwrap();
                        tray.update(&snapshot, &core.settings, core.demo);
                        let actions = tray.take();
                        if actions & tray::QUIT != 0 {
                            return true;
                        }
                        if actions & tray::TOGGLE != 0 {
                            if phase != Phase::AccessNeeded { core.toggle(); }
                        }
                        let token = tray.token.lock().unwrap().take();
                        let no_tray = *tray.available.lock().unwrap() == Some(false)
                            || (*tray.available.lock().unwrap() == None
                                && core.started.elapsed() > Duration::from_secs(4));
                        if actions & tray::SHOW != 0 || (actions & tray::TOGGLE != 0 && phase == Phase::AccessNeeded) || (cx.windows().is_empty() && (no_tray || phase == Phase::AccessNeeded)) {
                            if let Some(token) = token {
                                gpui_linux::set_pending_activation_token(token);
                            }
                            open_settings(cx);
                        }
                        if smoke {
                            match tick {
                                #[cfg(feature = "ui-test")]
                                8 if std::env::var_os("INPUT_OVERLAY_PREVIEW_ACCESS").is_some() => {
                                    // Screenshot-only state, guarded by --demo --smoke-test.
                                    let mut s = cx.global::<Core>().worker.as_ref().unwrap().state.lock().unwrap();
                                    s.phase = Phase::AccessNeeded;
                                    s.permission_denied = true;
                                    s.detail = "Approve keyboard/mouse access once, then the sender will turn on.".into();
                                }
                                10 => {
                                    assert_eq!(cx.windows().len(), 1);
                                    println!(
                                        "SMOKE window opened; tray available={:?}",
                                        cx.global::<Core>()
                                            .tray
                                            .as_ref()
                                            .unwrap()
                                            .available
                                            .lock()
                                            .unwrap()
                                    );
                                    #[cfg(feature = "ui-test")]
                                    if let Some(path) = std::env::var_os("INPUT_OVERLAY_SNAPSHOT") {
                                        if let Some(w) = cx.global::<Core>().window {
                                            let _ = w.update(cx, |_, w, _| match frame::ppm(w) {
                                                Ok(bytes) => {
                                                    std::fs::write(path, bytes).unwrap();
                                                    println!("SMOKE own-window preview saved");
                                                }
                                                Err(error) => {
                                                    println!("SMOKE preview unavailable: {error}")
                                                }
                                            });
                                        }
                                    }
                                    if let Some(view) = cx.global::<Core>().view.clone() {
                                        view.update(cx, |view, cx| view.apply(true, cx));
                                    }
                                }
                                #[cfg(feature = "ui-test")]
                                12 if std::env::var_os("INPUT_OVERLAY_PREVIEW_ACCESS").is_some() => {
                                    assert_eq!(phase, Phase::Disconnected);
                                    println!("SMOKE approval button passed in demo; no permissions changed");
                                    if let Some(view) = cx.global::<Core>().view.clone() {
                                        view.update(cx, |view, cx| view.apply(true, cx));
                                    }
                                }
                                15 => {
                                    assert_eq!(phase, Phase::Capturing);
                                    println!("SMOKE demo connect passed");
                                    cx.global::<Core>().toggle();
                                }
                                20 => {
                                    assert_eq!(phase, Phase::Disconnected);
                                    if let Some(w) = cx.global::<Core>().window {
                                        let _ = w.update(cx, |_, w, _| w.remove_window());
                                    }
                                    println!("SMOKE window closed; process remains in tray");
                                }
                                25 => {
                                    cx.global::<Core>()
                                        .tray
                                        .as_ref()
                                        .unwrap()
                                        .actions
                                        .fetch_or(tray::SHOW, std::sync::atomic::Ordering::Release);
                                }
                                27 => {
                                    assert_eq!(cx.windows().len(), 1);
                                    println!("SMOKE tray action reopened settings");
                                }
                                30 => {
                                    assert_eq!(cx.windows().len(), 1);
                                    cx.global::<Core>()
                                        .tray
                                        .as_ref()
                                        .unwrap()
                                        .actions
                                        .fetch_or(tray::QUIT, std::sync::atomic::Ordering::Release);
                                }
                                35 => panic!("Tray Quit was not handled"),
                                _ => {}
                            }
                        }
                        cx.refresh_windows();
                        false
                    });
                    if quit {
                        let _ = cx.update(|cx| cx.quit());
                        break;
                    }
                }
            })
            .detach();
        });
}
