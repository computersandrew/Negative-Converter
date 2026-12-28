"""Retake the manual's screenshots from the current app.

    python docs/manual/screenshots.py <folder of scans>

Opens the app off-screen at 2x resolution on a copy of the scans (a 35 mm roll of
about 10 colour negatives works best; frame 2 is the hero shot, frame 5 the
before/after, frame 6 the crop and B&W shots), grabs each view and dialog, and
writes the processed images to docs/manual/img/. Needs PySide6 and the app's
other requirements, plus Pillow.

The numbered markers on the window tour (TOUR_MARKS below) are placed for the
current layout. If the window's layout changes, check img/tour.jpg and move them."""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
IMG = HERE / "img"
ROLL_NAME = "Roll 14 - Gold 200"
SHOWN_HOME = "/Users/photoclub"          # the home folder shown in dialogs
DETAILS = "Kodak Gold 200 · Pentax K1000 · Troy, NY"

if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
    sys.exit(__doc__)
SRC = sys.argv[1]
WORK = Path(tempfile.mkdtemp(prefix="ncmanual-"))
HOME = WORK / "photoclub"
SCANS = HOME / "Pictures" / "Scans" / ROLL_NAME
TETHER = HOME / "Pictures" / "EOS Tether"
SHOTS = WORK / "shots"
for d in (SCANS, TETHER, SHOTS):
    d.mkdir(parents=True)
for f in sorted(os.listdir(SRC)):
    if not f.startswith(".") and not f.endswith(".negconv.json") and os.path.isfile(os.path.join(SRC, f)):
        shutil.copy(os.path.join(SRC, f), SCANS)

# a big virtual screen (so dialogs lay out as on a real display), drawn at 2x
os.environ["QT_QPA_PLATFORM"] = f"offscreen:configfile={HERE / 'screen.json'}"
os.environ["QT_SCALE_FACTOR"] = "2"
os.environ["HOME"] = str(HOME)                       # fresh settings and cache
sys.path.insert(0, str(REPO))
import negconvert as nc  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402
from PySide6.QtCore import QItemSelectionModel, QSettings  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

app = QApplication(sys.argv)
app.setOrganizationName(nc.ORG_NAME)
app.setApplicationName(nc.APP_NAME)
font = app.font()
font.setFamilies(nc.FONT_STACK)
font.setPixelSize(13)
app.setFont(font)
app.setStyleSheet(nc.build_style().replace("__ARROW__", nc._arrow_image()))


def pump(sec):
    t = time.time()
    while time.time() - t < sec:
        app.processEvents()
        time.sleep(0.02)


NAME, PREP, ACCEPT = ["dlg"], [None], [False]


def fake_exec(self):
    """Show a dialog, let PREP set it up, grab it, and cancel (or accept a
    Watch Folder dialog when ACCEPT is set)."""
    self.show()
    if not isinstance(self, QMessageBox):
        self.adjustSize()
    if PREP[0]:
        PREP[0](self)
    pump(0.8)
    self.grab().save(str(SHOTS / (NAME[0] + ".png")))
    self.hide()
    if ACCEPT[0] and isinstance(self, nc.WatchDialog):
        ACCEPT[0] = False
        self.auto.setChecked(True)           # shown unticked, but turn auto-export on for the top bar
        QDialog.accept(self)
        self.folder = str(TETHER)
        return QDialog.DialogCode.Accepted
    return QDialog.DialogCode.Rejected


QDialog.exec = fake_exec
QMessageBox.exec = fake_exec


def dialog(name, fn, prep=None):
    NAME[0], PREP[0] = name, prep
    fn()
    pump(0.3)


st = QSettings(nc.ORG_NAME, nc.APP_NAME)
st.setValue("exp_film", "Kodak Gold 200")
st.setValue("exp_camera", "Pentax K1000")
w = nc.MainWindow()
w.resize(1440, 1180)
w.show()
pump(0.5)
w.add_files(sorted(str(p) for p in SCANS.iterdir()))
t = time.time()
while (w.loaders or not all(f.ready for f in w.frames)) and time.time() - t < 600:
    pump(0.3)
pump(3)
print(f"{len(w.frames)} scans loaded")


def sel(i):
    w.thumbs.setCurrentRow(min(i, len(w.frames) - 1), QItemSelectionModel.SelectionFlag.ClearAndSelect)
    pump(1.5)


def shot(name, wait=1.0):
    pump(wait)
    w.grab().save(str(SHOTS / (name + ".png")))


