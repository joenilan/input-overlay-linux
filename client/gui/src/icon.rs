// SPDX-License-Identifier: GPL-3.0-only
//! A keyboard with an outbound arrow. One status palette for UI, window and tray.
use crate::model::{Phase, Snapshot};
use gpui_kit::{AssetSource, Result, SharedString};
use std::borrow::Cow;
gpui_kit::assets::icon_assets!(Tools, [Activity, Power]);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Offline,
    Connecting,
    Connected,
    Attention,
    Error,
    Demo,
}
impl Status {
    pub fn from_snapshot(snapshot: &Snapshot, demo: bool) -> Self {
        if snapshot.phase == Phase::Error {
            return Self::Error;
        }
        if matches!(
            snapshot.phase,
            Phase::AccessNeeded | Phase::Waiting | Phase::SettingUp
        ) || (snapshot.phase.running() && snapshot.permission_denied)
        {
            return Self::Attention;
        }
        match snapshot.phase {
            Phase::Connected | Phase::Capturing if demo => Self::Demo,
            Phase::Connected | Phase::Capturing => Self::Connected,
            Phase::Connecting | Phase::Reconnecting | Phase::Stopping => Self::Connecting,
            _ => Self::Offline,
        }
    }
    pub fn name(self) -> &'static str {
        match self {
            Self::Offline => "off",
            Self::Connecting => "connecting",
            Self::Connected => "connected",
            Self::Attention => "attention",
            Self::Error => "error",
            Self::Demo => "demo",
        }
    }
    pub fn color(self) -> u32 {
        match self {
            Self::Offline => 0x95a3b7,
            Self::Connecting | Self::Attention => 0xf6be4c,
            Self::Connected => 0x51e0c2,
            Self::Error => 0xf86871,
            Self::Demo => 0x70acff,
        }
    }
}
// Shared polygon geometry for SVG and antialiased StatusNotifierItem pixmaps.
const BODY: &[(f32, f32)] = &[
    (10., 24.),
    (42., 24.),
    (48., 30.),
    (48., 52.),
    (42., 58.),
    (10., 58.),
    (4., 52.),
    (4., 30.),
];
const ARROW: &[(f32, f32)] = &[
    (39., 4.),
    (60., 4.),
    (60., 25.),
    (53., 25.),
    (53., 16.),
    (40., 29.),
    (35., 24.),
    (48., 11.),
    (39., 11.),
];
const HOLES: &[(f32, f32, f32, f32)] = &[
    (12., 33., 6., 4.),
    (23., 33., 6., 4.),
    (34., 33., 6., 4.),
    (12., 41., 6., 4.),
    (23., 41., 6., 4.),
    (34., 41., 6., 4.),
    (13., 50., 26., 3.),
];
fn inside(x: f32, y: f32, points: &[(f32, f32)]) -> bool {
    let mut result = false;
    let mut previous = points[points.len() - 1];
    for &point in points {
        if (point.1 > y) != (previous.1 > y)
            && x < (previous.0 - point.0) * (y - point.1) / (previous.1 - point.1) + point.0
        {
            result = !result;
        }
        previous = point;
    }
    result
}
pub fn raster(status: Status, size: u32) -> Vec<u8> {
    assert!((16..=256).contains(&size));
    let color = status.color();
    let mut pixels = Vec::with_capacity((size * size * 4) as usize);
    for y in 0..size {
        for x in 0..size {
            let mut coverage = 0;
            for sy in 0..4 {
                for sx in 0..4 {
                    let px = (x as f32 + (sx as f32 + 0.5) / 4.) * 64. / size as f32;
                    let py = (y as f32 + (sy as f32 + 0.5) / 4.) * 64. / size as f32;
                    if (inside(px, py, BODY) || inside(px, py, ARROW))
                        && !HOLES
                            .iter()
                            .any(|&(x, y, w, h)| px >= x && px < x + w && py >= y && py < y + h)
                    {
                        coverage += 1;
                    }
                }
            }
            pixels.extend([
                (color >> 16) as u8,
                (color >> 8) as u8,
                color as u8,
                (coverage * 255 / 16) as u8,
            ]);
        }
    }
    pixels
}
pub fn svg(status: Status) -> String {
    fn polygon(points: &[(f32, f32)]) -> String {
        let mut path = String::new();
        for (i, (x, y)) in points.iter().enumerate() {
            path.push_str(&format!("{}{x} {y} ", if i == 0 { "M" } else { "L" }));
        }
        path.push_str("Z ");
        path
    }
    let mut body = polygon(BODY);
    for &(x, y, w, h) in HOLES {
        body.push_str(&format!("M{x} {y} h{w} v{h} h-{w} Z "));
    }
    let arrow = polygon(ARROW);
    format!(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 64 64\"><g fill=\"#{:06x}\"><path fill-rule=\"evenodd\" d=\"{body}\"/><path d=\"{arrow}\"/></g></svg>\n",
        status.color()
    )
}
pub struct Assets;
impl AssetSource for Assets {
    fn load(&self, path: &str) -> Result<Option<Cow<'static, [u8]>>> {
        if path == "sender.svg" {
            return Ok(Some(Cow::Owned(svg(Status::Offline).into_bytes())));
        }
        if let Some(asset) = Tools.load(path)? {
            return Ok(Some(asset));
        }
        gpui_kit::assets::Assets.load(path)
    }
    fn list(&self, path: &str) -> Result<Vec<SharedString>> {
        gpui_kit::assets::Assets.list(path)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn status_tracks_connection_and_never_treats_offline_activity_or_demo_as_obs() {
        let mut s = Snapshot::default();
        s.metrics
            .insert("capture_translated_events".into(), 100.into());
        assert_eq!(Status::from_snapshot(&s, false), Status::Offline);
        for phase in [Phase::Connected, Phase::Capturing] {
            s.phase = phase;
            assert_eq!(Status::from_snapshot(&s, false), Status::Connected);
            assert_eq!(Status::from_snapshot(&s, true), Status::Demo);
        }
        s.phase = Phase::Reconnecting;
        assert_eq!(Status::from_snapshot(&s, false), Status::Connecting);
        s.phase = Phase::Error;
        assert_eq!(Status::from_snapshot(&s, false), Status::Error);
        s.phase = Phase::Capturing;
        s.permission_denied = true;
        assert_eq!(Status::from_snapshot(&s, false), Status::Attention);
    }
    #[test]
    fn tray_sizes_share_silhouette_and_use_distinct_connection_colors() {
        for size in [16, 22, 32, 64] {
            let connected = raster(Status::Connected, size);
            let off = raster(Status::Offline, size);
            let waiting = raster(Status::Connecting, size);
            assert_eq!(connected.len(), (size * size * 4) as usize);
            assert!(connected.chunks_exact(4).any(|p| p[3] == 255));
            assert_ne!(connected, off);
            assert_ne!(connected, waiting);
            assert!(
                connected
                    .chunks_exact(4)
                    .zip(off.chunks_exact(4))
                    .all(|(a, b)| a[3] == b[3])
            );
        }
        assert_eq!(
            svg(Status::Offline),
            include_str!("../input-overlay-sender.svg")
        );
    }
}
