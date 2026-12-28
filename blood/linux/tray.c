// SPDX-License-Identifier: GPL-2.0-only
// Linux StatusNotifierItem and DBusMenu. One sd-bus connection, serviced
// on the Blood window thread. No device access, worker, or capture commands.
#include <systemd/sd-bus.h>
#include <errno.h>
#include <poll.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define ITEM "/StatusNotifierItem"
#define SNI "org.kde.StatusNotifierItem"
#define MENU "/Menu"
#define DBM "com.canonical.dbusmenu"
#define WATCH "org.kde.StatusNotifierWatcher"
#define ROOT "/StatusNotifierWatcher"
#define FLAGS SD_BUS_VTABLE_UNPRIVILEGED
#define CHECK(expr) do { int _rc = (expr); if (_rc < 0) return _rc; } while (0)

enum { SHOW=1, REVIEW=2, STOP=3, DIAGNOSTICS=4, QUIT=5 };
enum { READY=1u<<8, PENDING=1u<<9, LOST=1u<<10 };
static struct {
    sd_bus *bus;
    sd_bus_slot *registration, *host_query;
    bool registered, host, running;
    uint32_t revision, actions, state;
    char title[192];
} tray;

static const char *status(void) {
    return tray.state == 3 || tray.state == 4 ? "NeedsAttention" : "Active";
}

// SNI pixels are network-order ARGB. These are the overlay's three bars.
static int icon(sd_bus_message *reply) {
    static const uint32_t palette[] = {0x999aa6,0x75a9ff,0x50d7a4,0xffb15e,0xf26074};
    const uint32_t color = palette[tray.state];
    CHECK(sd_bus_message_open_container(reply, 'a', "(iiay)"));
    for (int n=22; n<=44; n+=22) {
        uint8_t pixels[44*44*4] = {0};
        for (int y=0; y<n; ++y) for (int x=0; x<n; ++x) {
            int a=x*22/n, b=y*22/n;
            if (!((a>=2 && a<6 && b>=8 && b<19) || (a>=9 && a<13 && b>=3 && b<19) ||
                  (a>=16 && a<20 && b>=6 && b<15))) continue;
            uint8_t *p = pixels+(y*n+x)*4;
            p[0]=255; p[1]=color>>16; p[2]=color>>8; p[3]=color;
        }
        CHECK(sd_bus_message_open_container(reply, 'r', "iiay"));
        CHECK(sd_bus_message_append(reply, "ii", n, n));
        CHECK(sd_bus_message_append_array(reply, 'y', pixels, (size_t)n*n*4));
        CHECK(sd_bus_message_close_container(reply));
    }
    return sd_bus_message_close_container(reply);
}

static int property(sd_bus *b, const char *path, const char *iface, const char *prop,
                    sd_bus_message *reply, void *data, sd_bus_error *error) {
    (void)b; (void)path; (void)data; (void)error;
    if (!strcmp(prop, "Category")) return sd_bus_message_append(reply,"s","ApplicationStatus");
    if (!strcmp(prop, "Id")) return sd_bus_message_append(reply,"s","input-overlay-blood");
    if (!strcmp(prop, "Title")) return sd_bus_message_append(reply,"s","Input Overlay");
    if (!strcmp(prop, "Status")) return sd_bus_message_append(reply,"s",!strcmp(iface, DBM) ? "normal" : status());
    if (!strcmp(prop, "Version")) return sd_bus_message_append(reply,"u",4u);
    if (!strcmp(prop, "WindowId")) return sd_bus_message_append(reply,"u",0u);
    if (!strcmp(prop, "ItemIsMenu")) return sd_bus_message_append(reply,"b",0);
    if (!strcmp(prop, "Menu")) return sd_bus_message_append(reply,"o",MENU);
    if (!strcmp(prop, "IconPixmap") || !strcmp(prop,"AttentionIconPixmap")) return icon(reply);
    if (!strcmp(prop, "ToolTip")) {
        CHECK(sd_bus_message_open_container(reply, 'r', "sa(iiay)ss"));
        CHECK(sd_bus_message_append(reply, "s", ""));
        CHECK(icon(reply));
        CHECK(sd_bus_message_append(reply, "ss", "Input Overlay", tray.title));
        return sd_bus_message_close_container(reply);
    }
    return sd_bus_message_append(reply,"s","");
}

