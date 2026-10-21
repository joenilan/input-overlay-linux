// SPDX-License-Identifier: GPL-2.0-only
#include "evdev_translate.hpp"
#include "evdev_devices.hpp"
#include "event_packet.hpp"
#include <mongoose.h>
#include "network_helper.hpp"
#include "gamepad_helper.hpp"
#include "uiohook_helper.hpp"
#include "client_util.hpp"
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <vector>
#include <cstring>

#define CHECK(expr) do { if(!(expr)) { std::cerr << __LINE__ << ": " #expr "\n"; std::exit(1); } } while(0)
static input_event input(unsigned type, unsigned code, int value)
{
    input_event e{}; e.type = type; e.code = code; e.value = value;
    e.time.tv_sec = 7; e.time.tv_usec = 123000; return e;
}
static uint64_t read_le(const unsigned char *bytes, size_t offset, size_t count)
{
    uint64_t value = 0;
    for(size_t i = 0; i < count; ++i) value |= uint64_t(bytes[offset + i]) << (8*i);
    return value;
}
static void translation()
{
    evdev::translator t(true, true);
    auto neutral = t.neutral(123);
    CHECK(neutral.size() > 100);
    for(auto e : neutral) CHECK(e.type == EVENT_KEY_RELEASED || e.type == EVENT_MOUSE_RELEASED);
    auto a = t.feed(0, input(EV_KEY, KEY_A, 1));
    CHECK(a.size() == 1 && a[0].type == EVENT_KEY_PRESSED && a[0].data.keyboard.keycode == 0x41);
    CHECK(a[0].time == 7123 && a[0].data.keyboard.keychar == 0);
    CHECK(t.feed(0, input(EV_KEY, KEY_A, 2)).empty());
    CHECK(t.feed(1, input(EV_KEY, KEY_A, 1)).empty());
    CHECK(t.release(0, 10).empty()); // another keyboard still holds A
    auto released = t.release(1, 11);
    CHECK(released.size() == 1 && released[0].type == EVENT_KEY_RELEASED);
    auto shift = t.feed(0, input(EV_KEY, KEY_RIGHTSHIFT, 1));
    CHECK(shift[0].mask == MASK_SHIFT_R && shift[0].data.keyboard.keycode == VC_SHIFT_R);
    auto mouse = t.feed(0, input(EV_KEY, BTN_RIGHT, 1));
    CHECK(mouse[0].data.mouse.button == 2);
    CHECK(t.feed(0, input(EV_REL, REL_X, -15)).empty());
    CHECK(t.feed(0, input(EV_REL, REL_Y, 27)).empty());
    auto motion = t.feed(0, input(EV_SYN, SYN_REPORT, 0));
    CHECK(motion.size() == 1 && motion[0].data.mouse.x == -15 && motion[0].data.mouse.y == 27);
    CHECK(t.feed(0, input(EV_SYN, SYN_REPORT, 0)).empty());
    auto wheel = t.feed(0, input(EV_REL, REL_WHEEL, -1));
    CHECK(wheel[0].data.wheel.rotation == -300 && wheel[0].data.wheel.direction == 3);
    CHECK(t.feed(0, input(EV_REL, REL_WHEEL_HI_RES, -120)).empty());
    CHECK(t.feed(0, input(EV_REL, REL_HWHEEL, 1))[0].data.wheel.direction == 4);
    CHECK(t.feed(0, input(EV_KEY, BTN_GAMEPAD, 1)).empty());
    CHECK(t.feed(0, input(EV_KEY, KEY_CNT, 1)).empty());
    CHECK(t.release(0, 20).size() == 2);
    evdev::translator keyboard(true, false), pointer(false, true);
    CHECK(keyboard.feed(0, input(EV_KEY, BTN_LEFT, 1)).empty());
    CHECK(pointer.feed(0, input(EV_KEY, KEY_A, 1)).empty());
    CHECK(evdev::keycode(KEY_KPENTER) == VC_KP_ENTER && evdev::keycode(KEY_F24) == VC_F24);
}
static void extended_keyboard_compatibility()
{
    // Numeric receiver fixtures independent of our uiohook constant names.
    // Legacy Japanese positions come from the plugin's old-preset conversion
    // table; shortcuts retain the same extended codes in both profiles.
    const struct { unsigned linux_code; uint16_t current, legacy; } cases[] = {
        {KEY_SEARCH,0xe065,0xe065}, {KEY_HOMEPAGE,0xe032,0xe032},
        {KEY_BACK,0xe06a,0xe06a}, {KEY_FORWARD,0xe069,0xe069},
        {KEY_REFRESH,0xe067,0xe067}, {KEY_BOOKMARKS,0xe066,0xe066},
        {KEY_CALC,0xe021,0xe021}, {KEY_MAIL,0xe06c,0xe06c},
        {KEY_MEDIA,0xe06d,0xe06d}, {KEY_EJECTCD,0xe02c,0xe02c},
        {KEY_RO,0x020b,0x0073}, {KEY_KATAKANA,0x00f1,0x0070},
        {KEY_HIRAGANA,0x00f2,0x007b}, {KEY_HENKAN,0x0019,0x0079},
        {KEY_YEN,0x020c,0x007d},
    };
    for(bool legacy : {false,true}) for(const auto &entry : cases) {
        const auto code = legacy ? entry.legacy : entry.current;
        evdev::translator keys(true,false,legacy), pointer(false,true,legacy);
        auto press = keys.feed(1,input(EV_KEY,entry.linux_code,1));
        CHECK(press.size()==1 && press[0].type==EVENT_KEY_PRESSED);
        CHECK(press[0].data.keyboard.keycode==code && press[0].data.keyboard.keychar==0);
        CHECK(keys.feed(1,input(EV_KEY,entry.linux_code,2)).empty());
        CHECK(keys.feed(2,input(EV_KEY,entry.linux_code,1)).empty());
        CHECK(keys.release(1,10).empty()); // second keyboard still holds it
        auto release = keys.release(2,11);
        CHECK(release.size()==1 && release[0].type==EVENT_KEY_RELEASED);
        CHECK(release[0].data.keyboard.keycode==code);
        CHECK(pointer.feed(1,input(EV_KEY,entry.linux_code,1)).empty());
        buffer wire; event_packet::header(wire,"extended-keyboard-test");
        event_packet::append(wire,press[0],legacy);
        event_packet::append(wire,release[0],legacy);
        const size_t record = 1+(legacy ? 40 : 32);
        CHECK(wire.write_pos()==64+2*record);
        CHECK(read_le(wire.get(),64+1+20,2)==code);
        CHECK(read_le(wire.get(),64+record+1+20,2)==code);
        bool reset = false;
        for(const auto &event : keys.neutral(12))
            if(event.type==EVENT_KEY_RELEASED && event.data.keyboard.keycode==code) reset=true;
        CHECK(reset);
    }
}
// Independent receiver-side layout for the released 5.0.6 Windows x64 ABI.
// Its wheel union is larger, so the event is 40 bytes despite identical key
// offsets. Decoding adjacent records catches the original stream desync.
struct legacy_keyboard { uint16_t keycode, rawcode, keychar; };
struct legacy_mouse { uint16_t button, clicks; int16_t x, y; };
struct legacy_wheel { uint16_t clicks; int16_t x, y; uint8_t type; uint16_t amount; int16_t rotation; uint8_t direction; };
struct legacy_event {
    uint32_t type; uint64_t time; uint16_t mask, reserved;
    union { legacy_keyboard keyboard; legacy_mouse mouse; legacy_wheel wheel; } data;
};
static_assert(sizeof(legacy_event) == 40 && offsetof(legacy_event, data) == 20 &&
              offsetof(legacy_event, data.wheel.rotation) == 30, "Legacy Windows ABI");
