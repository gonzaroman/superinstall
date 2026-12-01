# Changelog

## 1.1.3

* **New icon:** a white rounded tile with a blue rocket, in the style of current macOS and Linux icon themes.
  The old white-only rocket was hard to see on light docks and panels.

## 1.1.2

* **Fixed:** docks (Plank, Dash to Dock, Dash to Panel, Xfce docks…) showed a second generic icon for the
  SuperInstall window instead of highlighting the SuperInstall launcher. The window now identifies itself
  as `superinstall` and has its own icon.

## 1.1.1

* **Fixed:** after updating, *Restart* could leave SuperInstall closed instead of reopening it.
  The new window is now launched as an independent process.
* **New:** *Check for updates* button at the bottom of the sidebar (shows *You're up to date*,
  the update banner, or *No connection*).
* If your system language is not available, the interface falls back to English (it used to fall back to Spanish).
  The "Qt is missing" warning is now shown in your language.
* All documentation, release notes, scripts and code comments are now in English.
* `SUPERINSTALL_NO_UPDATE_CHECK=1` disables the automatic update check
  (the old `SUPERINSTALL_SIN_ACTUALIZAR` still works).

## 1.1.0

* **Works on older computers:** 1.0.x quit at startup with *"Incompatible processor"* on CPUs without SSE4.2
  (Core 2 Duo and similar). SuperInstall now uses your distribution's Qt instead of downloading it with pip,
  and no longer installs a ~700 MB virtual environment.
* **Any Linux distribution:** detects apt, dnf, zypper or pacman, only offers the formats your system can install,
  and now installs **.rpm** packages too.
* **Automatic updates** from GitHub Releases, verifying the SHA-256 checksum of the download.
* **Safe removal:** simulates the removal of system packages first and refuses if the package is essential
  or would remove other packages. Confirmation defaults to *Cancel*; the list no longer shifts under the mouse.
* Manages packages without a menu entry (terminal tools…) installed with SuperInstall.
* New interface design using your desktop font and icon theme.
* Commands no longer go through the shell; AppImages work without FUSE 2; Flathub is added when enabling Flatpak;
  open packages with a double click.
* New packaging: `build-deb.sh`, universal `install.sh` and `release.sh`.