static int activate(sd_bus_message *m, void *data, sd_bus_error *error) {
    (void)data; (void)error;
    tray.actions |= 1u<<SHOW;
    return sd_bus_reply_method_return(m, "");
}

static const sd_bus_vtable item[] = {
    SD_BUS_VTABLE_START(0),
    SD_BUS_METHOD("Activate", "ii", "", activate, FLAGS),
    SD_BUS_METHOD("SecondaryActivate", "ii", "", activate, FLAGS),
    SD_BUS_METHOD("ContextMenu", "ii", "", activate, FLAGS),
    SD_BUS_PROPERTY("Category", "s", property, 0, 0),
    SD_BUS_PROPERTY("Id", "s", property, 0, 0),
    SD_BUS_PROPERTY("Title", "s", property, 0, 0),
    SD_BUS_PROPERTY("Status", "s", property, 0, 0),
    SD_BUS_PROPERTY("IconName", "s", property, 0, 0),
    SD_BUS_PROPERTY("IconPixmap", "a(iiay)", property, 0, 0),
    SD_BUS_PROPERTY("AttentionIconName", "s", property, 0, 0),
    SD_BUS_PROPERTY("AttentionIconPixmap", "a(iiay)", property, 0, 0),
    SD_BUS_PROPERTY("WindowId", "u", property, 0, 0),
    SD_BUS_PROPERTY("ItemIsMenu", "b", property, 0, 0),
    SD_BUS_PROPERTY("Menu", "o", property, 0, 0),
    SD_BUS_PROPERTY("ToolTip", "(sa(iiay)ss)", property, 0, 0),
    SD_BUS_SIGNAL("NewIcon", "", 0),
    SD_BUS_SIGNAL("NewAttentionIcon", "", 0),
    SD_BUS_SIGNAL("NewStatus", "s", 0),
    SD_BUS_SIGNAL("NewToolTip", "", 0),
    SD_BUS_VTABLE_END
};

static bool current(int id) {
    if (id == REVIEW) return !tray.running;
    if (id == STOP) return tray.running;
    return id == SHOW || id == DIAGNOSTICS || id == QUIT;
}
static int attributes(sd_bus_message *r, int id) {
    static const char *labels[] = {"", "Show Input Overlay", "Connect…", "Disconnect", "Diagnostics", "Quit"};
    CHECK(sd_bus_message_open_container(r,'a',"{sv}"));
    if (id == 0) {
        CHECK(sd_bus_message_append(r,"{sv}","children-display","s","submenu"));
    } else {
        CHECK(sd_bus_message_append(r,"{sv}","label","s",labels[id]));
        CHECK(sd_bus_message_append(r,"{sv}","enabled","b",current(id)));
        CHECK(sd_bus_message_append(r,"{sv}","visible","b",current(id)));
    }
    return sd_bus_message_close_container(r);
}

static int layout(sd_bus_message *r, int id, bool children) {
    CHECK(sd_bus_message_open_container(r,'r',"ia{sv}av"));
    CHECK(sd_bus_message_append(r,"i",id));
    CHECK(attributes(r,id));
    CHECK(sd_bus_message_open_container(r,'a',"v"));
    if (!id && children) for (int i=SHOW; i<=QUIT; ++i) {
        if (!current(i)) continue;
        CHECK(sd_bus_message_open_container(r,'v',"(ia{sv}av)"));
        CHECK(layout(r,i,false));
        CHECK(sd_bus_message_close_container(r));
    }
    CHECK(sd_bus_message_close_container(r));
    return sd_bus_message_close_container(r);
}

