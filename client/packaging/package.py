#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Package a committed Fedora release without installing it or reading input."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile
import time
import tomllib

ROOT=Path(__file__).resolve().parents[2]

def run(args,**kwargs):
    return subprocess.check_output([str(a) for a in args],cwd=ROOT,text=True,**kwargs).strip()

def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def archive_file(tar,path,arcname,epoch):
    info=tar.gettarinfo(str(path),arcname)
    info.uid=info.gid=0;info.uname=info.gname='root';info.mtime=epoch
    if info.isfile():
        with path.open('rb') as stream:tar.addfile(info,stream)
    else:tar.addfile(info)

def tree_archive(folder,output,epoch):
    with tarfile.open(output,'w:xz',preset=3) as tar:
        for path in sorted(folder.rglob('*')):archive_file(tar,path,str(Path(folder.name)/path.relative_to(folder)),epoch)

def license_files(folder,packages):
    folder.mkdir()
    shutil.copy2(ROOT/'LICENSE',folder/'COPYING.core-GPL-2.0')
    shutil.copy2(ROOT/'client/gui/LICENSE',folder/'COPYING.gui-GPL-3.0')
    shutil.copy2(ROOT/'client/NOTICE.md',folder/'NOTICE.md')
    declarations=[]
    for package in sorted(packages,key=lambda p:(p['name'],p['version'])):
        declarations.append(dict(name=package['name'],version=package['version'],license=package.get('license'),source=package.get('source') or 'project/vendored source'))
        source=Path(package['manifest_path']).parent
        candidates=[p for p in source.iterdir() if p.is_file() and p.name.lower().startswith(('license','copying','notice','unlicense','copyright'))]
        if package.get('license_file'):candidates.append(source/package['license_file'])
        for path in set(candidates):
            if path.is_file():
                target=folder/'rust'/f"{package['name']}-{package['version']}"/path.name
                target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
    # These native components have their notices in their headers/source.
    native=folder/'native';native.mkdir()
    for name,path in [('libuiohook-header-notice.h',ROOT/'deps/libuiohook/include/uiohook.h'),('SDL3-LICENSE.txt',ROOT/'deps/sdl3/LICENSE.txt')]:
        if path.exists():shutil.copy2(path,native/name)
    (native/'mongoose-notice.txt').write_text('\n'.join((ROOT/'deps/mongoose/mongoose.c').read_text().splitlines()[:18])+'\n')
    (folder/'RUST-DEPENDENCIES.json').write_text(json.dumps(declarations,indent=2)+'\n')

