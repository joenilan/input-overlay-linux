// SPDX-License-Identifier: GPL-3.0-only
// Same design as LinX's native control: dispatch within GPUI, never OS input.
use super::{Core, SettingsView, model::{Phase, Settings}, open_settings, tray};
use gpui_kit::{*, test::TestWindowExt};
use serde_json::{Value, json};
use std::{io::Write, os::unix::fs::OpenOptionsExt};

const BUTTONS: &[&str] = &[
    "connect", "cancel-access", "save", "login", "confirm-login", "review-remove-access", "remove-access",
    "keyboard", "mouse", "refresh", "clear", "quit", "test-consent", "start-test", "stop-test", "refresh-test",
    "tab-0", "tab-1", "tab-2", "tab-3", "tab-4",
    "protocol-legacy", "protocol-current",
    "advanced", "cancel-settings", "minimize-window", "close-window",
];

pub fn dispatch(request: super::control::Request, cx: &mut App) -> bool {
    if request.expired() { return false; }
    debug_assert!(request.id().is_string() || request.id().is_number());
    let quit = request.op() == "quit";
    let result = execute(&request.value, cx);
    let quit = quit && result.is_ok();
    let response = match result {
        Ok(value) => json!({"ok":true,"value":value}),
        Err(error) => json!({"ok":false,"error":error}),
    };
    let _ = request.respond(response);
    quit
}