static int reply_layout(sd_bus_message *m, sd_bus_message *r) {
    int id, depth;
    CHECK(sd_bus_message_read(m, "ii", &id, &depth));
    if (id<0 || id>QUIT) return -EINVAL;
    CHECK(sd_bus_message_append(r,"u",tray.revision));
    return layout(r,id,depth!=0);
}
static int reply_group(sd_bus_message *m, sd_bus_message *r) {
    const void *raw;
    size_t bytes;
    CHECK(sd_bus_message_read_array(m,'i',&raw,&bytes));
    const int32_t *ids=raw;
    size_t size=bytes/sizeof(*ids);
    CHECK(sd_bus_message_open_container(r,'a',"(ia{sv})"));
    for (size_t i=0; i<(size ? size : QUIT+1); ++i) {
        int id = size ? ids[i] : (int)i;
        if (id<0 || id>QUIT) continue;
        CHECK(sd_bus_message_open_container(r,'r',"ia{sv}"));
        CHECK(sd_bus_message_append(r,"i",id));
        CHECK(attributes(r,id));
        CHECK(sd_bus_message_close_container(r));
    }
    return sd_bus_message_close_container(r);
}
static int read_event(sd_bus_message *m) {
    int id;
    const char *action;
    CHECK(sd_bus_message_read(m,"is",&id,&action));
    CHECK(sd_bus_message_skip(m,"vu"));
    if (current(id) && !strcmp(action,"clicked")) tray.actions |= 1u<<id;
    return 0;
}
static int menu_call(sd_bus_message *m, void *data, sd_bus_error *error) {
    (void)data; (void)error;
    const char *name=sd_bus_message_get_member(m);
    if (!strcmp(name,"AboutToShow")) return sd_bus_reply_method_return(m,"b",0);
    if (!strcmp(name,"AboutToShowGroup")) return sd_bus_reply_method_return(m,"aiai",0,0);
    if (!strcmp(name,"Event")) {
        CHECK(read_event(m));
        return sd_bus_reply_method_return(m,"");
    }
    if (!strcmp(name,"EventGroup")) {
        CHECK(sd_bus_message_enter_container(m,'a',"(isvu)"));
        int n;
        while ((n=sd_bus_message_enter_container(m,'r',"isvu"))>0) {
            CHECK(read_event(m));
            CHECK(sd_bus_message_exit_container(m));
        }
        CHECK(n);
        return sd_bus_reply_method_return(m,"ai",0);
    }
    sd_bus_message *r=NULL;
    CHECK(sd_bus_message_new_method_return(m,&r));
    int rc=!strcmp(name,"GetLayout") ? reply_layout(m,r) : reply_group(m,r);
    if (rc>=0) rc=sd_bus_send(NULL,r,NULL);
    sd_bus_message_unref(r);
    return rc;
}

static const sd_bus_vtable menu[] = {
    SD_BUS_VTABLE_START(0),
    SD_BUS_METHOD("GetLayout","iias","u(ia{sv}av)",menu_call,FLAGS),
    SD_BUS_METHOD("GetGroupProperties","aias","a(ia{sv})",menu_call,FLAGS),
    SD_BUS_METHOD("Event","isvu","",menu_call,FLAGS),
    SD_BUS_METHOD("EventGroup","a(isvu)","ai",menu_call,FLAGS),
    SD_BUS_METHOD("AboutToShow","i","b",menu_call,FLAGS),
    SD_BUS_METHOD("AboutToShowGroup","ai","aiai",menu_call,FLAGS),
    SD_BUS_PROPERTY("Version","u",property,0,0),
    SD_BUS_PROPERTY("Status","s",property,0,0),
    SD_BUS_SIGNAL("LayoutUpdated","ui",0),
    SD_BUS_VTABLE_END
};

static int host_reply(sd_bus_message *m, void *data, sd_bus_error *error) {
    (void)data; (void)error;
    int present = 0;
    if (sd_bus_message_enter_container(m,'v',"b")>0)
        sd_bus_message_read(m,"b",&present);
    tray.host = present != 0;
    return 1;
}

static int check_host(sd_bus_message *m, void *data, sd_bus_error *error) {
    (void)data; (void)error;
    if (m && sd_bus_message_is_signal(m, WATCH, "StatusNotifierHostUnregistered"))
        tray.host=false;
    tray.host_query=sd_bus_slot_unref(tray.host_query);
    if (sd_bus_call_method_async(tray.bus,&tray.host_query,WATCH,ROOT,
        "org.freedesktop.DBus.Properties","Get",host_reply,NULL,"ss",WATCH,
        "IsStatusNotifierHostRegistered")<0) tray.host=false;
    return 0;
}

