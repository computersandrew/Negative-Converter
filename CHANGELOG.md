# Changelog

All notable changes to Negative Converter. Newest first.
Versions follow *major.minor.patch*. Bump `APP_VERSION` in `negconvert.py` and add a section here for each release.

## 1.3.0 — 2026-12-12

### Added
- **Linux version**, in two forms:
  - an **AppImage** that runs on most 64-bit distros with nothing to install (make it executable, then double-click);
  - a **.deb** for Ubuntu, Debian, Mint and Pop!_OS, and an **.rpm** for Fedora, RHEL and openSUSE. Both add Negative Converter to the app menu and can be removed like any other package.
- On Linux the **license agreement appears on first launch**, since these packages have no install wizard.
- On Linux the interface uses Nimbus Sans or Liberation Sans, metric twins of Helvetica, when Helvetica isn't installed.
- Every build now runs a **self-test** of the packaged app on all three systems (opens the window, converts and exports a test negative) before an installer is published. The Linux packages are also tested on a real Fedora system.

## 1.2.1 — 2026-12-12

### Faster
- **Loading runs in parallel.** Up to four scans decode at once instead of one after another, so a roll fills in roughly 2–4× sooner on a multi-core Mac or PC.
- **Reopening is near-instant.** Each decoded preview is cached (in the system cache folder, capped at 2 GB, oldest dropped first), so opening the same scans again skips the RAW decode: about 0.2–0.4 s per frame instead of 2–3 s. Changing a file invalidates its cache entry.
- **Exports are 1.6–3.7× faster** (measured on a 2-core machine; more cores help more):
  - each frame is converted in strips spread over all CPU cores, and two or three frames export at once on 4+ and 8+ core machines;
  - the print curve and lens-falloff correction use lookup tables instead of per-pixel maths;
  - straightened frames resample about twice as fast;
  - when the megapixel cap is a quarter of the scan or less, the RAW is decoded at half size (2×2 binned), which roughly halves decode time with no change in tone.
- Output is unchanged: full-size exports match 1.2.0 to within 0.5/255 on average.

### Fixed
- An export error can no longer leave the progress window open forever.

## 1.2.0 — 2026-12-12

### Added
- **Click to zoom**: single click = 3×, double-click = 10× (about 1:1 on a 50 MP scan), triple-click = 16×, centred where you click. Drag to pan; click once to return to fit. Z cycles zoom levels and 0 (or Esc) fits, so zoom also works while healing or cropping. Zoomed views are drawn from the full-resolution scan, loaded in the background, with your lens, straighten and spot-heal settings applied.
- **Collapsible panels**: the thin arrow strips beside the image fold away the thumbnails (left) and the controls (right). Tab hides or shows both; F7 and F8 toggle each. The controls panel's state is remembered.
- **Themes**: a THEME button in the top bar swaps the RPI red accent for Safelight, Cobalt, Teal, Forest, Amber, Violet, Magenta or Graphite. The choice is remembered.

## 1.1.0 — 2026-12-11

### Added
- **Saved edits.** Every change is saved automatically to a small `<scan>.negconv.json` file next to the scan, or to the app's data folder if that folder is read-only. Reopening the scans picks up where you left off: adjustments, crop, straighten, healed spots, look and dust level. Originals are never touched.
- **Export metadata.** JPEG and TIFF exports embed the sRGB colour profile and EXIF: the scan's date, plus the film stock, camera and photographer typed in the Export dialog, which are remembered between exports.
- **Auto Exposure** (on by default). Thin, under-exposed negatives such as flash shots come up to normal brightness; well-exposed frames are left nearly alone. Density still adjusts from there. Lock colour to this frame also locks exposure across a roll.
- **Look.** Choice of print curve: Standard (close to a lab scan / Negative Lab Pro), Frontier (punchier) or Soft (flatter, lifted blacks). The L key cycles them.
- **Histogram** beside the image title, with corner warnings for crushed shadows and blown highlights. Click it, or press J, to mark clipped areas on the image (red = highlights, blue = shadows).
- **Straighten.** Fine rotation in 0.1° steps (– / +, or the , and . keys), plus **Auto**, which measures the film edge against the holder and squares it up. Auto Crop re-crops the straightened frame.
- **Spot Heal** (P). Click dust to replace it with matching texture from nearby; scroll to size the brush; right-click or Alt-click to undo a spot. Spots follow the frame through rotation, straightening and re-cropping, and are applied at full resolution on export.
- **Automatic dust filter** (Off / Low / Medium / High, off by default). Low removes only opaque specks. Higher levels catch more but can remove small highlights.
- **What's New** button in the About box, showing this changelog.

### Changed
- Previous / Next / Export buttons stay pinned at the bottom of the side panel; the adjustments above them scroll on smaller screens.
- Pillow added as a dependency (used to write EXIF and the colour profile into JPEGs).
- Shadow clipping now counts only true black (all three channels), not a single dark channel.

## 1.0.0 — 2026-12-11

First release for the RPI Photo Club.

### Added
- **Conversion** of colour negatives from camera scans (RAW via LibRaw: CR2, CR3, NEF, ARW, RW2, DNG, RAF, ORF and more, plus TIFF / JPEG / PNG). It uses per-channel levels in density space to remove the orange mask, and a print curve tuned against Negative Lab Pro.
- **Film-type tabs**: Color Negative, Black & White (with warm/cool Tone instead of Saturation) and Slide (no inversion, colours kept as shot).
- **Controls**: Contrast, Density, Saturation; C/M/Y filtration as per-channel midtone curves; Auto WB (matches the colour layers through the midtones), Recalc, Reset WB.
- **Auto Crop**, which trims backlight, holder, film base, the gap between frames and fogged film edges. It walks in from each edge and stops at real picture, so straight lines in the photo aren't cut. Scans with no border are left alone.
- **Fix Lens Falloff**, which removes the bright, tinted corners caused by the scanning lens's vignetting. The falloff is learned from your own frames and remembered per camera.
- **Editing tools**: Edit Crop with aspect presets (3:2, 4:3, 5:4, 7:6, 1:1, 16:9, XPan); rotate and mirror; Skip Image.
- **Copy / Paste Settings**, choosing what to paste (tone, colour trims, film type, rotation, crop), or **Lock colour to this frame** for consistent colour across a roll. Undo / redo for every edit.
- **Export dialog**: JPEG with a quality slider, or 16-bit TIFF; optional megapixel cap; every export goes into a new folder that never overwrites an existing one.
- **Keyboard shortcuts** for every adjustment. Press H for the list.
- **About box** with credits.
- **Installers**: a macOS .pkg and a Windows Setup wizard, each with a license agreement, plus a GitHub Actions workflow that builds both.
- **Design**: solid background, square corners, Helvetica, and RPI Primary Red (#D6001C) accents.

### Fixed (during 1.0.0 testing)
- Auto Crop missed dark film holders, which made whole frames come out almost black.
- Auto Crop left thin strips of film base and frame gaps (black lines) on the sides of 35mm frames.
- Auto Crop cut into the picture on frames with strong straight lines near the edges (door frames, shelves).
- Conversions were too dark with a yellow cast compared with Negative Lab Pro.
- Corners glowed green/yellow on thin flash frames (scanning-lens vignetting).
- The macOS installer failed to build with newer versions of Apple's packaging tools.
- "&" showed as "_" in tab and option labels.
