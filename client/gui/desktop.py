#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Register this build's launcher and icon for the current Linux account only."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile

APP_ID='io.github.input_overlay.sender'

def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(data)
        os.chmod(name,0o644)
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)

def install(binary,icon):
    binary=Path(binary).resolve(strict=True);icon=Path(icon).resolve(strict=True)
    if not binary.is_file() or not os.access(binary,os.X_OK):raise RuntimeError('GUI executable is unavailable')
    value=str(binary)
    if any(c in value for c in '\n\r'):raise RuntimeError('Invalid executable path')
    # Desktop Exec quoting, including literal percent field codes.
    value=value.replace('\\','\\\\').replace('"','\\"').replace('`','\\`').replace('$','\\$').replace('%','%%')
    data=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))
    image=data/'icons/hicolor/scalable/apps'/f'{APP_ID}.svg'
    launcher=data/'applications'/f'{APP_ID}.desktop'
    atomic(image,icon.read_bytes())
    atomic(launcher,f'''[Desktop Entry]
Type=Application
Version=1.0
Name=Input Overlay
Comment=Connect keyboard and mouse input to OBS
Exec="{value}" --show
Icon={APP_ID}
Terminal=false
Categories=Network;
StartupNotify=true
StartupWMClass={APP_ID}
'''.encode())
    refresh=shutil.which('update-desktop-database')
    if refresh:
        import subprocess
        subprocess.run([refresh,str(launcher.parent)],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    print('Registered user launcher:',launcher)
    print('Registered user icon:',image)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True);parser.add_argument('--icon',required=True)
    args=parser.parse_args();install(args.binary,args.icon)
