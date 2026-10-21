// SPDX-License-Identifier: GPL-2.0-only
// Lifecycle test only: all capture is replaced; no input APIs are initialized.
#include "client_util.hpp"
#include "network_helper.hpp"
#include "uiohook_helper.hpp"
#include "gamepad_helper.hpp"
namespace uiohook_helper {
event_queue queue;
std::atomic<bool> hook_state{false};
bool start() {
    hook_state = true;
    binfo("Synthetic capture active (no devices opened)");
    while(hook_state && network_helper::status && !util::stopping()) util::sleep_ms(5);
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
