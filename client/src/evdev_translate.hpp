// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <linux/input.h>
#include <uiohook.h>
#include <array>
#include <bitset>
#include <map>
#include <vector>

namespace evdev {
uint16_t keycode(unsigned code);
uint16_t legacy_keycode(unsigned code);
class translator {
    bool keyboard_, mouse_, legacy_;
    std::map<size_t, std::bitset<KEY_CNT>> held_;
    std::array<unsigned, KEY_CNT> counts_{};
    int64_t x_ = 0, y_ = 0;
    bool moved_ = false;
    uint16_t mask() const;
    std::vector<uiohook_event> key(size_t device, unsigned code, bool down, uint64_t time);
public:
    translator(bool keyboard, bool mouse, bool legacy = false) : keyboard_(keyboard), mouse_(mouse), legacy_(legacy) {}
    std::vector<uiohook_event> neutral(uint64_t time) const;
    std::vector<uiohook_event> feed(size_t device, const input_event &event);
    std::vector<uiohook_event> release(size_t device, uint64_t time);
};
}
