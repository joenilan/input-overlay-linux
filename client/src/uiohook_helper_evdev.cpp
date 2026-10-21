// SPDX-License-Identifier: GPL-2.0-only
#include "uiohook_helper.hpp"
#include "evdev_translate.hpp"
#include "evdev_devices.hpp"
#include "client_util.hpp"
#include "network_helper.hpp"
#include "gamepad_helper.hpp"
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstring>
#include <fcntl.h>
#include <map>
#include <poll.h>
#include <set>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace uiohook_helper {
std::atomic<bool> hook_state{false};
event_queue queue;
static void enqueue(const std::vector<uiohook_event> &events, bool releases = false)
{
    std::lock_guard<std::mutex> lock(queue.mutex);
    if(!releases && queue.events.size() + events.size() > 256) {
        berr("Input queue full; stopping capture"); hook_state = false;
        return;
    }
    queue.events.insert(queue.events.end(), events.begin(), events.end());
}
struct open_device { evdev::device info; int fd; size_t token; };
// Binding to the same device number and sysfs generation prevents alias duplicates
// and prevents eventN reuse on hotplug from inheriting the previous held state.
static int open_verified(const evdev::device &device)
{
    // The finite GUI test inherits already opened, pinned evdev handles.
    // Dup retains the original kernel device instance across hotplug.
    const std::string prefix = "/proc/self/fd/";
    int fd = -1;
    if(device.path.rfind(prefix, 0) == 0) {
        auto number = device.path.substr(prefix.size());
        if(number.empty() || number.size() > 6 ||
           !std::all_of(number.begin(), number.end(), [](unsigned char c) { return std::isdigit(c); })) {
            errno = EINVAL; return -1;
        }
        fd = fcntl(std::stoi(number), F_DUPFD_CLOEXEC, 3);
    } else fd = open(device.path.c_str(), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if(fd < 0) return -1;
    struct stat metadata{};
    unsigned long events[(EV_MAX + 8 * sizeof(long)) / (8 * sizeof(long))]{};
    if(fstat(fd, &metadata) || !S_ISCHR(metadata.st_mode) ||
       device.identity.rfind(std::to_string(metadata.st_rdev) + ":", 0) != 0 ||
       ioctl(fd, EVIOCGBIT(0, sizeof(events)), events) < 0) {
        close(fd); errno = ENODEV; return -1;
    }
    auto current = evdev::discover(device.path.c_str());
    if(current.devices.size() != 1 || current.devices[0].identity != device.identity) {
        close(fd); errno = ENODEV; return -1;
    }
    return fd;
}
bool start()
{
    std::vector<open_device> devices;
    std::map<std::string, std::string> reported_errors;
    std::set<std::string> reported_metadata;
    evdev::translator translator(util::cfg.monitor_keyboard, util::cfg.monitor_mouse, util::cfg.legacy_protocol);
    size_t next_token = 0;
    uint64_t kernel_events = 0, translated_events = 0;
    uint64_t keyboard_events = 0, button_events = 0, motion_events = 0, wheel_events = 0;
    auto next_report = std::chrono::steady_clock::now();
    bool ok = true, waiting_reported = false;
    hook_state = true;
    enqueue(translator.neutral(util::get_ticks()));
    auto remove = [&](size_t index) {
        enqueue(translator.release(devices[index].token, util::get_ticks()), true);
        binfo("Device removed: %s", devices[index].info.path.c_str());
        close(devices[index].fd);
        devices.erase(devices.begin() + index);
    };
    auto next_scan = std::chrono::steady_clock::now();
    binfo("Keyboard/mouse discovery: %s; target: %s; Ctrl+C stops",
          util::cfg.devices ? util::cfg.devices : "all appropriate event devices", util::cfg.websocket_address);
    while(hook_state && network_helper::status && !util::stopping()) {
        if(util::cfg.monitor_gamepad) gamepad_helper::poll();
        if(std::chrono::steady_clock::now() >= next_scan) {
            auto inventory = evdev::discover(util::cfg.devices);
            auto desired = evdev::select(inventory.devices, util::cfg.monitor_keyboard, util::cfg.monitor_mouse);
            std::vector<evdev::device> active;
            for(const auto &device : devices) active.push_back(device.info);
            auto changes = evdev::reconcile(active, desired);
            for(size_t i = devices.size(); i-- > 0;)
                if(std::find(changes.removed.begin(), changes.removed.end(), devices[i].info.identity) != changes.removed.end()) remove(i);
            std::set<std::string> current_metadata(inventory.diagnostics.begin(), inventory.diagnostics.end());
            for(const auto &message : current_metadata)
                if(!reported_metadata.count(message)) berr("%s", message.c_str());
            reported_metadata = std::move(current_metadata);
            std::set<std::string> desired_ids;
            for(const auto &device : desired) desired_ids.insert(device.identity);
            for(auto it = reported_errors.begin(); it != reported_errors.end();)
                if(!desired_ids.count(it->first)) it = reported_errors.erase(it); else ++it;
            for(const auto &device : changes.added) {
                int fd = open_verified(device);
                if(fd < 0) {
                    auto error = std::string(strerror(errno));
                    auto found = reported_errors.find(device.identity);
                    if(found == reported_errors.end() || found->second != error)
                        berr("Cannot read %s (%s): %s. Capture may be incomplete; permissions are not changed.",
                             device.path.c_str(), device.name.c_str(), error.c_str());
                    reported_errors[device.identity] = error;
                } else {
                    reported_errors.erase(device.identity);
                    devices.push_back({device, fd, next_token++});
                    binfo("CAPTURING %s: %s", device.path.c_str(), device.name.c_str());
                }
            }
            if(devices.empty() && !waiting_reported)
                binfo("WAITING: no readable keyboard/mouse devices; connected but not capturing input");
            waiting_reported = devices.empty();
            next_scan = std::chrono::steady_clock::now() + std::chrono::milliseconds(500);
        }
        std::vector<pollfd> polling;
        for(const auto &device : devices) polling.push_back({device.fd, POLLIN, 0});
        int ready = poll(polling.data(), polling.size(), util::cfg.monitor_gamepad ? 5 : 20);
        if(ready < 0) { if(errno == EINTR) continue; ok = false; break; }
        // Reverse iteration keeps poll indices valid when a device disappears.
        for(size_t i = devices.size(); i-- > 0 && hook_state;) {
            auto &p = polling[i];
            if(p.revents & (POLLERR | POLLHUP | POLLNVAL)) { remove(i); continue; }
            if(!(p.revents & POLLIN)) continue;
            input_event events[64];
            ssize_t bytes = read(p.fd, events, sizeof(events));
            if(bytes < 0 && (errno == EAGAIN || errno == EINTR)) continue;
            if(bytes <= 0 || bytes % sizeof(input_event)) { remove(i); continue; }
            for(size_t j = 0; j < size_t(bytes) / sizeof(input_event); ++j) {
                ++kernel_events;
                if(events[j].type == EV_SYN && events[j].code == SYN_DROPPED) {
                    berr("Lost events on %s; releasing held state and reopening at next discovery", devices[i].info.path.c_str());
                    remove(i); break;
                }
                auto translated = translator.feed(devices[i].token, events[j]);
                translated_events += translated.size();
                for(const auto &event : translated) {
                    if(event.type == EVENT_KEY_PRESSED || event.type == EVENT_KEY_RELEASED) ++keyboard_events;
                    else if(event.type == EVENT_MOUSE_PRESSED || event.type == EVENT_MOUSE_RELEASED) ++button_events;
                    else if(event.type == EVENT_MOUSE_MOVED) ++motion_events;
                    else if(event.type == EVENT_MOUSE_WHEEL) ++wheel_events;
                }
                enqueue(translated);
            }
        }
        if(std::chrono::steady_clock::now() >= next_report) {
            printf("metric: {\"capture_kernel_events\":%llu,\"capture_translated_events\":%llu,\"capture_keyboard_events\":%llu,\"capture_button_events\":%llu,\"capture_motion_events\":%llu,\"capture_wheel_events\":%llu,\"capture_devices\":%zu,\"capture_report_ms\":%u}\n",
                   static_cast<unsigned long long>(kernel_events), static_cast<unsigned long long>(translated_events),
                   static_cast<unsigned long long>(keyboard_events), static_cast<unsigned long long>(button_events),
                   static_cast<unsigned long long>(motion_events), static_cast<unsigned long long>(wheel_events), devices.size(), util::get_ticks());
            next_report = std::chrono::steady_clock::now() + std::chrono::seconds(1);
        }
    }
    while(!devices.empty()) remove(devices.size() - 1);
    if(!util::stopping() && network_helper::status) ok = false;
    hook_state = false;
    if(network_helper::connected) util::sleep_ms(30);
    // Counts exclude synthetic startup/reset releases and contain no key contents.
    binfo("Capture summary: kernel events=%llu; translated events=%llu (excludes reset releases)",
          static_cast<unsigned long long>(kernel_events), static_cast<unsigned long long>(translated_events));
    binfo("evdev capture stopped%s", ok ? "" : " after a capture failure");
    return ok;
}
void stop() { hook_state = false; }
}