fn execute(request: &Value, cx: &mut App) -> Result<Value, String> {
    let op = request["op"].as_str().ok_or("Missing op")?;
    let window = cx.global::<Core>().window.filter(|w| cx.windows().contains(w));
    let geometry = if matches!(op,"state"|"snapshot"|"status") {
        window.and_then(|w|w.update(cx,|_,w,_|json!({
            "size":{"width":f32::from(w.viewport_size().width),"height":f32::from(w.viewport_size().height)},
            "frame":{"client_decorated":matches!(w.window_decorations(),Decorations::Client{..}),"inset":f32::from(w.client_inset().unwrap_or(px(0.)))}
        })).ok())
    } else {None};
    let core = cx.global::<Core>();
    let snapshot = core.worker.as_ref().unwrap().snapshot();
    let test = core.test.as_ref().unwrap().snapshot();
    match op {
        "state" | "snapshot" | "status" => Ok(json!({
            "pid":std::process::id(), "demo":core.demo, "settings":core.settings,
            "sender":snapshot, "test":test, "window_open":window.is_some(),
            "phase_label":snapshot.phase.label(), "test_label":test.phase.label(),
            "tray_available":core.tray.as_ref().and_then(|t| *t.available.lock().unwrap()),
            "control_socket":super::control::path(),
            "tab":core.view.as_ref().map(|v| v.read(cx).tab),
            "status_icon":{"state":super::icon::Status::from_snapshot(&snapshot,core.demo).name(),"color":format!("#{:06x}",super::icon::Status::from_snapshot(&snapshot,core.demo).color())},
            "window_size":geometry.as_ref().map(|g|&g["size"]),
            "window_frame":geometry.as_ref().map(|g|&g["frame"]),
            "uptime_ms":core.started.elapsed().as_millis(),
            "capture_contents_available":false,
        })),
        "logs" => Ok(json!({"logs":snapshot.logs})),
        "devices" => Ok(json!({"devices":snapshot.devices,"permission_denied":snapshot.permission_denied,"access_configured":snapshot.access_configured})),
        "settings" => Ok(json!(core.settings)),
        "settings.set" => {
            if snapshot.phase.running() || test.phase.busy() { return Err("Turn off before changing settings".into()); }
            let settings: Settings = serde_json::from_value(request["settings"].clone()).map_err(|e|e.to_string())?;
            settings.endpoint()?;
            if !core.demo { settings.save()?; }
            cx.global_mut::<Core>().settings = settings;
            cx.global::<Core>().test.as_ref().unwrap().prepare();
            if let Some(window) = window {
                let view = cx.global::<Core>().view.clone().unwrap();
                window.update(cx, |_, window, cx| view.update(cx, |this,cx| *this=SettingsView::new(window,cx))).map_err(|e|e.to_string())?;
            }
            Ok(json!({"saved":true}))
        }
        "connect" | "turn_on" => {
            if test.phase.busy() { return Err("A bounded test is active".into()); }
            core.worker.as_ref().unwrap().connect(core.settings.clone());
            Ok(json!({"dispatched":true,"completion":"Poll state for capture or access approval"}))
        }
        "disconnect" | "turn_off" => {
            core.test.as_ref().unwrap().cancel();
            core.worker.as_ref().unwrap().disconnect();
            Ok(json!({"dispatched":true}))
        }
        "approve_access" => {
            if snapshot.phase != Phase::AccessNeeded || test.phase.busy() || request["confirm"] != true {
                return Err("Requires pending access review and confirm:true; Fedora still requires local authentication".into());
            }
            core.worker.as_ref().unwrap().approve_and_connect(core.settings.clone());
            Ok(json!({"dispatched":true,"local_authentication_required":true}))
        }
        "remove_access" => {
            if snapshot.phase.running() || test.phase.busy() || request["confirm"] != true { return Err("Turn off and supply confirm:true to request local approval".into()); }
            core.worker.as_ref().unwrap().remove_access();
            Ok(json!({"dispatched":true,"local_authentication_required":true}))
        }
        "refresh" => { core.worker.as_ref().unwrap().refresh(); Ok(json!({"dispatched":true})) }
        "clear_logs" => { core.worker.as_ref().unwrap().clear(); Ok(json!({"dispatched":true})) }
        "show" => { open_settings(cx); Ok(json!({"dispatched":true})) }
        "hide" => {
            core.test.as_ref().unwrap().cancel();
            if matches!(snapshot.phase, Phase::AccessNeeded | Phase::SettingUp) { core.worker.as_ref().unwrap().disconnect(); }
            if let Some(window) = window { window.update(cx, |_,w,_|w.remove_window()).map_err(|e|e.to_string())?; }
            Ok(json!({"dispatched":true}))
        }
        "tray.activate" | "tray.toggle" | "tray.quit" => {
            let action = match op { "tray.activate" => tray::SHOW, "tray.toggle" => tray::TOGGLE, _ => tray::QUIT };
            core.tray.as_ref().unwrap().actions.fetch_or(action,std::sync::atomic::Ordering::Release);
            Ok(json!({"dispatched":true}))
        }
        "quit" => Ok(json!({"dispatched":true})),
        "tab" => {
            let index = request["index"].as_u64().filter(|i|*i<5).ok_or("index must be 0..4")?;
            open_settings(cx);
            let view=cx.global::<Core>().view.clone().unwrap();
            cx.global::<Core>().window.unwrap().update(cx,|_,w,cx|view.update(cx,|v,cx|v.navigate(index as usize,w,cx))).map_err(|e|e.to_string())?;
            Ok(json!({"dispatched":true}))
        }
        "components" | "click" | "resize" | "scroll" | "screenshot" => {
            let window = window.ok_or("Window is hidden; use show first")?;
            window.update(cx, |_,window,cx| {
                window.render_frame(cx);
                match op {
                    "components" => {
                        let controls: Vec<_> = BUTTONS.iter().filter_map(|id| window.try_find(SharedString::from((*id).to_owned())).map(|e|json!({"id":id,"visible":e.visible(),"disabled":e.disabled()}))).collect();
                        Ok(json!({"controls":controls,"settings_fields":["host","port","name","filter","keyboard","mouse","protocol"]}))
                    }
                    "click" => {
                        let id = request["target"].as_str().ok_or("Missing target")?;
                        if !BUTTONS.contains(&id) { return Err("Unknown control ID".into()); }
                        if ["keyboard","mouse","save","review-remove-access","remove-access","protocol-legacy","protocol-current"].contains(&id)
                            && (snapshot.phase.running() || test.phase.busy()) {
                            return Err("Control is disabled while input is active".into());
                        }
                        if id == "test-consent" && (snapshot.phase.running() || test.phase != super::TestPhase::Ready) {
                            return Err("Test consent is disabled".into());
                        }
                        let element = window.try_find(SharedString::from(id.to_owned())).ok_or("Control is not rendered; open its tab first")?;
                        if !element.visible() || element.disabled()==Some(true) { return Err("Control is hidden or disabled".into()); }
                        window.click(SharedString::from(id.to_owned()),cx);
                        Ok(json!({"dispatched":true}))
                    }
                    "resize" => {
                        let w = request["width"].as_f64().filter(|v| (360.0..=1600.0).contains(v)).ok_or("width must be 360..1600")?;
                        let h = request["height"].as_f64().filter(|v| (240.0..=1400.0).contains(v)).ok_or("height must be 240..1400")?;
                        window.resize(size(px(w as f32),px(h as f32)));
                        Ok(json!({"dispatched":true}))
                    }
                    "scroll" => {
                        let id = request["target"].as_str().ok_or("Missing target")?;
                        if !["body","log-scroll","devices-scroll","test-devices"].contains(&id) { return Err("Unknown scroll target".into()); }
                        if window.try_find(SharedString::from(id.to_owned())).is_none() { return Err("Scroll target is not rendered".into()); }
                        let delta = request["delta"].as_f64().filter(|v|v.is_finite()&&v.abs()<=2000.).ok_or("delta must be within -2000..2000")?;
                        window.scroll(SharedString::from(id.to_owned()),ScrollDelta::Pixels(point(px(0.),px(delta as f32))),cx);
                        Ok(json!({"dispatched":true}))
                    }
                    _ => {
                        let path = super::control::screenshot_path().ok_or("Screenshot path is unavailable")?;
                        let pixels = super::frame::ppm(window)?;
                        let mut file = std::fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&path).map_err(|e|e.to_string())?;
                        file.write_all(&pixels).map_err(|e|e.to_string())?;
                        Ok(json!({"path":path,"format":"ppm","scope":"app window only"}))
                    }
                }
            }).map_err(|e|e.to_string())?
        }
        _ => Err("Unknown op; use state, logs, devices, settings, settings.set, components, click, tab, resize, scroll, screenshot, show, hide, connect, disconnect, approve_access, remove_access, refresh, clear_logs, tray.activate, tray.toggle, tray.quit or quit".into()),
    }
}