def source_archive(output,prefix,crates,epoch):
    tracked=run(['git','ls-files','-z']).split('\0')
    module=ROOT/'deps/libuiohook'
    module_files=run(['git','-C',module,'ls-files','-z']).split('\0')
    with tarfile.open(output,'w:xz',preset=3) as tar:
        for name in sorted(n for n in tracked if n):
            path=ROOT/name
            if path.is_file() or path.is_symlink():archive_file(tar,path,f'{prefix}/{name}',epoch)
        for name in sorted(n for n in module_files if n):
            path=module/name
            if path.is_file() or path.is_symlink():archive_file(tar,path,f'{prefix}/deps/libuiohook/{name}',epoch)
        for path in sorted(crates.rglob('*')):
            archive_file(tar,path,str(Path(prefix)/'vendor/rust-crates'/path.relative_to(crates)),epoch)
        config=b'[source.crates-io]\nreplace-with = "vendored-sources"\n\n[source.vendored-sources]\ndirectory = "vendor/rust-crates"\n'
        info=tarfile.TarInfo(f'{prefix}/.cargo/config.toml');info.size=len(config);info.mode=0o644;info.mtime=epoch
        tar.addfile(info,io.BytesIO(config))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-dir',type=Path,default=ROOT/'client/build-release')
    parser.add_argument('--output',type=Path,default=ROOT/'dist')
    parser.add_argument('--vendor-dir',type=Path)
    args=parser.parse_args();build=args.build_dir.resolve();output=args.output.resolve()
    if run(['git','status','--porcelain']):raise SystemExit('Commit the reviewed source before packaging a release.')
    os_release=Path('/etc/os-release').read_text()
    if '\nID=fedora\n' not in '\n'+os_release or 'VERSION_ID=44\n' not in os_release or platform.machine()!='x86_64':
        raise SystemExit('This binary packaging recipe targets Fedora 44 x86_64.')
    version=tomllib.loads((ROOT/'client/gui/Cargo.toml').read_text())['package']['version']
    name=f'input-overlay-sender-{version}'
    assert run([build/'input-overlay-sender','--version'])==f'Input Overlay Sender {version}'
    epoch=int(run(['git','show','-s','--format=%ct','HEAD']))
    revision=run(['git','rev-parse','HEAD'])
    crates=(args.vendor_dir or build/'crates').resolve()
    if not crates.is_dir():
        crates=ROOT/'vendor/rust-crates' if (ROOT/'vendor/rust-crates').is_dir() else crates
    if not crates.is_dir():
        with (build/'vendor-config.toml').open('w') as config:
            subprocess.run(['cargo','vendor','--locked','--offline','--manifest-path',str(ROOT/'client/gui/Cargo.toml'),str(crates)],cwd=ROOT,check=True,stdout=config)
    metadata=json.loads(run(['cargo','metadata','--locked','--offline','--manifest-path',ROOT/'client/gui/Cargo.toml','--format-version','1']))
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='sender-package-',dir=build) as temporary:
        stage=Path(temporary)/name;stage.mkdir()
        for filename in ('input-overlay-sender','io_client','input-overlay-access-setup.py','input-overlay-test-helper.py'):
            shutil.copy2(build/filename,stage/filename)
        for filename in ('input-overlay-sender.svg','desktop.py'):shutil.copy2(ROOT/'client/gui'/filename,stage/filename)
        shutil.copy2(ROOT/'client/packaging/README.binary.md',stage/'README.md')
        packaging=stage/'packaging';packaging.mkdir()
        (packaging/'io.github.input_overlay.sender.desktop').write_text('[Desktop Entry]\nType=Application\nName=Input Overlay\nComment=Connect keyboard and mouse input to OBS\nExec=/usr/bin/input-overlay-sender --show\nIcon=io.github.input_overlay.sender\nTerminal=false\nCategories=Network;\nStartupWMClass=io.github.input_overlay.sender\n')
        subprocess.run(['strip','--strip-unneeded',str(stage/'io_client')],check=True)
        license_files(stage/'LICENSES',metadata['packages'])
        info=dict(version=version,source_revision=revision,libuiohook_revision=run(['git','-C',ROOT/'deps/libuiohook','rev-parse','HEAD']),platform='Fedora 44 x86_64',rustc=run(['rustc','--version']),built_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),cargo_lock_sha256=sha(ROOT/'client/gui/Cargo.lock'),binaries={filename:sha(stage/filename) for filename in ('input-overlay-sender','io_client')})
        (stage/'BUILD-INFO.json').write_text(json.dumps(info,indent=2)+'\n')
        binary=output/f'{name}-fedora44-x86_64.tar.xz'
        print('Packing binary archive',flush=True);tree_archive(stage,binary,epoch)
    source=output/f'{name}-source.tar.xz'
    print('Packing complete source archive',flush=True);source_archive(source,name+'-source',crates,epoch)
    top=build/'rpmbuild'
    for directory in ('SOURCES','SPECS','BUILD','BUILDROOT','RPMS','SRPMS'):(top/directory).mkdir(parents=True,exist_ok=True)
    shutil.copy2(binary,top/'SOURCES'/binary.name)
    spec=top/'SPECS/input-overlay-sender.spec'
    spec.write_text((ROOT/'client/packaging/input-overlay-sender.spec').read_text())
    with (build/'rpmbuild.log').open('w') as log:
        subprocess.run(['rpmbuild','-bb','--define',f'_topdir {top}','--define','dist .fc44','--define','debug_package %{nil}',str(spec)],check=True,stdout=log,stderr=subprocess.STDOUT)
    rpm=next((top/'RPMS/x86_64').glob(f'{name}-*.rpm'))
    # Verify the packaged bytes without installing anything or running scriptlets.
    with tempfile.TemporaryDirectory(prefix='sender-rpm-check-',dir=build) as temporary, tempfile.TemporaryFile() as payload:
        subprocess.run(['rpm2cpio',str(rpm)],check=True,stdout=payload)
        payload.seek(0)
        subprocess.run(['cpio','-idm','--quiet','--no-preserve-owner'],cwd=temporary,stdin=payload,check=True)
        installed=Path(temporary)/'usr/libexec/input-overlay-sender'
        for filename,digest in info['binaries'].items():
            if sha(installed/filename)!=digest:raise SystemExit(f'RPM changed the recorded binary: {filename}')
    shutil.copy2(rpm,output/rpm.name)
    assets=[binary,source,output/rpm.name]
    (output/'SHA256SUMS').write_text(''.join(f'{sha(path)}  {path.name}\n' for path in assets))
    print('Release artifacts:',flush=True)
    for path in [*assets,output/'SHA256SUMS']:print(f'{path.name}: {path.stat().st_size/1024/1024:.1f} MiB',flush=True)

if __name__=='__main__':main()
