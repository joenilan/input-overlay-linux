// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <buffer.hpp>
#include <uiohook.h>
#include <SDL3/SDL.h>
#include <array>
#include <cstddef>
#include <string>
#include <algorithm>

// Windows x64 receiver structs: uiohook 40 bytes (5.0.6), 32 bytes (5.1+), SDL3 128.
// Write fields explicitly so no padding or unused union bytes leave the process.
namespace event_packet {
static_assert(sizeof(uiohook_event) == 32 && offsetof(uiohook_event, time) == 8 &&
              offsetof(uiohook_event, data) == 20, "Unsupported uiohook receiver ABI");
static_assert(sizeof(SDL_Event) == 128 && offsetof(SDL_GamepadAxisEvent, which) == 16 &&
              offsetof(SDL_GamepadAxisEvent, value) == 24, "Unsupported SDL3 receiver ABI");
template<size_t N, class T> void put(std::array<uint8_t, N> &bytes, size_t offset, T value)
{
    // Signed values are encoded by their two's-complement unsigned representation.
    uint64_t bits = static_cast<uint64_t>(value);
    for(size_t i = 0; i < sizeof(T); ++i) bytes[offset + i] = (bits >> (8 * i)) & 0xff;
}
inline void header(buffer &out, const char *name)
{
    std::array<char, 64> bytes{};
    if(name) std::copy_n(name, std::min<size_t>(std::strlen(name), 63), bytes.data());
    out.write(bytes.data(), bytes.size());
}
inline void append(buffer &out, const uiohook_event &e, bool legacy = false)
{
    std::array<uint8_t, 40> bytes{};
    put(bytes, 0, uint32_t(e.type)); put(bytes, 8, e.time); put(bytes, 16, e.mask);
    switch(e.type) {
    case EVENT_KEY_TYPED: case EVENT_KEY_PRESSED: case EVENT_KEY_RELEASED:
        put(bytes, 20, e.data.keyboard.keycode); put(bytes, 22, e.data.keyboard.rawcode);
        // keychar is deliberately omitted: sender transmits key positions, never typed text.
        break;
    case EVENT_MOUSE_WHEEL:
        if(legacy) {
            put(bytes, 22, e.data.wheel.x); put(bytes, 24, e.data.wheel.y);
            put(bytes, 26, e.data.wheel.type); put(bytes, 28, uint16_t(3));
            // 5.0.6 renderer switches on exactly -1 (up) / +1 (down).
            put(bytes, 30, int16_t(e.data.wheel.rotation > 0 ? -1 : e.data.wheel.rotation < 0 ? 1 : 0));
            put(bytes, 32, e.data.wheel.direction);
            break;
        }
        put(bytes, 20, e.data.wheel.x); put(bytes, 22, e.data.wheel.y);
        put(bytes, 24, e.data.wheel.type); put(bytes, 26, e.data.wheel.rotation);
        put(bytes, 28, e.data.wheel.delta); put(bytes, 30, e.data.wheel.direction); break;
    default:
        put(bytes, 20, e.data.mouse.button); put(bytes, 22, e.data.mouse.clicks);
        put(bytes, 24, e.data.mouse.x); put(bytes, 26, e.data.mouse.y); break;
    }
    out.write(uint8_t(0)); out.write(bytes.data(), legacy ? 40 : 32);
}
inline void append(buffer &out, const SDL_Event &e, const std::string &name = {})
{
    std::array<uint8_t, 128> bytes{};
    put(bytes, 0, uint32_t(e.type)); put(bytes, 8, e.common.timestamp); put(bytes, 16, e.gdevice.which);
    if(e.type == SDL_EVENT_GAMEPAD_AXIS_MOTION) {
        put(bytes, 20, e.gaxis.axis); put(bytes, 24, e.gaxis.value);
    } else if(e.type == SDL_EVENT_GAMEPAD_BUTTON_DOWN || e.type == SDL_EVENT_GAMEPAD_BUTTON_UP) {
        put(bytes, 20, e.gbutton.button); put(bytes, 21, uint8_t(e.gbutton.down));
    }
    out.write(uint8_t(1)); out.write(bytes.data(), bytes.size());
    if(e.type == SDL_EVENT_GAMEPAD_ADDED) {
        // Receiver constructs std::string from a C string; include its terminator.
        auto safe = name.substr(0, 254);
        out.write(uint8_t(safe.size() + 1)); out.write(safe.c_str(), safe.size() + 1);
    }
}
}
