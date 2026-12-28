from framework import *

I = IMG

KEYS = [
    ("Adjusting", [
        ("C  /  Shift+C", "More / less cyan"),
        ("M  /  Shift+M", "More / less magenta"),
        ("Y  /  Shift+Y", "More / less yellow"),
        ("Q  /  A", "Contrast + / –"),
        ("W  /  S", "Density + / –"),
        ("E  /  D", "Saturation + / – (Tone in Black & White)"),
        ("B", "Auto WB"),
        ("N", "Recalc"),
        ("L", "Cycle Look (Standard / Frontier / Soft)"),
        ("1  /  2  /  3", "Color Negative / Black & White / Slide"),
    ]),
    ("Framing", [
        ("[  /  ]", "Rotate left / right"),
        ("F", "Flip (mirror)"),
        (",  /  .", "Straighten – / + 0.1°"),
        ("Return", "Edit crop / apply crop"),
        ("Shift / Option·Alt + drag", "While cropping: keep the shape / resize from the centre"),
        ("Esc", "Cancel crop (or fit the zoom)"),
    ]),
    ("Viewing and tools", [
        ("Click / double / triple", "Zoom 3× / 10× / 16× (click again to fit, drag to pan)"),
        ("Z  /  0", "Cycle zoom / fit"),
        ("\\  (hold)", "See the frame without your edits"),
        ("V", "Before / after split view (drag the divider)"),
        ("J", "Show clipping (red = highlights, blue = shadows)"),
        ("P", "Spot Heal (click dust, scroll = size, right-click = undo)"),
        ("O  /  Shift+O", "Pick film base / back to automatic"),
        ("Tab  ·  F7  ·  F8", "Hide panels: both · thumbnails · controls"),
    ]),
    ("Images and files", [
        ("Space  /  Shift+Space", "Next / previous image (also Page Down / Page Up)"),
        ("X", "Skip / unskip image"),
        ("Delete · Cmd/Ctrl+Backspace", "Delete image (to the Trash, after asking)"),
        ("Cmd/Ctrl+A", "Select all thumbnails"),
        ("Cmd/Ctrl+Shift+C  /  V", "Copy / paste settings"),
        ("Cmd/Ctrl+Z", "Undo"),
        ("Cmd/Ctrl+Shift+Z", "Redo"),
        ("Cmd/Ctrl+O", "Add images"),
        ("Cmd/Ctrl+Shift+O", "Watch a folder / stop watching"),
        ("Cmd/Ctrl+E", "Export selection"),
        ("Cmd/Ctrl+Shift+E", "Export all"),
        ("Cmd/Ctrl+Shift+P", "Contact sheet"),
        ("H  or  F1", "Keyboard shortcuts"),
        ("I", "About"),
    ]),
]


# The manual's version history, newest first. Add a row for every release:
# build.py refuses to build without one for the version in negconvert.py.
HISTORY = [
    ("1.4.8", "Sliders replace the + / – buttons. Crop by dragging edges and corners (Shift keeps the shape, Option/Alt from the centre); "
              "double-click applies. Now licensed under the GNU GPL v3 or later."),
    ("1.4.7", "Delete Image: removes scans from the folder to the Trash / Recycle Bin, with their saved edits."),
    ("1.4.6", "Export sizes as buttons (Standard, Large, Full res JPEG or TIFF); several sizes in one pass."),
    ("1.4.5", "RPI Photo Club logo in About and both installers."),
    ("1.4.4", "Type in any value; Reset Settings for all selected images; Reset All; Look follows the "
         "selection; separate Look option in Paste."),
    ("1.4.3", "Watch Folder for tethered scanning, with optional auto-export."),
    ("1.4.2", "Release checksums; pinned, read-only builds; update links limited to this project."),
    ("1.4.1", "Auto Crop stays inside the scan after distortion correction, trims clear film between frames "
         "and matches frame sizes across a roll."),
    ("1.4.0", "Fix Distortion: lens barrel / pincushion and keystone, learned per roll."),
    ("1.3.5", "Roll Analysis, Pick Film Base, before / after, contact sheets, update notice, proper "
         "uninstallers."),
    ("1.3.0", "Linux: AppImage, .deb and .rpm."),
    ("1.2.x", "Click to zoom, collapsible panels, themes; much faster loading and export."),
    ("1.1.0", "Saved edits, export metadata, Auto Exposure, Looks, histogram, straighten, Spot Heal and the "
         "dust filter."),
    ("1.0.0", "First release for the RPI Photo Club."),
]


