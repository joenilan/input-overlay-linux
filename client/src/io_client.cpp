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



#include "network_helper.hpp"
#include "uiohook_helper.hpp"
#include "gamepad_helper.hpp"
#include "client_util.hpp"
#include <signal.h>
#ifdef IO_CLIENT_EVDEV
#include "evdev_devices.hpp"
#include <cstdlib>
#include <thread>
#include <unistd.h>
#endif
#include <stdio.h>

#ifndef SIGBREAK
#define SIGBREAK SIGQUIT /* SIGBREAK only exists on Windows, so just use quit otherwise */
#endif

/* Catch Application closing */
void sig_int__handler(int)
{
#ifdef IO_CLIENT_EVDEV
    util::stop_requested = 1;
#else
    util::close_all(); // Preserve upstream's blocking libuiohook shutdown path.
#endif
}

void sig_break__handler(int)
{
#ifdef IO_CLIENT_EVDEV
    util::stop_requested = 1;
#else
    util::close_all(); // Preserve upstream's blocking libuiohook shutdown path.
#endif
}

int main(int argc, char *argv[])
{
    setvbuf(stdout, nullptr, _IOLBF, 0); // Set buffering before any stdout use.
#ifdef IO_CLIENT_EVDEV
    // The desktop app owns stdin's write end. EOF means its owner quit/crashed.
    if (getenv("IO_CLIENT_CONTROL_STDIN")) {
        std::thread([] {
            char byte;
            while (read(STDIN_FILENO, &byte, 1) > 0) {}
            util::owner_closed = true;
        }).detach();
    }
#endif
    signal(SIGINT, &sig_int__handler);
    signal(SIGTERM, &sig_int__handler);
    signal(SIGBREAK, &sig_break__handler);

    if (!util::parse_arguments(argc, argv))
        return util::RET_ARGUMENT_PARSING; /* Invalid arguments */

#ifdef IO_CLIENT_EVDEV
    if(util::cfg.list_devices) {
        bool both = !util::cfg.monitor_keyboard && !util::cfg.monitor_mouse;
        evdev::list_devices(both || util::cfg.monitor_keyboard, both || util::cfg.monitor_mouse, util::cfg.devices);
        return 0;
    }
#endif
    if (!network_helper::start())
        return util::RET_NETWORK_INIT;

    // Allow slow LAN handshakes without starting capture before connection.
    for (int i = 0; i < 500 && network_helper::status && !network_helper::connected && !util::stopping(); ++i)
        util::sleep_ms(10);

    if (!network_helper::connected) {
        berr("Failed to connect to server");
        network_helper::stop();
        return util::RET_NETWORK_INIT;
    }

    binfo("Network init done.");
    util::limit_capture(util::cfg.duration);

    if (!util::cfg.monitor_keyboard && !util::cfg.monitor_mouse && !util::cfg.monitor_gamepad) {
        berr("Nothing to monitor!");
        util::close_all();
        return util::RET_NO_HOOKS;
    }

    if (util::cfg.monitor_gamepad) {
        if (!gamepad_helper::start()) {
            berr("Gamepad hook initialization failed!");
            util::close_all();
            return util::RET_GAMEPAD_INIT;
        }
    }

    if ((util::cfg.monitor_keyboard || util::cfg.monitor_mouse)) {
        if (!uiohook_helper::start()) {
            berr("uiohook init failed");
            util::close_all();
            return util::RET_UIOHOOK_INIT;
        }
    }

    if ((!util::cfg.monitor_mouse && !util::cfg.monitor_keyboard)) {
        /* If uiohook isn't used, we need to block here until we're told to quit */
        while (network_helper::status && !util::stopping()) {
#ifdef IO_CLIENT_EVDEV
            gamepad_helper::poll();
#endif
            util::sleep_ms(5);
        }
    }

    bool disconnected = !util::stopping() && (!network_helper::status || !network_helper::connected);
    util::close_all();

    return disconnected ? util::RET_NETWORK_INIT : 0;
}
