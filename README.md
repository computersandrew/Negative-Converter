# RPI Photo Club — Negative Converter

Design & development by **Andrew Dieu**, ECSE '29, for the RPI Photo Club, with a little
help from **Claude** by Anthropic. Free software under the [GNU GPL v3 or later](LICENSE) (versions up to 1.4.7 were MIT). What changed in each version: [`CHANGELOG.md`](CHANGELOG.md), also under About → What's New in the app.

**Download:** [latest release](https://github.com/computersandrew/Negative-Converter/releases/latest), with the Windows Setup.exe, the Mac .pkg, and a Linux AppImage, .deb and .rpm. No GitHub account needed.

**User manual:** [Negative Converter 1.4.8 User Manual (PDF)](docs/Negative-Converter-1.4.8-Manual.pdf), 35 pages on installing, scanning, every control, tethered scanning, exporting and troubleshooting. It's also attached to the release.

A small film-negative converter for macOS, Windows and Linux, modelled on Filmomat
SmartConvert's workflow: drop in camera scans (RAW or TIFF), get balanced
positives out, adjust them like a Frontier, and export.

Plain solid background, square corners, Helvetica, and RPI Primary Red
(#D6001C) for the top bar, selection and accents.

## Features

| | |
|---|---|
| **Add / Clear / drag-and-drop** | RAW (RW2, DNG, CR2/CR3, NEF, ARW, RAF, ORF, PEF…), TIFF, JPEG, PNG. Drop a folder to add everything in it. |
| **Watch Folder** | Scan straight from a tethering app: **Watch Folder…** (Ctrl/Cmd+Shift+O) opens each new scan as it's saved into the folder, for example by EOS Utility's Remote Shooting (Preferences → Destination Folder). The app waits until a file is completely written, then shows the newest frame so you can check it before the next shot. It won't pull you away if you're looking at an earlier frame or are mid-crop. Raw files in subfolders (dated folders) count too. With RAW+JPEG only the raw opens, and temp files are ignored. Roll corrections (distortion, frame size, Roll Analysis colour) firm up as frames arrive, and earlier frames follow; your own edits are kept. Optional **auto-export**: each frame is exported once it settles, and exported again into the same file if it changes later. Those re-exports wait for a pause between scans, so shooting isn't slowed. **WATCHING** shows in the top bar; click **Stop Watching** to end. |
| **Film type tabs** | **Color Negative**, **Black & White** or **Slide** across the top (keys 1 / 2 / 3). Clicking a tab switches the selected images and sets the type for newly added ones. B&W swaps Saturation for a warm/cool **Tone** control and hides C/M/Y. Slide skips inversion, and neutral settings reproduce the slide as shot. |
| **Auto Crop** | Trims backlight, holder, film rebate, the strip between frames and fogged film edges. A second pass at full resolution cuts past any sharp straight step within 4.5% of each edge. Scans with no border are left alone, and in Slide mode only the dark mount counts as border. |
| **Fix Lens Falloff** | Removes the bright, tinted corners and edges caused by vignetting in the scanning lens, which Lightroom normally removes with a lens profile before Negative Lab Pro sees the file. The falloff is learned from your own thin negatives (it needs at least two), remembered for that camera's scan size, and applied to previews and full-resolution exports. Untick it to compare. |
| **Auto Exposure** | Brings thin, under-exposed negatives (flash shots) up to normal brightness by stretching each frame's density range until its brightest 2% reaches a common level. Well-exposed frames are left nearly alone. Density still adjusts from there. On by default. |
| **Look** | Print curve: **Standard** (close to a lab scan / Negative Lab Pro), **Frontier** (punchier) or **Soft** (flatter, lifted blacks). Key L cycles. Applies to every selected thumbnail (or just the current image), like Dust and the film type. |
| **Straighten** | A slider up to ±10° (Shift-drag for fine, , and . keys for 0.1° steps, double-click for 0°). **Auto Level** measures the film edge against the holder and squares it up (up to ±6°). Auto Crop then re-crops the straightened frame. |
| **Histogram** | RGB histogram beside the title. The corner triangles turn red when shadows crush to black (left) or a channel blows out (right). Click it, or press J, to see clipped areas on the image (red = highlights, blue = shadows). |
| **Dust removal** | **Spot Heal** (P): click dust to replace it with matching texture from nearby, scroll to size the brush, right-click or Alt-click to undo a spot. **Dust** auto filter: Low removes only opaque specks; Medium and High catch more but can take out small highlights (catchlights, string lights), so it's Off by default. Spots follow the frame through rotation, straightening and re-cropping, and are applied at full resolution on export. |
| **Saved edits** | Every change is saved automatically in a small `<file>.negconv.json` next to the scan (or in the app's data folder if that folder is read-only). Reopen the scans and you pick up where you left off. Originals are never changed (only **Delete** removes a scan, and it goes to the Trash). |
| **Zoom** | Click = 3×, double-click = 10× (about 1:1 on a 50 MP scan), triple-click = 16×. Drag to pan, click to fit, Z / 0 from the keyboard. Detail comes from the full-resolution scan. |
| **Panels & themes** | Fold the thumbnails or controls away with the arrow strips (Tab = both, F7 / F8). THEME in the top bar changes the accent colour. |
| **Inversion** | Per-channel levels in density (log) space, taken from the frame itself. This removes the orange mask. |
| **Auto WB** | Lines up the three colour layers' tone curves through the midtones (the main thing that makes Negative Lab Pro / Frontier scans look clean). For a sunset or other single-colour scene, use **Reset WB** and filter by hand. |
| **Recalc** | Re-reads levels + white balance from the current crop (use after cropping out a holder). |
| **Contrast / Density / Saturation** | Contrast pivots on the midtones. Higher density = darker print, like an enlarger. |
| **Sliders** | Contrast, Density, Saturation (Tone in B&W), Cyan / Magenta / Yellow and Straighten are sliders. Neutral sits in the middle; drag (Shift for fine), click the track to jump, double-click to reset. The colour sliders show their two colours along the track. A drag is one undo step; the keyboard shortcuts still step them. |
| **Typed values** | Click any number (Contrast, Density, Saturation / Tone, C / M / Y, Straighten) and type a value instead of dragging to it. Enter or clicking away applies it, Esc cancels. Values outside the range are set to the nearest limit. |
| **C / M / Y** | Printer-style filtration, applied as a per-channel midtone curve so black and white stay neutral. C + = more cyan (less red), etc. |
| **L / R / Mirror** | Rotate and flip. The crop follows the image. |
| **Edit Crop** | Drag the edges or corners (Shift keeps the shape, Option/Alt resizes from the centre), drag inside to move, drag outside to draw a new box, double-click or Return to apply. Aspect presets (3:2, 4:3, 5:4, 7:6, 1:1, 16:9, XPan). Apply re-reads the colour for the new crop and keeps your C/M/Y trims. |
| **Fix Distortion** | Learns your copy setup's lens distortion (barrel / pincushion) and keystone (camera not quite square to the film) from the frame edges of each roll, and removes it from preview, crop, zoom and export. Learned per roll; on by default. |
| **Roll Analysis** | One reading of film base and colour for the whole roll, so frames shot in the same light match. A roll = the scans in one folder with the same film type. Auto Exposure still evens out brightness per frame (turn it off for one exposure across the roll). Your C/M/Y and Density tweaks stay per frame. |
| **Pick Film Base** | Click the clear film between frames (O) to measure the film base exactly instead of estimating it from the picture. Refuses clicks on the picture or holder. Shift+O = automatic again. |
| **Before / After** | Hold \\ to see the frame without your edits, or V for a split view with a draggable divider. |
| **Contact Sheet** | The roll as numbered frames on Letter / A4 / Tabloid pages, PDF or JPEG, 300 dpi, black or white background. |
| **Updates** | Checks GitHub for a new release at most once a day and shows an UPDATE button when there is one (turn off in ABOUT). |
| **Uninstall** | ABOUT › Uninstall… On a Mac also Applications › Utilities › Uninstall Negative Converter; on Windows the usual Apps list. Either can also remove your settings and cache. |
| **Copy / Paste Settings** | Copy from one frame, then paste onto the selected thumbnails or all the others. You choose what goes across: Tone; Look; Colour adjustments (C/M/Y trims added on top of each image's own Auto WB); Film type; Rotation & flip; Crop. **Lock colour to this frame** instead gives every image this frame's film reading and white balance, for consistent colour across a roll shot in the same light. |
| **Undo / Redo** | Every adjustment, paste and lock can be undone (Ctrl/Cmd+Z, redo Ctrl/Cmd+Shift+Z). Holding a key counts as one step. |
| **Skip Image** | Marks the frame "SKIP" and leaves it out of Export All. |
| **Delete Image** | **Delete Image…** (Delete or Ctrl/Cmd+Backspace) removes the selected scans from their folder as well as the session, after asking. They go to the Trash / Recycle Bin together with their saved edits, so you can put them back; if the Trash can't take a file (some network drives and cards) you're offered Delete Permanently. Exports aren't touched. |
| **Reset Settings / Reset All** | Puts images back to how they first opened: tone, colour, look, crop, rotation, straightening, dust spots and film-base picks. **Reset Settings** does the selected thumbnails (or the current image); **Reset All** does every image, after asking. Film type and Skip marks are kept, the scans themselves are never touched, and either is one undo step. |
| **Export Selection / Export All** | Opens the export dialog. Click one or more sizes:
  - **Standard:** 12 MP JPEG at quality 85, about 5 MB. For sharing and the web.
  - **Large:** 24 MP JPEG at quality 92, about 20 MB. For prints.
  - **Full res:** full size, as a JPEG at quality 92 (about 35 MB) or a 16-bit TIFF (about 250 MB) for further editing.

  File sizes are typical for a 35 mm camera scan. Pick several and each size goes into its own subfolder (Standard / Large / Full res). They all come from a single decode of the scan, so extra sizes add little time. Also choose where to save. Every export goes into a **new folder** (default “Converted YYYY-MM-DD HHMM”, next to your scans) that never overwrites an existing one, and it can open when done. Shift/Cmd-click thumbnails to export several at once. The dialog remembers your last settings. Exports embed the **sRGB colour profile** and EXIF: the scan's date, plus the **film stock, camera and photographer** you type in the dialog (remembered between exports). |

Settings are per frame, so B&W and colour can sit in the same batch
(use the **Black & White** tab for B&W negatives).

## Keyboard

Press **H** (or F1) in the app for this list.

| Key | Action |
|---|---|
| C / Shift+C | More / less cyan |
| M / Shift+M | More / less magenta |
| Y / Shift+Y | More / less yellow |
| Q / A | Contrast + / – |
| W / S | Density + / – |
| E / D | Saturation + / – (Tone in Black & White) |
| 1 / 2 / 3 | Color Negative / Black & White / Slide |
| Cmd/Ctrl+Shift+C, Cmd/Ctrl+Shift+V | Copy / paste settings |
| Cmd/Ctrl+Z, Cmd/Ctrl+Shift+Z | Undo / redo |
| Cmd/Ctrl+A | Select all thumbnails |
| [ / ] | Rotate left / right |
| , / . | Straighten – / + 0.1° |
| F | Flip (mirror) |
| Return | Edit crop / apply crop |
| Esc | Cancel crop |
| B | Auto WB |
| L | Cycle Look |
| P | Spot Heal |
| J | Show clipping |
| \\ (hold) | See the frame without your edits |
| V | Before / after split view |
| O / Shift+O | Pick film base / automatic film base |
| Click / double / triple | Zoom 3× / 10× / 16× |
| Z / 0 | Cycle zoom / fit |
| Tab · F7 · F8 | Hide panels: both · thumbnails · controls |
| N | Recalc |
| X | Skip / unskip |
| Delete · Cmd/Ctrl+Backspace | Delete image (to the Trash, after asking) |
| Space / Shift+Space | Next / previous image (also Page Down / Page Up) |
| I | About / credits |
| Cmd/Ctrl+O | Add images |
| Cmd/Ctrl+Shift+O | Watch a folder / stop watching |
| Cmd/Ctrl+E, Cmd/Ctrl+Shift+E | Export selection, export all |
| Cmd/Ctrl+Shift+P | Contact sheet |

Adjustment keys repeat when held.

## Run from source (any OS)

```
pip install -r requirements.txt
python negconvert.py
```

Python 3.10+.

## Installers

The Windows and Mac installers open with a welcome page that has the credits,
then a **license agreement you must accept**, then install. The Linux packages
have no wizard, so the app shows the same agreement on first launch.

| | Windows | macOS | Linux |
|---|---|---|---|
| File | `NegativeConverter-<version>-Windows-Setup.exe` | `NegativeConverter-<version>-macOS-arm64.pkg` | `NegativeConverter-<version>-Linux-x86_64.AppImage`, `negative-converter_<version>_amd64.deb` or `negative-converter-<version>-1.x86_64.rpm` |
| Steps | Welcome → License (accept) → Location → Shortcuts → Install → Finish (launch) | Introduction → License (Agree / Disagree) → Install → Summary | AppImage: make executable, run. .deb: `sudo apt install ./…deb`. .rpm: `sudo dnf install ./…rpm`. License (Accept / Decline) on first launch |
| Installs to | Program Files, or just for you (no admin needed) | /Applications | AppImage: wherever you keep it. .deb / .rpm: /opt/negative-converter |
| Extras | Start-menu entries for the app, license and uninstaller; optional desktop icon; listed in Apps & Features for uninstalling | | .deb / .rpm add an app-menu entry and icon; remove with `sudo apt remove negative-converter` or `sudo dnf remove negative-converter` |
| Built with | Inno Setup 6.3+ (`installer/windows/NegativeConverter.iss`) | Apple `pkgbuild` / `productbuild` (`installer/mac/`) | appimagetool, `dpkg-deb` and `rpmbuild` (`installer/linux/`) |

### Building them

PyInstaller and the installer tools only build for the OS they run on.

- **Easiest:** push to GitHub. The workflow in `.github/workflows/build.yml`
  builds both installers on every push and publishes them as a public Release
  named after `APP_VERSION` (an existing release of that version is refreshed).
  They are also under the run's **Artifacts** on the Actions tab.
- **On a Mac:** `./build_mac.sh` builds the app and then the `.pkg`, both into `dist/`.
- **On Linux:** `./build_linux.sh` builds the app, then an AppImage, a `.deb` and
  (if `rpmbuild` is installed) an `.rpm`, into `dist/` (needs `python3-venv`, `curl` and `dpkg-deb`).
- **On Windows:** install Inno Setup once (`winget install JRSoftware.InnoSetup`),
  then double-click `build_windows.bat`. That builds the app and the `Setup.exe` into `dist\`.

The version comes from `APP_VERSION` in `negconvert.py`. Change it there and both
installers follow. Add a matching section to `CHANGELOG.md` for each release.

To ship a user manual with a release, add it as `docs/Negative-Converter-<version>-Manual.pdf`.
The release then attaches it and lists its checksum. A manual pushed after its
version was released is attached by `.github/workflows/attach-manual.yml` without
rebuilding the installers. Pushes that only change `docs/` or `README.md` skip the build.
Every new version should come with an updated manual: `docs/manual/README.md` explains
how to update the text and screenshots and rebuild it.

Builds use exact, pinned versions of everything they download:
- Python packages: `requirements-build.txt`. `requirements.txt` keeps looser
  minimums for running from source.
- GitHub Actions: pinned to commits.
- Inno Setup: a fixed version.
- appimagetool and the AppImage runtime: fixed releases, checked against SHA-256
  checksums in `installer/linux/build_linux_pkgs.sh`.

Dependabot (`.github/dependabot.yml`) opens a pull request each week when any of
these has an update. The pull request runs the full build and install tests, so
merge it when they pass. Updating rawpy is how support for new cameras' raw files
arrives. appimagetool, the runtime and Inno Setup are bumped by hand.

### Unsigned installers

Neither installer is code-signed, which requires a paid Apple Developer ID or a Windows
signing certificate. So the first time:
- **Mac:** macOS says it "could not verify" the installer. Click **Done** (not Move to
  Trash), then open **System Settings → Privacy & Security**, scroll to **Security** and
  click **Open Anyway** (within about an hour of the warning). Or in Terminal:
  `xattr -d com.apple.quarantine ~/Downloads/NegativeConverter-*.pkg`.
- **Windows:** SmartScreen → More info → Run anyway.
- **Linux:** an AppImage needs to be marked executable first (`chmod +x`, or
  Properties → Allow executing as program). The `.deb` installs with
  `sudo apt install ./negative-converter_*_amd64.deb` and the `.rpm` with
  `sudo dnf install ./negative-converter-*.x86_64.rpm`. None of them has an install
  wizard, so the license agreement is shown on first launch.

### Checking a download

Each release lists the SHA-256 of every file (and attaches them as
`SHA256SUMS.txt`). To confirm a download is the one GitHub built, compare it with
`shasum -a 256 <file>` on a Mac or Linux, or `Get-FileHash <file>` in Windows
PowerShell. Only download from this repository's Releases page.

The GitHub-built Mac installer is for Apple Silicon. For Intel Macs, run
`build_mac.sh` on an Intel Mac.

## How the conversion works

1. RAW is developed linear with the camera's white balance (LibRaw via rawpy).
   Set your camera's WB on the bare light source when scanning for the most
   consistent results.
2. The image is oriented and cropped, and the 3% at the edges is ignored for analysis.
3. For each channel, the 99.9th and 0.1st log-value percentiles give the film
   base and the densest highlight. Each channel is normalized between them.
   This cancels the orange mask and the different contrast of each dye layer.
4. C/M/Y are per-channel powers on those values (Auto WB fits them so the
   layers' 20th–80th percentiles line up). Density shifts the values, and
   contrast scales them around the midpoint.
5. A print curve with lifted mids and a soft shoulder maps that to display
   values. It was tuned against Negative Lab Pro on a Portra-style frame.
   Saturation is applied last.

Previews are worked on a ≤1800 px copy. Export re-develops the full-size RAW
with the same numbers, processed in strips to keep memory low.

## Notes

- Fonts: Helvetica Neue / Helvetica on Mac. Windows doesn't ship Helvetica,
  so it falls back to Arial unless Helvetica is installed.
- Exports embed the sRGB profile.
- Speed: scans load four at a time, and decoded previews are cached in the
  system cache folder (`~/Library/Caches/RPI Photo Club/...` on a Mac,
  `%LOCALAPPDATA%\RPI Photo Club\...\cache` on Windows), capped at 2 GB, so
  reopening a roll skips the RAW decode. Deleting that folder is always safe.
  Exports convert in strips across all CPU cores. When every chosen size is
  a quarter of the scan or less (Standard on a big scan), RAWs decode at half
  size.
- The first launch of the unsigned Mac app can take a while because macOS
  scans the whole app once; later launches are quick.
