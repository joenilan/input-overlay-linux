// SPDX-License-Identifier: GPL-3.0-only
use super::*;
use gpui_kit::assets::IconName;

impl SettingsView {
    pub(crate) fn navigate(&mut self, tab: usize, window: &mut Window, cx: &mut Context<Self>) {
        if self.tab == 1 && tab == 0 {
            // Back/Cancel discards form edits; saved settings remain in Core.
            *self = Self::new(window, cx);
        }
        self.tab = tab;
        self.message.clear();
        self.resize_page(window, cx);
        cx.notify();
    }
    fn resize_page(&self, window: &mut Window, cx: &App) {
        let (w, h) = match self.tab {
            0 => (
                400.,
                if cx
                    .global::<Core>()
                    .worker
                    .as_ref()
                    .unwrap()
                    .snapshot()
                    .phase
                    == Phase::AccessNeeded
                {
                    405.
                } else {
                    240.
                },
            ),
            1 => (400., if self.advanced { 480. } else { 320. }),
            4 => (480., 540.),
            _ => (480., 400.),
        };
        window.resize(chrome::outer_size(w, h));
    }
}
impl Render for SettingsView {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let core = cx.global::<Core>();
        let snapshot = core.worker.as_ref().unwrap().snapshot();
        let test = core.test.as_ref().unwrap().snapshot();
        let running = snapshot.phase.running();
        let testing = test.phase.busy();
        let demo = core.demo;
        let needs_server=core.settings.host.trim().is_empty();
        let status = icon::Status::from_snapshot(&snapshot, demo);
        if self.native_icon != Some(status) {
            self.native_icon = Some(status);
            window_icon::update(window, status);
        }
        let access = snapshot.phase == Phase::AccessNeeded;
        // The first Wayland configure can still include the compositor's old
        // decoration extents. Size once after the client frame is established.
        if !self.size_initialized {
            self.size_initialized = true;
            self.resize_page(window, cx);
        }
        if self.tab == 0 && self.access_expanded != access {
            self.access_expanded = access;
            self.resize_page(window, cx);
        }
        let disabled = running || testing;
        let header = div()
            .h(px(42.)).flex_shrink_0().px(px(12.))
            .flex().items_center().gap(px(6.))
            .when(self.tab != 0, |d| d.child(
                Button::new("tab-0").ghost().small().size(px(26.)).p_0()
                    .icon(IconName::ArrowLeft).tooltip("Back to connection")
                    .on_click(cx.listener(|this, _, w, cx| this.navigate(0, w, cx)))
            ))
            .child(div().id("window-drag").flex_1().h_full().flex().items_center().gap_2()
                .on_mouse_down(MouseButton::Left, |_, w, _| w.start_window_move())
                .when(self.tab == 0, |d| d.child(svg().path("sender.svg").size(px(15.)).text_color(rgb(status.color()))))
                .child(div().font_weight(FontWeight::SEMIBOLD).text_size(px(12.)).text_color(rgb(0xb5bac5))
                    .child(if self.tab == 0 {"Input Overlay"} else if self.tab == 1 {"Settings"} else {"Diagnostics"})))
            .child(chrome::controls(cx));
        let diagnostic_tabs = div().flex().gap_1().children(
            [(2, "Devices"), (3, "Logs"), (4, "Test")]
                .into_iter()
                .map(|(index, text)| {
                    Button::new(SharedString::from(format!("tab-{index}")))
                        .small()
                        .ghost()
                        .label(text)
                        .selected(self.tab == index)
                        .on_click(cx.listener(move |this, _, w, cx| this.navigate(index, w, cx)))
                }),
        );
        let body=match self.tab {
            0=>{
                let title=if testing {"Input test active"}else{match status {
                    icon::Status::Offline=>"Disconnected",icon::Status::Connected=>"Connected to OBS",
                    icon::Status::Demo=>"Preview · no OBS connection",icon::Status::Error=>"Connection needs attention",
                    icon::Status::Attention=>if snapshot.phase==Phase::SettingUp {"Waiting for approval"}else{"Input access needed"},
                    icon::Status::Connecting=>if snapshot.phase==Phase::Stopping {"Disconnecting…"}else if snapshot.phase==Phase::Connecting {"Connecting to OBS…"}else{"Waiting for OBS…"},
                }};
                div().flex().flex_col().gap_3()
                    .child(div().flex().items_center().gap_3()
                        .child(svg().path("sender.svg").size(px(42.)).flex_shrink_0().text_color(rgb(status.color())))
                        .child(div().flex().flex_col().gap_1().min_w_0()
                            .child(div().text_size(px(16.)).font_weight(FontWeight::SEMIBOLD).child(title))
                            .child(label(&if needs_server {"Choose an OBS server".into()}else{format!("{}:{}",core.settings.host,core.settings.port)}).text_ellipsis())))
                    .child(div().flex().justify_between().gap_3().text_size(px(12.))
                        .child(label("OBS source"))
                        .child(div().font_family("monospace").text_ellipsis().child(core.settings.name.clone())))
                    .child(Button::new("connect").primary().w_full().h(px(36.))
                        .label(if snapshot.phase==Phase::SettingUp {"Cancel"}else if running {"Disconnect"}else if access {"Allow input & connect"}else if needs_server {"Set up connection"}else{"Connect"})
                        .disabled(snapshot.phase==Phase::Stopping||testing)
                        .on_click(cx.listener(move|this,_,w,cx|{
                            if running {cx.global::<Core>().worker.as_ref().unwrap().disconnect()}else if needs_server {this.navigate(1,w,cx)}else{this.apply(true,cx)}
                        })))
                    .when(access,|d|d.child(label("Allow this account to read all keyboards and mice, including new devices. Other apps under your account can read them too. Access remains until removed in Settings. Fedora will ask for your password."))
                        .child(Button::new("cancel-access").ghost().small().label("Cancel").on_click(|_,_,cx|cx.global::<Core>().worker.as_ref().unwrap().disconnect())))
                    .when(status==icon::Status::Error,|d|d.child(label("Open Diagnostics for connection details.")))
                    .when(snapshot.phase==Phase::Waiting,|d|d.child(label("Waiting for a readable keyboard or mouse.")))
                    .when(testing,|d|d.child(label(&test.detail)).child(Button::new("stop-test").small().label("Stop test").on_click(|_,_,cx|cx.global::<Core>().test.as_ref().unwrap().cancel())))
                    .into_any_element()
            }
            1=>div().flex().flex_col().gap_3()
                .child(div().flex().gap_3()
                    .child(div().flex_1().flex().flex_col().gap_1().child(label("OBS server")).child(Input::new(&self.host).disabled(disabled)))
                    .child(div().w(px(88.)).flex().flex_col().gap_1().child(label("Port")).child(Input::new(&self.port).disabled(disabled))))
                .child(div().flex().flex_col().gap_1().child(label("Client name")).child(Input::new(&self.name).disabled(disabled)))
                .child(div().flex().flex_col().gap_2().child(label("OBS Input Overlay version"))
                    .child(div().flex().gap_2()
                        .child(Button::new("protocol-legacy").small().label("5.0.6").selected(self.protocol=="legacy").when(self.protocol=="legacy",|b|b.primary()).disabled(disabled).on_click(cx.listener(|this,_,_,cx|{this.protocol="legacy".into();cx.notify()})))
                        .child(Button::new("protocol-current").small().label("5.1.0+").selected(self.protocol=="current").when(self.protocol=="current",|b|b.primary()).disabled(disabled).on_click(cx.listener(|this,_,_,cx|{this.protocol="current".into();cx.notify()})))))
                .when(running,|d|d.child(label("Disconnect to edit connection settings.")))
                .child(div().flex().items_start().child(Button::new("advanced").ghost().small().label("Advanced").icon(if self.advanced {IconName::ChevronDown}else{IconName::ChevronRight})
                    .on_click(cx.listener(|this,_,w,cx|{this.advanced=!this.advanced;this.resize_page(w,cx);cx.notify()}))))
                .when(self.advanced,|d|d
                    .child(div().flex().gap_4()
                        .child(Switch::new("keyboard").label("Keyboard").checked(self.keyboard).disabled(disabled).on_click(cx.listener(|this,value,_,cx|{this.keyboard=*value;cx.notify()})))
                        .child(Switch::new("mouse").label("Mouse").checked(self.mouse).disabled(disabled).on_click(cx.listener(|this,value,_,cx|{this.mouse=*value;cx.notify()}))))
                    .child(div().flex().flex_col().gap_1().child(label("Device filter · empty selects all keyboards and mice")).child(Input::new(&self.filter).disabled(disabled)))
                    .child(Button::new("login").small().label(if autostart_path().exists(){"Login startup · on"}else{"Login startup · off"}).on_click(cx.listener(|this,_,_,cx|{this.confirm_login=!this.confirm_login;cx.notify()})))
                    .when(self.confirm_login,|d|d.child(label(if autostart_path().exists(){"Remove this app’s login entry?"}else{"Start in the tray at login, disconnected?"}))
                        .child(Button::new("confirm-login").small().label("Confirm").on_click(cx.listener(|this,_,_,cx|{this.message=match autostart(){Ok(())=>"Login startup updated".into(),Err(e)=>e};this.confirm_login=false;cx.notify()}))))
                    .when(snapshot.access_configured,|d|d.child(Button::new("review-remove-access").small().label("Remove input access…").disabled(disabled).on_click(cx.listener(|this,_,_,cx|{this.confirm_remove_access=!this.confirm_remove_access;cx.notify()}))))
                    .when(self.confirm_remove_access&&snapshot.access_configured,|d|d.child(label("Revoke this account’s keyboard/mouse access. Fedora will ask for approval."))
                        .child(Button::new("remove-access").small().label("Approve removal").disabled(disabled).on_click(cx.listener(|this,_,_,cx|{cx.global::<Core>().worker.as_ref().unwrap().remove_access();this.confirm_remove_access=false;cx.notify()})))))
                .into_any_element(),
            2=>div().flex().flex_col().gap_3().child(diagnostic_tabs)
                .child(div().flex().justify_between().items_center().child(label("Keyboards & mice"))
                    .child(Button::new("refresh").ghost().small().label("Refresh").on_click(|_,_,cx|cx.global::<Core>().worker.as_ref().unwrap().refresh())))
                .child(div().id("devices-scroll").max_h(px(230.)).overflow_y_scroll().flex().flex_col().gap_1()
                    .children(snapshot.devices.iter().map(|line|div().p_2().rounded_md().bg(rgb(0x0F1012)).text_size(px(11.)).child(line.clone()))))
                .into_any_element(),
            4=>div().flex().flex_col().gap_3().child(diagnostic_tabs)
                .child(div().font_weight(FontWeight::SEMIBOLD).child("30-second input test"))
                .child(label(&test.detail))
                .child(label("Five-second countdown after local approval, then up to 30 seconds of keyboard/mouse capture. Stop or close this window to cancel."))
                .child(label("Temporary access allows other apps under your account to read these devices too. Avoid private input. Original access is restored when the test ends."))
                .child(div().id("test-devices").max_h(px(70.)).overflow_y_scroll().text_size(px(11.)).children(test.devices.iter().map(|path|div().child(path.clone()))))
                .child(Switch::new("test-consent").label("Allow temporary read access").checked(self.test_consent).disabled(test.phase!=TestPhase::Ready||running).on_click(cx.listener(|this,value,_,cx|{this.test_consent=*value;cx.notify()})))
                .child(div().flex().flex_wrap().gap_2()
                    .child(Button::new("start-test").primary().small().label("Start test").disabled(test.phase!=TestPhase::Ready||!self.test_consent||running||demo).on_click(cx.listener(|this,_,_,cx|{if this.test_consent{cx.global::<Core>().test.as_ref().unwrap().start();this.test_consent=false;}cx.notify()})))
                    .child(Button::new("stop-test").small().label("Stop").disabled(!testing).on_click(|_,_,cx|cx.global::<Core>().test.as_ref().unwrap().cancel()))
                    .child(Button::new("refresh-test").ghost().small().label("Refresh scope").disabled(testing||test.phase==TestPhase::Preparing).on_click(cx.listener(|this,_,_,cx|{this.test_consent=false;cx.global::<Core>().test.as_ref().unwrap().prepare();cx.notify()}))))
                .when(test.result.is_some(),|d|d.child(label(&format!("Evidence: {}",test.result.as_deref().unwrap_or_default()))))
                .when(running,|d|d.child(label("Disconnect before starting a test.")))
                .into_any_element(),
            _=>div().flex().flex_col().gap_3().child(diagnostic_tabs)
                .child(div().flex().justify_between().items_center().child(label("Last 200 messages · no key contents"))
                    .child(Button::new("clear").ghost().small().label("Clear").on_click(|_,_,cx|cx.global::<Core>().worker.as_ref().unwrap().clear())))
                .child(div().id("log-scroll").h(px(240.)).overflow_y_scroll().flex().flex_col().gap_1().font_family("monospace").text_size(px(11.)).bg(rgb(0x0A0B0D)).p_2().rounded_md()
                    .children(snapshot.logs.iter().map(|line|div().child(line.clone()))))
                .into_any_element(),
        };
        chrome::corners(div(), window)
            .size_full()
            .flex()
            .flex_col()
            .bg(rgb(0x141518))
            .text_color(rgb(0xECEEF1))
            .text_size(px(13.))
            .child(header)
            .child(
                div()
                    .id("body")
                    .flex_1()
                    .min_h_0()
                    .overflow_y_scroll()
                    .flex()
                    .flex_col()
                    .gap_2()
                    .p_4()
                    .child(body)
                    .when(!self.message.is_empty(), |d| d.child(label(&self.message))),
            )
            .when(self.tab == 0, |d| {
                d.child(
                    div()
                        .flex()
                        .items_center()
                        .gap_1()
                        .px_3()
                        .py_2()
                        .border_t_1()
                        .border_color(rgb(0x222428))
                        .child(
                            Button::new("tab-1")
                                .ghost()
                                .small()
                                .icon(IconName::Settings)
                                .label("Settings")
                                .on_click(cx.listener(|this, _, w, cx| this.navigate(1, w, cx))),
                        )
                        .child(
                            Button::new("tab-3")
                                .ghost()
                                .small()
                                .icon(IconName::Activity)
                                .label("Diagnostics")
                                .on_click(cx.listener(|this, _, w, cx| this.navigate(3, w, cx))),
                        )
                        .child(div().flex_1())
                        .child(
                            Button::new("quit")
                                .ghost()
                                .small()
                                .icon(IconName::Power)
                                .tooltip("Quit")
                                .on_click(|_, _, cx| cx.quit()),
                        ),
                )
            })
            .when(self.tab == 1, |d| {
                d.child(
                    div()
                        .flex()
                        .justify_end()
                        .gap_2()
                        .px_4()
                        .py_2()
                        .border_t_1()
                        .border_color(rgb(0x222428))
                        .child(
                            Button::new("cancel-settings")
                                .ghost()
                                .small()
                                .label("Cancel")
                                .on_click(cx.listener(|this, _, w, cx| this.navigate(0, w, cx))),
                        )
                        .child(
                            Button::new("save")
                                .primary()
                                .small()
                                .label("Save")
                                .disabled(disabled)
                                .on_click(cx.listener(|this, _, w, cx| {
                                    this.apply(false, cx);
                                    if this.message == "Settings saved" {
                                        this.navigate(0, w, cx)
                                    }
                                })),
                        ),
                )
            })
    }
}
