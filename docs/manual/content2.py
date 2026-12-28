from framework import *

I = IMG


def part2():
    s = []
    # ------------------------------------------------------------ 9 framing
    s += chapter(9, "Framing: Crop, Rotate and Correct", "ch9")
    s.append(h2("Rotate and mirror", "ch9-rot"))
    s.append(P("<b>L</b> and <b>R</b> (" + K("[") + " / " + K("]") + ") rotate a quarter turn left or right; "
               "<b>Mirror</b> (" + K("F") + ") flips the image, for negatives scanned emulsion side up. The crop "
               "follows the image, so you never need to redraw it."))
    s.append(h2("Straighten", "ch9-str"))
    s.append(P("The <b>Straighten</b> slider turns the frame up to 10° either way; drag it, holding "
               + K("Shift") + " for fine control, or use " + K(",") + " and " + K(".") + " for 0.1° steps, or click the "
               "angle to type one. Double-click the slider for 0°. The picture turns as you drag and is re-cropped "
               "when you let go. <b>Auto Level</b> "
               "measures the edge of the film against the holder and squares the frame up (up to 6°). With "
               "Auto Crop on, the straightened frame is re-cropped automatically."))
    s.append(h2("Auto Crop", "ch9-ac"))
    s.append(P("<b>Auto Crop</b> (on by default) trims the backlight, the film holder, the film rebate, the clear "
               "strip between frames and fogged film edges. It walks in from each edge and stops at real picture, "
               "so straight lines in the photo such as door frames and shelves aren't mistaken for the frame edge. "
               "A second pass at full resolution trims past any sharp straight step within 4.5% of each edge."))
    s += bullets([
        "<b>Scans with no border</b> are left alone. In Slide mode, only the dark mount counts as border.",
        "<b>Clear film between frames is trimmed:</b> the flat, bright band at each end of a frame is found and the "
        "crop stops where the picture starts.",
        "<b>Frames on a roll come out the same size.</b> When the frames whose edges were found outright agree on a "
        "standard shape (1:1, 5:4, 4:3, 3:2, 2:1, XPan 65:24 or 6×17), any automatic crop that's still longer "
        "than that is trimmed, but only where the extra is bare film. Rolls whose frames don't clearly agree are "
        "left alone.",
        "<b>After distortion correction</b> the crop always stays inside the area the scan actually covers.",
        "<b>Crops you've drawn by hand are never changed</b> by any of these steps.",
    ])
    s.append(h2("Edit Crop", "ch9-ec"))
    s += side_by_side(
        steps([
            "Click <b>Edit Crop</b> or press " + K("Return") + ". The whole scan is shown with the current crop "
            "and a handle on each corner and side.",
            "<b>Drag any edge</b> (anywhere along it, not just the handle) to move that side, or <b>a corner</b> to "
            "move two sides. Drag inside the box to move it. The pointer changes to show what you'll grab.",
            "Hold " + K("Shift") + " to keep the box's shape, or " + K("Option") + " (Mac) or " + K("Alt") + " to resize from the centre.",
            "Choose an aspect ratio from the menu for a fixed shape: Free, 3:2, 4:3, 5:4, 7:6, 1:1, 16:9 or XPan. "
            "Dragging then keeps that ratio, landscape or portrait to match the box.",
            "Click <b>Apply Crop</b> (" + K("Return") + "), or double-click inside the box, to keep it; "
            "<b>Cancel</b> (" + K("Esc") + ") leaves the crop as it was.",
        ]) + [P("To start again, drag outside the box to draw a new one. Applying a crop re-reads the colour for the new area and keeps your C / M / Y trims on top of it. "
                "A crop you've drawn yourself stays put through Auto Crop, roll frame-size matching and "
                "distortion corrections.")],
        [img_flow(I + "crop.jpg", TEXT_W * 0.36)], split=0.62)
    s.append(h2("Fix Distortion", "ch9-dist"))
    s.append(P("A copy setup is rarely perfect. The scanning lens can bow straight lines outward (<b>barrel</b>) or "
               "inward (<b>pincushion</b>), and a camera that isn't quite parallel to the film makes opposite "
               "edges lean towards each other (<b>keystone</b>). The film's edges and the holder's opening are "
               "straight and parallel, so <b>Fix Distortion</b> (on by default) measures every frame's edges at 28 "
               "points per side, works out the correction that makes them straight and parallel, and takes the "
               "middle value across the roll."))
    s.append(P("The correction is applied before anything else, so crop, healing, zoom and export all see the "
               "straightened image. It's learned per roll and remembered for that scan size, so the first frame "
               "of a new roll starts from your setup's last correction. Hover over the checkbox to see what was "
               "measured, for example “barrel 0.4%, keystone 0.2°”."))
    s.append(h2("Fix Lens Falloff", "ch9-fall"))
    s.append(P("Most macro lenses are a little darker in the corners (vignetting). On a negative, that becomes "
               "bright, tinted corners and edges in the positive. Lightroom removes it with a lens profile before "
               "Negative Lab Pro sees the file; here, <b>Fix Lens Falloff</b> (on by default) learns the falloff "
               "from your own thin negatives. It needs at least two frames, is remembered for that camera's scan "
               "size, and is applied to previews and full-resolution exports. Untick it to compare."))

    # ------------------------------------------------------------ 10 rolls
    s += chapter(10, "Working with Whole Rolls", "ch10")
    s.append(P("Frames from one roll, shot in the same light, should match. These tools make that happen "
               "without adjusting each frame by hand.", "lead"))
    s.append(h2("Roll Analysis", "ch10-roll"))
    s.append(P("With <b>Roll Analysis</b> ticked, the film base, density range and colour balance are read once "
               "from the whole roll instead of from each frame alone. A roll is the scans in one folder with the "
               "same film type. Auto Exposure still evens out brightness frame by frame (turn it off for one "
               "exposure across the roll), and your own C / M / Y and Density changes stay on the frame you made "
               "them on."))
    s.append(P("Use it for rolls shot in consistent light. For a roll that mixes daylight, tungsten and flash, "
               "per-frame analysis (Roll Analysis off) usually gets each frame closer on its own."))
    s.append(h2("Pick Film Base", "ch10-base"))
    s.append(P("The film base (the clear, orange film with no image on it) is what the inversion measures "
               "everything against. Normally it's estimated from the brightest part of each frame. For the "
               "exact value, click <b>Pick Film Base</b> (" + K("O") + "): the whole uncropped negative is shown, "
               "and you click the clear film between frames or along the sprocket edge. Clicks on the picture or "
               "the holder are refused, so a mistake can't ruin the reading. " + K("Shift+O") + " goes back to "
               "automatic."))
    s += tip("Pick the base on one frame of a roll with Roll Analysis on, and the whole roll uses it. This is the "
             "single most effective fix for a roll whose colours drift.")
    s.append(h2("Copy and Paste Settings", "ch10-paste"))
    s.append(P("Get one frame right, click <b>Copy Settings</b> (" + K("Cmd/Ctrl+Shift+C") + "), then <b>Paste "
               "Settings</b> (" + K("Cmd/Ctrl+Shift+V") + "). You choose what goes across and where:"))
    s += side_by_side(
        table([
            ["Option", "What is pasted"],
            ["Tone", "Contrast, Density, Saturation / Tone"],
            ["Look", "Standard / Frontier / Soft"],
            ["Colour adjustments", "Your C / M / Y trims, added on top of each image's own Auto WB"],
            ["Lock colour to this frame", "This frame's film reading and white balance for all of them"],
            ["Film type", "Color negative / B&amp;W / Slide"],
            ["Rotation, flip &amp; straighten", "Quarter turns, mirror and angle"],
            ["Dust removal level", "The automatic dust setting (not hand-healed spots)"],
            ["Crop", "The same crop box on every image"],
        ], [0.42, 0.58], total=TEXT_W * 0.64 - 14),
        [img_flow(I + "paste.jpg", TEXT_W * 0.33)], split=0.64)
    s.append(P("Under <b>Paste to</b>, pick <b>Selected images</b> or <b>All other images</b>. The dialog remembers "
               "your choices, and the whole paste is one undo step."))
    s.append(h2("Lock colour to this frame", "ch10-lock"))
    s.append(P("<b>Lock colour to this frame</b> (in the Paste dialog) gives every target image this frame's film "
               "reading and white balance, rather than adding trims to their own. It's the strongest way to make a "
               "roll match, for frames shot in the same light; the title of a locked frame says which frame it's "
               "locked to. Recalc or Reset Settings on a frame releases its lock."))

    # ------------------------------------------------------------ 11 dust
    s += chapter(11, "Dust and Spots", "ch11")
    s.append(h2("Spot Heal", "ch11-heal"))
    s += bullets([
        "Click <b>Spot Heal</b> or press " + K("P") + ", then click on dust or a scratch. It's replaced with matching "
        "texture from nearby, grain included.",
        "Scroll to change the brush size. Right-click or Alt-click a healed spot to remove it.",
        "Zoom in (chapter 12) for small specks; healing works at any zoom level.",
        "Spots follow the frame through rotation, straightening and re-cropping, and are applied at full "
        "resolution when you export.",
        "Press " + K("P") + " again to leave Spot Heal.",
    ])
    s.append(h2("Automatic dust filter", "ch11-auto"))
    s.append(P("The <b>Dust</b> menu removes specks automatically on the selected images:"))
    s += table([
        ["Level", "Effect"],
        ["Off", "Default. Nothing is removed automatically."],
        ["Low", "Removes only opaque specks, the dark dust on the negative that prints as white dots. Safe "
         "for most frames."],
        ["Medium", "Catches fainter dust too, but can remove small real highlights."],
        ["High", "The most aggressive. Check catchlights in eyes, string lights and stars before exporting."],
    ], [0.18, 0.82])
    s += tip("A blower and a clean holder still beat any filter. Use Low on a whole roll, then Spot Heal what's "
             "left.", "NOTE")

    # ------------------------------------------------------------ 12 viewing
    s += chapter(12, "Viewing: Zoom, Panels and Themes", "ch12")
    s.append(h2("Zoom", "ch12-zoom"))
    s += side_by_side(
        [P("Click the image to zoom to 3×, double-click for 10× (about 1:1 on a 50-megapixel scan) and "
           "triple-click for 16×, each centred where you click. Drag to pan. Click once more to fit the "
           "whole frame again."),
         P(K("Z") + " cycles through the zoom levels and " + K("0") + " or " + K("Esc") + " fits. Zoomed views "
           "are drawn from the full-resolution scan, which loads in the background the first time you zoom; "
           "the status bar says so while it loads, and the view sharpens a moment later."),
         P("Use zoom to check focus on the grain, judge dust, and place heal spots precisely.")],
        [img_flow(I + "zoom.jpg", TEXT_W * 0.36)], split=0.62)
    s.append(h2("Panels", "ch12-panels"))
    s.append(P("The thin arrow strips beside the picture fold away the thumbnails and the controls. "
               + K("Tab") + " toggles both, " + K("F7") + " the thumbnails and " + K("F8") + " the controls. "
               "The controls panel's state is remembered."))
    s.append(h2("Themes", "ch12-themes"))
    s.append(P("<b>THEME</b> in the top bar swaps the accent colour of the top bar, selections and buttons: "
               "Rensselaer Red (the default), Safelight, Cobalt, Teal, Forest, Amber, Violet, Magenta or Graphite. "
               "Your choice is remembered."))

    # ------------------------------------------------------------ 13 watch
    s += chapter(13, "Watch Folder: Tethered Scanning", "ch13")
    s.append(P("Watch Folder opens each new scan as your tethering software saves it, so you see the converted "
               "positive a second or two after pressing the shutter. It works with any app that saves into a "
               "folder: EOS Utility, Lightroom or Capture One tethering, Sony Imaging Edge, gphoto2 and others.",
               "lead"))
    s.append(h2("Setting it up", "ch13-setup"))
    s += steps([
        "In your tethering app, set where captures are saved. In Canon's EOS Utility, open Remote Shooting, then "
        "<b>Preferences › Destination Folder</b>. An empty folder per roll keeps things tidy.",
        "In Negative Converter, click <b>Watch Folder…</b> (" + K("Cmd/Ctrl+Shift+O") + ") and choose the same "
        "folder.",
        "If the folder already has scans in it (resuming a roll), tick <b>Also open the N scans already in it</b>.",
        "Optionally tick <b>Export each frame when it's ready</b> and choose the export sizes and folder.",
        "Click <b>Start Watching</b> and shoot. <b>WATCHING</b> and the folder name show in the top bar, and the "
        "button becomes <b>Stop Watching</b>.",
    ])
    s += fig(I + "watch.jpg", "Figure 13.1 — The Watch Folder dialog.", width=0.62)
    s += fig(I + "watchbar.jpg", "Figure 13.2 — The top bar while watching, with auto-export on.", width=0.62)
    s.append(h2("What happens as scans arrive", "ch13-how"))
    s += bullets([
        "<b>Files are opened only when complete.</b> A scan counts once its size has stopped changing for a moment "
        "and it can be read, so a half-written raw never loads.",
        "<b>The newest frame is shown</b> so you can check focus, framing and exposure before the next shot. If "
        "you're looking at an earlier frame, or are in the middle of a crop, heal or film-base pick, you're left "
        "where you are.",
        "<b>Only the right files are picked up.</b> Raw files in subfolders count too (for apps that save into "
        "dated folders, up to two levels deep). With RAW+JPEG, only the raw opens. Hidden and temporary files "
        "are ignored. Other images are only taken from the watched folder itself, so your exports, which go into "
        "a new subfolder, never come back in as new scans.",
        "<b>Roll corrections firm up as frames arrive.</b> Fix Distortion, frame-size matching and Roll "
        "Analysis keep learning, and earlier frames follow. Your own edits are never changed.",
        "<b>If the folder disappears</b> (an unplugged drive), the app keeps watching for it to come back.",
    ])
    s.append(h2("Auto-export", "ch13-auto"))
    s.append(P("With auto-export on, each frame is exported as soon as its corrections settle: nothing is "
               "loading and the frame hasn't changed for a couple of seconds. If a frame changes later, because "
               "the roll's colour firms up or you edit it, it's exported again into the same file. Those "
               "re-exports wait for a pause of about 20 seconds between scans, so they never slow you down "
               "while shooting."))
    s += tip("Stopping the watch also stops auto-export. Earlier frames may not have the roll's final colour "
             "if you stop before a pause, so run <b>Export All</b> as the final step for a finished roll.", "NOTE")

    # ------------------------------------------------------------ 14 export
    s += chapter(14, "Exporting", "ch14")
    s.append(P("<b>Export Selection</b> (" + K("Cmd/Ctrl+E") + ") exports the selected thumbnails (or the current "
               "image); <b>Export All</b> (" + K("Cmd/Ctrl+Shift+E") + ") exports every image not marked SKIP. "
               "Both open the export dialog.", "lead"))
    s += side_by_side(
        [P("<b>Size.</b> Click one or more of the three sizes:"),
         *bullets([
             "<b>Standard:</b> 12 MP JPEG at quality 85. For sharing, the web, and a lab's everyday orders.",
             "<b>Large:</b> 24 MP JPEG at quality 92. For prints.",
             "<b>Full res:</b> the full scan, as a JPEG at quality 92 or a 16-bit TIFF for further editing. "
             "Choose with <b>Full res as</b>.",
         ]),
         P("Pick several and each goes into its own subfolder (Standard, Large, Full res). The scan is decoded "
           "and converted once for all of them, so three sizes take about as long as one."),
         P("<b>Save in</b> and <b>New folder</b> choose where. Every export goes into a new folder (by default "
           "“Converted YYYY-MM-DD HHMM” next to your scans) that never overwrites an existing one."),
         P("<b>Film stock, Camera, Photographer</b> are written into every file's EXIF, with the sRGB colour "
           "profile and the scan's date. They're remembered between exports.")],
        [img_flow(I + "export_multi.jpg", TEXT_W * 0.42)], split=0.56)
    s.append(h2("File sizes", "ch14-sizes"))
    s.append(P("Measured on two 35 mm camera scans of about 44 megapixels (5214 × 8544 pixels). Grainy, "
               "detailed frames are at the top of each range."))
    s += table([
        ["Size", "Pixels", "Per frame", "36-exposure roll"],
        ["Standard (12 MP, q85)", "2706 × 4434", "4 – 5 MB", "about 150 – 200 MB"],
        ["Large (24 MP, q92)", "3827 × 6271", "16 – 22 MB", "about 0.6 – 0.8 GB"],
        ["Full res JPEG (q92)", "5214 × 8544", "30 – 40 MB", "about 1.1 – 1.4 GB"],
        ["Full res 16-bit TIFF", "5214 × 8544", "about 270 MB", "about 9.5 GB"],
    ], [0.3, 0.22, 0.2, 0.28])
    s.append(h2("Choosing a size", "ch14-choose"))
    s += bullets([
        "<b>Sharing, Instagram, websites:</b> Standard. Those sites recompress everything anyway.",
        "<b>Prints:</b> Large. At 300 dpi, 24 MP prints at about 13 × 21 in, enough for most prints.",
        "<b>Big prints, archiving a best frame, or editing further in Photoshop:</b> Full res, TIFF for editing.",
        "<b>A lab with many customers:</b> Standard for every order and Large for paid print orders, in one pass. "
        "Archive the raw scans and their " + C(".negconv.json") + " files rather than the exports: you can re-export "
        "any roll at any size later without redoing work.",
    ])
    s.append(P("Why two JPEG qualities? From quality 90 up, the app keeps full colour resolution in the JPEG "
               "(4:4:4); below 90, colour is stored at half resolution (4:2:0), as most cameras and websites do. "
               "With film grain, full colour resolution makes files about 60% bigger for a difference you only "
               "see up close, which is why Standard uses 85 and the print sizes use 92."))
    s.append(h2("Speed", "ch14-speed"))
    s.append(P("Each frame is converted in strips across all your processor's cores, and two or three frames "
               "export at once on machines with 4 or 8 cores and more. On a slow 2-core test machine, a full-size "
               "frame took about 5 seconds, so a 36-exposure roll exports in about 3 minutes; a modern desktop is "
               "quicker. When every chosen size is a quarter of the scan or less, RAWs are decoded at half size, "
               "which roughly halves the time. A progress window shows each frame, and <b>Cancel</b> stops "
               "cleanly."))

    # ------------------------------------------------------------ 15 contact sheets
    s += chapter(15, "Contact Sheets", "ch15")
    s.append(P("<b>Contact Sheet…</b> (" + K("Cmd/Ctrl+Shift+P") + ") lays a roll out as numbered frames on "
               "printable pages, like a darkroom contact print. It uses the selected thumbnails if you've "
               "selected several, otherwise every image not marked SKIP.", "lead"))
    s += side_by_side(
        table([
            ["Option", "Choices"],
            ["Title, Details", "A heading and a line such as “Portra 400 · Pentax K1000 · Troy, NY”"],
            ["Format", "PDF, or JPEG (one per page), at 300 dpi"],
            ["Page", "Letter, A4 or Tabloid (11 × 17), portrait or landscape"],
            ["Columns", "3 to 10. The first time, the fewest that fit the roll on one page"],
            ["Background", "Black (like film) or white (saves ink)"],
            ["Labels", "Frame numbers and / or file names"],
            ["Save in", "Folder for the sheet; it can open when done"],
        ], [0.3, 0.7], total=TEXT_W * 0.64 - 14),
        [img_flow(I + "sheet_out.jpg", TEXT_W * 0.34)], split=0.64)
    s.append(P("The sheet uses each frame exactly as it looks in the app, crop and adjustments included, and "
               "skipped frames are left out."))
    return s
