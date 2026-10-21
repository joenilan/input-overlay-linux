// SPDX-License-Identifier: GPL-3.0-only
// Frameless window treatment adapted from LinX's GPL-3.0 desktop client.
use super::*;

pub const SHADOW: f32 = 20.;
const RADIUS: f32 = 9.;

/// Page sizes describe the visible surface; Linux adds a transparent shadow.
pub fn outer_size(width: f32, height: f32) -> Size<Pixels> {
    size(px(width + SHADOW * 2.), px(height + SHADOW * 2.))
}

pub fn corners(body: Div, window: &Window) -> Div {
    let tiling = match window.window_decorations() {
        Decorations::Client { tiling } => tiling,
        Decorations::Server => return body.rounded(px(RADIUS)),
    };
    body.when(!(tiling.top || tiling.left), |d| d.rounded_tl(px(RADIUS)))
        .when(!(tiling.top || tiling.right), |d| d.rounded_tr(px(RADIUS)))
        .when(!(tiling.bottom || tiling.left), |d| {
            d.rounded_bl(px(RADIUS))
        })
        .when(!(tiling.bottom || tiling.right), |d| {
            d.rounded_br(px(RADIUS))
        })
}

/// Both the native close request and our button use the same cancellation rules.
pub fn close_requested(window: &mut Window, cx: &mut App) -> bool {
    let core = cx.global::<Core>();
    if let Some(worker) = &core.worker {
        if matches!(
            worker.snapshot().phase,
            Phase::AccessNeeded | Phase::SettingUp
        ) {
            worker.disconnect();
        }
    }
    if let Some(test) = &core.test {
        test.cancel();
    }
    if core
        .tray
        .as_ref()
        .and_then(|t| *t.available.lock().unwrap())
        == Some(true)
    {
        true
    } else {
        window.minimize_window();
        false
    }
}

pub fn controls(cx: &App) -> Div {
    let button = |id: &'static str, glyph: &'static str, tip: &'static str| {
        Button::new(id)
            .ghost()
            .small()
            .size(px(28.))
            .p_0()
            .rounded(px(5.))
            .text_color(rgb(0x95a3b7))
            .tooltip(tip)
            .on_mouse_down(MouseButton::Left, |_, _, cx| cx.stop_propagation())
            .child(div().text_size(px(14.)).child(glyph))
    };
    div()
        .flex()
        .items_center()
        .gap(px(2.))
        .child(
            button("minimize-window", "−", "Minimize")
                .on_click(|_, window, _| window.minimize_window()),
        )
        .child(
            button("close-window", "×", "Close to tray")
                .custom(
                    gpui_kit::component::button::ButtonCustomVariant::new(cx)
                        .foreground(rgb(0x95a3b7).into())
                        .hover(rgb(0x39262d).into())
                        .active(rgb(0x4a2c35).into()),
                )
                .on_click(|_, window, cx| {
                    if close_requested(window, cx) {
                        window.remove_window();
                    }
                }),
        )
}
