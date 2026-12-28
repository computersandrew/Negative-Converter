#!/bin/bash
# Packages dist/Negative Converter/ (from PyInstaller) as
#   dist/NegativeConverter-<version>-Linux-x86_64.AppImage   (runs on most distros, no install)
#   dist/negative-converter_<version>_amd64.deb              (Ubuntu / Debian / Mint / Pop!_OS)
#   dist/negative-converter-<version>-1.x86_64.rpm           (Fedora / RHEL / openSUSE; needs rpmbuild)
# Run build_linux.sh first (it calls this automatically).
# Linux packages have no install wizard, so the app shows the license
# agreement on first launch instead.
set -euo pipefail
cd "$(dirname "$0")/../.."                      # project root

APP="dist/Negative Converter"
VERSION=$(python3 -c "import re;print(re.search(r'APP_VERSION = \"(.+?)\"', open('negconvert.py').read()).group(1))")
ARCH=$(uname -m)                                 # x86_64 or aarch64
case "$ARCH" in x86_64) DEBARCH=amd64 ;; aarch64) DEBARCH=arm64 ;; *) DEBARCH=$ARCH ;; esac
[ -d "$APP" ] || { echo "Missing $APP - run ./build_linux.sh first"; exit 1; }

icons() {   # $1 = share dir: hicolor PNG icons at the usual sizes
  for s in 32 48 64 128 256 512; do
    mkdir -p "$1/icons/hicolor/${s}x${s}/apps"
    python3 -c "from PIL import Image; Image.open('icon.png').resize(($s,$s), Image.LANCZOS).save('$1/icons/hicolor/${s}x${s}/apps/negative-converter.png')"
  done
}

# ---------------- AppImage ----------------
AD="build/AppDir"
rm -rf "$AD"
mkdir -p "$AD/usr/lib" "$AD/usr/share/applications"
cp -a "$APP" "$AD/usr/lib/negative-converter"
icons "$AD/usr/share"
cp installer/linux/negative-converter.desktop "$AD/usr/share/applications/"
cp installer/linux/negative-converter.desktop "$AD/"
cp "$AD/usr/share/icons/hicolor/256x256/apps/negative-converter.png" "$AD/negative-converter.png"
ln -sf negative-converter.png "$AD/.DirIcon"
cat > "$AD/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/negative-converter/Negative Converter" "$@"
RUN
chmod +x "$AD/AppRun"

# appimagetool and the AppImage runtime are fixed releases, checked against
# known SHA-256 checksums, so a changed or tampered download stops the build.
# To update: change the version, download both files, and put their
# `sha256sum` here.
AIT_VERSION="1.9.1"
RUNTIME_VERSION="20251108"
case "$ARCH" in
  x86_64) AIT_SHA="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
          RUNTIME_SHA="2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d" ;;
  *)      AIT_SHA=""; RUNTIME_SHA="" ;;
esac
fetch() {   # $1 = url, $2 = file, $3 = expected sha256 ("" = unknown for this CPU)
  if [ ! -f "$2" ]; then
    curl -fL -o "$2.part" "$1"
    mv "$2.part" "$2"
  fi
  if [ -n "$3" ]; then
    echo "$3  $2" | sha256sum -c - || { rm -f "$2"; echo "Checksum mismatch for $2 - refusing to use it"; exit 1; }
  else
    echo "WARNING: no known checksum for $2 on $ARCH; it was not verified"
  fi
}
mkdir -p build
TOOL="build/appimagetool-$AIT_VERSION-$ARCH.AppImage"
RUNTIME="build/runtime-$RUNTIME_VERSION-$ARCH"
fetch "https://github.com/AppImage/appimagetool/releases/download/$AIT_VERSION/appimagetool-$ARCH.AppImage" "$TOOL" "$AIT_SHA"
fetch "https://github.com/AppImage/type2-runtime/releases/download/$RUNTIME_VERSION/runtime-$ARCH" "$RUNTIME" "$RUNTIME_SHA"
chmod +x "$TOOL"
OUT_AI="dist/NegativeConverter-$VERSION-Linux-$ARCH.AppImage"
rm -f "$OUT_AI"
# extract-and-run: works without FUSE (CI runners, containers)
ARCH=$ARCH APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream --runtime-file "$RUNTIME" "$AD" "$OUT_AI"

