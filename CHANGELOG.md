# Changelog

All notable changes to Negative Converter. Newest first.
Versions follow *major.minor.patch*. Bump `APP_VERSION` in `negconvert.py` and add a section here for each release.

## 1.4.8 — 2026-12-28

### Changed
- **Sliders instead of + / – buttons.** Contrast, Density, Saturation (Tone in Black & White), the colour controls and Straighten are now sliders, with the typed value beside each.
  - Neutral (1.00, or 0 for Tone and Straighten) sits in the middle of every slider, marked with a tick; each half covers its own side of the range, and the handle catches briefly at neutral.
  - Drag the handle, or click the track to jump there; **Shift** drags five times finer; **double-click** resets to neutral. A whole drag is one undo step.
  - The colour sliders are now labelled **Cyan, Magenta, Yellow** and show their two colours along the track (red–cyan, green–magenta, blue–yellow): drag right to add the named colour.
  - Straighten turns the picture live while you drag and re-crops when you let go. **Auto** is now **Auto Level**, next to Mirror.
  - Keyboard shortcuts, typed values and panel scrolling work as before (the sliders ignore the scroll wheel, so scrolling the panel can't nudge a setting).
- **Cropping is done with handles now.** Edit Crop shows the current crop with a handle on each corner and side. Drag any edge (anywhere along it) to move that side, a corner to move two sides, or the inside to move the box. The pointer shows what you're about to grab.
  - **Shift** keeps the box's shape; **Option** (Mac) / **Alt** resizes from the centre.
  - With an aspect ratio chosen, dragging an edge or corner keeps that ratio (landscape or portrait, matching the box) and stays inside the image.
  - **Double-click inside the box** applies the crop, as Return does.
  - Dragging outside the box still draws a new one, and so does dragging anywhere on an uncropped frame.
- **Licence: Negative Converter is now free software under the GNU GPL v3 or later.** You can still use, copy, change and share it freely; a modified version that's shared must stay open source under the same licence. Versions up to 1.4.7 remain under the MIT licence. The full text is in `LICENSE` and on the installers' licence page.

### Fixed
- The installers' licence page no longer says the app never touches your scans: Delete (1.4.7) moves them to the Trash. Send2Trash and certifi were added to the third-party list.

## 1.4.7 — 2026-12-14

### Added
- **Delete images.** **Delete Image…** under the image buttons (or the Delete key, or Ctrl/Cmd+Backspace) removes the scan from its folder as well as from the session. With several thumbnails selected it reads **Delete N Images…** and deletes them all.
  - It asks first, listing the files, with **Cancel** as the default button.
  - Files go to the **Trash** (Mac, Linux) or **Recycle Bin** (Windows), not straight off the disk, so you can put them back. The scan's saved edits (`.negconv.json`) go with it, so restoring both brings your edits back too.
  - If the Trash can't take a file (some network drives and memory cards), the app says so and offers **Delete Permanently**, with **Keep** as the default.
  - Exported copies aren't touched. Frames still loading are left alone.
  - Deleting can't be undone with Cmd/Ctrl+Z; restore from the Trash instead.

### Build
- New dependency: `send2trash` 2.2.0, the Trash fallback used on Linux and wherever Qt's own Move to Trash isn't available.

## 1.4.6 — 2026-12-14

### Changed
- **Export sizes are buttons now, instead of the quality slider and megapixel box.** Click one or more sizes:
  - **Standard:** 12 MP JPEG at quality 85, about 5 MB. For sharing, the web, and a lab's everyday orders.
  - **Large:** 24 MP JPEG at quality 92, about 20 MB. For prints.
  - **Full res:** full size, as a JPEG at quality 92 (about 35 MB) or a 16-bit TIFF (about 250 MB) for further editing. You choose JPEG or TIFF with the buttons below it.
- **Several sizes in one pass.** Select more than one and each goes into its own subfolder (Standard / Large / Full res). The scan is decoded and converted once for all of them, so three sizes take about as long as one.
- **Auto-export while watching a folder uses the same buttons,** so a tethered session can produce Standard and Large together.
- **Your last choice is remembered.** The first time, it's picked from your old setting: no megapixel cap → Full res, about 12 MP or less → Standard, otherwise Large.

## 1.4.5 — 2026-12-13

### Changed
- **The RPI Photo Club logo** now appears in the About box, on the Windows installer's side panel and header, and in the Mac installer's sidebar (in both light and dark mode).

## 1.4.4 — 2026-12-13

### Added
- **Type in any value.** Click the number under Contrast, Density, Saturation / Tone or C / M / Y, or the Straighten angle, and type a value instead of stepping to it with – / +.
  - **Enter** or clicking away applies it, **Esc** cancels, and a comma works as the decimal point.
  - A value outside a control's range is set to the nearest limit, and the status bar says so.
  - While you type, letter keys go into the box instead of triggering the C/M/Y and other shortcuts.
- **Reset All** puts every image back to how it first opened, after asking. It's one undo step.

### Changed
- **Reset Settings resets every selected thumbnail.** It used to reset only the image on screen. With several selected, the button reads "Reset N Images", and it's still one undo step.
- **Look applies to the selected thumbnails, like Dust and the film type.** Before, choosing Frontier and then Standard could seem to affect different images: Paste Settings carried the Look along with Tone, but the Look menu only ever changed the image on screen. Now both directions cover the same images.
- **Paste Settings has its own Look checkbox**, so you can paste tone without changing each image's look.

## 1.4.3 — 2026-12-13

### Added
- **Watch Folder** (button under Copy / Paste Settings, or Ctrl/Cmd+Shift+O). Scan straight from a tethering app: point Negative Converter at the folder your tethering app saves into, for example EOS Utility's Remote Shooting (Preferences → Destination Folder). Each new scan opens as soon as it's completely written.
  - **Shows the newest frame** so you can check focus, crop and exposure before the next shot. If you're looking at an earlier frame, or are in the middle of a crop, heal or film-base pick, it leaves you there.
  - **Waits for files to finish.** A file only opens once its size has stopped changing and it can be read, so half-written raws never load.
  - **Finds the right files.** Raw files in subfolders count too (for tethering apps that save into dated folders). With RAW+JPEG only the raw opens, and hidden and temp files are ignored.
  - **Roll corrections firm up as frames arrive.** Fix Distortion, matching frame sizes and Roll Analysis colour all keep learning, and earlier frames follow. The first frame starts from the correction last learned for that scan size. Your own edits and hand-set crops are never changed.
  - **Optional auto-export.** Pick the format and folder once, and each frame is exported as soon as its corrections settle. If a frame changes later (the roll's colour firms up, or you edit it), it's exported again into the same file. Those re-exports wait for a pause between scans, so they don't slow you down while shooting.
  - **WATCHING** in the top bar shows the folder, and the button turns into **Stop Watching**. You can also choose to open the scans already in the folder when you start.

### Fixed
- Learning the roll's corrections again no longer redoes work for frames it has already measured, so adding scans to a big roll stays quick.
- Two distortion corrections can no longer run at once. If more scans arrived while frames were being redone, an older correction could finish last and win.

## 1.4.2 — 2026-12-13

### Security
- **Checksums for every download.** Each release now lists the SHA-256 of every installer and attaches them as `SHA256SUMS.txt`, so you can confirm a download is the one GitHub built (see *Checking a download* in the README).
- **The update notice only links to this project's own release page,** whatever the update check gets back. Links in its release notes open only web pages, never files on your computer.
- **Builds no longer pull in whatever is newest:**
  - Every Python package is pinned to an exact, tested version (`requirements-build.txt`).
  - Every GitHub Action is pinned to an exact commit, and Inno Setup to a fixed version.
  - appimagetool and the AppImage runtime are fixed releases, checked against known checksums, so a changed or tampered download stops the build.
  - Dependabot proposes updates as pull requests, which run the full build and install tests before anything is merged.
- **Build jobs get read-only access to the repository.** Only the release step can write.

The app itself works exactly as before.

## 1.4.1 — 2026-12-12

### Fixed
- **Auto Crop no longer reaches past the scan's edge after Fix Distortion.** Straightening a bowed or keystoned scan leaves thin areas near the corners that the scan never covered. Auto Crop could reach into them, which left white wedges in the corners of some frames. Crops now stay inside the area the scan actually covers, and those areas are filled with black instead of repeating the scan's edge.
- **Auto Crop trims the clear film between frames.** On 35 mm scans shot with a holder that shows a strip of the next frame's gap, crops used to include that strip, so frames came out a little long (e.g. 1.56:1 instead of 3:2). Auto Crop now finds the flat, bright band of bare film at each end and stops where the picture starts.
- **Frames on a roll come out the same size.** When the frames whose edges were found outright agree on a standard film shape (1:1, 5:4, 4:3, 3:2, 2:1, 6×17 and so on), any automatic crop that is still longer than that is trimmed, but only where the extra is bare film, never into the picture. Rolls whose frames don't clearly agree are left alone, and crops you've set by hand are never changed. This also runs after Reset, re-enabling Auto Crop and straightening.

## 1.4.0 — 2026-12-12

### Added
- **Fix Distortion** (checkbox under Fix Lens Falloff, on by default). Learns the copy setup's geometry from the frame edges of every roll and removes it before anything else, so crop, healing, zoom and export all see straight edges:
  - the scanning lens's **barrel or pincushion** distortion, which bows straight edges and lines near the frame's sides;
  - **keystone** from a camera that isn't quite parallel to the film, which makes opposite edges lean toward each other.

  The film's edges and the holder's opening are straight and parallel, so each scan's frame edges are measured at 28 points per side (to a fraction of a pixel), and the correction that makes them straight and parallel is fitted. Each roll (the scans in one folder) uses the median over its frames, so an odd frame can't skew it. Two rolls open at once each keep their own correction, each roll's correction is remembered, and the last one learned is the starting guess for a new roll of the same size. Frames are redone in the background when the correction is first learned or changes. Automatic crops follow the new edges, and your heal spots and film-base pick move with the picture, so nothing lands in the wrong place. Hover over the checkbox to see what was corrected on the current scan, e.g. "pincushion 1.3%, keystone 0.52°".
- The self-test that every build runs now also warps a synthetic frame by a known amount and checks the fit recovers it.

### Fixed
- The release notes' Mac instructions said to right-click the .pkg and choose Open, which recent macOS no longer allows. They now point to System Settings → Privacy & Security → Open Anyway.

## 1.3.5 — 2026-12-12

### Added
- **Roll Analysis** (checkbox under Auto Crop). Reads the film base, density range and colour balance from the whole roll instead of each frame alone, so frames shot in the same light come out matching. A roll is the scans in one folder with the same film type, so two rolls open at once stay separate. Auto Exposure still evens out each frame's brightness; turn it off as well to print the roll at one exposure, as a lab would. Your C/M/Y and Density tweaks stay on top of each frame. Untick it to go back to per-frame readings.
- **Film-base picker** (Pick Film Base, or O). Click the clear film between frames or along the sprocket edge to measure the film base exactly. The picker shows the whole uncropped negative, and clicks on the picture or the holder are refused with an explanation. With Roll Analysis on, the base applies to the whole roll. Shift+O goes back to automatic. It also copies with Paste Settings → Colour, and is saved with your edits.
- **Before / after.** Hold `\` to see the frame without your edits (tone, colour, look, dust and healing; crop and rotation stay). Or press **V** (or the Before / After button) for a split view with a draggable divider.
- **Contact sheet** (Contact Sheet… under Export, or Ctrl/Cmd+Shift+P). Lays the roll out as numbered frames on Letter, A4 or Tabloid pages, as a PDF or one JPEG per page at 300 dpi. You choose the title and a details line, 3–10 columns, portrait or landscape, a black or white background, and frame-number / file-name labels. Cells take the roll's frame shape, so portrait rolls aren't shrunk. Uses the selected thumbnails if you select two or more, otherwise every frame that isn't skipped.
- **Update notice.** At most once a day, the app asks GitHub for the latest release (one small request; nothing about you or your photos is sent). When there's a newer version, an UPDATE button appears in the top bar with the release notes and a Download link, and **Skip This Version** silences it. ABOUT has **Check for Updates** and a switch to turn automatic checks off.
- **Uninstalling, done properly.**
  - Mac: the installer now adds **Uninstall Negative Converter** to Applications › Utilities. It quits the app, removes it (asking for your password), forgets the installer receipt, and offers to remove your settings and preview cache.
  - Windows: the uninstaller now asks whether to remove your settings, saved-edit backups and preview cache as well.
  - Every system: **ABOUT › Uninstall…** opens the right uninstaller, or on Linux shows the remove command and can clear your settings and cache.
  - Your photos and their `.negconv.json` edit files are never touched.

### Fixed
- Quitting while scans were still loading, a zoom tile was rendering or an update check was running could print "QThread: Destroyed while thread still running" or crash on exit. The app now stops its background work cleanly, and asks first if an export is still running.
- Straightening a frame with Auto Crop off reset its auto exposure.
- Applying a crop reset your C/M/Y trims; they're now kept on top of the new reading.
- Zooming into a frame while the previous frame's full-resolution scan was still loading left the zoom blurry.
- **Clear Images** now stops scans that are still loading and frees the full-size scan kept for zooming (about 300 MB).
- The film-base picker and split view close when you change frames, film type or crop.

### Build
- Every build now also **installs** the Mac .pkg and runs the installed app, checks that the uninstaller is in place, and on Windows does a full silent install → run → uninstall.
- Updated the build actions to their Node 24 versions, which removes the deprecation warnings.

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