static void receiver_versions()
{
    evdev::translator old(true,true,true), modern(true,true);
    CHECK(old.feed(0,input(EV_KEY,KEY_A,1))[0].data.keyboard.keycode == 0x1e);
    CHECK(modern.feed(0,input(EV_KEY,KEY_A,1))[0].data.keyboard.keycode == 0x41);
    CHECK(evdev::legacy_keycode(KEY_W) == 0x11 && evdev::legacy_keycode(KEY_RIGHTCTRL) == 0x0e1d);
    CHECK(evdev::legacy_keycode(KEY_UP) == 0xe048 && evdev::legacy_keycode(KEY_F24) == 0x6b);
    for(unsigned code=1;code<KEY_CNT;++code) if(evdev::keycode(code)) CHECK(evdev::legacy_keycode(code));
    buffer bytes;
    event_packet::header(bytes,"fedora-test");
    // Mix keys, buttons and wheel records, as a real high-rate mouse stream does.
    for(int i=0;i<120;++i) {
        auto event = old.feed(1,input(EV_KEY,KEY_W,!(i%2)))[0];
        event_packet::append(bytes,event,true);
        event = old.feed(1,input(EV_KEY,BTN_LEFT,!(i%2)))[0];
        event_packet::append(bytes,event,true);
        event = old.feed(1,input(EV_REL,REL_WHEEL,i%2 ? 1 : -1))[0];
        event_packet::append(bytes,event,true);
    }
    CHECK(bytes.write_pos()==64+120*3*41);
    buffer received(bytes.get(),bytes.write_pos());
    CHECK(received.read(64));
    for(int i=0;i<120;++i) {
        for(int kind=0;kind<3;++kind) {
            CHECK(*received.read<uint8_t>()==0);
            auto payload=received.read(sizeof(legacy_event));CHECK(payload);
            legacy_event decoded{};std::memcpy(&decoded,payload,sizeof decoded);
            if(kind==0) { CHECK(decoded.data.keyboard.keycode==0x11); CHECK(decoded.type==uint32_t(i%2 ? EVENT_KEY_RELEASED : EVENT_KEY_PRESSED)); }
            if(kind==1) { CHECK(decoded.data.mouse.button==1); CHECK(decoded.type==uint32_t(i%2 ? EVENT_MOUSE_RELEASED : EVENT_MOUSE_PRESSED)); }
            if(kind==2) { CHECK(decoded.type==EVENT_MOUSE_WHEEL); CHECK(decoded.data.wheel.rotation==(i%2 ? -1 : 1)); CHECK(decoded.data.wheel.amount==3 && decoded.data.wheel.direction==3); }
        }
    }
    CHECK(received.data_left()==0);
    // Current receiver must retain wheel magnitude and its 32-byte alignment
    // when another key immediately follows it in the same frame.
    buffer current;
    auto wheel=modern.feed(0,input(EV_REL,REL_WHEEL,1))[0];
    event_packet::append(current,wheel);
    event_packet::append(current,modern.feed(0,input(EV_KEY,KEY_A,0))[0]);
    buffer current_reader(current.get(),current.write_pos());
    CHECK(*current_reader.read<uint8_t>()==0);
    uiohook_event decoded{};
    std::memcpy(&decoded,current_reader.read(sizeof decoded),sizeof decoded);
    CHECK(decoded.type==EVENT_MOUSE_WHEEL && decoded.data.wheel.rotation==300 &&
          decoded.data.wheel.delta==100 && decoded.data.wheel.direction==3);
    CHECK(*current_reader.read<uint8_t>()==0);
    std::memcpy(&decoded,current_reader.read(sizeof decoded),sizeof decoded);
    CHECK(decoded.type==EVENT_KEY_RELEASED && decoded.data.keyboard.keycode==0x41);
    CHECK(current_reader.data_left()==0);
    auto neutral=old.neutral(1);CHECK(neutral[0].data.keyboard.rawcode!=0);
    // A single modern event is too short for a legacy receiver: the failure
    // that allowed occasional batched mouse clicks but dropped other frames.
    buffer mismatch;event_packet::header(mismatch,"fedora-test");
    uiohook_event event{};event.type=EVENT_MOUSE_PRESSED;event.data.mouse.button=1;
    event_packet::append(mismatch,event);
    buffer legacy_reader(mismatch.get(),mismatch.write_pos());CHECK(legacy_reader.read(65));
    CHECK(!legacy_reader.read<legacy_event>());
}
static void discovery()
{
    evdev::capabilities keyboard, mouse, controller, power;
    keyboard.events.set(EV_KEY); keyboard.keys.set(KEY_A); keyboard.keys.set(KEY_Z);
    mouse.events.set(EV_KEY); mouse.events.set(EV_REL); mouse.keys.set(BTN_LEFT);
    mouse.relative.set(REL_X); mouse.relative.set(REL_Y);
    controller = keyboard; controller.keys.set(BTN_GAMEPAD);
    power.events.set(EV_KEY); power.keys.set(KEY_POWER);
    CHECK(evdev::classify(keyboard).keyboard && !evdev::classify(keyboard).mouse);
    CHECK(evdev::classify(mouse).mouse && !evdev::classify(mouse).keyboard);
    CHECK(!evdev::classify(controller).keyboard && !evdev::classify(controller).mouse);
    CHECK(!evdev::classify(power).keyboard);
    std::vector<evdev::device> candidates = {
        {"/dev/input/event2", "Keyboard", "generation-a", keyboard},
        {"/dev/input/by-id/keyboard", "Keyboard alias", "generation-a", keyboard},
        {"/dev/input/event14", "Mouse", "generation-b", mouse},
        {"/dev/input/event16", "Controller", "generation-c", controller},
        {"/dev/input/event0", "Power", "generation-d", power}};
    auto selected = evdev::select(candidates, true, true);
    CHECK(selected.size() == 2); // alias opens once; controller/power ignored
    CHECK(evdev::select(candidates, true, false).size() == 1);
    CHECK(evdev::select(candidates, false, true).size() == 1);
    CHECK(evdev::select(candidates, false, false).empty());
    CHECK(evdev::reconcile(selected, selected).added.empty());
    auto replugged = selected;
    replugged[1].identity = "generation-e"; // event14 reused by a new input generation
    auto change = evdev::reconcile(selected, replugged);
    CHECK(change.removed.size() == 1 && change.removed[0] == "generation-b");
    CHECK(change.added.size() == 1 && change.added[0].identity == "generation-e");
    CHECK(evdev::reconcile(selected, {}).removed.size() == 2);
    CHECK(evdev::reconcile({}, selected).added.size() == 2);
    auto bits = evdev::bitmap_bits("1 0000000000000001", 64);
    CHECK(bits.size() == 2 && bits[0] == 0 && bits[1] == 64);
    CHECK(evdev::bitmap_bits("1 1", 32)[1] == 32);
    CHECK(evdev::bitmap_bits("0").empty());
    CHECK(evdev::bitmap_bits("garbage").empty());
}
static void packet(buffer &out)
{
    event_packet::header(out, "fedora-test");
    uiohook_event key; std::memset(&key, 0xAB, sizeof key);
    key.type = EVENT_KEY_PRESSED; key.time = 7123; key.mask = MASK_SHIFT_R;
    key.data.keyboard.keycode = VC_A; key.data.keyboard.rawcode = KEY_A;
    event_packet::append(out, key);
    auto b = out.get();
    CHECK(out.write_pos() == 97 && b[63] == 0 && b[64] == 0);
    CHECK(read_le(b, 65, 4) == 4 && read_le(b, 73, 8) == 7123);
    CHECK(read_le(b, 85, 2) == 0x41 && read_le(b, 87, 2) == KEY_A);
    CHECK(b[69] == 0 && b[83] == 0 && read_le(b, 89, 8) == 0); // sanitized padding/text
    // Independent receiver-style native decoding, copied to avoid unaligned access.
    uiohook_event decoded{}; std::memcpy(&decoded, b + 65, 32);
    CHECK(decoded.type == EVENT_KEY_PRESSED && decoded.data.keyboard.keycode == VC_A);
    SDL_Event gamepad{};
    gamepad.type = SDL_EVENT_GAMEPAD_ADDED; gamepad.gdevice.which = 42;
    event_packet::append(out, gamepad, std::string(400, 'x'));
    b = out.get();
    CHECK(b[97] == 1 && b[226] == 255 && b[481] == 0);
    CHECK(read_le(b, 114, 4) == 42);
    gamepad = {}; gamepad.type = SDL_EVENT_GAMEPAD_AXIS_MOTION;
    gamepad.gaxis.which = 42; gamepad.gaxis.axis = 2; gamepad.gaxis.value = -32768;
    auto offset = out.write_pos(); event_packet::append(out, gamepad); b = out.get();
    CHECK(b[offset] == 1 && b[offset+21] == 2 && read_le(b, offset+25, 2) == 32768);
    SDL_Event axis{}; std::memcpy(&axis, b + offset + 1, 128);
    CHECK(axis.gaxis.which == 42 && axis.gaxis.value == -32768);
    gamepad = {}; gamepad.type = SDL_EVENT_GAMEPAD_BUTTON_DOWN;
    gamepad.gbutton.which = 42; gamepad.gbutton.button = 3; gamepad.gbutton.down = true;
    offset = out.write_pos(); event_packet::append(out, gamepad); b = out.get();
    CHECK(b[offset+21] == 3 && b[offset+22] == 1);
    gamepad = {}; gamepad.type = SDL_EVENT_GAMEPAD_REMOVED; gamepad.gdevice.which = 42;
    event_packet::append(out, gamepad);
}
struct transport_state { buffer *packet; bool received = false, error = false; };
static void server(mg_connection *c, int ev, void *data, void *arg)
{
    auto &state = *static_cast<transport_state *>(arg);
    if(ev == MG_EV_HTTP_MSG) mg_ws_upgrade(c, static_cast<mg_http_message *>(data), nullptr);
    if(ev == MG_EV_WS_MSG) {
        auto &message = *static_cast<mg_ws_message *>(data);
        CHECK((message.flags & 0xf) == WEBSOCKET_OP_BINARY);
        CHECK(message.data.len == state.packet->write_pos());
        CHECK(std::memcmp(message.data.ptr, state.packet->get(), message.data.len) == 0);
        state.received = true; c->is_closing = 1;
    }
    if(ev == MG_EV_ERROR) state.error = true;
}
static void transport(buffer &packet, bool legacy = false)
{
    transport_state state{&packet};
    mg_mgr manager; mg_mgr_init(&manager);
    auto listener = mg_http_listen(&manager, "http://127.0.0.1:0", server, &state);
    CHECK(listener);
    std::string address = "ws://127.0.0.1:" + std::to_string(mg_ntohs(listener->peer.port)) + "/";
    util::cfg = {};
    std::strcpy(util::cfg.username, "fedora-test");
    util::cfg.websocket_address = address.data();
    util::cfg.monitor_keyboard = 1; util::cfg.monitor_gamepad = !legacy;
    util::cfg.legacy_protocol = legacy;
    uiohook_event key{}; key.type = EVENT_KEY_PRESSED; key.data.keyboard.keycode = legacy ? 0x1e : VC_A;
    SDL_Event axis{}; axis.type = SDL_EVENT_GAMEPAD_AXIS_MOTION; axis.gaxis.which = 42; axis.gaxis.value = -17;
    { std::lock_guard<std::mutex> lock(uiohook_helper::queue.mutex); uiohook_helper::queue.events.push_back(key); }
    if(!legacy) { std::lock_guard<std::mutex> lock(gamepad_helper::queue.mutex); gamepad_helper::queue.events.push_back(axis); }
    packet.reset(); event_packet::header(packet, "fedora-test");
    event_packet::append(packet, key, legacy);
    if(!legacy) event_packet::append(packet, axis);
    CHECK(network_helper::start());
    auto until = std::chrono::steady_clock::now() + std::chrono::seconds(3);
    while(!state.received && !state.error && std::chrono::steady_clock::now() < until) mg_mgr_poll(&manager, 2);
    CHECK(state.received && !state.error);
    // Server close must clear connected/status, and stop must join even after a disconnect.
    while(network_helper::status && std::chrono::steady_clock::now() < until) mg_mgr_poll(&manager, 2);
    CHECK(!network_helper::status && !network_helper::connected);
    network_helper::stop();
    mg_mgr_free(&manager);
}
// Only capture is stubbed: production transport and argument parser run unchanged.
namespace uiohook_helper {
event_queue queue; std::atomic<bool> hook_state{false};
bool start() { return true; } void stop() { hook_state = false; }
}
namespace gamepad_helper {
event_queue queue;
bool start() { return true; } void stop() {}
}
static void arguments()
{
    const char *argv[] = {"io_client", "-n", "fedora-test", "-a", "ws://127.0.0.1:1/", "-g", "-m", "-k", "--devices", "/not-a-device"};
    CHECK(util::parse_arguments(10, const_cast<char **>(argv)));
    CHECK(util::cfg.monitor_gamepad == 1 && util::cfg.monitor_keyboard == 1 && util::cfg.monitor_mouse == 1);
    util::cfg = {};
    const char *automatic[] = {"io_client", "-n", "fedora-test", "-a", "ws://127.0.0.1:1/", "-k", "-m"};
    CHECK(util::parse_arguments(7, const_cast<char **>(automatic)));
    CHECK(util::cfg.devices == nullptr && util::cfg.monitor_gamepad == 0);
    CHECK(util::cfg.verbose == 0 && std::strcmp(util::cfg.username, "fedora-test") == 0);
    CHECK(!util::cfg.legacy_protocol);
    util::cfg = {};
    const char *legacy[] = {"io_client", "-n", "fedora-test", "-a", "ws://127.0.0.1:1/", "-k", "-m", "--protocol", "legacy"};
    CHECK(util::parse_arguments(9, const_cast<char **>(legacy)) && util::cfg.legacy_protocol);
    util::cfg = {};
    const char *unsupported[] = {"io_client", "-n", "fedora-test", "-a", "ws://127.0.0.1:1/", "-g", "--protocol", "legacy"};
    CHECK(!util::parse_arguments(8, const_cast<char **>(unsupported)));
}
int main()
{
    mg_log_set("0");
    arguments(); discovery(); translation(); extended_keyboard_compatibility(); receiver_versions(); buffer out; packet(out); transport(out); transport(out,true);
    std::cout << "Synthetic evdev translation, receiver ABI and localhost WebSocket tests passed\n";
}