# ---------------- .deb ----------------
DR="build/deb/negative-converter_${VERSION}_$DEBARCH"
rm -rf "build/deb"
mkdir -p "$DR/DEBIAN" "$DR/opt" "$DR/usr/bin" "$DR/usr/share/applications" "$DR/usr/share/doc/negative-converter"
cp -a "$APP" "$DR/opt/negative-converter"
ln -s "/opt/negative-converter/Negative Converter" "$DR/usr/bin/negative-converter"
icons "$DR/usr/share"
cp installer/linux/negative-converter.desktop "$DR/usr/share/applications/"
cp installer/LICENSE.txt "$DR/usr/share/doc/negative-converter/copyright"
cp CHANGELOG.md "$DR/usr/share/doc/negative-converter/"
SIZE=$(du -sk "$DR" | cut -f1)
cat > "$DR/DEBIAN/control" <<CTL
Package: negative-converter
Version: $VERSION
Architecture: $DEBARCH
Maintainer: RPI Photo Club <computersandrew@users.noreply.github.com>
Installed-Size: $SIZE
Depends: libxcb-cursor0, libxkbcommon-x11-0, libegl1, libgl1, libfontconfig1, libdbus-1-3
Section: graphics
Priority: optional
Homepage: https://github.com/computersandrew/Negative-Converter
Description: Film negative converter for camera scans
 Converts camera scans (RAW or TIFF) of colour negatives, black-and-white
 negatives and slides into balanced positives, with Frontier-style
 adjustments, auto crop, dust removal and batch export.
 Made by Andrew Dieu, ECSE '29, for the RPI Photo Club, with a little help
 from Claude by Anthropic. Licensed under the GNU GPL v3 or later.
CTL
cat > "$DR/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
POST
cp "$DR/DEBIAN/postinst" "$DR/DEBIAN/postrm"
chmod 755 "$DR/DEBIAN/postinst" "$DR/DEBIAN/postrm"
OUT_DEB="dist/negative-converter_${VERSION}_$DEBARCH.deb"
dpkg-deb --root-owner-group --build "$DR" "$OUT_DEB"

# ---------------- .rpm (same files as the .deb) ----------------
OUT_RPM=""
if command -v rpmbuild >/dev/null; then
  RT="$(pwd)/build/rpm"
  rm -rf "$RT"
  mkdir -p "$RT/root" "$RT/SPECS"
  cp -a "$DR/." "$RT/root/"
  rm -rf "$RT/root/DEBIAN"
  cat > "$RT/SPECS/negative-converter.spec" <<SPEC
Name:           negative-converter
Version:        $VERSION
Release:        1
Summary:        Film negative converter for camera scans
License:        GPL-3.0-or-later
URL:            https://github.com/computersandrew/Negative-Converter
BuildArch:      $ARCH
AutoReqProv:    no
Requires:       xcb-util-cursor, libxkbcommon-x11, mesa-libEGL, mesa-libGL, fontconfig, dbus-libs
%global __os_install_post %{nil}
%global debug_package %{nil}
%global _build_id_links none

%description
Converts camera scans (RAW or TIFF) of colour negatives, black-and-white
negatives and slides into balanced positives, with Frontier-style
adjustments, auto crop, dust removal and batch export.
Made by Andrew Dieu, ECSE '29, for the RPI Photo Club, with a little help
from Claude by Anthropic. Licensed under the GNU GPL v3 or later.

%install
mkdir -p %{buildroot}
cp -a $RT/root/. %{buildroot}/

%files
/opt/negative-converter
/usr/bin/negative-converter
/usr/share/applications/negative-converter.desktop
/usr/share/icons/hicolor/*/apps/negative-converter.png
%doc /usr/share/doc/negative-converter

%post
update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || :
gtk-update-icon-cache -q -t /usr/share/icons/hicolor >/dev/null 2>&1 || :

%postun
update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || :
gtk-update-icon-cache -q -t /usr/share/icons/hicolor >/dev/null 2>&1 || :
SPEC
  rpmbuild --define "_topdir $RT" -bb "$RT/SPECS/negative-converter.spec"
  OUT_RPM="dist/negative-converter-$VERSION-1.$ARCH.rpm"
  cp "$RT/RPMS/$ARCH/negative-converter-$VERSION-1.$ARCH.rpm" "$OUT_RPM"
else
  echo "rpmbuild not found - skipping the .rpm (Debian/Ubuntu: sudo apt install rpm)"
fi

echo
echo "Done: $OUT_AI"
echo "      $OUT_DEB"
[ -n "$OUT_RPM" ] && echo "      $OUT_RPM"