static int registration_reply(sd_bus_message *m, void *data, sd_bus_error *error) {
    (void)data; (void)error;
    tray.registered = !sd_bus_message_is_method_error(m,NULL);
    if (tray.registered) check_host(NULL,NULL,NULL);
    return 1;
}

static int register_item(sd_bus_message *m, void *data, sd_bus_error *error) {
    (void)data; (void)error;
    tray.registered=tray.host=false;
    tray.registration=sd_bus_slot_unref(tray.registration);
    tray.host_query=sd_bus_slot_unref(tray.host_query);
    if (m) {
        const char *name,*old,*owner;
        CHECK(sd_bus_message_read(m,"sss",&name,&old,&owner));
        if (!*owner) return 0;
    }
    CHECK(sd_bus_call_method_async(tray.bus,&tray.registration,WATCH,ROOT,WATCH,
        "RegisterStatusNotifierItem",registration_reply,NULL,"s",ITEM));
    return 0;
}

void overlay_tray_close(void) {
    sd_bus_slot_unref(tray.registration);
    sd_bus_slot_unref(tray.host_query);
    sd_bus_close_unref(tray.bus);
    memset(&tray,0,sizeof tray);
}

static int setup(void) {
    CHECK(sd_bus_open_user(&tray.bus));
    CHECK(sd_bus_add_object_vtable(tray.bus,NULL,ITEM,SNI,item,NULL));
    CHECK(sd_bus_add_object_vtable(tray.bus,NULL,MENU,DBM,menu,NULL));
    CHECK(sd_bus_add_match_async(tray.bus,NULL,
        "type='signal',sender='org.freedesktop.DBus',interface='org.freedesktop.DBus',"
        "member='NameOwnerChanged',arg0='" WATCH "'",register_item,NULL,NULL));
    CHECK(sd_bus_match_signal_async(tray.bus,NULL,WATCH,ROOT,WATCH,
        "StatusNotifierHostRegistered",check_host,NULL,NULL));
    CHECK(sd_bus_match_signal_async(tray.bus,NULL,WATCH,ROOT,WATCH,
        "StatusNotifierHostUnregistered",check_host,NULL,NULL));
    CHECK(register_item(NULL,NULL,NULL));
    return sd_bus_get_fd(tray.bus);
}

int32_t overlay_tray_open(void) {
    const char *address=getenv("DBUS_SESSION_BUS_ADDRESS");
    if (!address || strncmp(address,"unix:",5)) return -1;
    int fd=setup();
    if (fd<0) overlay_tray_close();
    return fd;
}

uint32_t overlay_tray_pump(void) {
    if (!tray.bus) return 0;
    int i;
    for (i=0; i<32; ++i) {
        int n=sd_bus_process(tray.bus,NULL);
        if (n<0) return LOST | tray.actions;
        if (!n) break;
    }
    int events=sd_bus_get_events(tray.bus);
    if (events<0) return LOST | tray.actions;
    uint32_t result=tray.actions;
    tray.actions=0;
    if (i==32 || (events & POLLOUT)) result|=PENDING;
    if (tray.registered && tray.host) result|=READY;
    return result;
}

void overlay_tray_publish(uint32_t state, uint32_t running, const uint8_t *text, uint64_t len) {
    if (!tray.bus || state>4 || len>=sizeof tray.title) return;
    bool changed=tray.state!=state;
    if (changed) {
        tray.state=state;
        sd_bus_emit_signal(tray.bus,ITEM,SNI,"NewStatus","s",status());
        sd_bus_emit_signal(tray.bus,ITEM,SNI,"NewIcon","");
        sd_bus_emit_signal(tray.bus,ITEM,SNI,"NewAttentionIcon","");
    }
    if (changed || strlen(tray.title)!=len || memcmp(tray.title,text,len)) {
        memcpy(tray.title,text,len);
        tray.title[len]=0;
        sd_bus_emit_signal(tray.bus,ITEM,SNI,"NewToolTip","");
    }
    if (tray.running!=!!running) {
        tray.running=!!running;
        sd_bus_emit_signal(tray.bus,MENU,DBM,"LayoutUpdated","ui",++tray.revision,0);
    }
}
