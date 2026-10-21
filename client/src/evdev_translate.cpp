// SPDX-License-Identifier: GPL-2.0-only
#include "evdev_translate.hpp"
#include <algorithm>
#include <cstring>

namespace evdev {
uint16_t keycode(unsigned code)
{
    // Additional shortcut/Japanese mappings adapted from univrsal's GPL-2.0
    // evdev_keycode_map.cpp, copyright 2026 univrsal <uni@vrsal.cc>:
    // https://github.com/univrsal/input-overlay/pull/515
    // Reviewed at b994fca73acfd781d5e3842f8c982590a9bf258b.
    // That source credits https://codeberg.org/MaxCross/obs-input-overlay-zig.
    switch(code) {
    case KEY_ESC: return VC_ESCAPE;
    case KEY_BACKSPACE: return VC_BACKSPACE;
    case KEY_TAB: return VC_TAB;
    case KEY_ENTER: return VC_ENTER;
    case KEY_SPACE: return VC_SPACE;
    case KEY_MINUS: return VC_MINUS;
    case KEY_EQUAL: return VC_EQUALS;
    case KEY_LEFTBRACE: return VC_OPEN_BRACKET;
    case KEY_RIGHTBRACE: return VC_CLOSE_BRACKET;
    case KEY_BACKSLASH: return VC_BACK_SLASH;
    case KEY_SEMICOLON: return VC_SEMICOLON;
    case KEY_APOSTROPHE: return VC_QUOTE;
    case KEY_GRAVE: return VC_BACK_QUOTE;
    case KEY_COMMA: return VC_COMMA;
    case KEY_DOT: return VC_PERIOD;
    case KEY_SLASH: return VC_SLASH;
    case KEY_LEFTSHIFT: return VC_SHIFT_L;
    case KEY_RIGHTSHIFT: return VC_SHIFT_R;
    case KEY_LEFTCTRL: return VC_CONTROL_L;
    case KEY_RIGHTCTRL: return VC_CONTROL_R;
    case KEY_LEFTALT: return VC_ALT_L;
    case KEY_RIGHTALT: return VC_ALT_R;
    case KEY_LEFTMETA: return VC_META_L;
    case KEY_RIGHTMETA: return VC_META_R;
    case KEY_COMPOSE: return VC_CONTEXT_MENU;
    case KEY_CAPSLOCK: return VC_CAPS_LOCK;
    case KEY_NUMLOCK: return VC_NUM_LOCK;
    case KEY_SCROLLLOCK: return VC_SCROLL_LOCK;
    case KEY_SYSRQ: return VC_PRINT_SCREEN;
    case KEY_PAUSE: return VC_PAUSE;
    case KEY_INSERT: return VC_INSERT;
    case KEY_DELETE: return VC_DELETE;
    case KEY_HOME: return VC_HOME;
    case KEY_END: return VC_END;
    case KEY_PAGEUP: return VC_PAGE_UP;
    case KEY_PAGEDOWN: return VC_PAGE_DOWN;
    case KEY_UP: return VC_UP;
    case KEY_DOWN: return VC_DOWN;
    case KEY_LEFT: return VC_LEFT;
    case KEY_RIGHT: return VC_RIGHT;
    case KEY_KPENTER: return VC_KP_ENTER;
    case KEY_KPDOT: return VC_KP_DECIMAL;
    case KEY_KPSLASH: return VC_KP_DIVIDE;
    case KEY_KPASTERISK: return VC_KP_MULTIPLY;
    case KEY_KPMINUS: return VC_KP_SUBTRACT;
    case KEY_KPPLUS: return VC_KP_ADD;
    case KEY_KPEQUAL: return VC_KP_EQUALS;
    case KEY_102ND: return VC_102;
    case KEY_MUTE: return VC_VOLUME_MUTE;
    case KEY_VOLUMEDOWN: return VC_VOLUME_DOWN;
    case KEY_VOLUMEUP: return VC_VOLUME_UP;
    case KEY_PLAYPAUSE: return VC_MEDIA_PLAY;
    case KEY_STOPCD: return VC_MEDIA_STOP;
    case KEY_PREVIOUSSONG: return VC_MEDIA_PREVIOUS;
    case KEY_NEXTSONG: return VC_MEDIA_NEXT;
    case KEY_POWER: return VC_POWER;
    case KEY_SLEEP: return VC_SLEEP;
    case KEY_WAKEUP: return VC_WAKE;
    case KEY_SEARCH: return VC_BROWSER_SEARCH;
    case KEY_HOMEPAGE: return VC_BROWSER_HOME;
    case KEY_BACK: return VC_BROWSER_BACK;
    case KEY_FORWARD: return VC_BROWSER_FORWARD;
    case KEY_REFRESH: return VC_BROWSER_REFRESH;
    case KEY_BOOKMARKS: return VC_BROWSER_FAVORITES;
    case KEY_CALC: return VC_APP_CALCULATOR;
    case KEY_MAIL: return VC_APP_MAIL;
    case KEY_MEDIA: return VC_MEDIA_SELECT;
    case KEY_EJECTCD: return VC_MEDIA_EJECT;
    case KEY_RO: return VC_UNDERSCORE;
    case KEY_KATAKANA: return VC_KATAKANA;
    case KEY_HIRAGANA: return VC_HIRAGANA;
    case KEY_HENKAN: return VC_KANJI;
    case KEY_YEN: return VC_YEN;
    case KEY_A: return VC_A;
    case KEY_B: return VC_B;
    case KEY_C: return VC_C;
    case KEY_D: return VC_D;
    case KEY_E: return VC_E;
    case KEY_F: return VC_F;
    case KEY_G: return VC_G;
    case KEY_H: return VC_H;
    case KEY_I: return VC_I;
    case KEY_J: return VC_J;
    case KEY_K: return VC_K;
    case KEY_L: return VC_L;
    case KEY_M: return VC_M;
    case KEY_N: return VC_N;
    case KEY_O: return VC_O;
    case KEY_P: return VC_P;
    case KEY_Q: return VC_Q;
    case KEY_R: return VC_R;
    case KEY_S: return VC_S;
    case KEY_T: return VC_T;
    case KEY_U: return VC_U;
    case KEY_V: return VC_V;
    case KEY_W: return VC_W;
    case KEY_X: return VC_X;
    case KEY_Y: return VC_Y;
    case KEY_Z: return VC_Z;
    case KEY_0: return VC_0;
    case KEY_1: return VC_1;
    case KEY_2: return VC_2;
    case KEY_3: return VC_3;
    case KEY_4: return VC_4;
    case KEY_5: return VC_5;
    case KEY_6: return VC_6;
    case KEY_7: return VC_7;
    case KEY_8: return VC_8;
    case KEY_9: return VC_9;
    case KEY_F1: return VC_F1;
    case KEY_F2: return VC_F2;
    case KEY_F3: return VC_F3;
    case KEY_F4: return VC_F4;
    case KEY_F5: return VC_F5;
    case KEY_F6: return VC_F6;
    case KEY_F7: return VC_F7;
    case KEY_F8: return VC_F8;
    case KEY_F9: return VC_F9;
    case KEY_F10: return VC_F10;
    case KEY_F11: return VC_F11;
    case KEY_F12: return VC_F12;
    case KEY_F13: return VC_F13;
    case KEY_F14: return VC_F14;
    case KEY_F15: return VC_F15;
    case KEY_F16: return VC_F16;
    case KEY_F17: return VC_F17;
    case KEY_F18: return VC_F18;
    case KEY_F19: return VC_F19;
    case KEY_F20: return VC_F20;
    case KEY_F21: return VC_F21;
    case KEY_F22: return VC_F22;
    case KEY_F23: return VC_F23;
    case KEY_F24: return VC_F24;
    case KEY_KP0: return VC_KP_0;
    case KEY_KP1: return VC_KP_1;
    case KEY_KP2: return VC_KP_2;
    case KEY_KP3: return VC_KP_3;
    case KEY_KP4: return VC_KP_4;
    case KEY_KP5: return VC_KP_5;
    case KEY_KP6: return VC_KP_6;
    case KEY_KP7: return VC_KP_7;
    case KEY_KP8: return VC_KP_8;
    case KEY_KP9: return VC_KP_9;
    default: return 0;
    }
}
static unsigned button(unsigned code)
{
    switch(code) {
    case BTN_LEFT: return 1;
    case BTN_RIGHT: return 2; // OBS layouts use Windows button numbering
    case BTN_MIDDLE: return 3;
    case BTN_SIDE: return 4;
    case BTN_EXTRA: return 5;
    default: return 0;
    }
}
// The 5.0.6 wire protocol uses IBM scan-code positions plus its extended-key
// prefixes. This is independent of the current libuiohook virtual-key constants.
uint16_t legacy_keycode(unsigned code)
{
    if(!keycode(code)) return 0;
    if((code >= KEY_ESC && code <= KEY_KPDOT) || code == KEY_F11 || code == KEY_F12)
        return static_cast<uint16_t>(code);
    if(code >= KEY_F13 && code <= KEY_F24) {
        constexpr uint16_t codes[] = {0x5b,0x5c,0x5d,0x63,0x64,0x65,0x66,0x67,0x68,0x69,0x6a,0x6b};
        return codes[code - KEY_F13];
    }
    switch(code) {
    case KEY_102ND: return 0x0e46;
    case KEY_KPENTER: return 0x0e1c;
    case KEY_RIGHTCTRL: return 0x0e1d;
    case KEY_KPSLASH: return 0x0e35;
    case KEY_SYSRQ: return 0x0e37;
    case KEY_RIGHTALT: return 0x0e38;
    case KEY_HOME: return 0x0e47;
    case KEY_UP: return 0xe048;
    case KEY_PAGEUP: return 0x0e49;
    case KEY_LEFT: return 0xe04b;
    case KEY_RIGHT: return 0xe04d;
    case KEY_END: return 0x0e4f;
    case KEY_DOWN: return 0xe050;
    case KEY_PAGEDOWN: return 0x0e51;
    case KEY_INSERT: return 0x0e52;
    case KEY_DELETE: return 0x0e53;
    case KEY_MUTE: return 0xe020;
    case KEY_VOLUMEDOWN: return 0xe02e;
    case KEY_VOLUMEUP: return 0xe030;
    case KEY_POWER: return 0xe05e;
    case KEY_KPEQUAL: return 0x0e0d;
    case KEY_PAUSE: return 0x0e45;
    case KEY_LEFTMETA: return 0x0e5b;
    case KEY_RIGHTMETA: return 0x0e5c;
    case KEY_COMPOSE: return 0x0e5d;
    case KEY_SLEEP: return 0xe05f;
    case KEY_WAKEUP: return 0xe063;
    case KEY_NEXTSONG: return 0xe019;
    case KEY_PLAYPAUSE: return 0xe022;
    case KEY_PREVIOUSSONG: return 0xe010;
    case KEY_STOPCD: return 0xe024;
    // These extended shortcut codes are unchanged between receiver profiles.
    case KEY_SEARCH: case KEY_HOMEPAGE: case KEY_BACK: case KEY_FORWARD:
    case KEY_REFRESH: case KEY_BOOKMARKS: case KEY_CALC: case KEY_MAIL:
    case KEY_MEDIA: case KEY_EJECTCD: return keycode(code);
    // Released 5.0.6 physical codes, also retained in the plugin's compatibility
    // table in src/util/overlay.cpp. Do not send current virtual codes here.
    case KEY_RO: return 0x0073;
    case KEY_KATAKANA: return 0x0070;
    case KEY_HIRAGANA: return 0x007b;
    case KEY_HENKAN: return 0x0079;
    case KEY_YEN: return 0x007d;
    default: return 0;
    }
}
uint16_t translator::mask() const
{
    uint16_t result = 0;
    const unsigned codes[] = {KEY_LEFTSHIFT, KEY_LEFTCTRL, KEY_LEFTMETA, KEY_LEFTALT,
                              KEY_RIGHTSHIFT, KEY_RIGHTCTRL, KEY_RIGHTMETA, KEY_RIGHTALT,
                              BTN_LEFT, BTN_RIGHT, BTN_MIDDLE, BTN_SIDE, BTN_EXTRA};
    for(unsigned i = 0; i < 13; ++i)
        if(counts_[codes[i]]) result |= (1u << i);
    return result;
}
// The receiver expects signed 16-bit absolute coordinates. These are an integrated,
// wrapping virtual pointer, not the compositor's accelerated desktop cursor.
static int16_t coordinate(int64_t value)
{
    uint16_t low = static_cast<uint16_t>(value);
    int16_t result;
    std::memcpy(&result, &low, sizeof result);
    return result;
}
std::vector<uiohook_event> translator::key(size_t device, unsigned code, bool down, uint64_t time)
{
    if(code >= KEY_CNT || ((!keyboard_ || !keycode(code)) && (!mouse_ || !button(code)))) return {};
    auto &held = held_[device];
    if(held[code] == down) return {};
    held[code] = down;
    auto before = counts_[code];
    if(down) ++counts_[code]; else --counts_[code];
    if((before != 0) == (counts_[code] != 0)) return {};
    uiohook_event e{};
    e.time = time;
    e.mask = mask();
    if(auto b = button(code)) {
        e.type = down ? EVENT_MOUSE_PRESSED : EVENT_MOUSE_RELEASED;
        e.data.mouse.button = b;
        e.data.mouse.clicks = 1;
        e.data.mouse.x = coordinate(x_);
        e.data.mouse.y = coordinate(y_);
    } else {
        e.type = down ? EVENT_KEY_PRESSED : EVENT_KEY_RELEASED;
        e.data.keyboard.keycode = legacy_ ? legacy_keycode(code) : keycode(code);
        e.data.keyboard.rawcode = code;
    }
    return {e};
}
std::vector<uiohook_event> translator::neutral(uint64_t time) const
{
    std::vector<uiohook_event> result;
    for(unsigned code = 0; code < KEY_CNT; ++code) {
        uiohook_event e{}; e.time = time;
        if(keyboard_ && keycode(code)) {
            e.type = EVENT_KEY_RELEASED; e.data.keyboard.keycode = legacy_ ? legacy_keycode(code) : keycode(code);
            e.data.keyboard.rawcode = code;
        } else if(mouse_ && button(code)) {
            e.type = EVENT_MOUSE_RELEASED; e.data.mouse.button = button(code);
        } else continue;
        result.push_back(e);
    }
    return result;
}
std::vector<uiohook_event> translator::feed(size_t device, const input_event &event)
{
    uint64_t time = uint64_t(event.time.tv_sec) * 1000 + event.time.tv_usec / 1000;
    if(event.type == EV_KEY && (event.value == 0 || event.value == 1))
        return key(device, event.code, event.value == 1, time); // ignore autorepeat
    if(mouse_ && event.type == EV_REL) {
        if(event.code == REL_X) { x_ += event.value; moved_ = true; }
        if(event.code == REL_Y) { y_ += event.value; moved_ = true; }
        if((event.code == REL_WHEEL || event.code == REL_HWHEEL) && event.value) {
            uiohook_event e{};
            e.type = EVENT_MOUSE_WHEEL; e.time = time; e.mask = mask();
            e.data.wheel.x = coordinate(x_); e.data.wheel.y = coordinate(y_);
            e.data.wheel.type = WHEEL_UNIT_SCROLL;
            e.data.wheel.delta = 100;
            e.data.wheel.rotation = std::clamp<int64_t>(int64_t(event.value) * 300, -32768, 32767);
            e.data.wheel.direction = event.code == REL_WHEEL ? WHEEL_VERTICAL_DIRECTION : WHEEL_HORIZONTAL_DIRECTION;
            return {e}; // ignore HI_RES companion events to avoid doubled scroll
        }
    }
    if(mouse_ && event.type == EV_SYN && event.code == SYN_REPORT && moved_) {
        moved_ = false;
        uiohook_event e{};
        e.type = EVENT_MOUSE_MOVED; e.time = time; e.mask = mask();
        e.data.mouse.x = coordinate(x_); e.data.mouse.y = coordinate(y_);
        return {e};
    }
    return {};
}
std::vector<uiohook_event> translator::release(size_t device, uint64_t time)
{
    std::vector<uiohook_event> result;
    auto found = held_.find(device);
    if(found == held_.end()) return result;
    auto held = found->second;
    for(unsigned code = 0; code < KEY_CNT; ++code)
        if(held[code]) {
            auto events = key(device, code, false, time);
            result.insert(result.end(), events.begin(), events.end());
        }
    held_.erase(device);
    return result;
}
}
