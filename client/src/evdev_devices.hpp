// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <linux/input.h>
#include <bitset>
#include <string>
#include <vector>

namespace evdev {
struct capabilities {
    std::bitset<EV_CNT> events;
    std::bitset<KEY_CNT> keys;
    std::bitset<REL_CNT> relative;
};
struct device {
    std::string path, name, identity;
    capabilities caps;
};
struct categories { bool keyboard = false, mouse = false; };
// sysfs prints most-significant machine words first; no input events are read.
std::vector<unsigned> bitmap_bits(const std::string &text, unsigned word_bits = sizeof(unsigned long) * 8);
categories classify(const capabilities &caps);
std::vector<device> select(const std::vector<device> &devices, bool keyboard, bool mouse);
struct changes { std::vector<std::string> removed; std::vector<device> added; };
changes reconcile(const std::vector<device> &active, const std::vector<device> &desired);
struct inventory { std::vector<device> devices; std::vector<std::string> diagnostics; };
inventory discover(const char *filter = nullptr);
void list_devices(bool keyboard, bool mouse, const char *filter = nullptr);
}
