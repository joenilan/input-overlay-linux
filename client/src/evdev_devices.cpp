// SPDX-License-Identifier: GPL-2.0-only
#include "evdev_devices.hpp"
#include "evdev_translate.hpp"
#include "client_util.hpp"
#include <algorithm>
#include <cctype>
#include <cerrno>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <set>
#include <sstream>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

namespace evdev {
std::vector<unsigned> bitmap_bits(const std::string &text, unsigned word_bits)
{
    std::istringstream stream(text);
    std::vector<std::string> words;
    for(std::string word; stream >> word;) words.push_back(word);
    std::vector<unsigned> bits;
    unsigned base = 0;
    for(auto word = words.rbegin(); word != words.rend(); ++word, base += word_bits) {
        unsigned nibble = 0;
        for(auto digit = word->rbegin(); digit != word->rend() && nibble * 4 < word_bits; ++digit, ++nibble) {
            int value = std::isdigit(static_cast<unsigned char>(*digit)) ? *digit - '0' :
                        std::tolower(static_cast<unsigned char>(*digit)) - 'a' + 10;
            if(value < 0 || value > 15) return {};
            for(unsigned bit = 0; bit < 4 && nibble * 4 + bit < word_bits; ++bit)
                if(value & (1 << bit)) bits.push_back(base + nibble * 4 + bit);
        }
    }
    return bits;
}
categories classify(const capabilities &caps)
{
    categories result;
    // Keep controller/joystick nodes out of keyboard/mouse auto capture.
    for(unsigned code = BTN_JOYSTICK; code < BTN_DIGI; ++code)
        if(caps.keys[code]) return result;
    if(caps.events[EV_KEY]) {
        for(unsigned code = 1; code < KEY_CNT; ++code) {
            // Power-only and system wake nodes are not keyboards.
            if(code == KEY_POWER || code == KEY_SLEEP || code == KEY_WAKEUP) continue;
            if(caps.keys[code] && keycode(code)) { result.keyboard = true; break; }
        }
    }
    result.mouse = caps.events[EV_REL] && caps.events[EV_KEY] &&
                   caps.relative[REL_X] && caps.relative[REL_Y] && caps.keys[BTN_LEFT];
    return result;
}
std::vector<device> select(const std::vector<device> &devices, bool keyboard, bool mouse)
{
    std::vector<device> result;
    std::set<std::string> seen;
    for(const auto &device : devices) {
        auto kind = classify(device.caps);
        if(((keyboard && kind.keyboard) || (mouse && kind.mouse)) && seen.insert(device.identity).second)
            result.push_back(device);
    }
    return result;
}
changes reconcile(const std::vector<device> &active, const std::vector<device> &desired)
{
    changes result;
    std::set<std::string> old_ids, new_ids;
    for(const auto &device : active) old_ids.insert(device.identity);
    for(const auto &device : desired) new_ids.insert(device.identity);
    for(const auto &id : old_ids) if(!new_ids.count(id)) result.removed.push_back(id);
    for(const auto &device : desired)
        if(!old_ids.count(device.identity) && old_ids.insert(device.identity).second) result.added.push_back(device);
    return result;
}
static bool read_text(const std::filesystem::path &path, std::string &text)
{
    std::ifstream file(path);
    if(!file) return false;
    text.assign(std::istreambuf_iterator<char>(file), {});
    return true;
}
static bool describe(const std::string &path, device &result, std::string &error)
{
    struct stat metadata{};
    if(stat(path.c_str(), &metadata) || !S_ISCHR(metadata.st_mode)) {
        error = "Unavailable event node " + path;
        return false;
    }
    auto sys = std::filesystem::path("/sys/dev/char") /
               (std::to_string(major(metadata.st_rdev)) + ":" + std::to_string(minor(metadata.st_rdev))) / "device";
    std::error_code ec;
    auto canonical = std::filesystem::canonical(sys, ec);
    std::string events, keys, relative;
    if(ec || !read_text(sys / "capabilities/ev", events) ||
       !read_text(sys / "capabilities/key", keys) || !read_text(sys / "capabilities/rel", relative)) {
        error = "Cannot read evdev capability metadata for " + path;
        return false;
    }
    result.path = path;
    result.identity = std::to_string(metadata.st_rdev) + ":" + canonical.string();
    read_text(sys / "name", result.name);
    for(char &c : result.name) if(std::iscntrl(static_cast<unsigned char>(c))) c = ' ';
    if(result.name.size() > 120) result.name.resize(120);
    for(auto bit : bitmap_bits(events)) if(bit < EV_CNT) result.caps.events.set(bit);
    for(auto bit : bitmap_bits(keys)) if(bit < KEY_CNT) result.caps.keys.set(bit);
    for(auto bit : bitmap_bits(relative)) if(bit < REL_CNT) result.caps.relative.set(bit);
    return true;
}
inventory discover(const char *filter)
{
    inventory result;
    std::vector<std::string> paths;
    if(filter && std::strcmp(filter, "auto")) {
        std::stringstream stream(filter);
        for(std::string path; std::getline(stream, path, ',');) {
            if(!path.empty()) paths.push_back(path);
        }
    } else {
        std::error_code ec;
        std::filesystem::directory_iterator entries("/sys/class/input", ec);
        if(ec) result.diagnostics.push_back("Cannot enumerate /sys/class/input: " + ec.message());
        for(const auto &entry : entries) {
            auto name = entry.path().filename().string();
            if(name.size() > 5 && name.compare(0, 5, "event") == 0 &&
               std::all_of(name.begin() + 5, name.end(), [](unsigned char c) { return std::isdigit(c); }))
                paths.push_back("/dev/input/" + name);
        }
    }
    std::sort(paths.begin(), paths.end());
    for(const auto &path : paths) {
        device description;
        std::string error;
        if(describe(path, description, error)) result.devices.push_back(description);
        else result.diagnostics.push_back(error);
    }
    return result;
}
void list_devices(bool keyboard, bool mouse, const char *filter)
{
    auto inventory = discover(filter);
    auto selected = select(inventory.devices, keyboard, mouse);
    for(const auto &device : selected) {
        auto kind = classify(device.caps);
        binfo("%s [%s%s] %s: %s", device.path.c_str(), kind.keyboard ? "keyboard" : "",
              kind.mouse ? (kind.keyboard ? "+mouse" : "mouse") : "",
              access(device.path.c_str(), R_OK) == 0 ? "readable" : "DENIED", device.name.c_str());
    }
    for(const auto &error : inventory.diagnostics) berr("%s", error.c_str());
    binfo("%zu appropriate event node(s); metadata only, no input devices opened", selected.size());
}
}
