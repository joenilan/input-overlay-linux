// SPDX-License-Identifier: GPL-2.0-only
// Native window identity. The icon is the three bars used in the app header.
#define _GNU_SOURCE
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <xcb/xcb.h>
#include <wayland-client.h>
#include "protocols/xdg-toplevel-icon-v1-client-protocol.h"
#include "protocols/xdg-toplevel-icon-v1-protocol.c"

// The app draws its own title and window buttons. Only the top margin
// and the mark/title region initiate compositor moves, never an action.
bool blood_linux_title_drag(double x, double y) {
    return x >= 0 && y >= 0 && (y < 10 || (x < 198 && y < 40));
}

enum { SIDE = 64, COUNT = SIDE * SIDE };

static void draw_mark(uint32_t *pixels) {
    // Opaque pixels work with both premultiplied wl_shm and straight X11 ARGB.
    for (int y=0; y<SIDE; ++y) for (int x=0; x<SIDE; ++x) {
        int dx = x < 15 ? x-15 : x > 48 ? x-48 : 0;
        int dy = y < 15 ? y-15 : y > 48 ? y-48 : 0;
        uint32_t color = dx*dx+dy*dy <= 225 ? 0xff211e33 : 0;
        for (int i=0; i<3; ++i) {
            static const int start[] = {31, 15, 23}, end[] = {45, 45, 37};
            dx = x-(16+16*i);
            dy = y < start[i] ? y-start[i] : y > end[i] ? y-end[i] : 0;
            if (dx*dx+dy*dy <= 25) color = i == 2 ? 0xff78e1b7 : 0xffb5a6ff;
        }
        pixels[y*SIDE+x] = color;
    }
}

void blood_linux_decorate_x11(xcb_connection_t *connection, xcb_window_t win) {
    const char motif[] = "_MOTIF_WM_HINTS";
    xcb_intern_atom_reply_t *hints = xcb_intern_atom_reply(connection,
        xcb_intern_atom(connection, 0, sizeof(motif)-1, motif), NULL);
    if (hints) {
        const uint32_t frame[] = {2,0,0,0,0}; // MWM_HINTS_DECORATIONS, no WM frame.
        xcb_change_property(connection, XCB_PROP_MODE_REPLACE, win, hints->atom,
                            hints->atom, 32, 5, frame);
        free(hints);
    }
    const char atom[] = "_NET_WM_ICON";
    xcb_intern_atom_reply_t *r = xcb_intern_atom_reply(connection,
        xcb_intern_atom(connection, 0, sizeof(atom)-1, atom), NULL);
    if (!r) return;
    uint32_t data[2+COUNT] = { SIDE, SIDE };
    draw_mark(data+2);
    xcb_change_property(connection, XCB_PROP_MODE_REPLACE, win, r->atom,
                        XCB_ATOM_CARDINAL, 32, 2+COUNT, data);
    free(r);
}

// The icon protocol is optional. Keep discovery on its own queue so an
// initial or remapped window never dispatches app input inside this hook.
struct globals { struct wl_shm *shm; struct xdg_toplevel_icon_manager_v1 *icons; };

static void global(void *data, struct wl_registry *registry, uint32_t id,
                   const char *interface, uint32_t version) {
    (void)version;
    struct globals *g = data;
    if (!g->shm && !strcmp(interface,wl_shm_interface.name))
        g->shm = wl_registry_bind(registry,id,&wl_shm_interface,1);
    if (!g->icons && !strcmp(interface,xdg_toplevel_icon_manager_v1_interface.name))
        g->icons = wl_registry_bind(registry,id,&xdg_toplevel_icon_manager_v1_interface,1);
}

static void removed(void *data, struct wl_registry *registry, uint32_t id) {
    (void)data; (void)registry; (void)id;
}

static void assign_icon(struct globals *g, struct xdg_toplevel *top) {
    int fd = memfd_create("overlay-icon", MFD_CLOEXEC);
    if (fd < 0) return;
    uint32_t pixels[COUNT];
    draw_mark(pixels);
    struct wl_shm_pool *pool = NULL;
    if (write(fd,pixels,sizeof pixels) == (ssize_t)sizeof pixels)
        pool = wl_shm_create_pool(g->shm,fd,sizeof pixels);
    close(fd);
    if (!pool) return;
    struct wl_buffer *buf = wl_shm_pool_create_buffer(pool,0,SIDE,SIDE,4*SIDE,WL_SHM_FORMAT_ARGB8888);
    wl_shm_pool_destroy(pool);
    if (!buf) return;
    struct xdg_toplevel_icon_v1 *icon = xdg_toplevel_icon_manager_v1_create_icon(g->icons);
    if (icon) {
        xdg_toplevel_icon_v1_add_buffer(icon,buf,1);
        xdg_toplevel_icon_manager_v1_set_icon(g->icons,top,icon);
        xdg_toplevel_icon_v1_destroy(icon);
    }
    wl_buffer_destroy(buf);
}

void blood_linux_decorate_wayland(struct wl_display *display, struct xdg_toplevel *top) {
    static const struct wl_registry_listener listener = {global,removed};
    struct wl_event_queue *q = wl_display_create_queue(display);
    if (!q) return;
    struct globals g = {0};
    struct wl_registry *registry = wl_display_get_registry(display);
    if (registry) {
        wl_proxy_set_queue((struct wl_proxy *)registry,q);
        wl_registry_add_listener(registry,&listener,&g);
        if (wl_display_roundtrip_queue(display,q) >= 0 && g.shm && g.icons)
            assign_icon(&g,top);
        if (g.icons) xdg_toplevel_icon_manager_v1_destroy(g.icons);
        if (g.shm) wl_shm_destroy(g.shm);
        wl_registry_destroy(registry);
    }
    wl_event_queue_destroy(q);
}
