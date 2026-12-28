// SPDX-License-Identifier: GPL-2.0-only
// Link the working reference translator and encoder, never its capture backend.
// No device reads or stored events. Binary output is consumed by the fixture.
#include "evdev_translate.hpp"
#include "event_packet.hpp"
#include <cstdio>
#include <cstdlib>

int main(int argc, char **argv) {
    if (argc == 1) {
        for (unsigned code = 0; code < KEY_CNT; ++code) {
            auto current = evdev::keycode(code);
            if (current) std::printf("%u %u %u %u\n", code, evdev::legacy_keycode(code),
                                     current, event_packet::modern_keycode(current));
        }
        return 0;
    }
    const int profile = std::atoi(argv[1]);
    evdev::translator reference(true, false, profile == 0);
    buffer output;
    auto emit = [&](const auto &events) {
        for (const auto &event : events) {
            if (profile == 2) event_packet::append_modern(output, event);
            else event_packet::append(output, event, profile == 0);
        }
    };
    emit(reference.neutral(0));
    auto feed = [&](unsigned code, int value) {
        input_event event{};
        event.time.tv_sec = 1;
        event.type = EV_KEY;
        event.code = code;
        event.value = value;
        emit(reference.feed(0, event));
    };
    for (unsigned code = 0; code < KEY_CNT; ++code) {
        for (int value : {0, 1, 1, 2}) feed(code, value);
    }
    for (int code = KEY_CNT - 1; code >= 0; --code) {
        feed(code, 0);
        feed(code, 0);
    }
    for (unsigned code = 0; code < KEY_CNT; ++code) feed(code, 1);
    emit(reference.release(0, 0));
    return std::fwrite(output.get(), 1, output.write_pos(), stdout) != output.write_pos();
}
