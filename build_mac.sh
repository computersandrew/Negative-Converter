#!/bin/bash
# Builds "Negative Converter.app" and the installer package into ./dist  (run on a Mac)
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
  --osx-bundle-identifier edu.rpi.photoclub.negconverter \
  negconvert.py
bash installer/mac/build_pkg.sh
echo
echo "Done: dist/Negative Converter.app and dist/NegativeConverter-*-macOS-*.pkg"
