<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/input-overlay-dark.svg">
    <img src="docs/brand/input-overlay-light.svg" alt="Input Overlay, Linux sender in Blood with Plasma UI" width="420">
  </picture>
</h1>

Send keyboard and mouse input from a Linux gaming PC to the Input Overlay plugin on your OBS PC. The Blood sender starts disconnected, remembers reviewed devices and reconnects after OBS restarts.

## Install the Blood sender on Fedora 44 x86_64

Extract the Fedora archive from [Releases](https://github.com/joenilan/input-overlay-linux/releases). Run `./install.sh` in that directory as your normal user. Open **Input Overlay (Blood)**, check the OBS PC address and choose **Connect**. Quit any other sender first.

The default scope covers game keys and mouse buttons. Other keys are filtered unless you choose full keyboard for the session. Use a trusted LAN only. Input is unencrypted. Disconnect before entering private information.

[Setup and removal](blood/packaging/README.md) · [Build and test](blood/README.md) · [Troubleshooting](docs/joe-test.md)

## Classic C++ and Rust sender

The [linux-sender branch](https://github.com/joenilan/input-overlay-linux/tree/linux-sender) retains the earlier sender and its RPM instructions. The [classic 0.1.0 release](https://github.com/joenilan/input-overlay-linux/releases/tag/sender-v0.1.0) remains available. Quit one sender before using the other.

## Credits and licenses

This repository is a fork of [univrsal/input-overlay](https://github.com/univrsal/input-overlay). The original OBS plugin and remote-client work belong to their upstream authors; this fork adds the Fedora evdev sender and desktop client. The original project README is preserved in [README.upstream.md](README.upstream.md).

The Blood sender is [GPL-2.0-only](blood/LICENSE). Blood and Plasma UI are MIT licensed. See the [classic sender notices](client/NOTICE.md) for the C++ and Rust components.
