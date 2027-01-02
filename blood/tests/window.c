// XTest driver. Run under private.sh only.
#include <X11/Xlib.h>
#include <X11/extensions/XTest.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if(!getenv("PRIVATE_OVERLAY_TEST")) return 1;
    Display *d = XOpenDisplay(NULL);
    if (!d) return 2;
    Window root = DefaultRootWindow(d), parent, *wins, win = 0;
    unsigned n;
    XQueryTree(d, root, &root, &parent, &wins, &n);
    for (unsigned i=0;i<n;i++) {
        char *title = NULL;
        if(XFetchName(d, wins[i], &title) && strstr(title,"Input Overlay")) win=wins[i];
        if(title) XFree(title);
    }
    XFree(wins);
    if(!win) return 3;
    XWindowAttributes a;
    XGetWindowAttributes(d, win, &a);
    if(argc == 2 && !strcmp(argv[1],"visible")) {
        puts(a.map_state == IsViewable ? "yes" : "no");
        XCloseDisplay(d);
        return 0;
    }
    XSetInputFocus(d,win,RevertToParent,CurrentTime);
    if(argc == 1) printf("%lu\n",win);
    else if(argc == 3) {
        XTestFakeMotionEvent(d,-1,a.x + atoi(argv[1])*a.width/480,a.y + atoi(argv[2])*a.height/440,0);
        XTestFakeButtonEvent(d,1,True,40);
        XTestFakeButtonEvent(d,1,False,50);
        XTestFakeMotionEvent(d,-1,1,1,50); // Capture without hover styling.
    } else if(!strcmp(argv[1],"select-all")) {
        KeyCode ctrl=XKeysymToKeycode(d,XStringToKeysym("Control_L"));
        KeyCode akey=XKeysymToKeycode(d,XStringToKeysym("a"));
        XTestFakeKeyEvent(d,ctrl,True,10);
        XTestFakeKeyEvent(d,akey,True,10);
        XTestFakeKeyEvent(d,akey,False,10);
        XTestFakeKeyEvent(d,ctrl,False,10);
    } else if(!strcmp(argv[1],"japanese")) {
        // The private display maps these two keys to 日 and 本 before launch.
        for(int i=0;i<2;i++) {
            KeyCode code=XKeysymToKeycode(d,i ? 0x0100672c : 0x010065e5);
            if(!code) return 4;
            XTestFakeKeyEvent(d,code,True,30);
            XTestFakeKeyEvent(d,code,False,30);
        }
    } else if(!strcmp(argv[1],"close")) {
        XEvent event = {0};
        event.xclient.type = ClientMessage;
        event.xclient.window = win;
        event.xclient.message_type = XInternAtom(d,"WM_PROTOCOLS",False);
        event.xclient.format = 32;
        event.xclient.data.l[0] = XInternAtom(d,"WM_DELETE_WINDOW",False);
        XSendEvent(d,win,False,NoEventMask,&event);
    } else if(!strcmp(argv[1],"Tab") || !strcmp(argv[1],"Return") ||
              !strcmp(argv[1],"Escape") || !strcmp(argv[1],"Left")) {
        KeyCode code=XKeysymToKeycode(d,XStringToKeysym(argv[1]));
        XTestFakeKeyEvent(d,code,True,10);
        XTestFakeKeyEvent(d,code,False,10);
    } else {
        for(char *p=argv[1];*p;p++) {
            char key[2] = {*p,0};
            KeyCode code=XKeysymToKeycode(d,XStringToKeysym(*p=='.'?"period":key));
            XTestFakeKeyEvent(d,code,True,10);
            XTestFakeKeyEvent(d,code,False,10);
        }
    }
    XSync(d,False);
    XCloseDisplay(d);
}
