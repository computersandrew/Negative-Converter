#!/bin/bash
# Builds the app, an AppImage and a .deb into ./dist  (run on Linux)
# Needs: python3 with venv, curl, dpkg-deb (Debian/Ubuntu: sudo apt install python3-venv curl dpkg)
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt pyinstaller pillow
pyinstaller --noconfirm --windowed \
  --name "Negative Converter" \
  --icon icon.png \
  --add-data "icon.png:." \
  --add-data "installer/LICENSE.txt:." \
  --add-data "CHANGELOG.md:." \
  --collect-all rawpy --exclude-module pkg_resources \
  negconvert.py
bash installer/linux/build_linux_pkgs.sh
