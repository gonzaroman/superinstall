# 📦 SuperInstall — Universal App Installer for Linux (.deb, .rpm, AppImage, Flatpak, Snap)

[![Version](https://img.shields.io/badge/version-1.1.3-blue.svg)](https://github.com/gonzaroman/superinstall/releases)
[![Platform](https://img.shields.io/badge/platform-Linux-orange.svg)](https://github.com/gonzaroman/superinstall)

**SuperInstall** is a free, open-source graphical package installer for Linux. Forget about different terminal
commands for every format (`dpkg -i`, `rpm -i`, `chmod +x`, `flatpak install`, `snap install`…): just drag, drop and
install — or uninstall — `.deb`, `.rpm`, AppImage, Flatpak and Snap apps from a single window. Lightweight and
distro-independent, for the packages you download from the web.

**[Website](https://gonzaroman.github.io/superinstall/)** · Guides: [install a .deb file](https://gonzaroman.github.io/superinstall/how-to-install-deb-file-linux.html) ·
[install an AppImage](https://gonzaroman.github.io/superinstall/how-to-install-appimage-linux.html) ·
[uninstall apps on Linux](https://gonzaroman.github.io/superinstall/uninstall-apps-linux.html)

It works on **any Linux distribution** (Ubuntu, Debian, Linux Mint, Zorin OS, Pop!_OS, Fedora, openSUSE, Arch, Manjaro…)
and on **old computers too**: it uses the Qt library shipped by your distribution, so it runs even on CPUs without SSE4.2
(Core 2 Duo and similar).

## 📸 Screenshots
<img width="2871" height="1800" alt="SuperInstall universal Linux app installer on the desktop" src="https://github.com/user-attachments/assets/93a90b30-ee12-4a85-a5ad-c935fdc3b3a6" />

### Video
<div > <video src="https://github.com/user-attachments/assets/13802edf-6b58-4d89-a6b5-b5d572f4d3b9" controls="controls"></video></div>

| Install Screen | App Management - uninstall |
| :---: | :---: |
| <img width="600"  alt="SuperInstall installing a .deb package on Linux" src="https://github.com/user-attachments/assets/86b53cfd-249d-4835-a2a8-348003ceab82" /> | <img width="400"  alt="SuperInstall list of installed Linux apps with uninstall button" src="https://github.com/user-attachments/assets/615648b2-5c7f-4d1f-85a9-a21f682192ec" />|
| *Midnight UI Design* | *List and Uninstall Apps* |

---

## ✨ Key Features

* **🚀 Universal Support:** `.deb`, `.rpm`, AppImage, Flatpak and Snap from a single place. SuperInstall only offers
  the formats your system can actually install.
* **🖱️ Drag & Drop** — or right-click a package → *Open with SuperInstall*.
* **🔍 Integrated Manager:** list your installed apps (yours and the system's), search them and remove what you don't need.
* **🛡️ Safe removal:** before uninstalling a system package it simulates the removal and refuses if it is essential
  or would drag other packages along (so you can't remove your desktop by accident).
* **🧩 Smart Diagnostics:**
  * Detects your package manager (apt, dnf, zypper, pacman) and offers to enable Flatpak (with Flathub) or Snap.
  * Checks the package architecture before installing.
  * AppImages work even on distros without FUSE 2.
* **🌍 Multilingual:** English, Spanish, German, French, Italian, Portuguese and Russian.
* **🎨 Midnight Theme:** a modern, frameless dark interface that uses your desktop's font and icon theme.

---

## 📥 Installation

### Debian, Ubuntu, Linux Mint, Zorin OS, Pop!_OS…

1. Download `superinstall_1.1.3_all.deb` from the [Releases](https://github.com/gonzaroman/superinstall/releases) page.
2. Install it (apt installs the dependencies automatically):
   ```bash
   sudo apt install ./superinstall_1.1.3_all.deb
   ```

### Any other distribution (Fedora, openSUSE, Arch, Manjaro…)

```bash
git clone https://github.com/gonzaroman/superinstall.git
cd superinstall
./install.sh
```

The script installs the dependencies with your package manager and adds SuperInstall to your applications menu
(under `/usr/local`). To remove it: `./install.sh --uninstall`.

### 🔄 Updates

SuperInstall checks GitHub Releases when it starts (in the background, nothing is sent but a request to the GitHub API).
When a new version is out, a banner offers to **update with one click**: it downloads the new package, verifies its
SHA-256 checksum against the one published by GitHub, and installs it. Installations made with `install.sh` are
updated from the release source code. To disable the automatic check: `SUPERINSTALL_NO_UPDATE_CHECK=1`.

> Version 1.0.x has no updater: install 1.1.0 manually once, and from then on you'll get updates automatically.

## ❓ FAQ

**How do I install a .deb file on Ubuntu, Linux Mint or Zorin OS without the terminal?**
Open it with SuperInstall (double-click, drag & drop or right-click → *Open with SuperInstall*) and press *Install Now*.

**How do I install an .rpm file on Fedora or openSUSE?**
The same way: SuperInstall uses `dnf` or `zypper` under the hood and installs the dependencies too.

**How do I install an AppImage and add it to the applications menu?**
Drop the AppImage on SuperInstall: it copies it to `~/Applications`, makes it executable and creates the menu entry
(it even works without FUSE 2).

**How do I uninstall an app on Linux?**
Go to *Manage*, search for it and press *Remove*. System packages are checked first, so you can't break your
desktop by accident.

## 🛠️ Requirements

* Python 3.8+
* **PyQt6**, PySide6 or PyQt5 (from your distribution — the installers handle it)
* The Qt SVG plugin for icons (`libqt6svg6`, `qt6-qtsvg`, `qt6-svg`…)
* polkit / `pkexec` (to ask for your password)

> **Why not pip?** Recent PyQt/PySide wheels from PyPI require a CPU with SSE4.2 and crash on older machines with
> *"Incompatible processor"*. The packages from your distribution don't have that limitation.

## 🧑‍💻 Development

```bash
python3 main.py                        # run from the source folder
./build-deb.sh                         # build dist/superinstall_<version>_all.deb (needs dpkg-deb)
SUPERINSTALL_QT_API=PySide6 python3 main.py   # force a Qt binding
```

### Publishing a new version

1. Bump the number in `VERSION` (e.g. `1.1.0` → `1.2.0`), commit and push.
2. Build the package on a Debian-based system: `./build-deb.sh`
3. Publish it: `./release.sh` (creates the GitHub Release `v1.2.0` with the `.deb`, using the `gh` CLI).

Every installation of 1.1.0 or later will then see the update banner.

Screenshot mode, useful to review the UI without a display:

```bash
QT_QPA_PLATFORM=offscreen SUPERINSTALL_SCREENSHOT=/tmp/ui.png SUPERINSTALL_VIEW=manage python3 main.py
# SUPERINSTALL_FILE=app.deb loads a package; SUPERINSTALL_DELAY=ms waits before the capture;
# SUPERINSTALL_FAKE_VERSION=1.0.0 makes the app believe it is older (to test the update banner).
```

## 🤝 Contributing
This is an open-source project! If you want to contribute:

1. Fork the project.
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`).
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`).
4. Push to the Branch (`git push origin feature/AmazingFeature`).
5. Open a Pull Request.

Developed by Gonzaroman
