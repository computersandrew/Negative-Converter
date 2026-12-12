#!/bin/bash
# Wraps dist/Negative Converter.app in a macOS Installer package with a
# Welcome page, License agreement (Agree / Disagree) and Summary.
# Run build_mac.sh first (it calls this automatically).
set -euo pipefail
cd "$(dirname "$0")/../.."                      # project root

APP="dist/Negative Converter.app"
ID="edu.rpi.photoclub.negconverter"
VERSION=$(python3 -c "import re;print(re.search(r'APP_VERSION = \"(.+?)\"', open('negconvert.py').read()).group(1))")
ARCH=$(uname -m)                                 # arm64 or x86_64 - matches the app PyInstaller built
OUT="dist/NegativeConverter-$VERSION-macOS-$ARCH.pkg"

[ -d "$APP" ] || { echo "Missing $APP - run ./build_mac.sh first"; exit 1; }

WORK="build/pkg"
rm -rf "$WORK"
mkdir -p "$WORK/root/Applications" "$WORK/resources"
ditto "$APP" "$WORK/root/Applications/Negative Converter.app"

# Always install to /Applications (don't "relocate" onto some other copy)
pkgbuild --analyze --root "$WORK/root" "$WORK/component.plist"
/usr/libexec/PlistBuddy -c "Delete :0:BundleIsRelocatable" "$WORK/component.plist" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :0:BundleIsRelocatable bool false" "$WORK/component.plist"

pkgbuild --root "$WORK/root" \
         --component-plist "$WORK/component.plist" \
         --identifier "$ID" \
         --version "$VERSION" \
         --install-location "/" \
         "$WORK/NegativeConverter-component.pkg"

cp installer/LICENSE.txt installer/mac/background.png installer/mac/conclusion.html "$WORK/resources/"
sed "s/__VERSION__/$VERSION/g" installer/mac/welcome.html > "$WORK/resources/welcome.html"
sed -e "s/__VERSION__/$VERSION/g" -e "s/__ARCH__/$ARCH/g" installer/mac/distribution.xml > "$WORK/distribution.xml"

productbuild --distribution "$WORK/distribution.xml" \
             --resources "$WORK/resources" \
             --package-path "$WORK" \
             "$OUT"

echo
echo "Installer: $OUT"
echo "It isn't signed by Apple: right-click the .pkg > Open the first time."
