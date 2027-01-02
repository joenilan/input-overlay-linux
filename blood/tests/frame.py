"""Verify a single custom frame and native controls in private virtual KWin."""
import os
from pathlib import Path
import re
import subprocess
import threading
import time

from PIL import Image
from tray_host import Host


def capture(dest):
    assert os.environ['WAYLAND_DISPLAY'] == 'overlay-test'
    tool = os.environ['FRAME_CAPTURE']
    args = ['capture']
    dest.unlink(missing_ok=True)
    subprocess.run(['timeout','6',tool,*args,'-o',str(dest.resolve())],check=True)


def shot(app, tag, height):
    time.sleep(.65)
    assert app.poll() is None
    dest = Path('build/frame') / (tag+'.png')
    capture(dest)
    with Image.open(dest) as image:
        im = image.convert("RGB")
    # The old renderer left the bottom half in the host's clear color.
    # Measure the actual painted surface, separately from its decoration.
    left, top, right, bottom = im.width, im.height, 0, 0
    pixels = im.load()
    for y in range(im.height):
        for x in range(im.width):
            if pixels[x,y] in ((11,11,11), (56,56,56)):
                left, top = min(left,x), min(top,y)
                right, bottom = max(right,x+1), max(bottom,y+1)
    size = right-left, bottom-top
    assert size == (460,height), (tag,size)
    # The compositor should draw no title bar above our own header.
    assert pixels[left+95,top-12] == (0,0,0), tag
    # Both colors of the mark are visible next to the draggable title.
    colors = {pixels[x,y] for y in range(top+10,top+36) for x in range(left+10,left+38)}
    assert any(b>210 and b>r+28 and b>g+40 for r,g,b in colors), tag
    assert any(g>170 and g>r+40 and b>130 for r,g,b in colors), tag
    if height == 154:
        assert pixels[left+32,top+102] == (169,156,244), tag
    elif height == 292:
        # The Apply button ends one shell inset above the frame.
        assert pixels[left+408,bottom-12] == (169,156,244), tag
        assert pixels[left+408,bottom-8] == (11,11,11), tag
    print(tag, size, 'single custom frame and content verified',flush=True)
    return left,top


def click(origin, x, y):
    subprocess.run(['build/frame-click',str(origin[0]+x),str(origin[1]+y)],check=True,timeout=5)


def absent(tag):
    time.sleep(.65)
    dest = Path('build/frame') / (tag+'.png')
    capture(dest)
    with Image.open(dest) as im:
        assert (169,156,244) not in {col for _,col in im.convert('RGB').getcolors(1_000_000) or []}, tag


def unminimize(host, app):
    # Exercise a normal compositor restore on the test-owned window only.
    name = 'restore-' + str(time.monotonic_ns())
    script = Path.home()/(name+'.js')
    script.write_text('for (const w of workspace.windowList()) { if (w.pid == %d && w.minimized) w.minimized = false; }' % app.pid)
    idx, = host.call('org.kde.KWin','/Scripting','org.kde.kwin.Scripting','loadScript',
                     '(ss)',str(script),name)
    host.call('org.kde.KWin',f'/Scripting/Script{idx}','org.kde.kwin.Script','run')


def main():
    assert os.environ['PRIVATE_OVERLAY_TEST']=='1' and 'DISPLAY' not in os.environ
    assert os.environ['WAYLAND_DISPLAY']=='overlay-test' and Path.home().joinpath('overlay-test').is_socket()
    host = Host()
    # Retain only geometry. Check that the restoration test actually
    # exercised the stale compositor suggestion, even after a tray remap.
    geometry = []

    def sizes(stream):
        pattern = re.compile(r'xdg_toplevel[#@]\d+\.(set_min_size|set_max_size|configure)\((\d+), (\d+)')
        for line in stream:
            if match := pattern.search(line):
                geometry.append(match.groups())

    env = dict(os.environ, BLOOD_OVERLAY_MODE='live', WAYLAND_DEBUG='client')
    app = subprocess.Popen(['build/release'], env=env, stderr=subprocess.PIPE, text=True)
    reader = threading.Thread(target=sizes, args=(app.stderr,), daemon=True)
    reader.start()
    try:
        host.wait()
        click(shot(app,'home',154),272,23)
        click(shot(app,'settings',292),424,272)
        click(shot(app,'applied',154),346,23)
        prefs = Path.home()/'config/input-overlay-blood/receiver'
        assert prefs.read_text() == '127.0.0.1|16899|desk-studio|modern|both|v2'
        click(shot(app,'details',344),256,23)
        click(shot(app,'returned',154),272,23)
        click(shot(app,'edit',292),360,272)
        origin = shot(app,'cancelled',154)
        subprocess.run(['build/frame-click',str(origin[0]+95),str(origin[1]+23),'80','40'],check=True,timeout=5)
        moved = shot(app,'moved',154)
        assert moved != origin, (origin,moved)
        click(moved,404,23)
        absent('minimized')
        unminimize(host,app)
        click(shot(app,'unminimized',154),436,23)
        absent('closed')
        host.activate()
        shot(app,'restored',154)
        host.click(5)
        assert app.wait(timeout=4)==0
        reader.join(timeout=2)
        assert not reader.is_alive()
        assert geometry[:2] == [('set_min_size','460','154'), ('set_max_size','460','154')], geometry
        if os.environ.get('RESTORE_SIZE_TEST') == '1':
            stale = ('configure','480','220')
            assert geometry[2] == stale and geometry.count(stale) >= 2, geometry
            print('Old size proposed on launch and remap. Both painted at 460 x 154.')
    finally:
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=4)
        host.stop()


if __name__ == '__main__':
    main()