sel(1); shot("main")
w.toggle_clipping(); shot("clipping"); w.toggle_clipping()
sel(5); w.toggle_crop(); pump(1); shot("crop"); w.cancel_crop()
sel(4)
f = w.current()
f.params.contrast, f.params.density = 1.35, 1.1
w.schedule_refresh(); w.toggle_split(True); shot("split", 2); w.toggle_split(False)
f.params.contrast, f.params.density = 1.0, 1.0
w.schedule_refresh()
sel(1); w.cycle_zoom(); shot("zoom", 15); w.cycle_zoom(); w.cycle_zoom(); pump(1)
sel(5); w.set_mode_key(1); shot("bw", 2); w.set_mode_key(0); pump(1)
sel(1)
dialog("export_multi", w.export_all,
       lambda d: ([b.setChecked(True) for b in d.tier_btns.values()], d.full_tif.setChecked(True),
                  d.parent_dir.setText(f"{SHOWN_HOME}/Pictures/Scans/{ROLL_NAME}")))
w.copy_settings(); sel(2)
dialog("paste", w.paste_settings)
sel(1)
for r in (2, 3):
    w.thumbs.item(r).setSelected(True)
pump(0.5)
dialog("delete", w.delete_images)          # the confirmation only: it's grabbed and cancelled
sel(1)
ACCEPT[0] = True


def watch_prep(d):
    d.path.setText(f"{SHOWN_HOME}/Pictures/EOS Tether")
    d._count()
    d.auto.setChecked(False)


def auto_export(self):                     # the auto-export size dialog: Standard, accepted
    [b.setChecked(k == "standard") for k, b in self.tier_btns.items()]
    QDialog.accept(self)
    self.dest = str(TETHER / "Converted")
    return QDialog.DialogCode.Accepted


nc.ExportDialog.exec = auto_export
dialog("watch", w.toggle_watch, watch_prep)
pump(1)
w.grab().save(str(SHOTS / "watching.png"))
w.stop_watch()
opts = dict(title=ROLL_NAME, subtitle=DETAILS, cols=5, page="letter", landscape=False, background="black",
            labels=True, names=True, fmt="jpg", accent=nc.accent())
nc.make_contact_sheet([x for x in w.frames if x.ready], str(SHOTS / "sheet_out"), opts)
w.close()

# ------------------------------------------------------------------ process
S = SHOTS


def jpg(name, src, box=None, width=None, q=88):
    im = Image.open(S / src).convert("RGB")
    if box:
        im = im.crop(box)
    if width and im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    im.save(IMG / (name + ".jpg"), quality=q)


for n in ("clipping", "split", "bw"):
    jpg(n, n + ".png", width=1800)
jpg("crop", "crop.png", box=(860, 160, 2080, 2290), width=1000)
jpg("zoom", "zoom.png", box=(860, 160, 2080, 2290), width=1000)
jpg("hist", "main.png", box=(1540, 180, 2060, 340))
jpg("watchbar", "watching.png", box=(1400, 0, 2880, 92), q=90)
for n in ("export_multi", "watch", "paste", "delete"):
    jpg(n, n + ".png", q=90)
sheet = sorted(S.glob("sheet_out*.jpg"))[0]
Image.open(sheet).resize((1275, 1650), Image.LANCZOS).save(IMG / "sheet_out.jpg", quality=86)

# the window tour: numbered markers (positions in the 2x window grab)
TOUR_MARKS = [(1, (830, 46)), (2, (935, 134)), (3, (395, 1110)), (4, (1345, 262)), (5, (1560, 372)),
              (6, (1180, 620)), (7, (848, 2255)), (8, (2075, 378)), (9, (2075, 672)), (10, (2075, 992)),
              (11, (2075, 1392)), (12, (2075, 1792)), (13, (2075, 2144)), (14, (60, 2338))]
im = Image.open(S / "main.png").convert("RGB")
d = ImageDraw.Draw(im)
try:
    mark_font = ImageFont.truetype("LiberationSans-Bold.ttf", 40)
except OSError:
    mark_font = ImageFont.load_default()
for n, (x, y) in TOUR_MARKS:
    d.rectangle((x - 30, y - 30, x + 30, y + 30), fill=(214, 0, 28), outline=(255, 255, 255), width=4)
    tw = d.textlength(str(n), font=mark_font)
    d.text((x - tw / 2, y - 23), str(n), font=mark_font, fill="white")
im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS).save(IMG / "tour.jpg", quality=88)

# the club logo: with a white ring for the red cover, and plain
src = Image.open(REPO / "logo.png").convert("RGBA")


def logo(px, ring=0.0):
    big = 4 * px
    out = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if ring:
        ImageDraw.Draw(out).ellipse((0, 0, big - 1, big - 1), fill=(255, 255, 255, 255))
        inner = round(big * (1 - 2 * ring))
        out.alpha_composite(src.resize((inner, inner), Image.LANCZOS), ((big - inner) // 2,) * 2)
    else:
        out = src.resize((big, big), Image.LANCZOS)
    return out.resize((px, px), Image.LANCZOS)


logo(900, ring=0.035).save(IMG / "logo_ring.png")
logo(300).save(IMG / "logo_small.png")
shutil.rmtree(WORK, ignore_errors=True)
print(f"Screenshots written to {IMG}")
