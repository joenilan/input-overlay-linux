"""Map, hide and restore the real release under tests/wayland.sh only."""
import os
from pathlib import Path
import re
import subprocess
import threading
import time

from tray_host import Host


class Surface:
    """Keep only synthetic surface lifecycle signals from the private client."""
    def __init__(self):
        self.icons = self.title = self.config = self.commits = self.unmaps = self.close = 0

    def observe(self, stream):
        attached = None
        for line in stream:
            if 'xdg_toplevel' in line and 'set_title("Input Overlay")' in line:
                self.title += 1
            elif 'xdg_toplevel_icon_manager_v1' in line and '.set_icon(' in line:
                self.icons += 1
            elif self.title and 'xdg_surface' in line and '.ack_configure' in line:
                self.config = self.title
            elif self.config and (match := re.search(r'(wl_surface[#@]\d+)\.attach\(wl_buffer', line)):
                attached = match[1]
            elif attached and attached+'.commit()' in line:
                self.commits = self.config
                attached = None
            elif 'xdg_toplevel' in line and '.close(' in line:
                self.close += 1
            elif 'wl_surface' in line and '.attach(' in line and 'wl_buffer' not in line:
                self.unmaps += 1

    def wait(self, app, test):
        for _ in range(80):
            if test():
                return
            if app.poll() is not None:
                break
            time.sleep(.08)
        raise AssertionError((app.poll(), vars(self)))


def main():
    assert os.environ['WAYLAND_DISPLAY']=='overlay-test' and 'DISPLAY' not in os.environ
    assert Path(os.environ['XDG_RUNTIME_DIR'],'overlay-test').is_socket()
    host = Host()
    surface = Surface()
    p = subprocess.Popen(['build/release'], stderr=subprocess.PIPE, text=True,
                         env=dict(os.environ, WAYLAND_DEBUG='client'))
    reader = threading.Thread(target=surface.observe, args=(p.stderr,), daemon=True)
    reader.start()
    try:
        host.wait()
        surface.wait(p, lambda: surface.commits >= 1)
        host.click(4)
        time.sleep(.5)
        # The session is an isolated KWin with this test app as its only client.
        script = Path.home()/'test-close.js'
        script.write_text('''for (const w of workspace.windowList()) {
            if (w.pid == %d) { print("overlay-test closing PID match"); w.closeWindow(); }
        }''' % p.pid)
        script_id, = host.call('org.kde.KWin','/Scripting','org.kde.kwin.Scripting',
                               'loadScript','(ss)',str(script),'overlay-close')
        assert script_id >= 0
        host.call('org.kde.KWin',f'/Scripting/Script{script_id}','org.kde.kwin.Script','run')
        surface.wait(p, lambda: surface.close and surface.unmaps >= 1)
        host.activate()
        surface.wait(p, lambda: surface.commits >= 2)
        if surface.icons:
            assert surface.icons >= 2, 'remapped window lost its icon'
        host.click(5)
        assert p.wait(timeout=5)==0
        print('KWin Wayland initial buffer, idle close to tray, activation and remapped buffer verified.')
    finally:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=4)
        reader.join(3)
        host.stop()


if __name__ == '__main__':
    main()
