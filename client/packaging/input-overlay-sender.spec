Name:           input-overlay-sender
Version:        0.1.1
Release:        1%{?dist}
Summary:        Compact Wayland keyboard/mouse sender for the OBS Input Overlay plugin
License:        GPL-2.0-only AND GPL-3.0-only
URL:            https://github.com/joenilan/input-overlay-linux
Source0:        %{name}-%{version}-fedora44-x86_64.tar.xz
Requires:       python3, polkit, acl, systemd-udev, SDL3
Requires:       fontconfig, vulkan-loader, libglvnd-egl
ExclusiveArch:  x86_64

# Both release executables are already stripped. Preserve their recorded hashes
# so BUILD-INFO.json identifies the exact binaries in either download.
%global __brp_strip %{nil}
%global __brp_strip_comment_note %{nil}
%global __brp_strip_lto %{nil}

%description
A tray client that sends selected keyboard and mouse input from Linux to the
Input Overlay plugin in OBS on a trusted LAN. Supports native Wayland apps,
multiple devices and automatic reconnection. Installing this RPM does not grant
input permissions or enable capture or login startup. Input access is approved
explicitly through the desktop app.

%prep
%setup -q

%build
# Prebuilt from the matching source archive supplied with this release.

%install
install -d %{buildroot}%{_libexecdir}/%{name} %{buildroot}%{_bindir}
install -m 0755 input-overlay-sender io_client %{buildroot}%{_libexecdir}/%{name}/
install -m 0644 input-overlay-access-setup.py input-overlay-test-helper.py %{buildroot}%{_libexecdir}/%{name}/
ln -s ../libexec/%{name}/input-overlay-sender %{buildroot}%{_bindir}/input-overlay-sender
install -D -m 0644 packaging/io.github.input_overlay.sender.desktop %{buildroot}%{_datadir}/applications/io.github.input_overlay.sender.desktop
install -D -m 0644 input-overlay-sender.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/io.github.input_overlay.sender.svg

%preun
if [ "$1" -eq 0 ]; then
    # The package manager already owns this authenticated removal. Reuse the
    # installed, root-owned restoration helper and its original account ledger.
    /usr/bin/python3 - <<'PY'
import json, os, pathlib, stat, subprocess
state=pathlib.Path('/var/lib/input-overlay-sender/config.json')
helper=pathlib.Path('/usr/local/libexec/input-overlay-access.py')
if state.is_file():
    metadata=helper.stat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid!=0 or metadata.st_mode&0o022:
        raise SystemExit('Input access helper is unavailable or untrusted; revoke access in Settings first.')
    uid=json.loads(state.read_text())['uid']
    if type(uid) is not int or uid<=0:raise SystemExit('Invalid input-access account ledger')
    subprocess.run(['/usr/bin/python3',str(helper),'--remove'],env={'PATH':'/usr/bin:/bin','PKEXEC_UID':str(uid)},check=True)
PY
fi

%files
%license LICENSES
%doc README.md BUILD-INFO.json
%{_bindir}/input-overlay-sender
%{_libexecdir}/%{name}/
%{_datadir}/applications/io.github.input_overlay.sender.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.input_overlay.sender.svg

%changelog
* Wed Oct 21 2026 DreadedZombie <153985+joenilan@users.noreply.github.com> - 0.1.1-1
- Frameless rounded window, custom controls and compact settings.
- Additional shortcut and Japanese key mappings for both receiver profiles.

* Wed Oct 21 2026 DreadedZombie <joenilan@users.noreply.github.com> - 0.1.0-1
- Initial Fedora 44 keyboard/mouse sender release.
