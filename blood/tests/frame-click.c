// Private KWin test output only. Pointer subset of org_kde_kwin_fake_input v1.
#include <wayland-client.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static struct wl_proxy *input;
static const struct wl_message requests[]={
    {"authenticate","ss",NULL},{"pointer_motion","ff",NULL},{"button","uu",NULL}
};
static const struct wl_interface fake={"org_kde_kwin_fake_input",1,3,requests,0,NULL};
static void global(void *data, struct wl_registry *reg, uint32_t id, const char *name, uint32_t version) {
    (void)data; (void)version;
    if (!strcmp(name,fake.name)) input=wl_registry_bind(reg,id,&fake,1);
}
static void removed(void *p, struct wl_registry *r,uint32_t id) { (void)p;(void)r;(void)id; }
int main(int argc,char **argv) {
    static const struct wl_registry_listener listener={global,removed};
    if((argc!=3 && argc!=5) || !getenv("PRIVATE_OVERLAY_TEST") || !getenv("WAYLAND_DISPLAY") ||
       strcmp(getenv("WAYLAND_DISPLAY"),"overlay-test") || !getenv("HOME") ||
       !getenv("XDG_RUNTIME_DIR") || strcmp(getenv("HOME"),getenv("XDG_RUNTIME_DIR")) ||
       getenv("WAYLAND_SOCKET")) return 2;
    struct wl_display *d=wl_display_connect("overlay-test");
    if (!d) return 2;
    struct wl_registry *r=wl_display_get_registry(d);
    wl_registry_add_listener(r,&listener,NULL);
    if(wl_display_roundtrip(d)<0||!input) return 3;
    wl_proxy_marshal(input,0,"Overlay UI test","Click in private KWin");
    wl_proxy_marshal(input,1,wl_fixed_from_int(-1500),wl_fixed_from_int(-1500));
    wl_display_roundtrip(d);usleep(80000);
    wl_proxy_marshal(input,1,wl_fixed_from_int(atoi(argv[1])),wl_fixed_from_int(atoi(argv[2])));
    wl_display_roundtrip(d);usleep(80000);
    wl_proxy_marshal(input,2,272u,1u);
    wl_display_roundtrip(d);usleep(80000);
    if (argc==5) {
        wl_proxy_marshal(input,1,wl_fixed_from_int(atoi(argv[3])),wl_fixed_from_int(atoi(argv[4])));
        wl_display_roundtrip(d); usleep(100000);
    }
    wl_proxy_marshal(input,2,272u,0u);
    wl_proxy_marshal(input,1,wl_fixed_from_int(-1500),wl_fixed_from_int(-1500));
    wl_display_roundtrip(d);
    wl_proxy_destroy(input);
    wl_registry_destroy(r);
    wl_display_disconnect(d);
    return 0;
}