def part3():
    s = []
    # ------------------------------------------------------------ 16 keys
    s += chapter(16, "Keyboard Shortcuts", "ch16")
    s.append(P("Adjustment keys repeat when held, and a held key counts as one undo step. On a Mac, use Command "
               "where the table says Cmd/Ctrl. Press " + K("H") + " in the app for this list.", "lead"))
    for group, rows in KEYS:
        s.append(P(group.upper(), "kicker"))
        s += table([[K(k), esc(d)] for k, d in rows], [0.34, 0.66], header=False, first_bold=False)

    # ------------------------------------------------------------ 17 conversion
    s += chapter(17, "How the Conversion Works", "ch17")
    s.append(P("For the curious, and for anyone deciding how to scan. Each step below happens in this order, "
               "on the preview as you work and again on the full-resolution scan when you export.", "lead"))
    s += steps([
        "<b>Develop.</b> RAW files are developed linear (no tone curve) with the camera's white balance, using "
        "LibRaw through rawpy. TIFF, JPEG and PNG are converted to linear values.",
        "<b>Correct the copy setup.</b> Lens distortion and keystone are removed (Fix Distortion).",
        "<b>Orient and crop.</b> Rotation, mirror, straightening and the crop are applied. For analysis, the "
        "outer 3% of the crop is ignored.",
        "<b>Even out the light.</b> The scanning lens's falloff is divided out (Fix Lens Falloff), and healed "
        "spots are patched in.",
        "<b>Invert.</b> For each colour channel separately, the film base (the clearest film, or the one you "
        "picked) and the densest highlight are found in density (log) space, from the 99.9th and 0.1st "
        "percentiles. Each channel is stretched between them. This removes the orange mask and evens out the "
        "different contrast of each dye layer.",
        "<b>Filter.</b> C / M / Y are applied as a power on each channel, a curve through its midtones. Auto WB "
        "chooses them so the three layers' 20th to 80th percentiles line up.",
        "<b>Expose.</b> Auto Exposure's gain stretches the density range; Density shifts it, and Contrast scales "
        "it around the midpoint.",
        "<b>Print.</b> The Look's print curve (lifted mids, a soft shoulder) maps the result to display values. It "
        "was tuned against Negative Lab Pro on a Portra-style frame. Saturation is applied last, and the image "
        "is output in sRGB.",
    ])
    s.append(P("Black &amp; white averages the three normalised layers before the curve for cleaner grain, then "
               "adds the warm or cool Tone. Slides skip the inversion: neutral settings send the slide's own "
               "densities straight back to light."))
    s.append(h2("Why a stock doesn't need a profile", "ch17-stock"))
    s.append(P("Different films have different mask colours and different contrast in each dye layer. Because "
               "step 5 measures both from the frame (or roll) itself rather than assuming them, one conversion "
               "works on Portra, Gold, Ektar, Superia and CineStill alike. What remains, such as slight colour in "
               "deep shadows or bright highlights on some stocks, is what C / M / Y, the Look, and Copy / Paste "
               "Settings across a roll are for."))

    # ------------------------------------------------------------ 18 files
    s += chapter(18, "Files, Folders and Privacy", "ch18")
    s += table([
        ["What", "Where", "Notes"],
        ["Your scans", "Wherever you keep them", "Never modified, moved or deleted by the app."],
        ["Saved edits", C("<scan>.negconv.json") + " next to each scan", "Small text files. Copy them with the "
         "scans to keep your edits; delete them to start over. If the folder is read-only, they're kept in the "
         "app's data folder instead."],
        ["Exports", "A new folder you choose, by default next to the scans", "Never overwrites anything. "
         "Auto-export overwrites only its own earlier copy of a frame."],
        ["Preview cache", "Mac: " + C("~/Library/Caches/RPI Photo Club/") + "<br/>Windows: "
         + C("%LOCALAPPDATA%\\RPI Photo Club\\") + "<br/>Linux: " + C("~/.cache/RPI Photo Club/"),
         "Decoded previews for fast reopening, capped at 2 GB. Always safe to delete."],
        ["Settings", "Your user account's settings for the app", "Theme, export choices, learned lens "
         "falloff and distortion, update preference."],
    ], [0.17, 0.4, 0.43])
    s.append(h2("Privacy", "ch18-priv"))
    s.append(P("Everything happens on your computer. The only network request the app makes is the once-a-day "
               "update check, which asks GitHub's public website for the latest release number. GitHub sees your "
               "IP address and the app version; nothing about you or your photos is sent. You can turn the "
               "check off in ABOUT. The update notice only ever links to this project's own release page."))

    # ------------------------------------------------------------ 19 troubleshooting
    s += chapter(19, "Troubleshooting and FAQ", "ch19")
    faq = [
        ("macOS says the installer “could not be verified”.",
         "The installer isn't code-signed. Click Done, then System Settings › Privacy &amp; Security › Open "
         "Anyway (chapter 2)."),
        ("Windows says it protected my PC.",
         "SmartScreen warns about unsigned installers. Click More info, then Run anyway."),
        ("A raw file from my new camera won't open.",
         "Raw support comes from LibRaw. Very new camera models arrive with a later version of the app; until "
         "then, convert the files to DNG with Adobe's free DNG Converter, or export TIFFs from your camera "
         "software."),
        ("Colours look wrong on a sunset or a scene with one strong colour.",
         "Auto WB is trying to neutralise a colour that should be there. Click <b>Reset WB</b> and filter by eye "
         "with C / M / Y."),
        ("Frames on the same roll don't match.",
         "Tick <b>Roll Analysis</b>, and use <b>Pick Film Base</b> on one frame. For frames shot in the same light, "
         "Copy Settings and Paste with <b>Lock colour to this frame</b>."),
        ("Auto Crop cut into the picture, or left a border.",
         "Use <b>Edit Crop</b> to set it by hand; your crop is never changed afterwards. Leaving a little border "
         "around the frame when scanning helps Auto Crop."),
        ("The image is too dark or too light.",
         "Use Density (" + K("W") + " / " + K("S") + "). For a whole roll of thin negatives, make sure Auto "
         "Exposure is on."),
        ("Bright, tinted corners.",
         "That's lens vignetting. Keep <b>Fix Lens Falloff</b> on; it needs at least two frames from the same "
         "setup to learn the falloff."),
        ("White specks remain.",
         "Use Spot Heal (" + K("P") + "), or Dust set to Low for the roll. Higher levels can remove real highlights."),
        ("The dust filter removed catchlights or lights.",
         "Lower the Dust level, or set it to Off and heal by hand."),
        ("Zooming looks blurry for a moment.",
         "The full-resolution scan is loading; the view sharpens when it's ready."),
        ("Watch Folder doesn't show new scans.",
         "Check the tethering app saves into the same folder (or a dated subfolder no more than two levels "
         "deep). JPEG-only captures are only picked up directly in the watched folder."),
        ("Export is slow.",
         "Full-size TIFFs are large (about 270 MB each). Choose Standard or Large for faster exports; when every "
         "chosen size is a quarter of the scan or less, raws decode at half size."),
        ("I want to start a roll over.",
         "Select the thumbnails and click <b>Reset Settings</b>, or use <b>Reset All</b>. Both can be undone."),
        ("Where do I report a bug or ask for a feature?",
         "Open an issue on the GitHub page, or ask a Photo Club officer. Include the version from ABOUT."),
    ]
    for q, a in faq:
        s.append(KeepTogether([P("<b>" + q + "</b>", "body"), P(a, "body"), Spacer(1, 2)]))

    # ------------------------------------------------------------ 20 history & credits
    s += chapter(20, "Version History and Credits", "ch20")
    s += table([["Version", "Highlights"]] + [[v, h] for v, h in HISTORY], [0.14, 0.86])
    s.append(P("The full list of changes for every version is under ABOUT › <b>What's New</b> in the app."))
    s.append(h2("Credits", "ch20-credits"))
    s += side_by_side(
        [P("<b>Design and development:</b> Andrew Dieu, ECSE ’29, for the RPI Photo Club."),
         P("<b>A little help:</b> Claude by Anthropic."),
         P("Inspired by Filmomat SmartConvert and the Fuji Frontier. Built with Qt for Python (PySide6), "
           "LibRaw / rawpy, NumPy, tifffile and Pillow."),
         P("Source code, releases and issues: <b>github.com/computersandrew/Negative-Converter</b>.")],
        [img_flow(I + "logo_small.png", 1.5 * inch)], split=0.75)
    s.append(h2("Licence", "ch20-lic"))
    s.append(P("From version 1.4.8 Negative Converter is free software under the <b>GNU General Public "
               "License, version 3 or later</b>. You may use it for anything, and copy, modify and share it. If you "
               "share a modified version, you must release its source code under the same licence. It comes with "
               "no warranty. Versions up to 1.4.7 were released under the MIT licence. The full licence is shown "
               "by the installers, included with the app, and in the LICENSE file of the source code."))
    return s
