"""Minimal test watcher on an isolated dbus-run-session bus, never the desktop."""
import os
import queue
import threading

from gi.repository import Gio, GLib

WATCH = 'org.kde.StatusNotifierWatcher'
ITEM = 'org.kde.StatusNotifierItem'
MENU = 'com.canonical.dbusmenu'
PROPS = 'org.freedesktop.DBus.Properties'
ROOT = '/StatusNotifierWatcher'
DBUS = 'org.freedesktop.DBus'
IFACE = f"""<node><interface name="{WATCH}">
<method name="RegisterStatusNotifierItem"><arg direction="in" type="s"/></method>
<property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
<signal name="StatusNotifierHostUnregistered"/>
<signal name="StatusNotifierHostRegistered"/>
</interface></node>"""


class Host:
    def __init__(self, ready=True):
        assert os.environ['PRIVATE_OVERLAY_TEST'] == '1'
        assert os.environ['DBUS_SESSION_BUS_ADDRESS'].startswith('unix:')
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.ready = ready
        self.registrations = queue.Queue()
        self.loop = GLib.MainLoop()
        self.thread = threading.Thread(target=self.loop.run, daemon=True)
        self.node = Gio.DBusNodeInfo.new_for_xml(IFACE)
        self.registration = self.bus.register_object(ROOT, self.node.interfaces[0],
                                                     self.register, self.property_read, None)
        self.thread.start()
        self.claim()

    def call(self, destination, path, interface, method, sig='', *args):
        param = GLib.Variant(sig, args) if sig else None
        return self.bus.call_sync(destination, path, interface, method, param, None,
                                  Gio.DBusCallFlags.NO_AUTO_START, 4000, None).unpack()

    def claim(self):
        assert self.call(DBUS, '/org/freedesktop/DBus', DBUS, 'RequestName', '(su)', WATCH, 4) == (1,)

    def release(self):
        assert self.call(DBUS, '/org/freedesktop/DBus', DBUS, 'ReleaseName', '(s)', WATCH) == (1,)

    def stop(self):
        self.release()
        self.bus.unregister_object(self.registration)
        self.loop.quit()
        self.thread.join(3)
        assert not self.thread.is_alive()

    def set_ready(self, ready):
        self.ready = ready
        event = 'StatusNotifierHostRegistered' if ready else 'StatusNotifierHostUnregistered'
        self.bus.emit_signal(None, ROOT, WATCH, event, None)

    def property_read(self, conn, sender, path, iface, prop):
        assert prop == 'IsStatusNotifierHostRegistered'
        return GLib.Variant('b', self.ready)

    def register(self, conn, sender, path, iface, method, args, response):
        service, = args.unpack()
        response.return_value(None)
        self.registrations.put((sender, service) if service.startswith('/') else (service, '/StatusNotifierItem'))

    def wait(self):
        self.target, self.path = self.registrations.get(timeout=6)
        self.info('Id')

    def info(self, attribute):
        return self.call(self.target, self.path, PROPS, 'Get', '(ss)', ITEM, attribute)[0]

    def activate(self):
        self.call(self.target, self.path, ITEM, 'Activate', '(ii)', 0, 0)

    def menu(self, method, *args):
        return self.call(self.target, '/Menu', MENU, method, *args)

    def labels(self):
        version, root = self.menu('GetLayout', '(iias)', 0, -1, [])
        return {i: row['label'] for i, row, children in root[2]}

    def click(self, i):
        self.menu('Event', '(isvu)', i, 'clicked', GLib.Variant('i', 0), 0)
