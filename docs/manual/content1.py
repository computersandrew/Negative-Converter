from framework import *

I = IMG


def part1():
    s = []
    # ------------------------------------------------------------ 1 welcome
    s += chapter(1, "Welcome", "ch1")
    s.append(P("Negative Converter turns camera scans of film into finished positives. Photograph your "
               "negatives on a light source with a digital camera, drop the files in, and the app removes the "
               "orange mask, balances the colour, crops away the holder and fixes the scanning lens's flaws. "
               "You then adjust each frame the way a lab operator would on a Fuji Frontier, and export "
               "JPEGs or TIFFs ready to share or print.", "lead"))
    s.append(P("It was made for the RPI Photo Club, modelled on Filmomat SmartConvert's workflow, and runs on "
               "macOS, Windows and Linux. It's free and open source (MIT licence) and never changes your "
               "original files (it only removes a scan when you Delete it)."))
    s.append(h2("What it does", "ch1-what"))
    s += bullets([
        "<b>Converts</b> colour negatives, black &amp; white negatives and slides from RAW files (Canon CR2/CR3, "
        "Nikon NEF, Sony ARW, Fujifilm RAF, Panasonic RW2, Olympus ORF, Pentax PEF, DNG and more), TIFF, JPEG "
        "and PNG.",
        "<b>Does the tedious parts automatically:</b> crop, colour balance, exposure, straightening, lens "
        "vignetting and lens distortion, frame by frame or across a whole roll.",
        "<b>Gives you lab-style controls:</b> Contrast, Density, Saturation, C / M / Y filtration and three print "
        "looks, each on a key you can hold down, or a value you can type.",
        "<b>Handles volume:</b> copy settings across a roll, scan tethered with Watch Folder, export several "
        "sizes in one pass, and print contact sheets.",
        "<b>Remembers everything:</b> edits are saved next to each scan, so you can pick up where you left off.",
    ])
    s.append(h2("What you need", "ch1-need"))
    s += bullets([
        "A Mac with Apple Silicon running a recent version of macOS, a PC with 64-bit Windows 10 or 11, or a "
        "64-bit Linux distribution. Intel Macs can run it by building from source (see chapter 2).",
        "Scans of your film made with a digital camera, ideally in RAW. A flatbed or dedicated film scanner's "
        "TIFF output works too.",
        "About 300 MB of memory per frame while exporting full-size images, so 8 GB of RAM or more is "
        "comfortable for big rolls.",
    ])
    s.append(h2("How this manual is organised", "ch1-org"))
    s.append(P("Chapters 2 to 5 get you set up and through your first roll. Chapters 6 to 15 explain every "
               "control in detail. Chapters 16 to 19 are reference: keyboard shortcuts, how the conversion "
               "works, where files are kept, and troubleshooting."))
    s.append(P(f"Keys are shown like this: {K('C')}. Where a shortcut uses the Command key on a Mac and Ctrl on "
               f"Windows and Linux, it's written {K('Cmd/Ctrl+E')}. Buttons and other on-screen controls are "
               f"in <b>bold</b>. In the app, {K('H')} lists every shortcut and {K('I')} opens the About box."))

    # ------------------------------------------------------------ 2 installing
    s += chapter(2, "Installing and Updating", "ch2")
    s.append(P("Download the installer for your system from the Releases page: "
               "<b>github.com/computersandrew/Negative-Converter/releases/latest</b>. You don't need a GitHub "
               "account. Every release has the same five files:", "lead"))
    s += table([
        ["System", "File", "Installs to"],
        ["Windows 10 / 11", C(f"NegativeConverter-{VERSION}-Windows-Setup.exe", 7.6),
         "Program Files, or just for you (no admin password needed)"],
        ["macOS (Apple Silicon)", C(f"NegativeConverter-{VERSION}-macOS-arm64.pkg", 7.6), "/Applications"],
        ["Linux, any distro", C(f"NegativeConverter-{VERSION}-Linux-x86_64.AppImage", 7.6), "Wherever you keep it"],
        ["Ubuntu, Debian, Mint, Pop!_OS", C(f"negative-converter_{VERSION}_amd64.deb", 7.6), "/opt/negative-converter"],
        ["Fedora, RHEL, openSUSE", C(f"negative-converter-{VERSION}-1.x86_64.rpm", 7.6), "/opt/negative-converter"],
    ], [0.25, 0.47, 0.28])
    s.append(h2("Windows", "ch2-win"))
    s += steps([
        "Run the Setup file. Because the installer isn't code-signed, Windows SmartScreen may say it "
        "protected your PC: click <b>More info</b>, then <b>Run anyway</b>.",
        "Read and accept the licence agreement, choose where to install and whether to add a desktop icon, "
        "then click <b>Install</b>.",
        "Tick <b>Launch</b> on the last page, or open Negative Converter from the Start menu.",
    ])
    s.append(P("The Start menu also gets entries for the licence and the uninstaller, and the app appears in "
               "<b>Settings › Apps</b> like any other program."))
    s.append(h2("macOS", "ch2-mac"))
    s += steps([
        "Double-click the .pkg. The first time, macOS says it “could not verify” the installer because "
        "it isn't signed with a paid Apple Developer ID. Click <b>Done</b> (not Move to Trash).",
        "Open <b>System Settings › Privacy &amp; Security</b>, scroll down to <b>Security</b> and click "
        "<b>Open Anyway</b> next to the message about the installer. This button appears for about an hour "
        "after the warning.",
        "The installer opens. Click through the introduction, <b>Agree</b> to the licence, and install.",
        "Open Negative Converter from Applications. The very first launch can take a little while because "
        "macOS checks the whole app once; after that it starts quickly.",
    ])
    s.append(P("Prefer the Terminal? This removes the quarantine flag so the installer opens normally:"))
    s.append(P(esc("xattr -d com.apple.quarantine ~/Downloads/NegativeConverter-*.pkg"), "code"))
    s.append(P("The Mac installer from GitHub is for Apple Silicon (M1 and later). For an Intel Mac, build "
               "it yourself by running " + C("./build_mac.sh") + " from the source code on that Mac."))
    s.append(h2("Linux", "ch2-linux"))
    s += bullets([
        "<b>AppImage:</b> mark it executable (right-click › Properties › Allow executing as program, or "
        + C("chmod +x NegativeConverter-*.AppImage") + ") and double-click it. Nothing else is installed.",
        "<b>.deb:</b> " + C("sudo apt install ./negative-converter_*_amd64.deb"),
        "<b>.rpm:</b> " + C("sudo dnf install ./negative-converter-*.x86_64.rpm"),
    ])
    s.append(P("The .deb and .rpm add Negative Converter to your app menu. Linux packages have no install "
               "wizard, so the licence agreement appears the first time you start the app instead. The "
               "interface uses Helvetica if it's installed, or its look-alikes Nimbus Sans or Liberation Sans."))
    s.append(h2("Checking a download", "ch2-sha"))
    s.append(P("Each release lists the SHA-256 checksum of every file in its notes and in an attached "
               + C("SHA256SUMS.txt") + ". Comparing them confirms your download is exactly the file GitHub "
               "built. Optional, but worth doing if you got the installer from anywhere other than the "
               "Releases page. On a Mac or Linux, run " + C("shasum -a 256 <file>") + "; in Windows PowerShell, "
               + C("Get-FileHash <file>") + " (it prints capital letters, which is fine)."))
    s.append(h2("Updates", "ch2-upd"))
    s.append(P("At most once a day, the app asks GitHub whether a newer release exists. It sends nothing about "
               "you or your photos. When there is one, an <b>UPDATE</b> button appears in the top bar with "
               "the release notes, a <b>Download</b> link and <b>Skip This Version</b>. Download and run the new "
               "installer; it installs over the old version and keeps your settings and edits."))
    s.append(P("<b>ABOUT</b> has a <b>Check for Updates</b> button and a switch to turn the daily check off. "
               "The update check was added in 1.3.5, so anyone on an older version needs to download the latest "
               "release once by hand."))
    s.append(h2("Uninstalling", "ch2-uninst"))
    s += bullets([
        "<b>Any system:</b> ABOUT › <b>Uninstall…</b> opens the right uninstaller (on Linux it shows the remove "
        "command).",
        "<b>Mac:</b> also Applications › Utilities › <b>Uninstall Negative Converter</b>. It quits the app, "
        "removes it (asking for your password) and offers to remove your settings and cache.",
        "<b>Windows:</b> Settings › Apps, or the Start-menu uninstaller. It asks whether to remove settings, "
        "saved-edit backups and the preview cache too.",
        "<b>Linux:</b> delete the AppImage, or " + C("sudo apt remove negative-converter") + " / "
        + C("sudo dnf remove negative-converter") + ".",
    ])
    s.append(P("Uninstalling never touches your photos or the " + C(".negconv.json") + " edit files next to them."))
    s.append(h2("Running from source", "ch2-src"))
    s.append(P("With Python 3.10 or newer installed, you can run the app straight from the source code on any "
               "system:"))
    s.append(P("pip install -r requirements.txt<br/>python negconvert.py", "code"))

    # ------------------------------------------------------------ 3 scanning
    s += chapter(3, "Scanning Your Negatives", "ch3")
    s.append(P("The app can only work with what the camera captured. A few habits at the copy stand make "
               "the conversion cleaner and save adjusting later.", "lead"))
    s.append(h2("Set up the camera", "ch3-cam"))
    s += bullets([
        "<b>Shoot RAW.</b> RAW keeps every bit of each colour layer's density, which the inversion relies on. "
        "JPEGs from the camera work, but the shadows of the negative (the highlights of the print) lose detail.",
        "<b>Set a custom white balance on the bare light source,</b> with no film in place, and keep it for the "
        "whole session. The app develops RAWs with the camera's white balance, so a fixed setting gives frames "
        "that match from the start.",
        "<b>Expose so the clear film is bright but not clipped.</b> Check the camera's histogram on the gap "
        "between frames: it should sit near the right edge without piling up against it. Use the same "
        "exposure for the whole roll.",
        "<b>Use manual focus on the grain,</b> with the lens stopped down a little (around f/5.6 to f/8 on most "
        "macro lenses) for edge-to-edge sharpness.",
    ])
    s.append(h2("Frame the negative", "ch3-frame"))
    s += bullets([
        "<b>Leave a little border</b> of holder, film rebate or the clear gap between frames around the picture. "
        "Auto Crop finds the picture's edges from that border, and Pick Film Base needs some clear film to click on.",
        "<b>Keep the camera square to the film.</b> Small tilts are fine: <b>Fix Distortion</b> learns and removes "
        "keystone and lens distortion. But the less there is, the less the corrected frame has to be cropped.",
        "<b>Keep the setup fixed for a roll.</b> Lens falloff and distortion are learned from the roll itself and "
        "remembered for that camera's scan size, so a setup that doesn't move gives the best corrections.",
        "<b>Scan each roll into its own folder.</b> The app treats the scans in one folder with the same film "
        "type as one roll for Roll Analysis, distortion and frame size.",
    ])
    s += tip("Scanning tethered? Point your camera software at an empty folder and use Watch Folder "
             "(chapter 13): each scan appears in the app a second or two after you press the shutter, so you "
             "can check focus and framing before moving to the next frame.")

    # ------------------------------------------------------------ 4 tour
    s += chapter(4, "A Tour of the Window", "ch4")
    s.append(P("Everything happens in one window. The numbers below match the picture.", "lead"))
    s += fig(I + "tour.jpg", "Figure 4.1 — The main window with a colour negative open.")
    s += table([
        ["", "Area", "What it's for"],
        ["1", "Top bar", "Shows the number of images, <b>WATCHING</b> while a folder is watched, an <b>UPDATE</b> "
         "button when a new version is out, <b>THEME</b> (accent colour) and <b>ABOUT</b>."],
        ["2", "Film type tabs", "<b>Color Negative</b>, <b>Black &amp; White</b> or <b>Slide</b> for the selected "
         "images, and for any you add next. On the right, a hint for the current type."],
        ["3", "Thumbnails", "Every image in the session. Click to open one; Shift-click or Cmd/Ctrl-click to select "
         "several. Skipped frames are marked SKIP."],
        ["4", "Title", "Position in the session and the file name, plus notes such as “colour locked to”."],
        ["5", "Histogram", "RGB histogram of the converted image, with clipping warnings in its corners."],
        ["6", "Image", "The converted frame. Click to zoom; drag to pan."],
        ["7", "Edit Crop, Before / After", "Draw or adjust the crop; compare with and without your edits."],
        ["8", "Image buttons", "Add, Clear, Skip, Watch Folder, Reset Settings, Reset All, Copy and Paste "
         "Settings, Delete."],
        ["9", "Rotation", "Rotate left / right, mirror, Auto Level, and the Straighten slider."],
        ["10", "Tone", "Contrast, Density and Saturation sliders (Tone in black &amp; white), and the Look menu."],
        ["11", "Colour", "Cyan / Magenta / Yellow sliders, Auto WB, Recalc and Reset WB."],
        ["12", "Options", "Auto Crop, Auto Exposure, Fix Lens Falloff, Fix Distortion, Dust, Spot Heal, Roll "
         "Analysis, Pick Film Base and Show Thumbnails."],
        ["13", "Navigate &amp; export", "Previous / Next, Export Selection, Export All and Contact Sheet. These stay "
         "pinned at the bottom; the controls above scroll on small screens."],
        ["14", "Status bar", "Confirms what just happened (“Reset 3 images”, “Auto-exported…”) "
         "and gives hints for the current tool."],
    ], [0.06, 0.24, 0.70], first_bold=False)
    s.append(P("The thin strips with small arrows on either side of the image fold away the thumbnails (left) "
               "and the controls (right) to give the picture more room. " + K("Tab") + " hides or shows both, "
               + K("F7") + " the thumbnails and " + K("F8") + " the controls."))

    # ------------------------------------------------------------ 5 quick start
    s += chapter(5, "Quick Start: Your First Roll", "ch5")
    s.append(P("This is the whole job from scans to finished files. Most rolls need nothing more.", "lead"))
    s += steps([
        "<b>Add your scans.</b> Drag the roll's folder onto the window, or click <b>Add Images</b> "
        f"({K('Cmd/Ctrl+O')}). Thumbnails appear as the files load, four at a time.",
        "<b>Choose the film type</b> with the tabs if this isn't a colour negative roll: <b>Black &amp; White</b> "
        f"({K('2')}) or <b>Slide</b> ({K('3')}). Select all thumbnails first ({K('Cmd/Ctrl+A')}) so the whole roll "
        "switches.",
        "<b>Let the automatic steps finish.</b> Each frame is inverted, colour-balanced, exposed, cropped and "
        "corrected for lens falloff and distortion. Distortion correction redoes the roll in the background "
        "once it has learned your setup; the status bar says when.",
        "<b>For matching colour across the roll,</b> tick <b>Roll Analysis</b>. Frames shot in the same light then "
        "share one film reading and colour balance.",
        f"<b>Go through the frames</b> with {K('Space')} (next) and {K('Shift+Space')} (previous). Adjust any "
        f"that need it: {K('W')}/{K('S')} for density, {K('Q')}/{K('A')} for contrast, {K('C')} {K('M')} {K('Y')} "
        "(with Shift for less) for colour. Hold a key to keep adjusting.",
        f"<b>Fix crops</b> where needed with <b>Edit Crop</b> ({K('Return')}), and press {K('X')} to skip any "
        "frame you don't want exported.",
        f"<b>Export.</b> Click <b>Export All</b> ({K('Cmd/Ctrl+Shift+E')}), pick a size (Standard, Large or Full "
        "res), and click <b>Export</b>. The files go into a new folder next to your scans.",
    ])
    s += tip("Your edits are saved automatically as you work. You can quit at any point and reopen the same "
             "scans later; every frame comes back exactly as you left it.")
    s.append(h2("A few habits that help", "ch5-habits"))
    s += bullets([
        "Fix one representative frame first, then <b>Copy Settings</b> and <b>Paste Settings</b> onto the rest of "
        "the roll (chapter 10).",
        f"Hold {K('\\')} to check what your edits did, or press {K('V')} for a split before/after view.",
        f"If a frame's colour looks wrong after a big crop change, press {K('N')} (<b>Recalc</b>) to re-read it "
        "from the new crop.",
        "Don't chase perfection on the screen if it isn't calibrated: a consistent roll matters more than any "
        "single frame.",
    ])

    # ------------------------------------------------------------ 6 images
    s += chapter(6, "Images, Saving and Undo", "ch6")
    s.append(h2("Adding images", "ch6-add"))
    s.append(P("Click <b>Add Images</b> (" + K("Cmd/Ctrl+O") + ") or drag files or whole folders onto the window. "
               "Dropping a folder adds every supported file in it. Supported files: RAW from almost any camera "
               "(through LibRaw, including CR2, CR3, NEF, ARW, RW2, DNG, RAF, ORF and PEF), TIFF, JPEG and PNG."))
    s.append(P("Previews are worked on a copy about 1800 pixels across, which keeps adjusting instant. "
               "Zooming and exporting always go back to the full-resolution file. Decoded previews are cached "
               "(up to 2 GB, oldest dropped first), so reopening a roll you've worked on recently is near-instant."))
    s.append(h2("Selecting and moving around", "ch6-sel"))
    s += bullets([
        "Click a thumbnail to open it. " + K("Space") + " / " + K("Page Down") + " goes to the next image and "
        + K("Shift+Space") + " / " + K("Page Up") + " to the previous one; so do <b>Next Image</b> and "
        "<b>Previous Image</b>.",
        "Shift-click selects a range and Cmd/Ctrl-click adds single images; " + K("Cmd/Ctrl+A") + " selects all. "
        "Film type, Look, Dust, Reset Settings, Paste Settings, Export Selection and Contact Sheet all act on "
        "the selected thumbnails.",
        "Untick <b>Show Thumbnails</b> (or press " + K("F7") + ") to hide the strip.",
    ])
    s.append(h2("Skipping frames", "ch6-skip"))
    s.append(P("<b>Skip Image</b> (" + K("X") + ") marks a frame SKIP. Skipped frames stay in the session but are "
               "left out of <b>Export All</b> and contact sheets. Press it again to unskip."))
    s.append(h2("Saved edits", "ch6-saved"))
    s.append(P("Every change is saved as you go in a small file next to the scan, named after it: "
               + C("IMG_0002.CR2.negconv.json") + ". If the scan's folder is read-only (a card, a network share), "
               "the file goes in the app's own data folder instead. When you add the same scans again, all your "
               "edits come back: tone, colour, crop, rotation, straightening, healed spots and film-base picks."))
    s.append(P("Your original scans are never modified; only Delete removes one. To start a roll completely fresh, clear the images, "
               "delete its " + C(".negconv.json") + " files and add the scans again, or use Reset All."))
    s.append(h2("Reset Settings and Reset All", "ch6-reset"))
    s.append(P("<b>Reset Settings</b> puts the current image back to how it first opened: tone, colour, look, "
               "crop, rotation, straightening, dust spots and film-base picks are reset, and the automatic steps "
               "(Auto Crop, Auto WB, Auto Exposure) run again. With several thumbnails selected, the button reads "
               "<b>Reset N Images</b> and resets all of them."))
    s.append(P("<b>Reset All</b> does the same for every image, after asking you to confirm. Both keep each "
               "image's film type and Skip mark, and both are a single step you can undo."))
    s.append(h2("Undo and redo", "ch6-undo"))
    s.append(P("Every adjustment, paste, reset and colour lock can be undone with " + K("Cmd/Ctrl+Z") + " and "
               "redone with " + K("Cmd/Ctrl+Shift+Z") + ". Holding a key down to adjust counts as one step, and "
               "pasting to a whole roll is also one step."))
    s.append(h2("Clear Images", "ch6-clear"))
    s.append(P("<b>Clear Images</b> empties the session. Scans still loading are stopped, and the memory used for "
               "zooming is freed. Nothing is deleted from disk, and your edits are already saved. To remove scans "
               "from their folder, use Delete Image (below)."))
    s.append(h2("Deleting images", "ch6-delete"))
    s.append(P("<b>Delete Image…</b> (" + K("Delete") + " or " + K("Cmd/Ctrl+Backspace") + ") removes the "
               "current scan from its folder, not just from the session. With several thumbnails selected the "
               "button reads <b>Delete N Images…</b> and deletes all of them. Use it for blank frames, "
               "duplicates and test shots."))
    s += fig(I + "delete.jpg", "Figure 6.1 — Deleting three selected images. Cancel is the default button.",
             width=0.56)
    s += bullets([
        "The app always asks first. Pressing Return or Esc in that box cancels.",
        "Files go to the <b>Trash</b> (Mac, Linux) or <b>Recycle Bin</b> (Windows), so you can put them back. "
        "The scan's " + C(".negconv.json") + " edit file goes with it; restore both and your edits come back "
        "when you add the scan again.",
        "If the Trash can't take a file (some network drives and memory cards), you're told and offered "
        "<b>Delete Permanently</b>. That can't be undone, so <b>Keep</b> is the default.",
        "Deleting isn't an undo step: " + K("Cmd/Ctrl+Z") + " won't bring a scan back. Restore it from the Trash "
        "and add it again.",
        "Exported JPEGs and TIFFs aren't touched, and a scan still loading can't be deleted until it has opened.",
        "While typing in a value box, " + K("Delete") + " edits the text as usual.",
    ])

    # ------------------------------------------------------------ 7 film types
    s += chapter(7, "Film Types", "ch7")
    s.append(P("The tabs across the top tell the app what kind of film each scan is. Clicking a tab switches the "
               "selected images and sets the type for images you add next. Settings are kept per frame, so colour "
               "and black &amp; white can sit in the same session.", "lead"))
    s += table([
        ["Tab", "Key", "What changes"],
        ["Color Negative", "1", "Full inversion with the orange mask removed, Auto WB, Saturation and C / M / Y."],
        ["Black &amp; White", "2", "The three colour layers are averaged for cleaner grain. Saturation becomes "
         "<b>Tone</b>, a warm (+) or cool (–) print tone, and C / M / Y are hidden."],
        ["Slide", "3", "No inversion. With neutral settings the slide is reproduced as shot; Auto Crop only treats "
         "the dark mount as border."],
    ], [0.22, 0.08, 0.70])
    s += fig(I + "bw.jpg", "Figure 7.1 — A frame on the Black &amp; White tab: Tone replaces Saturation and "
             "the colour controls are hidden.", width=0.8)

    # ------------------------------------------------------------ 8 tone & colour
    s += chapter(8, "Tone and Colour", "ch8")
    s.append(P("These controls behave like the dials on a lab printer: each one does one thing, they're applied "
               "in a fixed order, and none of them throws image information away until export.", "lead"))
    s.append(h2("Contrast, Density and Saturation", "ch8-cds"))
    s += table([
        ["Control", "Keys", "Range (key step)", "What it does"],
        ["Contrast", K("Q") + " / " + K("A"), "0.40 – 2.50 (0.05)", "Steepens or flattens the image around the "
         "midtones, so mid-grey stays put."],
        ["Density", K("W") + " / " + K("S"), "0.40 – 1.60 (0.05)", "Like printing time on an enlarger: higher "
         "is a darker print, lower a lighter one."],
        ["Saturation", K("E") + " / " + K("D"), "0.00 – 2.00 (0.05)", "Colour intensity. 0 is monochrome."],
        ["Tone (B&amp;W)", K("E") + " / " + K("D"), "–1.00 – +1.00 (0.05)", "Warm (+) or cool (–) "
         "print tone, strongest in the midtones."],
        ["C / M / Y", K("C") + " " + K("M") + " " + K("Y") + "<br/>Shift = less", "0.50 – 2.00 (0.01)",
         "Printer-style filtration (below)."],
    ], [0.15, 0.17, 0.22, 0.46])
    s.append(P("Each control is a <b>slider</b>. Drag the handle, or click anywhere on the track to jump there; "
               "hold " + K("Shift") + " while dragging for five times finer movement. The mark in the middle is the "
               "neutral value (1.00, or 0 for Tone): each half of the track covers its own side of the range, and "
               "the handle stops briefly at the mark on the way past. <b>Double-click</b> a slider to put it back to "
               "neutral. The red bar shows how far, and which way, you've moved from neutral. A whole drag is one "
               "undo step. The keys step by the amount in the table and repeat when held. Every control starts at "
               "neutral except C / M / Y, which start at the values Auto WB chose."))
    s.append(h2("Typing values", "ch8-type"))
    s.append(P("Click the number beside any slider (or the Straighten angle) and type a value. "
               + K("Return") + " or clicking elsewhere applies it, " + K("Esc") + " cancels. A comma works as the "
               "decimal point, and a value outside the range is set to the nearest limit, with a note in the "
               "status bar. While you're typing, letters go into the box rather than triggering shortcuts."))
    s.append(h2("C / M / Y filtration", "ch8-cmy"))
    s.append(P("C, M and Y work like the filtration dials on a colour enlarger. Each slider's track shows its two "
               "colours: drag <b>Cyan</b> right to add cyan (remove red) or left for more red, <b>Magenta</b> right "
               "for magenta or left for green, and <b>Yellow</b> right for yellow or left for blue. The keys "
               "do the same: " + K("C") + ", " + K("M") + " and " + K("Y") + " add, and with Shift they take away. Each is applied as a curve through the midtones of its own colour "
               "layer, so blacks and whites stay neutral while the middle of the image shifts."))
    s += table([
        ["If the picture looks too…", "Slider", "Or press"],
        ["Red", "Cyan → right", K("C")], ["Cyan", "Cyan ← left", K("Shift+C")],
        ["Green", "Magenta → right", K("M")], ["Magenta", "Magenta ← left", K("Shift+M")],
        ["Blue", "Yellow → right", K("Y")], ["Yellow", "Yellow ← left", K("Shift+Y")],
    ], [0.4, 0.35, 0.25], first_bold=False)
    s.append(h2("Auto WB, Recalc and Reset WB", "ch8-wb"))
    s += bullets([
        "<b>Auto WB</b> (" + K("B") + ") lines up the three colour layers' tone curves through the midtones, which "
        "is what makes lab scans look clean. It leaves a little of the film's own character on purpose.",
        "<b>Recalc</b> (" + K("N") + ") re-reads the frame's film base, density range, Auto WB and exposure from "
        "the current crop. Use it after cropping out a holder or a light leak that confused the first reading.",
        "<b>Reset WB</b> sets C / M / Y to a neutral 1.00. For a sunset, a neon sign or any scene dominated by one "
        "colour, Auto WB tries to “correct” the colour that should be there; start from Reset WB and "
        "filter by eye instead.",
    ])
    s.append(h2("Auto Exposure", "ch8-ae"))
    s.append(P("<b>Auto Exposure</b> (on by default) brings thin, under-exposed negatives such as flash shots up "
               "to normal brightness by stretching each frame's density range until its brightest 2% reach a "
               "common level. Well-exposed frames are left nearly alone. Density adjusts from there. Turn it off "
               "when you want one fixed exposure for a whole roll, for example a bracketing test."))
    s.append(h2("Look", "ch8-look"))
    s.append(P("The <b>Look</b> menu chooses the print curve, the final step from your adjustments to the "
               "screen. " + K("L") + " cycles through them. A new Look applies to every selected thumbnail, the "
               "same way the film type and Dust do."))
    s += table([
        ["Look", "Character"],
        ["Standard", "Close to a lab scan or Negative Lab Pro's default. A good neutral starting point."],
        ["Frontier", "Punchier contrast and colour, in the spirit of a Fuji Frontier lab scanner."],
        ["Soft", "Flatter, with lifted blacks: gentle, low-contrast prints and a base for further editing."],
    ], [0.2, 0.8])
    s.append(h2("Histogram and clipping", "ch8-hist"))
    s += side_by_side(
        [P("The RGB histogram beside the title shows the converted image's tones from black (left) to white "
           "(right). The small triangles in its corners turn red when the shadows crush to pure black (left) "
           "or a channel blows out to white (right)."),
         P("Click the histogram, or press " + K("J") + ", to mark clipped areas on the picture: red where "
           "highlights clip, blue where shadows do. Lower Density or Contrast to bring them back.")],
        [img_flow(I + "hist.jpg", TEXT_W * 0.36)], split=0.6)
    s.append(h2("Before and after", "ch8-ba"))
    s.append(P("Hold " + K("\\") + " to see the frame without your edits (tone, colour, look, dust and "
               "healing; the crop and rotation stay). Press " + K("V") + ", or click <b>Before / After</b>, for "
               "a split view with a divider you can drag."))
    cw = (TEXT_W - 14) / 2
    s += side_by_side(
        [img_flow(I + "clipping.jpg", cw), P("Figure 8.1 — Clipping shown on the image (" + K("J") + "): red "
                                            "marks highlights that blow out.", "caption")],
        [img_flow(I + "split.jpg", cw), P("Figure 8.2 — Split before / after view (" + K("V") + "). Drag the "
                                         "divider to compare any part of the frame.", "caption")])
    return s
