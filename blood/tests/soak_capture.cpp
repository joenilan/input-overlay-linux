// SPDX-License-Identifier: GPL-2.0-only
// Test replacement for the original sender's capture and device inventory.
// No input devices. Match the six synthetic records in app/devices.blood.
#include "client_util.hpp"
#include "network_helper.hpp"
#include "uiohook_helper.hpp"
#include "gamepad_helper.hpp"
#include "evdev_devices.hpp"
#include "evdev_translate.hpp"
#include <chrono>
#include <thread>

namespace evdev {
void list_devices(bool, bool, const char *) {
    puts("info: /dev/input/event999 [keyboard] readable: synthetic");
    puts("info: /dev/input/event998 [mouse] readable: synthetic");
}
}

namespace uiohook_helper {
event_queue queue;
std::atomic<bool> hook_state{false};
bool start() {
    evdev::translator translate(true, true, util::cfg.legacy_protocol);
    hook_state = true;
    auto next = std::chrono::steady_clock::now();
    while (hook_state && network_helper::status && !util::stopping()) {
        std::vector<uiohook_event> batch;
        auto feed = [&](unsigned short type, unsigned short code, int value) {
            input_event e{};
            e.type = type; e.code = code; e.value = value;
            auto translated = translate.feed(0, e);
            batch.insert(batch.end(), translated.begin(), translated.end());
        };
        feed(EV_KEY, KEY_W, 1);
        feed(EV_KEY, KEY_W, 0);
        feed(EV_KEY, BTN_LEFT, 1);
        feed(EV_KEY, BTN_LEFT, 0);
        feed(EV_REL, REL_X, 3);
        feed(EV_SYN, SYN_REPORT, 0);
        feed(EV_REL, REL_WHEEL, 1);
        if (batch.size() != 6) return false;
        {
            std::lock_guard<std::mutex> guard(queue.mutex);
            queue.events.insert(queue.events.end(), batch.begin(), batch.end());
        }
        next += std::chrono::milliseconds(100);
        std::this_thread::sleep_until(next);
    }
    hook_state = false;
    return true;
}
void stop() { hook_state = false; }
}
namespace gamepad_helper {
event_queue queue;
bool start() { return false; }
void stop() {}
void poll() {}
}
