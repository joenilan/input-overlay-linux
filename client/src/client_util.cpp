/*************************************************************************
 * This file is part of input-overlay
 * git.vrsal.xyz/alex/input-overlay
 * Copyright 2023 univrsal <uni@vrsal.xyz>.
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 2 of the License.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 *************************************************************************/
// Modified October 2026: Fedora evdev capture, OBS compatibility and supervised lifecycle.


#include "client_util.hpp"
#include "uiohook_helper.hpp"
#include "gamepad_helper.hpp"
#include "network_helper.hpp"
#include "argparse.h"
#include <cstdio>
#include <cstdlib>
#include <string>
#include <chrono>
#include <thread>

#include <cmath>
#include <cstdio>

#ifdef _WIN32
#define NOMINMAX
#include <Windows.h>
#else
#include <cstring>

#include <time.h>
#include <uiohook.h>
#endif

static const char *const usages[] = {
    "io_client [options]",
    NULL,
};

using namespace std::chrono;

namespace util {
config cfg;
volatile sig_atomic_t stop_requested = 0;
std::atomic<bool> owner_closed{false};
static std::atomic<uint64_t> capture_deadline_ms{0};
static uint64_t monotonic_ms() {
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}
bool stopping() {
    auto deadline = capture_deadline_ms.load();
    return stop_requested || owner_closed.load() || (deadline && monotonic_ms() >= deadline);
}
void limit_capture(unsigned seconds) {
    capture_deadline_ms = seconds ? monotonic_ms() + uint64_t(seconds) * 1000 : 0;
}

bool parse_arguments(int argc, char **args)
{
    char *user_name{};
    struct argparse_option options[] = {
        OPT_HELP(),
        OPT_STRING('a', "address", &cfg.websocket_address,
                   "websocket host address (e.g. ws://localhost:16899/)(required)", NULL, 0, 0),
        OPT_STRING('n', "name", &user_name, "name of this client (required)", NULL, 0, 0),
        OPT_BOOLEAN('k', "keyboard", &cfg.monitor_keyboard, "enable keyboard hook", NULL, 0, 0),
        OPT_BOOLEAN('m', "mouse", &cfg.monitor_mouse, "enable mouse hook", NULL, 0, 0),
        OPT_BOOLEAN('g', "gamepad", &cfg.monitor_gamepad, "enable gamepad hook", NULL, 0, 0),
        OPT_BOOLEAN('v', "verbose", &cfg.verbose, "enable verbose logging", NULL, 0, 0),
#ifdef IO_CLIENT_EVDEV
        OPT_INTEGER(0, "duration", &cfg.duration, "maximum capture seconds (0: until stopped, maximum 3600)", NULL, 0, 0),
        OPT_BOOLEAN(0, "list-devices", &cfg.list_devices, "list appropriate devices and access; no capture or connection", NULL, 0, 0),
        OPT_STRING(0, "devices", &cfg.devices, "optional comma-separated event path filter (default: auto)", NULL, 0, 0),
        OPT_STRING(0, "protocol", &cfg.protocol, "receiver protocol: current (5.1+) or legacy (5.0.6 keyboard/mouse)", NULL, 0, 0),
#endif
        OPT_END(),
    };

    struct argparse argparse;
    argparse_init(&argparse, options, usages, 0);
    argparse_describe(&argparse, "\nClient for sending input events to the input-overlay obs plugin via websockets.",
                      "\nLicensed under the GPL 2.0");
    argparse_parse(&argparse, argc, (const char **)args);

#ifdef IO_CLIENT_EVDEV
    if(cfg.list_devices) return true;
    if(cfg.duration < 0 || cfg.duration > 3600) { berr("Duration must be 0–3600 seconds"); return false; }
    if(cfg.protocol && strcmp(cfg.protocol, "current") && strcmp(cfg.protocol, "legacy")) { berr("Protocol must be current or legacy"); return false; }
    cfg.legacy_protocol = cfg.protocol && !strcmp(cfg.protocol, "legacy");
    if(cfg.legacy_protocol && cfg.monitor_gamepad) { berr("Legacy protocol supports keyboard/mouse only"); return false; }
#endif
    if (!cfg.websocket_address || strlen(cfg.websocket_address) < 3 || !user_name || strlen(user_name) < 3) {
        argparse_usage(&argparse);
        return false;
    }

    memset(cfg.username, 0, sizeof cfg.username);
    memcpy(cfg.username, user_name, std::min<size_t>(strlen(user_name), 63ul));

    binfo("io_client configuration:");
    binfo(" Host:     %s", cfg.websocket_address);
    binfo(" Name:     %s", cfg.username);
    binfo(" Keyboard: %s", cfg.monitor_keyboard ? "Yes" : "No");
    binfo(" Mouse:    %s", cfg.monitor_mouse ? "Yes" : "No");
    binfo(" Gamepad:  %s", cfg.monitor_gamepad ? "Yes" : "No");
    binfo(" Protocol: %s", cfg.legacy_protocol ? "5.0.6 (40-byte events / scan codes)" : "5.1+ (32-byte events / virtual keys)");

    return true;
}

void sleep_ms(uint32_t ms)
{
    std::this_thread::sleep_for(milliseconds(ms));
}

uint32_t get_ticks()
{
#ifdef _WIN32
    SYSTEMTIME time;
    GetSystemTime(&time);
    return (time.wSecond * 1000) + time.wMilliseconds;
#else
    struct timespec spec;
    clock_gettime(CLOCK_MONOTONIC, &spec);
    return uint32_t(uint64_t(spec.tv_sec) * 1000 + spec.tv_nsec / 1000000);
#endif
}

void close_all()
{
    uiohook_helper::stop();
    if(cfg.monitor_gamepad) gamepad_helper::stop();
    if(network_helper::connected) sleep_ms(30); // flush graceful gamepad removals
    network_helper::stop();
}
}
