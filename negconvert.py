#!/usr/bin/env python3
"""
RPI Photo Club - Negative Converter
A small cross-platform (macOS / Windows / Linux) film-negative converter
in the spirit of Filmomat SmartConvert.

Pipeline (per channel, in log / density space):
    RAW (linear, camera WB)  ->  orient  ->  crop
    -> per-channel levels from the frame's own density range
       (removes the orange mask)
    -> C/M/Y as per-channel midtone curves (Auto WB matches the layers)
    -> density, contrast about a pivot -> print curve -> saturation

Run:  python negconvert.py
Deps: PySide6, numpy, rawpy, tifffile
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime
import sys
import threading
import time
from dataclasses import asdict, dataclass, field, replace

import numpy as np

from PySide6.QtCore import QEvent, QFile, QItemSelectionModel, QMarginsF, QPointF, QRectF, QSettings, QSize, Qt, QThread, QTimer, QUrl, Signal, qVersion
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QImage,
                           QKeySequence, QPainter, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QTextBrowser, QMenu,
                               QButtonGroup, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit,
                               QListView, QListWidget, QListWidgetItem, QRadioButton, QScrollArea, QTabBar,
                               QMainWindow, QMessageBox, QProgressDialog,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget,
                               QAbstractItemView)

try:
    import rawpy
except ImportError:  # app still opens TIFF/JPEG/PNG without it
    rawpy = None
try:
    import tifffile
except ImportError:
    tifffile = None

# --------------------------------------------------------------------------
# Look & feel
# --------------------------------------------------------------------------
APP_NAME = "Negative Converter"
APP_VERSION = "1.4.8"
ORG_NAME = "RPI Photo Club"
RPI_RED = "#D6001C"          # RPI Primary Red
THEMES = [  # name, accent, darker accent (hover/pressed)
    ("Rensselaer Red", "#D6001C", "#B00017"),
    ("Safelight", "#9E1B1B", "#7F1414"),
    ("Cobalt", "#1F5FD6", "#1749AA"),
    ("Teal", "#00897B", "#006E63"),
    ("Forest", "#2E7D32", "#236127"),
    ("Amber", "#C77700", "#A36100"),
    ("Violet", "#6A3FC9", "#5531A6"),
    ("Magenta", "#C2185B", "#9C124A"),
    ("Graphite", "#5F5F5F", "#4A4A4A"),
]
ACCENT = RPI_RED              # current theme accent (painted widgets read this)


def accent():
    return ACCENT
BG = "#161616"               # one solid background everywhere
LINE = "#3A3A3A"
TEXT = "#EDEDED"
MUTED = "#8C8C8C"
# Helvetica first; on Linux the metric-compatible Helvetica clones, then Arial's
FONT_STACK = ["Helvetica Neue", "Helvetica", "Nimbus Sans", "Nimbus Sans L", "TeX Gyre Heros",
              "Liberation Sans", "Arial"]

RAW_EXTS = {".rw2", ".dng", ".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw",
            ".srf", ".sr2", ".raf", ".orf", ".pef", ".srw", ".rwl", ".3fr",
            ".iiq", ".erf", ".kdc", ".dcr", ".mrw", ".x3f", ".mos"}
IMG_EXTS = {".tif", ".tiff", ".jpg", ".jpeg", ".png"}
ALL_EXTS = RAW_EXTS | IMG_EXTS

PREVIEW_MAX = 1800           # longest side of the working preview
THUMB_SRC_MAX = 360
FULL = (0.0, 0.0, 1.0, 1.0)
MODES = [("color", "COLOR NEGATIVE"), ("bw", "BLACK & WHITE"), ("slide", "SLIDE")]
MODE_NAMES = {"color": "Color Negative", "bw": "Black & White", "slide": "Slide"}

# --------------------------------------------------------------------------
# Image model
# --------------------------------------------------------------------------


@dataclass
class Params:
    contrast: float = 1.00
    density: float = 1.00
    saturation: float = 1.00
    c: float = 1.00
    m: float = 1.00
    y: float = 1.00
    rot: int = 0              # quarter turns counter-clockwise
    mirror: bool = False      # horizontal flip, applied before rotation
    crop: tuple = FULL        # normalized (x, y, w, h) in displayed orientation
    mode: str = "color"       # "color" negative, "bw" negative, or "slide" (positive)
    tone: float = 0.00        # B&W toning: + warm (sepia), - cool (selenium)
    look: str = "standard"    # print curve: "standard", "frontier" or "soft"
    angle: float = 0.0        # straighten, degrees counter-clockwise
    dust: str = "off"         # automatic dust removal: off / low / medium / high
    spots: list = field(default_factory=list)   # hand-healed spots [u, v, r] (raw scan coords)
    base: list | None = None  # picked film base, linear RGB of the clear rebate (None = automatic)
    base_at: list | None = None   # where it was picked [u, v] (raw scan coords), for the marker
    crop_auto: bool = True    # crop came from Auto Crop (so it can follow geometry fixes)


@dataclass
class Levels:
    hi: np.ndarray            # log10 of the thinnest negative area (film base)
    lo: np.ndarray            # log10 of the densest negative area
    gain: float = 1.0         # auto exposure: stretch of the density range


class Frame:
    def __init__(self, path: str):
        self.path = path
        self.name = os.path.basename(path)
        self.preview: np.ndarray | None = None       # what we convert (lens-corrected)
        self.raw_preview: np.ndarray | None = None   # as scanned: used for Auto Crop
        self.env: np.ndarray | None = None           # brightness-vs-radius, for lens learning
        self.touched = False                         # user has edited this frame
        self.thumb_src: np.ndarray | None = None
        self.params = Params()
        self.levels: Levels | None = None
        self.auto_cmy = (1.0, 1.0, 1.0)   # what Auto WB chose (C/M/Y trims sit on top)
        self.locked: str | None = None    # name of the frame whose colour reading this uses
        self.skip = False
        self.error: str | None = None
        self.roll_cache = None            # (geometry key, pixel samples) for roll analysis
        self.distort = None               # scan-distortion correction applied to preview / export
        self.dmeas = None                 # this scan's frame-edge measurement (for learning it)

    @property
    def ready(self) -> bool:
        return self.preview is not None and self.levels is not None


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------

def read_array(path: str, preview: bool):
    """Return (array HxWx3, scale) with float value = array / scale.
    RAW files are developed linear with the camera white balance."""
    ext = os.path.splitext(path)[1].lower()
    if ext in RAW_EXTS:
        if rawpy is None:
            raise RuntimeError("rawpy is not installed, so RAW files can't be read")
        with rawpy.imread(path) as raw:
            rgb = raw.postprocess(half_size=preview, gamma=(1, 1),
                                  no_auto_bright=True, output_bps=16,
                                  use_camera_wb=True)
        return rgb, 65535.0
    if ext in (".tif", ".tiff") and tifffile is not None:
        arr = tifffile.imread(path)
        if arr.ndim == 3 and arr.shape[0] in (3, 4) and arr.shape[-1] not in (3, 4):
            arr = np.moveaxis(arr, 0, -1)
        if arr.ndim == 2:
            arr = np.repeat(arr[..., None], 3, axis=2)
        arr = arr[..., :3]
        if arr.dtype == np.uint16:
            return arr, 65535.0
        if arr.dtype == np.uint8:
            return arr, 255.0
        return arr.astype(np.float32), 1.0
    # JPEG / PNG (and TIFF if tifffile is missing) through Qt
    q = QImage(path)
    if q.isNull():
        raise RuntimeError("unsupported or unreadable file")
    q = q.convertToFormat(QImage.Format.Format_RGB888)
    w, h, bpl = q.width(), q.height(), q.bytesPerLine()
    buf = np.frombuffer(q.constBits(), np.uint8, count=bpl * h)
    arr = buf.reshape(h, bpl)[:, : w * 3].reshape(h, w, 3).copy()
    # Gamma-encoded files need no linearization: the log-space levels step
    # below is invariant to a power-law encoding.
    return arr, 255.0


PREVIEW_CACHE_GB = 2.0
PREVIEW_CACHE_VERSION = 1    # bump when load_preview's output changes


def _preview_cache_path(path):
    import hashlib
    from PySide6.QtCore import QStandardPaths
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}|{PREVIEW_MAX}|v{PREVIEW_CACHE_VERSION}"
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    return os.path.join(base or os.path.expanduser("~"), "previews",
                        hashlib.sha1(key.encode("utf-8")).hexdigest()[:24] + ".npy")


def cached_preview(path):
    """Decoded preview, from disk if this exact file was opened before.
    Decoding a RAW takes seconds; reading the cache takes milliseconds.
    Stored as 16-bit, and returned 16-bit-rounded on the first open too, so
    auto crop and levels come out the same either way."""
    cp = _preview_cache_path(path)
    if cp and os.path.exists(cp):
        try:
            q = np.load(cp)
            if q.dtype == np.uint16 and q.ndim == 3:
                os.utime(cp, None)                   # mark recently used
                return q.astype(np.float32) * np.float32(1 / 65535)
        except (OSError, ValueError):
            pass
        try:
            os.remove(cp)                            # unreadable / old format
        except OSError:
            pass
    img = load_preview(path)
    if not cp or float(img.max()) > 1.0:             # float TIFFs: don't round
        return img
    q = (np.clip(img, 0, 1) * 65535 + 0.5).astype(np.uint16)
    try:
        os.makedirs(os.path.dirname(cp), exist_ok=True)
        tmp = cp + f".{threading.get_ident()}.tmp.npy"
        np.save(tmp, q)
        os.replace(tmp, cp)
    except OSError:
        pass
    return q.astype(np.float32) * np.float32(1 / 65535)


def prune_preview_cache():
    """Keep the preview cache under PREVIEW_CACHE_GB (oldest go first)."""
    cp = _preview_cache_path(__file__)
    if not cp:
        return
    d = os.path.dirname(cp)
    try:
        files = [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".npy")]
    except OSError:
        return
    files.sort(key=lambda f: os.path.getmtime(f))
    total = sum(os.path.getsize(f) for f in files)
    while files and total > PREVIEW_CACHE_GB * 1e9:
        f = files.pop(0)
        total -= os.path.getsize(f)
        try:
            os.remove(f)
        except OSError:
            pass


def downscale(img: np.ndarray, max_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    f = int(math.ceil(max(h, w) / max_side))
    if f <= 1:
        return np.ascontiguousarray(img, dtype=np.float32)
    h2, w2 = h // f * f, w // f * f
    small = img[:h2, :w2].reshape(h2 // f, f, w2 // f, f, 3)
    return small.mean(axis=(1, 3), dtype=np.float32)


def load_preview(path: str) -> np.ndarray:
    arr, scale = read_array(path, preview=True)
    if arr.dtype != np.float32:
        # downscale integer data in strips to keep memory low
        arr = arr.astype(np.float32)
    arr = downscale(arr, PREVIEW_MAX)
    arr /= np.float32(scale)
    return arr


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------

def orient(img, rot, mirror):
    if mirror:
        img = img[:, ::-1]
    if rot % 4:
        img = np.rot90(img, rot % 4)
    return img


def rot_rect(r, k):
    """Rotate a normalized rect with the image. k=+1 counter-clockwise."""
    x, y, w, h = r
    for _ in range(k % 4):
        x, y, w, h = y, 1 - x - w, h, w
    return (x, y, w, h)


def mirror_rect(r):
    x, y, w, h = r
    return (1 - x - w, y, w, h)


def crop_box(shape, crop):
    h, w = shape[:2]
    x, y, cw, ch = crop
    x0 = int(round(x * w)); x1 = int(round((x + cw) * w))
    y0 = int(round(y * h)); y1 = int(round((y + ch) * h))
    x0 = max(0, min(x0, w - 8)); y0 = max(0, min(y0, h - 8))
    x1 = max(x0 + 8, min(x1, w)); y1 = max(y0 + 8, min(y1, h))
    return x0, y0, x1, y1


def apply_crop(img, crop):
    x0, y0, x1, y1 = crop_box(img.shape, crop)
    return img[y0:y1, x0:x1]


# --------------------------------------------------------------------------
# Lens falloff (vignetting) of the scanning lens
# --------------------------------------------------------------------------
# A macro lens passes less light to the corners. On a negative that reads as
# extra density, so after inversion the corners glow. The falloff is the same
# on every frame of a session, so it is learned from the frames themselves:
# on thin negatives the brightest areas are close to bare film everywhere,
# and how they fade toward the corners is the lens. Model (log10 gain):
#   v(r) = a r^2 + b r^4 + c r^6 per channel, r = 1 at the image corner.
LENS_BINS = 12


def radius_map(H, W, y0=0, y1=None, x0=0, x1=None):
    """Distance from the centre of an H x W image, 1 = corner, for a window."""
    y1 = H if y1 is None else y1
    x1 = W if x1 is None else x1
    cy, cx = (H - 1) / 2, (W - 1) / 2
    yy = (np.arange(y0, y1, dtype=np.float32) - cy)[:, None]
    xx = (np.arange(x0, x1, dtype=np.float32) - cx)[None, :]
    return np.sqrt(yy * yy + xx * xx) / np.float32(math.hypot(cy, cx))


GAIN_LUT_N = 8192
GAIN_LUT_MAX = 1.25          # r^2 range covered (1 = frame corner)
_gain_luts = {}


def _gain_lut(coef):
    key = np.asarray(coef, np.float32).tobytes()
    lut = _gain_luts.get(key)
    if lut is None:
        r2 = np.linspace(0, GAIN_LUT_MAX, GAIN_LUT_N, dtype=np.float64)[:, None]
        c = np.asarray(coef, np.float64)
        v = c[:, 0] * r2 + c[:, 1] * r2 ** 2 + c[:, 2] * r2 ** 3
        lut = np.power(10.0, -np.minimum(v, 0)).astype(np.float32)
        if len(_gain_luts) > 16:
            _gain_luts.clear()
        _gain_luts[key] = lut
    return lut


def _gain_from_r2(r2, coef):
    idx = r2 * np.float32((GAIN_LUT_N - 1) / GAIN_LUT_MAX)
    idx += np.float32(0.5)
    np.minimum(idx, np.float32(GAIN_LUT_N - 1), out=idx)
    return _gain_lut(coef)[idx.astype(np.int32)]


def falloff_gain(r, coef):
    """Per-pixel, per-channel multiplier (>= 1) that undoes the falloff."""
    return _gain_from_r2(r * r, coef)


def falloff_gain_box(H, W, y0, y1, x0, x1, coef):
    """falloff_gain for a window of an H x W frame, without square roots."""
    cy, cx = (H - 1) / 2, (W - 1) / 2
    k = np.float32(1.0 / (cy * cy + cx * cx))
    yy = (np.arange(y0, y1, dtype=np.float32) - np.float32(cy)) ** 2 * k
    xx = (np.arange(x0, x1, dtype=np.float32) - np.float32(cx)) ** 2 * k
    return _gain_from_r2(yy[:, None] + xx[None, :], coef)


def lens_correct(img, coef):
    if coef is None:
        return img
    h, w = img.shape[:2]
    return img * falloff_gain(radius_map(h, w), coef)


def lens_envelope(img, crop):
    """99th-percentile log brightness in rings from the image centre,
    using only pixels inside the film area."""
    h, w = img.shape[:2]
    r = radius_map(h, w)
    x0, y0, x1, y1 = crop_box(img.shape, crop)
    inside = np.zeros((h, w), bool)
    inside[y0:y1, x0:x1] = True
    step = 2
    lg = np.log10(np.clip(img[::step, ::step], 1e-6, None))
    r, inside = r[::step, ::step], inside[::step, ::step]
    env = np.full((LENS_BINS, 3), np.nan, np.float32)
    for b in range(LENS_BINS):
        sel = inside & (r >= b / LENS_BINS) & (r < (b + 1) / LENS_BINS)
        if sel.sum() > 100:
            env[b] = np.percentile(lg[sel], 99, axis=0)
    return env


def learn_falloff(envs):
    """Fit the lens falloff from frames whose bright areas fade steadily
    toward the corners (thin negatives). Returns (coef 3x3, frames used)."""
    curves = []
    for e in envs:
        d = e - e[0]
        lum = d.mean(axis=1)
        ok = ~np.isnan(lum)
        v = lum[ok]
        if v.size >= 6 and np.all(np.diff(v) <= 0.012) and -0.5 < v[-1] < -0.03:
            curves.append(d)
    if not curves:
        return None, 0
    med = np.nanmedian(np.stack(curves), axis=0)
    rc = (np.arange(LENS_BINS) + 0.5) / LENS_BINS
    coef = np.zeros((3, 3), np.float32)
    for c in range(3):
        ok = ~np.isnan(med[:, c])
        A = np.stack([rc[ok] ** 2, rc[ok] ** 4, rc[ok] ** 6], axis=1)
        coef[c] = np.linalg.lstsq(A, med[ok, c], rcond=None)[0]
    return coef, len(curves)


def falloff_at_corner(coef):
    return np.minimum(coef.sum(axis=1), 0)


def _sample(img, inset=0.03, n=250_000):
    if img.ndim == 2:                      # already a list of pixels (pooled roll samples)
        step = max(1, img.shape[0] // n)
        return img[::step].astype(np.float32, copy=False)
    h, w = img.shape[:2]
    my, mx = int(h * inset), int(w * inset)
    s = img[my:h - my if my else h, mx:w - mx if mx else w]
    step = max(1, int(math.sqrt(s.shape[0] * s.shape[1] / n)))
    return s[::step, ::step].reshape(-1, 3).astype(np.float32)


def _edge_cut(m, s, n, spread):
    """How many lines to trim from the start of profile m (line medians,
    s = line spreads). Walks inward while lines look like border:
      - holder:     darker than any picture line
      - film base:  as thin as the thinnest picture line and brighter than
                    the picture just past the edge zone
      - frame gap / fogged edge: a flat strip whose level differs clearly
                    from the picture
      - the quick ramp between holder and film
    and stops at the first line of real picture. Straight lines inside the
    picture (door frames, horizons) are never mistaken for border."""
    zone = max(4, int(n * 0.045))
    inner = m[zone:n - zone]
    if inner.size < 8:
        return 0
    lo = np.percentile(inner, 1) - 0.15
    top = inner.max() + 0.02
    uni = max(0.5 * spread, 0.10)
    k = max(6, int(n * 0.015))
    ref = np.median(m[zone:zone + 2 * k])
    ramp_max = max(4, int(n * 0.02))

    run_max = max(3, int(n * 0.015))       # film-base strips are narrow

    def kind(i):
        if m[i] < lo:
            return "holder"
        d = m[i] - ref
        if d > 0.03 and (s[i] < max(0.75 * spread, 0.2) or m[i] > top):
            return "base"                  # thin film base, brighter than the picture
        if s[i] < uni and abs(d) > 0.06:
            return "flat"                  # frame gap / fogged edge
        return None

    # Typical edge, outside in: holder (dark) -> steady climb -> narrow
    # film-base bump brighter than the picture -> picture.
    last, ramp, run, i = -1, 0, 0, 0
    seen_holder, prev = False, None
    while i < zone:
        kd = kind(i)
        if kd is None and prev == "base" and m[i] - ref > 0.01:
            kd = "base"                    # falling edge of the film-base bump
        if kd:
            seen_holder = seen_holder or kd == "holder"
            run = run + 1 if kd == "base" else 0
            if run > run_max:              # too wide for film base: it's picture
                last = i - run
                break
            last, ramp = i, 0
        elif (last == i - 1 or i == 0) and ramp < ramp_max and (
                abs(m[i + 1] - m[i]) > 0.06 or (seen_holder and m[i + 1] > m[i] + 0.003)):
            last, ramp, run = i, ramp + 1, 0   # climbing out of the holder
            kd = "ramp"
        elif last >= 0 and any(kind(j) for j in range(i + 1, min(i + 3, zone))):
            kd = "gap"                     # 1-2 line gap inside the border
        else:
            break
        prev = kd
        i += 1
    return (last + 1 + max(2, int(n * 0.003))) if last >= 0 else 0


def _step_touchup(m, s, n, spread):
    """Final light pass: cut past a soft step in the outer 1.5%, but only
    when the strip it would remove is flat (border), not picture detail."""
    zone = max(3, int(n * 0.015))
    g = max(2, n // 300)
    lo = np.percentile(m[int(n * 0.05):int(n * 0.95)], 1) - 0.15
    cut = 0
    for i in range(min(zone, n - g)):
        if m[i] < lo or abs(m[i + g] - m[i]) > 0.035:
            cut = i + g + 1
    if cut:
        k = max(6, int(n * 0.015))
        ref = np.median(m[cut + 2:cut + 2 + k])
        flat = np.median(s[:cut]) < max(0.6 * spread, 0.15)
        holder = m[:cut].min() < lo or m[:cut].mean() < ref - 0.04   # falloff into the holder
        if not (flat or holder):
            return 0                     # it's picture detail: leave it
    return cut + (max(1, int(n * 0.002)) if cut else 0)


def _profiles(L, r0, r1, c0, c1):
    h, w = r1 - r0, c1 - c0
    box = L[r0:r1, c0:c1]
    rows = box[:, int(w * 0.1):int(w * 0.9)]
    cols = box[int(h * 0.1):int(h * 0.9), :]
    rm = np.median(rows, axis=1)
    cm = np.median(cols, axis=0)
    rs = np.percentile(rows, 90, axis=1) - np.percentile(rows, 10, axis=1)
    cs = np.percentile(cols, 90, axis=0) - np.percentile(cols, 10, axis=0)
    return h, w, rm, cm, rs, cs


def _refine_edges(L, r0, r1, c0, c1):
    """Tighten a coarse film box on full-resolution log luminance L."""
    for _ in range(2):
        h, w, rm, cm, rs, cs = _profiles(L, r0, r1, c0, c1)
        sr = np.median(rs[int(h * 0.1):int(h * 0.9)])
        sc = np.median(cs[int(w * 0.1):int(w * 0.9)])
        t, b = _edge_cut(rm, rs, h, sr), _edge_cut(rm[::-1], rs[::-1], h, sr)
        lf, rt = _edge_cut(cm, cs, w, sc), _edge_cut(cm[::-1], cs[::-1], w, sc)
        if not (t or b or lf or rt):
            break
        r0, r1, c0, c1 = r0 + t, r1 - b, c0 + lf, c1 - rt
    h, w, rm, cm, rs, cs = _profiles(L, r0, r1, c0, c1)
    sr = np.median(rs[int(h * 0.1):int(h * 0.9)])
    sc = np.median(cs[int(w * 0.1):int(w * 0.9)])
    return (r0 + _step_touchup(rm, rs, h, sr), r1 - _step_touchup(rm[::-1], rs[::-1], h, sr),
            c0 + _step_touchup(cm, cs, w, sc), c1 - _step_touchup(cm[::-1], cs[::-1], w, sc))


def auto_crop(img, mode: str = "color") -> tuple:
    """Find the picture area: trim backlight, holder, rebate and the strip
    between frames. Scans with no border are left alone. For slides only
    dark borders (the mount) count, so bright skies are never trimmed."""
    L = np.log10(np.clip(img.mean(axis=2), 1e-6, None))
    lg = L[::2, ::2]
    H, W = lg.shape

    def trim(frac, lo, hi):
        a, b = lo, hi
        while a < hi and frac[a - lo] > 0.6:
            a += 1
        while b > a and frac[b - 1 - lo] > 0.6:
            b -= 1
        return a, b

    # Coarse: peel layers from the outside in (backlight, holder, rebate).
    r0, r1, c0, c1 = 0, H, 0, W
    for _ in range(3):
        region = lg[r0:r1, c0:c1]
        bright = np.percentile(region, 99.7)
        if mode == "slide":
            border = region < bright - 2.2
        else:
            border = (region > bright - 0.10) | (region < bright - 1.6)
        nr0, nr1 = trim(border.mean(axis=1), r0, r1)
        sub = border[nr0 - r0:nr1 - r0]
        if sub.size == 0:
            break
        nc0, nc1 = trim(sub.mean(axis=0), c0, c1)
        if (nr0, nr1, nc0, nc1) == (r0, r1, c0, c1):
            break
        r0, r1, c0, c1 = nr0, nr1, nc0, nc1
    r0, c0 = min(r0, int(H * 0.3)), min(c0, int(W * 0.3))
    r1, c1 = max(r1, H - int(H * 0.3)), max(c1, W - int(W * 0.3))
    if (r1 - r0) < H * 0.4 or (c1 - c0) < W * 0.4:
        return FULL
    if r0 == 0 and c0 == 0 and r1 == H and c1 == W:
        return FULL          # no border found: leave already-cropped scans alone
    # Fine: full resolution
    FH, FW = L.shape
    R0, R1 = min(r0 * 2, FH), min(r1 * 2, FH)
    C0, C1 = min(c0 * 2, FW), min(c1 * 2, FW)
    R0, R1, C0, C1 = _refine_edges(L, R0, R1, C0, C1)
    if mode != "slide":
        R0, R1, C0, C1 = _trim_gaps(L, R0, R1, C0, C1)
    if (R1 - R0) < FH * 0.4 or (C1 - C0) < FW * 0.4:
        return FULL
    return (C0 / FW, R0 / FH, (C1 - C0) / FW, (R1 - R0) / FH)


def _gap_end(med, spr, edge, d, n, base):
    """From the holder edge at `edge`, stepping by d (+1/-1): past the holder's
    soft edge, along a band of clear film (flat, about as thin as unexposed
    film; level judged locally, since the frame's ends read a little darker
    before falloff correction), to a sharp step into the picture. Returns the
    picture's first row, or None if it isn't clearly a gap: a dark sky or
    shadow at the frame's edge must never be trimmed."""
    lim = int(0.04 * n)
    near = [edge + k * d for k in range(1, int(0.03 * n) + 1) if 0 <= edge + k * d < n]
    if len(near) < 8:
        return None
    floor = float(np.min(spr[near]))             # film grain alone: the texture floor
    y = edge + d
    while 0 <= y < n and abs(y - edge) < lim and (spr[y] > 1.5 * floor or med[y] < base - 0.15):
        y += d                                   # the holder's soft edge
    start = y
    if not (0 <= y + 5 * d < n) or abs(y - edge) >= lim:
        return None
    level = float(np.median(med[[y + k * d for k in range(5)]]))
    if level < base - 0.10:
        return None                              # not clear film
    sg = float(np.median(spr[[y + k * d for k in range(5)]]))
    while 0 <= y < n and abs(y - edge) < 0.1 * n and spr[y] < 1.7 * sg and med[y] >= base - 0.12:
        back = [y - k * d for k in range(1, 7) if (y - k * d - start) * d >= 0]   # plateau rows only
        ref = float(np.median(med[back])) if back else level
        if abs(med[y] - ref) >= 0.03:
            break                                # follows slow shading, stops at the step
        y += d
    level = float(np.median(med[[y - k * d for k in range(1, 6) if 0 <= y - k * d < n]]))
    if abs(y - start) < max(4, 0.006 * n):
        return None                              # too short to be a gap
    far = [y + k * d for k in range(4, 17) if 0 <= y + k * d < n]
    if len(far) < 6:
        return None
    pic = float(np.median(med[far]))             # the picture just past the step
    pic_tex = float(np.median(spr[far]))
    # a long flat band of clear film is good evidence by itself, so it needs less of a step
    long_gap = 0.025 * n <= abs(y - start) <= 0.045 * n      # about a frame gap's width, no more
    denser = level - pic >= (0.03 if long_gap else 0.08)      # the picture starts denser...
    detailed = pic_tex >= (1.4 if long_gap else 1.8) * sg and level - pic >= -0.02   # ...or with detail
    if not (denser or detailed):
        return None                              # no clear step into the picture
    z = y
    while abs(z - y) < 16 and 0 <= z < n and \
            ((denser and med[z] > pic + 0.03) or (not denser and spr[z] < 0.6 * pic_tex)):
        z += d                                   # through the step's soft edge
    return z


def _trim_gaps(L, R0, R1, C0, C1):
    """Trim the unexposed gap between frames (or a clear rebate) that Auto
    Crop left inside the crop: a flat band of clear film between the holder
    and a sharp step into the picture. Only ever makes the crop smaller."""
    FH, FW = L.shape
    inner = L[R0:R1, C0:C1]
    if inner.size == 0:
        return R0, R1, C0, C1
    bright = np.percentile(inner, 99.7)

    def side(prof_med, prof_spr, a, b, n):
        base = np.percentile(prof_med[a:b], 99)
        holder = prof_med < bright - 1.0
        out = []
        for edge_from, d, cur in ((a, -1, a), (b - 1, +1, b)):
            # nearest holder line just outside this crop edge (within 10%)
            e, k = edge_from, 0
            while 0 <= e < n and not holder[e] and k < 0.1 * n:
                e += d
                k += 1
            if not (0 <= e < n) or not holder[e]:
                out.append(cur)
                continue
            first = _gap_end(prof_med, prof_spr, e, -d, n, base)
            if first is None:
                out.append(cur)
            else:
                out.append(max(cur, first) if d < 0 else min(cur, first + 1))
        return out

    cols = L[:, C0 + (C1 - C0) // 20:C1 - (C1 - C0) // 20]
    rmed = _smooth5(np.median(cols, axis=1))
    rspr = _smooth5(np.percentile(cols, 90, axis=1) - np.percentile(cols, 10, axis=1))
    R0, R1 = side(rmed, rspr, R0, R1, FH)
    rows = L[R0 + (R1 - R0) // 20:R1 - (R1 - R0) // 20, :]
    cmed = _smooth5(np.median(rows, axis=0))
    cspr = _smooth5(np.percentile(rows, 90, axis=0) - np.percentile(rows, 10, axis=0))
    C0, C1 = side(cmed, cspr, C0, C1, FW)
    return R0, R1, C0, C1


# Picture shapes of common film formats (long side / short side): 6x6, 6x7 & 4x5,
# 6x4.5 & half frame, 35mm & 6x9, 6x12, XPan, 6x17
FORMAT_RATIOS = (1.0, 1.25, 4 / 3, 1.5, 2.0, 65 / 24, 17 / 6)


def roll_frame_ratio(crops_px):
    """The roll's picture shape (long / short side) from its frames' crops
    [(w, h)], snapped to a standard film format, or None if the frames don't
    clearly agree with one. Frames that still hold some gap only make the
    ratio larger, so the low quartile is what counts."""
    r = [max(w, h) / max(min(w, h), 1) for w, h in crops_px if min(w, h) > 0]
    if len(r) < 3:
        return None
    q = float(np.percentile(r, 25))
    best = min(FORMAT_RATIOS, key=lambda f: abs(q / f - 1))
    if abs(q / best - 1) > 0.03:
        return None
    # only when frames whose edges were found outright confirm that shape: a guess
    # could trim dark shadows that look just like clear film
    exact = sum(abs(x / best - 1) <= 0.008 for x in r)
    return best if exact >= max(2, 0.2 * len(r)) else None


def fit_frame_length(img, crop, ratio):
    """If a crop is longer than the roll's picture shape allows, trim the
    excess where it looks like clear film (the gap between frames), from
    whichever ends that is. Returns the new crop, or the same one when the
    extra isn't clearly gap (then it's left alone)."""
    H, W = img.shape[:2]
    x0, y0, x1, y1 = crop_box(img.shape, crop)
    w, h = x1 - x0, y1 - y0
    along_rows = h >= w
    long_, short = (h, w) if along_rows else (w, h)
    target = int(round(ratio * short))
    E = long_ - target
    if E <= max(3, 0.012 * target):
        return crop
    Lc = np.log10(np.clip(img, 1e-6, None))
    L = Lc.mean(axis=2)
    if along_rows:
        sub = L[y0:y1, x0 + w // 20:x1 - w // 20]
        med, spr = np.median(sub, axis=1), np.percentile(sub, 90, axis=1) - np.percentile(sub, 10, axis=1)
        chan = np.median(Lc[y0:y1, x0 + w // 20:x1 - w // 20], axis=1)
    else:
        sub = L[y0 + h // 20:y1 - h // 20, x0:x1]
        med, spr = np.median(sub, axis=0), np.percentile(sub, 90, axis=0) - np.percentile(sub, 10, axis=0)
        chan = np.median(Lc[y0 + h // 20:y1 - h // 20, x0:x1], axis=0)
    med, spr = _smooth5(med), _smooth5(spr)
    chan = np.stack([_smooth5(chan[:, k]) for k in range(chan.shape[1])], axis=1)
    base, floor = np.percentile(med, 99), np.percentile(spr, 10)
    gaplike = ((spr <= 1.5 * floor) & (med >= base - 0.10)).astype(np.float32)
    cum = np.concatenate([[0.0], np.cumsum(gaplike)])
    n = len(med)

    def step(i, outside):                        # evidence of a picture edge at i
        """Clear film outside (-1: before i, +1: after) thinner than the
        picture inside, in any colour channel; or the inside more detailed."""
        before, after = chan[max(0, i - 8):max(0, i - 1)], chan[i + 1:i + 8]
        if len(before) < 3 or len(after) < 3:
            return 0.0
        out, inn = (before, after) if outside < 0 else (after, before)
        dens = float(np.max(np.median(out, axis=0) - np.median(inn, axis=0)))
        so, si = (spr[max(0, i - 8):max(0, i - 1)], spr[i + 1:i + 8]) if outside < 0 else \
            (spr[i + 1:i + 8], spr[max(0, i - 8):max(0, i - 1)])
        tex = math.log(max(float(np.median(si)), 1e-4) / max(float(np.median(so)), 1e-4))
        return max(dens, 0.0) + 0.1 * max(tex, 0.0)
    fracs = [(cum[t] + (cum[n] - cum[n - (E - t)])) / E for t in range(E + 1)]
    top = max(fracs)
    if top < 0.85:
        return crop                              # the extra doesn't look like gap: keep it
    # of the gap-like splits, take the one where the picture's edges show; with no
    # clear edges anywhere, the most gap-like one
    ok = [t for t in range(E + 1) if fracs[t] >= 0.85]
    edges = {t: step(t, -1) + step(n - (E - t), +1) for t in ok}
    t = max(ok, key=lambda t: edges[t])
    if edges[t] < 0.03:
        t = max(ok, key=lambda t: (fracs[t], edges[t]))
    lo, hi = t, n - (E - t)
    frac = fracs[t]
    if frac < 0.85:
        return crop                              # the extra doesn't look like gap: keep it
    if along_rows:
        y0, y1 = y0 + lo, y0 + hi
    else:
        x0, x1 = x0 + lo, x0 + hi
    return (x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H)


def _smooth5(v):
    """Running median of 5 (rows of grain shouldn't decide an edge)."""
    p = np.pad(v, 2, mode="edge")
    return np.median(np.stack([p[i:i + len(v)] for i in range(5)]), axis=0)


# --------------------------------------------------------------------------
# Conversion
# --------------------------------------------------------------------------
PIVOT = 0.50      # contrast pivot in normalized density
# Print curve: normalized density -> display value. Lifted mids and a soft
# shoulder, similar in feel to a lab scan (and to Negative Lab Pro's default).
CURVE_X = np.array([0.0, 0.03, 0.15, 0.30, 0.48, 0.62, 0.75, 0.86, 0.93, 1.0], np.float32)
CURVE_Y = np.array([0.0, 0.02, 0.20, 0.42, 0.62, 0.75, 0.845, 0.91, 0.948, 0.985], np.float32)
LOOKS = {   # print curves
    "standard": CURVE_Y,                                                        # lab scan / NLP-like
    "frontier": np.array([0.0, 0.01, 0.15, 0.37, 0.60, 0.755, 0.865, 0.93, 0.962, 0.99], np.float32),
    "soft": np.array([0.035, 0.06, 0.24, 0.44, 0.62, 0.735, 0.825, 0.885, 0.925, 0.965], np.float32),
}
LOOK_NAMES = [("standard", "Standard"), ("frontier", "Frontier"), ("soft", "Soft")]
LUT_N = 4096
LOOK_LUTS = {k: np.interp(np.linspace(0, 1, LUT_N + 1, dtype=np.float32), CURVE_X, v).astype(np.float32)
             for k, v in LOOKS.items()}


def apply_curve(x, look):
    """Print curve via a lookup table (several times faster than np.interp
    on big images; identical to 1/4096)."""
    lut = LOOK_LUTS.get(look, LOOK_LUTS["standard"])
    idx = np.clip(x, 0.0, 1.0)
    idx *= np.float32(LUT_N)
    idx += np.float32(0.5)
    return lut[idx.astype(np.int32)]
AUTO_EXPOSURE = True       # set by the app's Auto Exposure checkbox
EXPOSURE_TARGET = 0.80     # where the brightest 2% of the picture should land (normalized density)


def auto_gain(img, lv, p):
    """Auto exposure: stretch the density range so the picture's brightest
    2% reaches a common level. Thin, flash-starved negatives come up toward
    what a lab (or NLP) would print; dense, well-exposed ones stay put."""
    if not AUTO_EXPOSURE or p.mode == "slide":
        return 1.0
    x = np.clip(normalize(_sample(img, n=120_000), lv, True), 0, 1)
    if p.mode != "bw":
        x = x ** np.array([p.c, p.m, p.y], np.float32)
    hi = float(np.percentile(x.mean(axis=1), 98))
    return float(round(min(max(EXPOSURE_TARGET / max(hi, 1e-3), 0.92), 1.6), 3))
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


SLIDE_RANGE = 2.6   # log10 range a slide scan is mapped over


def analyze(img, mode: str = "color", base=None) -> Levels:
    """Read the density range. `base` = picked film base (linear RGB): the
    clear rebate is exactly zero density, so it pins the black point far
    more reliably than the thinnest part of the picture can."""
    lg = np.log10(np.clip(_sample(img), 1e-6, None))
    if mode == "slide":
        # one white point for all channels keeps the slide's own colour
        hi = np.float32(np.percentile(lg.max(axis=1), 99.8))
        return Levels(hi=np.full(3, hi, np.float32),
                      lo=np.full(3, hi - SLIDE_RANGE, np.float32))
    # ignore holder / unlit surround that the crop missed: anything far
    # denser than the film base can't be image (helps when Auto Crop is off)
    lum = lg.mean(axis=1)
    keep = lum > np.percentile(lum, 99.7) - 2.0
    if keep.sum() > 1000:
        lg = lg[keep]
    hi = np.percentile(lg, 99.9, axis=0)
    lo = np.percentile(lg, 0.1, axis=0)
    rng = np.maximum(hi - lo, 0.05)
    hi = hi + 0.01 * rng
    if base is not None:
        hi = np.log10(np.clip(np.asarray(base, np.float64), 1e-6, None)) + 0.003
        rng = np.maximum(hi - lo, 0.05)
    return Levels(hi=np.asarray(hi, np.float32),
                  lo=np.asarray(lo - 0.02 * rng, np.float32))


def normalize(img, lv: Levels, invert: bool):
    lg = np.log10(np.clip(img, 1e-6, None))
    span = lv.hi - lv.lo
    if invert:
        return (lv.hi - lg) / span          # 0 = film base (black), 1 = densest (white)
    return (lg - lv.lo) / span


def auto_wb(img, lv: Levels, p: Params):
    """Match the three channels' tone curves through the midtones.
    Each channel gets a power (its C/M/Y value) so its 20th-80th
    percentiles line up with the others; black and white stay put.
    Strong single-colour scenes (sunsets) may want Reset WB instead."""
    x = np.clip(normalize(_sample(img, n=120_000), lv, p.mode != "slide"), 1e-3, 1.0)
    a = np.log(np.percentile(x, [20, 35, 50, 65, 80], axis=0))    # 5 x 3
    t = a.mean(axis=1, keepdims=True)
    g = (a * t).sum(axis=0) / np.maximum((a * a).sum(axis=0), 1e-6)
    g = 1.0 + 0.85 * (g - 1.0)                 # leave a little of the film's character
    g = g / np.exp(np.log(g).mean())           # brightness is Density's job
    g = np.clip(g, 0.6, 1.6)
    return tuple(float(round(v, 2)) for v in g)


def _srgb(lin):
    return np.where(lin <= 0.0031308, lin * 12.92,
                    1.055 * np.power(np.maximum(lin, 0), 1 / 2.4) - 0.055)


WARM = np.array([1.0, 0.45, -0.9], np.float32)    # sepia direction
COOL = np.array([-0.55, -0.05, 1.0], np.float32)  # selenium / blue-black


def render(img, lv: Levels, p: Params) -> np.ndarray:
    """img: linear float HxWx3 -> display (sRGB) float 0..1"""
    if p.mode == "bw":
        # average the three normalized layers: cleaner grain than one channel
        x = np.clip(normalize(img, lv, True), 0.0, 1.0).mean(axis=-1) * np.float32(lv.gain)
        x -= np.float32(p.density - 1)
        x = PIVOT + (x - PIVOT) * np.float32(p.contrast)
        y = apply_curve(x, p.look)
        out = np.repeat(y[..., None], 3, axis=-1)
        if p.tone:
            tint = WARM if p.tone > 0 else COOL
            out += (np.float32(0.09 * abs(p.tone)) * 4 * y * (1 - y))[..., None] * tint
            np.clip(out, 0, 1, out=out)
        return out
    slide = p.mode == "slide"
    x = np.clip(normalize(img, lv, not slide), 0.0, 1.0)
    x = np.power(x, np.array([p.c, p.m, p.y], np.float32))   # C/M/Y filtration
    if not slide:
        x *= np.float32(lv.gain)
    x -= np.float32(p.density - 1)
    x = PIVOT + (x - PIVOT) * np.float32(p.contrast)
    if slide:   # straight back to light: neutral settings reproduce the slide
        lin = np.power(np.float32(10.0), np.float32(-SLIDE_RANGE) * (1.0 - np.minimum(x, 1.0)))
        y = _srgb(lin).astype(np.float32)
    else:
        y = apply_curve(x, p.look)
    if p.saturation != 1.0:
        lum = y @ LUMA
        y = lum[..., None] + (y - lum[..., None]) * np.float32(p.saturation)
        np.clip(y, 0, 1, out=y)
    return y


def render_u8(img, lv, p):
    return np.ascontiguousarray((render(img, lv, p) * 255 + 0.5).astype(np.uint8))


# --------------------------------------------------------------------------
# Straighten
# --------------------------------------------------------------------------

def straighten_region(src, angle, box, scale=1.0, step=1):
    """Pixels of `src` rotated by `angle` degrees counter-clockwise about its
    centre, for the window box=(x0, y0, x1, y1) of the rotated image.
    Bilinear; float32 output divided by `scale`. Works on any dtype, so a
    full-resolution uint16 frame can be sampled a strip at a time."""
    H, W = src.shape[:2]
    cx, cy = (W - 1) / 2, (H - 1) / 2
    a = math.radians(angle)
    ca, sa = np.float32(math.cos(a)), np.float32(math.sin(a))
    x0, y0, x1, y1 = box
    dx = np.arange(x0, x1, step, dtype=np.float32)[None, :] - cx
    dy = np.arange(y0, y1, step, dtype=np.float32)[:, None] - cy
    return bilinear(src, cx + ca * dx - sa * dy, cy + sa * dx + ca * dy, scale)


def bilinear(src, sx, sy, scale=1.0):
    """Sample `src` at float coordinates (sx, sy) (any matching 2-D shape),
    clamped to the image. Float32 result divided by `scale`."""
    H, W = src.shape[:2]
    sx = np.clip(sx, 0, W - 1.001)
    sy = np.clip(sy, 0, H - 1.001)
    ix, iy = sx.astype(np.int32), sy.astype(np.int32)
    fx, fy = sx - ix, sy - iy
    k = np.float32(1.0 / scale)
    gx, hx = (1 - fx) * k, fx * k
    w00 = (gx * (1 - fy)).reshape(-1, 1)
    w01 = (hx * (1 - fy)).reshape(-1, 1)
    w10 = (gx * fy).reshape(-1, 1)
    w11 = (hx * fy).reshape(-1, 1)
    C = src.shape[2] if src.ndim == 3 else 1
    if not src.flags.c_contiguous:      # rotated/mirrored view: gather in 2-D
        def g(yy, xx):
            return src[yy, xx].reshape(-1, C)
        out = g(iy, ix) * w00
        out += g(iy, ix + 1) * w01
        out += g(iy + 1, ix) * w10
        out += g(iy + 1, ix + 1) * w11
        return out.astype(np.float32, copy=False).reshape(ix.shape + ((C,) if src.ndim == 3 else ()))
    flat = src.reshape(-1, C)
    i00 = (iy * W + ix).ravel()
    out = np.empty((i00.size, C), np.float32)
    np.multiply(flat.take(i00, axis=0), w00, out=out, casting="unsafe")
    out += flat.take(i00 + 1, axis=0) * w01
    i00 += W
    out += flat.take(i00, axis=0) * w10
    out += flat.take(i00 + 1, axis=0) * w11
    return out.reshape(ix.shape + ((C,) if src.ndim == 3 else ()))


def straighten(img, angle):
    if not angle:
        return img
    h, w = img.shape[:2]
    return straighten_region(img, angle, (0, 0, w, h))


def detect_tilt(img):
    """Angle (degrees) that squares up the film edge against the holder, or
    None if no clear edge is found. Fits a line to the holder/film boundary
    along each side and takes the median."""
    L = np.log10(np.clip(img.mean(axis=2), 1e-6, None))
    H, W = L.shape
    found = []
    for side in ("left", "right", "top", "bottom"):
        A = L if side in ("left", "right") else L.T       # walk along columns of A
        if side in ("right", "bottom"):
            A = A[:, ::-1]
        n_along, n_across = A.shape
        depth = max(8, int(n_across * 0.12))
        film = np.median(A[int(n_along * .3):int(n_along * .7), depth:depth * 2])
        holder = np.percentile(A[:, :max(3, depth // 4)], 20)
        if film - holder < 0.5:
            continue                                          # no dark holder on this side
        mid = (film + holder) / 2
        pos, at = [], []
        for c in np.linspace(0.1, 0.9, 41):
            r = int(c * n_along)
            band = np.median(A[max(0, r - 3):r + 4, :depth], axis=0)
            idx = np.nonzero(band > mid)[0]
            if idx.size:
                pos.append(idx[0])
                at.append(r)
        if len(pos) < 15:
            continue
        pos, at = np.array(pos, np.float32), np.array(at, np.float32)
        keep = np.abs(pos - np.median(pos)) < max(3.0, 3 * np.median(np.abs(pos - np.median(pos))) + 1)
        if keep.sum() < 12:
            continue
        slope = np.polyfit(at[keep], pos[keep], 1)[0]
        # a frame turned counter-clockwise by t pushes the left edge right going
        # down (+slope), the right edge left (seen mirrored: +slope), the top edge
        # up going right; the fix is the opposite turn
        t = math.degrees(math.atan(slope))
        found.append(-t if side in ("left", "bottom") else t)
    if not found:
        return None
    ang = float(np.median(found))
    if abs(ang) > 5:
        return None
    return round(ang, 2)


# --------------------------------------------------------------------------
# Scan distortion: the copy lens's barrel / pincushion and keystone from a
# camera that isn't quite square to the film. Learned from the frame edges
# (the film's edges and the holder's opening are straight and parallel) and
# undone before anything else, so crop, healing and export all see straight
# edges. Model, in coordinates normalized to the half-diagonal about the
# image centre:  ideal q -> keystone t = q / (1 + a·qx + b·qy)
#                       -> lens   d = t · (1 + k1·|t|²)   (k1 < 0: barrel)
# --------------------------------------------------------------------------

DISTORT_MIN = 0.0015       # below this (in the model's units) it isn't worth correcting


def _dnorm(H, W):
    cx, cy = (W - 1) / 2, (H - 1) / 2
    return cx, cy, math.hypot(cx, cy)


def distort_forward(qx, qy, D, H, W):
    """Ideal (corrected) pixel coords -> where they are in the scan."""
    k1, a, b = D
    cx, cy, R = _dnorm(H, W)
    x, y = (qx - cx) / R, (qy - cy) / R
    w = 1 + a * x + b * y
    tx, ty = x / w, y / w
    f = 1 + k1 * (tx * tx + ty * ty)
    return cx + R * tx * f, cy + R * ty * f


def distort_inverse(px, py, D, H, W):
    """Scan pixel coords -> ideal (corrected) coords."""
    k1, a, b = D
    cx, cy, R = _dnorm(H, W)
    dx, dy = (np.asarray(px, np.float64) - cx) / R, (np.asarray(py, np.float64) - cy) / R
    tx, ty = dx, dy
    for _ in range(6):                       # invert the lens term (k1 is small)
        f = 1 + k1 * (tx * tx + ty * ty)
        tx, ty = dx / f, dy / f
    w = 1 - a * tx - b * ty
    return cx + R * tx / w, cy + R * ty / w


def distort_active(D):
    return D is not None and max(abs(D[0]), abs(D[1]) * 4, abs(D[2]) * 4) >= DISTORT_MIN


def undistort(img, D, pool=None, step=128):
    """The scan with distortion D removed (same size; corners that fall
    outside the scan come out black). Works strip by strip, so a 50 MP
    uint16 scan is fine; pass a ThreadPoolExecutor to use every core."""
    if not distort_active(D):
        return img
    H, W = img.shape[:2]
    out = np.empty_like(img)
    xs = np.arange(W, dtype=np.float32)[None, :]
    integer = np.issubdtype(img.dtype, np.integer)
    top = float(np.iinfo(img.dtype).max) if integer else None

    def strip(y0):
        y1 = min(H, y0 + step)
        ys = np.arange(y0, y1, dtype=np.float32)[:, None]
        sx, sy = distort_forward(np.broadcast_to(xs, (y1 - y0, W)), np.broadcast_to(ys, (y1 - y0, W)),
                                 D, H, W)
        v = bilinear(img, sx.astype(np.float32), sy.astype(np.float32))
        outside = (sx < -0.5) | (sx > W - 0.5) | (sy < -0.5) | (sy > H - 0.5)
        if outside.any():                    # past the scan's edge: black, like the holder
            v.reshape(outside.shape + (-1,))[outside] = 0
        if integer:
            np.clip(v + np.float32(0.5), 0, top, out=v)
        out[y0:y1] = v.astype(img.dtype, copy=False).reshape(out[y0:y1].shape)
    rows = range(0, H, step)
    if pool is not None:
        list(pool.map(strip, rows))
    else:
        for y0 in rows:
            strip(y0)
    return out


def scan_valid_mask(H, W, D):
    """After correcting distortion D: 1 where the picture came from the scan,
    0 where it falls past the scan's edge (left black). None if no correction."""
    if not distort_active(D):
        return None
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    sx, sy = distort_forward(xs, ys, D, H, W)
    return ((sx >= -0.5) & (sx <= W - 0.5) & (sy >= -0.5) & (sy <= H - 0.5)).astype(np.float32)


def keep_inside(crop, valid):
    """Shrink a crop until it holds nothing from past the scan's edge, moving
    whichever side touches the most of it, one pixel at a time."""
    if valid is None:
        return crop
    H, W = valid.shape[:2]
    x0, y0, x1, y1 = crop_box((H, W), crop)
    bad = valid < 0.999
    if not bad[y0:y1, x0:x1].any():
        return crop
    for _ in range(int(0.2 * (H + W))):
        sub = bad[y0:y1, x0:x1]
        if sub.size == 0 or not sub.any():
            break
        cnt = {"t": sub[0].sum(), "b": sub[-1].sum(), "l": sub[:, 0].sum(), "r": sub[:, -1].sum()}
        side = max(cnt, key=cnt.get)
        if cnt[side] == 0:
            break
        if side == "t":
            y0 += 1
        elif side == "b":
            y1 -= 1
        elif side == "l":
            x0 += 1
        else:
            x1 -= 1
        if x1 - x0 < 0.3 * W or y1 - y0 < 0.3 * H:
            return crop                      # something's off: keep what Auto Crop said
    return (x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H)


def auto_crop_corrected(raw, D, p):
    """Auto Crop on the distortion-corrected scan as it will be shown
    (rotated, mirrored, straightened), kept clear of anything past the
    scan's edge that the correction leaves black."""
    geom = undistort(raw, D)
    crop = auto_crop(straighten(orient(geom, p.rot, p.mirror), p.angle), p.mode)
    valid = scan_valid_mask(raw.shape[0], raw.shape[1], D)
    if valid is not None:
        crop = keep_inside(crop, straighten(orient(valid, p.rot, p.mirror), p.angle))
    return crop


def remap_point(u, v, old, new, H, W):
    """A point stored in corrected, normalized coords under correction `old`,
    re-expressed under correction `new` (spots and the film-base marker
    follow the picture when the learned distortion changes)."""
    x, y = u * W, v * H
    if distort_active(old):
        x, y = distort_forward(x, y, old, H, W)
    if distort_active(new):
        x, y = distort_inverse(x, y, new, H, W)
    return float(x) / W, float(y) / H


def _edge_points(lum, box, side, K=28, win=0.035, band=0.012):
    """Subpixel positions of the strongest edge across one side of `box`
    (x0, y0, x1, y1 in px) at K places along it: [(x, y, strength)]."""
    H, W = lum.shape
    vertical = side in ("left", "right")
    x0, y0, x1, y1 = box
    e = {"left": x0, "right": x1, "top": y0, "bottom": y1}[side]
    a0, a1 = (y0, y1) if vertical else (x0, x1)
    n_along, n_across = (H, W) if vertical else (W, H)
    hb = max(2, int(band * n_along))
    w = max(8, int(win * n_across))
    lo, hi = max(2, int(e - w)), min(n_across - 2, int(e + w))
    if hi - lo < 12:
        return np.zeros((0, 3))
    kern = np.array([1, 4, 6, 4, 1], np.float32) / 16
    pts = []
    for t in np.linspace(0.08, 0.92, K):
        a = int(a0 + t * (a1 - a0))
        if a - hb < 0 or a + hb > n_along:
            continue
        prof = lum[a - hb:a + hb, lo:hi].mean(0) if vertical else lum[lo:hi, a - hb:a + hb].mean(1)
        g = np.abs(np.gradient(np.convolve(prof, kern, "same")))
        g[:3] = g[-3:] = 0
        i = int(np.argmax(g))
        d = g[i - 1] - 2 * g[i] + g[i + 1]
        off = 0.5 * (g[i - 1] - g[i + 1]) / d if d < 0 else 0.0
        pos = lo + i + off
        pts.append((pos, a, g[i]) if vertical else (a, pos, g[i]))
    return np.array(pts, np.float64).reshape(-1, 3)


def _clean_side(P, vertical, tol):
    """Drop outliers (a picture edge caught instead of the frame edge) with a
    quadratic fit; None if what's left isn't a clean edge."""
    if len(P) < 10:
        return None
    along, across = (P[:, 1], P[:, 0]) if vertical else (P[:, 0], P[:, 1])
    keep = P[:, 2] > 0.25 * np.median(P[:, 2])
    for _ in range(3):
        if keep.sum() < 10:
            return None
        c = np.polyfit(along[keep], across[keep], 2)
        r = np.abs(across - np.polyval(c, along))
        mad = np.median(r[keep]) + 1e-6
        keep = keep & (r < max(tol, 3.5 * mad))
    if keep.sum() < 10 or np.sqrt(np.mean(r[keep] ** 2)) > tol:
        return None
    return P[keep, :2]


def measure_distortion(raw, crop):
    """Edge points of a scan's frame, for fitting: {side: Nx2 points} in the
    scan's own pixel coords, or None when no clean frame edge shows."""
    H, W = raw.shape[:2]
    if tuple(crop) == FULL:
        return None
    lum = np.log10(np.clip(raw.mean(axis=2), 1e-5, None)).astype(np.float32)
    x0, y0 = crop[0] * W, crop[1] * H
    box = (x0, y0, x0 + crop[2] * W, y0 + crop[3] * H)
    tol = 0.0013 * max(H, W)
    sides = {}
    for side in ("left", "right", "top", "bottom"):
        P = _clean_side(_edge_points(lum, box, side), side in ("left", "right"), tol)
        if P is not None:
            sides[side] = P
    return {"shape": (H, W), "sides": sides} if len(sides) >= 2 else None


def _nelder_mead(f, x0, step, iters=400, tol=1e-12):
    n = len(x0)
    pts = [np.array(x0, float)] + [np.array(x0, float) + np.eye(n)[i] * step[i] for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = np.argsort(vals)
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < tol:
            break
        c = np.mean(pts[:-1], axis=0)
        xr = c + (c - pts[-1])
        fr = f(xr)
        if fr < vals[0]:
            xe = c + 2 * (c - pts[-1])
            fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c)
            fc = f(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0]] + [pts[0] + 0.5 * (p - pts[0]) for p in pts[1:]]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    i = int(np.argmin(vals))
    return pts[i], vals[i]


def fit_distortion(m):
    """The correction (k1, a, b) for one scan's frame edges: every edge
    straight, opposite edges parallel. a (horizontal keystone) needs the top
    and bottom edges, b (vertical keystone) the left and right; a missing
    pair leaves its term out (None)."""
    if not m:
        return None
    H, W = m["shape"]
    tb = "top" in m["sides"] and "bottom" in m["sides"]     # a: scale varies across x
    lr = "left" in m["sides"] and "right" in m["sides"]     # b: scale varies down y
    longest = max(H, W)

    def line_fit(x, y):
        mx, my = x.mean(), y.mean()
        cov = np.cov(np.vstack([x - mx, y - my]))
        ev, evec = np.linalg.eigh(cov)
        n = evec[:, 0]                              # normal of the best line
        res = (x - mx) * n[0] + (y - my) * n[1]
        return math.atan2(evec[1, 1], evec[0, 1]), res

    def cost(v):
        D = (v[0], v[1] if tb else 0.0, v[2] if lr else 0.0)
        if abs(D[0]) > 0.25 or abs(D[1]) > 0.1 or abs(D[2]) > 0.1:
            return 1e12
        total, ang = 0.0, {}
        for side, P in m["sides"].items():
            x, y = distort_inverse(P[:, 0], P[:, 1], D, H, W)
            th, res = line_fit(x, y)
            total += float(np.sum(res ** 2)) / len(res)
            ang[side] = th
        for s1, s2 in (("left", "right"), ("top", "bottom")):
            if s1 in ang and s2 in ang:
                d = (ang[s1] - ang[s2] + math.pi / 2) % math.pi - math.pi / 2
                total += (d * 0.5 * longest) ** 2
        return total

    v, c = _nelder_mead(cost, [0.0, 0.0, 0.0], [0.02, 0.01, 0.01])
    if c > 0.25 * (0.0013 * longest) ** 2 * len(m["sides"]) * 4:
        return None                                  # edges don't fit the model: not a frame
    return (float(v[0]), float(v[1]) if tb else None, float(v[2]) if lr else None)


def learn_distortion(measures):
    """One correction for a set of scans from the same setup: the median of
    each scan's own fit, so one odd frame can't skew it. Returns
    (D, frames used) or (None, 0)."""
    def fit(m):                 # each scan's fit is kept with its measurement:
        if "_fit" not in m:     # learning reruns as frames arrive
            m["_fit"] = fit_distortion(m)
        return m["_fit"]
    fits = [d for d in (fit(m) for m in measures if m) if d is not None]
    if not fits:
        return None, 0

    def med(i):
        vals = [f[i] for f in fits if f[i] is not None]
        return float(np.median(vals)) if vals else 0.0
    return (round(med(0), 5), round(med(1), 5), round(med(2), 5)), len(fits)


def distortion_summary(D, H, W):
    """Plain words for a correction: barrel / pincushion in % of the frame
    height at its edges, and the keystone as an angle."""
    if not distort_active(D):
        return "none"
    cx, cy, R = _dnorm(H, W)
    # TV distortion (SMIA): height of the distorted frame at its side edges vs
    # at its centre; + = pincushion, - = barrel
    xs = np.array([0.0, cx, 0.0, cx])
    ys = np.array([0.0, 0.0, H - 1.0, H - 1.0])
    _, dy = distort_forward(xs, ys, (D[0], 0, 0), H, W)
    A, B = dy[2] - dy[0], dy[3] - dy[1]
    tv = (A - B) / B * 100
    parts = []
    if abs(tv) >= 0.05:
        parts.append(f"{'barrel' if D[0] < 0 else 'pincushion'} {abs(tv):.1f}%")
    ks = math.degrees(math.atan(math.hypot(D[1], D[2])))
    if ks >= 0.05:
        parts.append(f"keystone {ks:.2f}°")
    return ", ".join(parts) or "slight"


def auto_straighten_angle(img, start=0.0):
    """Measure, correct, and re-measure (the edge fit underestimates a
    little each pass). Returns the total angle, or None."""
    total = start
    first = None
    for _ in range(3):
        a = detect_tilt(straighten(img, total))
        if a is None:
            break
        first = True
        total += a
        if abs(a) < 0.05:
            break
    if not first or abs(total) > 6:
        return None
    return 0.0 if abs(total) < 0.1 else round(total, 2)   # below 0.1° isn't visible


# --------------------------------------------------------------------------
# Spots (dust): coordinates live in the raw scan so they survive rotating,
# straightening and re-cropping
# --------------------------------------------------------------------------

def raw_to_work(u, v, rn, raw_hw, p, crop_xy=(0, 0)):
    """Raw-normalized spot -> pixel position in the oriented, straightened,
    cropped working image (whose uncropped size follows raw_hw)."""
    if p.mirror:
        u = 1 - u
    for _ in range(p.rot % 4):
        u, v = v, 1 - u
    H, W = raw_hw if p.rot % 2 == 0 else raw_hw[::-1]
    X, Y = u * W, v * H
    if p.angle:
        cx, cy = (W - 1) / 2, (H - 1) / 2
        a = math.radians(p.angle)
        dx, dy = X - cx, Y - cy
        X, Y = cx + math.cos(a) * dx + math.sin(a) * dy, cy - math.sin(a) * dx + math.cos(a) * dy
    return X - crop_xy[0], Y - crop_xy[1], rn * math.hypot(W, H)


def work_to_raw(x, y, r, raw_hw, p, crop_xy=(0, 0)):
    H, W = raw_hw if p.rot % 2 == 0 else raw_hw[::-1]
    X, Y = x + crop_xy[0], y + crop_xy[1]
    if p.angle:
        cx, cy = (W - 1) / 2, (H - 1) / 2
        a = math.radians(p.angle)
        dx, dy = X - cx, Y - cy
        X, Y = cx + math.cos(a) * dx - math.sin(a) * dy, cy + math.sin(a) * dx + math.cos(a) * dy
    u, v = X / W, Y / H
    for _ in range(p.rot % 4):
        u, v = 1 - v, u
    if p.mirror:
        u = 1 - u
    return u, v, r / math.hypot(W, H)


def _maxf(a, r, axis):
    out = a.copy()
    for k in range(1, r + 1):
        sl_a = [slice(None)] * 2
        sl_b = [slice(None)] * 2
        sl_a[axis], sl_b[axis] = slice(k, None), slice(None, -k)
        np.maximum(out[tuple(sl_a)], a[tuple(sl_b)], out=out[tuple(sl_a)])
        np.maximum(out[tuple(sl_b)], a[tuple(sl_a)], out=out[tuple(sl_b)])
    return out


def detect_dust(raw, crop=FULL):
    """Dust and lint block light, so on the scan they are small, sharp blobs
    darker than their surroundings. Returns candidates as rows
    [u, v, r_norm, strength, opaque, strength/grain, busyness] in
    raw-normalized coordinates. The threshold follows the frame's own grain."""
    L = np.log10(np.clip(raw.mean(axis=2), 1e-6, None))
    H, W = L.shape
    rad = 3
    closed = -_maxf(_maxf(-_maxf(_maxf(L, rad, 0), rad, 1), rad, 0), rad, 1)   # grey closing
    D = closed - L
    cx0, cy0, cx1, cy1 = crop_box(raw.shape, crop)
    core = D[cy0 + (cy1 - cy0) // 10:cy1 - (cy1 - cy0) // 10, cx0 + (cx1 - cx0) // 10:cx1 - (cx1 - cx0) // 10]
    sigma = 1.4826 * float(np.median(np.abs(core - np.median(core)))) + 1e-4   # grain level
    mask = D > max(0.12, 4.5 * sigma)
    # only inside the film area (holder and rebate are noise, not dust)
    x0, y0, x1, y1 = crop_box(raw.shape, crop)
    mx_, my_ = max(4, int((x1 - x0) * 0.01)), max(4, int((y1 - y0) * 0.01))
    inside = np.zeros_like(mask)
    inside[y0 + my_:y1 - my_, x0 + mx_:x1 - mx_] = True
    mask &= inside
    if mask.sum() > 30000:                       # very grainy: keep the strongest
        mask &= D >= np.partition(D[mask], -30000)[-30000]
    ys, xs = np.nonzero(mask)
    if ys.size == 0:
        return np.zeros((0, 7), np.float32)
    floor = np.percentile(L[cy0 + (cy1 - cy0) // 10:cy1 - (cy1 - cy0) // 10,
                            cx0 + (cx1 - cx0) // 10:cx1 - (cx1 - cx0) // 10], 0.05)
    # connected components (8-way) over the few candidate pixels
    idx = {(y, x): i for i, (y, x) in enumerate(zip(ys.tolist(), xs.tolist()))}
    label = [-1] * len(idx)
    out = []
    diag = math.hypot(W, H)
    for start in range(len(label)):
        if label[start] >= 0:
            continue
        stack, members = [start], []
        label[start] = start
        while stack:
            i = stack.pop()
            members.append(i)
            y, x = ys[i], xs[i]
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    j = idx.get((y + dy, x + dx))
                    if j is not None and label[j] < 0:
                        label[j] = start
                        stack.append(j)
        if len(members) > 40:
            continue                                     # too big for dust: picture detail
        my, mx = ys[members], xs[members]
        strength = float(D[my, mx].max())
        opaque = float(L[my, mx].min() < floor - 0.05)   # darker than anything in the picture
        r = math.sqrt(len(members) / math.pi) + 1.2
        cy_, cx_ = float(my.mean()), float(mx.mean())
        # how busy the surroundings are: dust shows on smooth areas (sky, walls,
        # skin); a dark dot among other detail is usually picture
        b = int(r + 7)
        y0_, y1_, x0_, x1_ = max(0, int(cy_) - b), min(H, int(cy_) + b + 1), max(0, int(cx_) - b), min(W, int(cx_) + b + 1)
        yy, xx = np.mgrid[y0_:y1_, x0_:x1_]
        dd = np.hypot(yy - cy_, xx - cx_)
        ring = L[y0_:y1_, x0_:x1_][(dd > r + 1.5) & (dd <= r + 7)]
        busy = float(ring.std()) if ring.size > 8 else 1.0
        out.append([(cx_ + 0.5) / W, (cy_ + 0.5) / H, r / diag,
                    strength, opaque, strength / sigma, busy])
    return np.array(out, np.float32).reshape(-1, 7)


DUST_LEVELS = [("off", "Off"), ("low", "Low"), ("medium", "Medium"), ("high", "High")]


def active_spots(frame):
    """Hand-healed spots plus auto-detected dust for the frame's level."""
    spots = [list(sp) for sp in frame.params.spots]
    lvl = frame.params.dust
    c = getattr(frame, "dust", None)
    if lvl != "off" and c is not None and len(c):
        # strength in log units, and against the frame's own grain (column 5)
        # strength in log units, against the frame's grain (col 5), and only
        # where the surroundings are smooth enough for a speck to show (col 6)
        if lvl == "low":        # opaque specks, far above the grain
            sel = (c[:, 3] > 0.30) & (c[:, 5] > 9) & (c[:, 4] > 0) & (c[:, 6] < 0.12)
        elif lvl == "medium":
            sel = (c[:, 3] > 0.22) & (c[:, 5] > 8) & ((c[:, 4] > 0) | (c[:, 6] < 0.05))
        else:
            sel = (c[:, 3] > 0.15) & (c[:, 5] > 6) & (c[:, 6] < 0.07)
        spots += c[sel, :3].tolist()
    return spots


def heal(img, x, y, r):
    """Replace a round spot with texture from the best-matching nearby patch,
    feathered, with its brightness matched to the spot's surroundings.
    Works in place on a float32 HxWx3 array; returns the box it changed."""
    h, w = img.shape[:2]
    R = r * 1.6 + 1.5
    b = int(math.ceil(R))
    tx0, ty0, tx1, ty1 = int(x) - b, int(y) - b, int(x) + b + 1, int(y) + b + 1
    if tx0 < 0 or ty0 < 0 or tx1 > w or ty1 > h:
        tx0, ty0, tx1, ty1 = max(tx0, 0), max(ty0, 0), min(tx1, w), min(ty1, h)
        if tx1 - tx0 < 3 or ty1 - ty0 < 3:
            return None
    yy, xx = np.mgrid[ty0:ty1, tx0:tx1].astype(np.float32)
    dist = np.hypot(xx - x, yy - y)
    m = np.clip((R - dist) / max(R - r, 1.0), 0, 1)[..., None]
    ring = (dist > r) & (dist <= R)
    tgt = img[ty0:ty1, tx0:tx1]
    if ring.sum() < 4:
        return None
    t_ring = tgt[ring]
    best, best_cost = None, None
    d = 2.4 * R + 1
    for k in range(12):
        th = k * math.pi / 6
        ox, oy = int(round(d * math.cos(th))), int(round(d * math.sin(th)))
        sx0, sy0, sx1, sy1 = tx0 + ox, ty0 + oy, tx1 + ox, ty1 + oy
        if sx0 < 0 or sy0 < 0 or sx1 > w or sy1 > h:
            continue
        src = img[sy0:sy1, sx0:sx1]
        cost = float(np.abs(np.log(src[ring] + 1e-4) - np.log(t_ring + 1e-4)).mean())
        cost += 0.5 * float(np.log(src.std(axis=(0, 1)).mean() + 1e-4) -
                            np.log(tgt[ring].std(axis=0).mean() + 1e-4)) ** 2
        if best_cost is None or cost < best_cost:
            best, best_cost = src, cost
    if best is None:
        return None
    gain = np.clip((t_ring.mean(axis=0) + 1e-5) / (best[ring].mean(axis=0) + 1e-5), 0.5, 2.0)
    img[ty0:ty1, tx0:tx1] = tgt * (1 - m) + best * gain * m
    return tx0, ty0, tx1, ty1


def work_image(frame, src=None, crop=True, heal_spots=True):
    """The frame as it is converted: oriented, straightened, cropped and
    healed, in linear light. `src` defaults to the working preview."""
    p = frame.params
    img = frame.preview if src is None else src
    o = straighten(orient(img, p.rot, p.mirror), p.angle)
    x0 = y0 = 0
    if crop:
        x0, y0, x1, y1 = crop_box(o.shape, p.crop)
        o = o[y0:y1, x0:x1]
    spots = active_spots(frame) if heal_spots else []
    if spots:
        o = np.array(o, np.float32, copy=True)
        raw_hw = img.shape[:2]
        for u, v, rn in spots:
            x, y, r = raw_to_work(u, v, rn, raw_hw, p, (x0, y0))
            if -r < x < o.shape[1] + r and -r < y < o.shape[0] + r:
                heal(o, x, y, max(r, 1.0))
    return o


def render_tile(full, scale, p, lv, coef, spots, box, out_w):
    """Render part of a frame from the full-resolution scan, for zooming in.
    box = (x0, y0, x1, y1) as fractions of the working (cropped) image;
    out_w = rough output width in pixels. Returns (uint8 image, actual box)."""
    o = orient(full, p.rot, p.mirror)
    FH, FW = o.shape[:2]
    x0, y0, x1, y1 = crop_box(o.shape, p.crop)
    w, h = x1 - x0, y1 - y0
    bx0, by0 = max(0, int(box[0] * w)), max(0, int(box[1] * h))
    bx1, by1 = min(w, int(math.ceil(box[2] * w))), min(h, int(math.ceil(box[3] * h)))
    if bx1 - bx0 < 8 or by1 - by0 < 8:
        return None, box
    s = max(1, int((bx1 - bx0) / max(out_w, 1)))       # scan pixels per output pixel
    step = max(1, s // 2)
    k = max(1, int(round(s / step)))                     # anti-alias by block averaging
    reg = straighten_region(o, p.angle, (x0 + bx0, y0 + by0, x0 + bx1, y0 + by1), scale, step) \
        if p.angle else o[y0 + by0:y0 + by1:step, x0 + bx0:x0 + bx1:step].astype(np.float32) / np.float32(scale)
    if coef is not None:
        cy, cx = (FH - 1) / 2, (FW - 1) / 2
        ys = (np.arange(y0 + by0, y0 + by1, step, dtype=np.float32)[:reg.shape[0]] - cy)[:, None]
        xs = (np.arange(x0 + bx0, x0 + bx1, step, dtype=np.float32)[:reg.shape[1]] - cx)[None, :]
        r = np.sqrt(ys * ys + xs * xs) / np.float32(math.hypot(cy, cx))
        reg *= falloff_gain(r, coef)
    if spots:
        reg = np.ascontiguousarray(reg)
        for u, v, rn in spots:
            x, y, rr = raw_to_work(u, v, rn, full.shape[:2], p, (x0, y0))
            tx, ty, tr = (x - bx0) / step, (y - by0) / step, rr / step
            if -tr < tx < reg.shape[1] + tr and -tr < ty < reg.shape[0] + tr:
                heal(reg, tx, ty, max(tr, 1.0))
    if k > 1:
        hh, ww = reg.shape[0] // k * k, reg.shape[1] // k * k
        reg = reg[:hh, :ww].reshape(hh // k, k, ww // k, k, 3).mean(axis=(1, 3))
    out = render_u8(reg, lv, p)
    ex = bx0 + out.shape[1] * step * k
    ey = by0 + out.shape[0] * step * k
    return out, (bx0 / w, by0 / h, min(ex, w) / w, min(ey, h) / h)


def geom_source(frame):
    """The scan as captured (no falloff fix) but with distortion removed:
    what Auto Crop and Auto Straighten look at."""
    src = frame.raw_preview if frame.raw_preview is not None else frame.preview
    return undistort(src, frame.distort)


def dkey(img):
    """Scan size and orientation (unlike falloff, keystone isn't symmetric,
    so portrait and landscape scans differ)."""
    return f"{img.shape[0]}x{img.shape[1]}"


def droll(frame):
    """Distortion is learned per roll: the scans in one folder, of one size."""
    return os.path.dirname(os.path.abspath(frame.path)) + "|" + dkey(frame.raw_preview)


def distort_close(A, B, H, W):
    """True if two corrections move no point by more than ~0.04% of the frame."""
    if not distort_active(A) and not distort_active(B):
        return True
    A = A if distort_active(A) else (0.0, 0.0, 0.0)
    B = B if distort_active(B) else (0.0, 0.0, 0.0)
    xs = np.array([0.0, W - 1.0, 0.0, W - 1.0, (W - 1) / 2, 0.0])
    ys = np.array([0.0, 0.0, H - 1.0, H - 1.0, 0.0, (H - 1) / 2])
    ax, ay = distort_forward(xs, ys, A, H, W)
    bx, by = distort_forward(xs, ys, B, H, W)
    return float(np.hypot(ax - bx, ay - by).max()) < 0.0004 * max(H, W)


def init_frame(frame: Frame, use_auto_crop: bool):
    p = frame.params
    src = geom_source(frame)
    if use_auto_crop:
        raw = frame.raw_preview if frame.raw_preview is not None else frame.preview
        p.crop = auto_crop_corrected(raw, frame.distort, p) if frame.distort else \
            auto_crop(straighten(orient(src, p.rot, p.mirror), p.angle), p.mode)
    else:
        p.crop = FULL
    p.crop_auto = use_auto_crop
    recalc(frame)


def recalc(frame: Frame):
    """Re-read the frame's own levels; colour negatives also get Auto WB.
    Slides and B&W start neutral (C/M/Y 1.00)."""
    p = frame.params
    img = work_image(frame, heal_spots=False)
    frame.levels = analyze(img, p.mode, frame_base(frame))
    cmy = auto_wb(img, frame.levels, p) if p.mode == "color" else (1.0, 1.0, 1.0)
    p.c, p.m, p.y = cmy
    frame.auto_cmy = cmy
    frame.levels.gain = auto_gain(img, frame.levels, p)
    frame.locked = None


def before_params(frame):
    """The frame's settings without your edits: same geometry and reading,
    default tone, automatic colour, no dust removal or healing."""
    p = frame.params
    b = Params(mode=p.mode, rot=p.rot, mirror=p.mirror, crop=p.crop, angle=p.angle,
               base=p.base, base_at=p.base_at)
    if p.mode == "color":
        b.c, b.m, b.y = frame.auto_cmy
    return b


def frame_base(frame):
    """The picked film base if it applies (not for slides: their rebate is black)."""
    p = frame.params
    return p.base if (p.base is not None and p.mode != "slide") else None


def relevel(frame: Frame):
    """Re-read levels and Auto WB but keep the user's C/M/Y trims on top."""
    p = frame.params
    trims = (p.c - frame.auto_cmy[0], p.m - frame.auto_cmy[1], p.y - frame.auto_cmy[2])
    recalc(frame)
    if p.mode == "color":
        p.c, p.m, p.y = (round(min(max(a + t, 0.5), 2.0), 2) for a, t in zip(frame.auto_cmy, trims))


ROLL = "roll analysis"      # Frame.locked value for frames sharing the roll's reading


def analyze_roll(frames, base=None):
    """One reading for a whole roll: film base, density range, colour balance
    and exposure from all its frames pooled, so frames shot in the same
    light print the same (a lab printing the roll at one setting).
    Returns (Levels, auto C/M/Y)."""
    mode = frames[0].params.mode
    pooled = np.concatenate([roll_sample(f, roll_n(frames)) for f in frames])
    lv = analyze(pooled, mode, base if mode != "slide" else None)
    p = Params(mode=mode)
    cmy = auto_wb(pooled, lv, p) if mode == "color" else (1.0, 1.0, 1.0)
    p.c, p.m, p.y = cmy
    lv.gain = auto_gain(pooled, lv, p)
    return lv, tuple(cmy)


def roll_n(frames):
    """Samples per frame for roll analysis (about 600k pixels in all)."""
    return max(15_000, 600_000 // max(len(frames), 1))


def roll_key(frame):
    """Which roll a frame belongs to: its folder and film type."""
    return frame.params.mode, os.path.dirname(os.path.abspath(frame.path))


def roll_sample(frame, n):
    """Pixel samples of a frame's picture area, cached until its geometry changes."""
    p = frame.params
    key = (id(frame.preview), p.rot, p.mirror, p.angle, tuple(p.crop), n)
    if frame.roll_cache is None or frame.roll_cache[0] != key:
        frame.roll_cache = (key, _sample(work_image(frame, heal_spots=False), n=n))
    return frame.roll_cache[1]


def apply_roll(frames, lv, cmy, n=None):
    """Give frames the roll's reading (film base, density range, colour),
    keeping each frame's own C/M/Y trims. Exposure: with Auto Exposure on,
    each frame's brightness is still evened out on top of the roll's
    reading; with it off the whole roll prints at one exposure, like a lab."""
    n = n or roll_n(frames)
    for f in frames:
        p = f.params
        trims = (p.c - f.auto_cmy[0], p.m - f.auto_cmy[1], p.y - f.auto_cmy[2]) \
            if f.levels is not None else (0.0, 0.0, 0.0)
        f.levels = Levels(hi=lv.hi.copy(), lo=lv.lo.copy(), gain=lv.gain)
        f.auto_cmy = cmy
        if p.mode == "color":
            p.c, p.m, p.y = (round(min(max(a + t, 0.5), 2.0), 2) for a, t in zip(cmy, trims))
        else:
            p.c = p.m = p.y = 1.0
        f.levels.gain = auto_gain(roll_sample(f, n), f.levels, p) if AUTO_EXPOSURE else lv.gain
        f.locked = ROLL


def sample_base(frame, u, v):
    """Median linear RGB of the working preview around raw-normalized (u, v)."""
    img = frame.preview
    H, W = img.shape[:2]
    r = max(3, int(0.006 * max(H, W)))
    x, y = int(round(u * (W - 1))), int(round(v * (H - 1)))
    patch = img[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].reshape(-1, 3)
    if patch.size == 0:
        return None
    return [float(c) for c in np.median(patch, axis=0)]


def check_base_pick(frame, u, v, base):
    """Why a picked spot can't be the film base, or None if it can.
    The base is the clear film outside the picture: as thin as the thinnest
    shadow (so not the holder or the picture's darker parts), and the
    picture area itself is never base when the frame is cropped."""
    p = frame.params
    if tuple(p.crop) != FULL:
        x, y, _ = raw_to_work(u, v, 0, frame.preview.shape[:2], p)
        o_h, o_w = (frame.preview.shape[:2] if p.rot % 2 == 0 else frame.preview.shape[1::-1])
        x0, y0, x1, y1 = crop_box((o_h, o_w), p.crop)
        pad = 0.01 * max(o_w, o_h)
        if x0 + pad < x < x1 - pad and y0 + pad < y < y1 - pad:
            return ("That's inside the picture — click the clear film outside the crop: "
                    "between frames or along the sprocket edge")
    img = work_image(frame, heal_spots=False)
    lv = analyze(img, p.mode)
    b = np.log10(np.clip(np.asarray(base, np.float64), 1e-6, None))
    # clear film is never denser than the picture's thinnest shadow (noise allowance 0.05)
    if float(b.mean()) < float(np.mean(lv.hi)) - 0.06:
        return ("That spot is denser than the thinnest part of the picture, so it isn't clear "
                "film base (the holder's edge?). If your holder hides the film between frames, "
                "leave the base on automatic")
    return None


def snapshot(frame: Frame):
    return (frame, copy_params(frame.params), frame.levels, frame.auto_cmy,
            frame.locked, frame.skip)


def copy_params(p):
    return replace(p, spots=[list(sp) for sp in p.spots])


def restore(snap):
    frame, params, levels, auto_cmy, locked, skip = snap
    frame.params, frame.levels = copy_params(params), levels
    frame.auto_cmy, frame.locked, frame.skip = auto_cmy, locked, skip


def reorient_crop(crop, src_rot, src_mirror, dst_rot, dst_mirror):
    """Express a crop made in one orientation in another orientation."""
    c = rot_rect(crop, -src_rot)
    if src_mirror:
        c = mirror_rect(c)
    if dst_mirror:
        c = mirror_rect(c)
    return rot_rect(c, dst_rot)


def shape_key(img):
    """Scan size, either way round: the lens falloff is the same when the
    camera is turned, and it's radial so it needs no rotating."""
    h, w = img.shape[:2]
    return f"{max(h, w)}x{min(h, w)}"


def to_qimage(arr_u8: np.ndarray) -> QImage:
    h, w = arr_u8.shape[:2]
    return QImage(arr_u8.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


def unique_path(path):
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(path):
        path = f"{base}_{i}{ext}"
        i += 1
    return path


# --------------------------------------------------------------------------
# Metadata: read the scan's date/camera, write sRGB + EXIF into exports
# --------------------------------------------------------------------------

def read_exif_basic(path):
    """Make, Model and DateTimeOriginal from a TIFF-style RAW (CR2, NEF, ARW,
    DNG, RW2, ORF, PEF...) or the TIFF blocks inside a CR3. Best effort."""
    import struct
    out = {}
    try:
        with open(path, "rb") as fh:
            data = fh.read(1 << 20)
    except OSError:
        return out
    starts = [0] if data[:2] in (b"II", b"MM") else []
    for magic in (b"II*\x00", b"MM\x00*"):
        k = data.find(magic, 1)
        while k != -1 and len(starts) < 6:
            starts.append(k)
            k = data.find(magic, k + 1)
    for base in starts:
        try:
            bo = "<" if data[base:base + 2] == b"II" else ">"
            ifd = struct.unpack(bo + "I", data[base + 4:base + 8])[0]
            todo = [ifd]
            seen = set()
            while todo:
                off = todo.pop()
                if off in seen or base + off + 2 > len(data):
                    continue
                seen.add(off)
                n = struct.unpack(bo + "H", data[base + off:base + off + 2])[0]
                if n > 500:
                    continue
                for e in range(n):
                    p0 = base + off + 2 + e * 12
                    tag, typ, cnt = struct.unpack(bo + "HHI", data[p0:p0 + 8])
                    val = data[p0 + 8:p0 + 12]
                    if tag == 0x8769 and typ in (4, 13):
                        todo.append(struct.unpack(bo + "I", val)[0])
                    elif typ == 2 and tag in (0x010F, 0x0110, 0x0132, 0x9003):
                        if cnt <= 4:
                            raw = val[:cnt]
                        else:
                            vo = struct.unpack(bo + "I", val)[0]
                            raw = data[base + vo:base + vo + cnt]
                        txt = raw.split(b"\x00")[0].decode("ascii", "ignore").strip()
                        key = {0x010F: "make", 0x0110: "model", 0x0132: "datetime", 0x9003: "taken"}[tag]
                        if txt and key not in out:
                            out[key] = txt
        except (struct.error, ValueError):
            continue
    return out


_SRGB = None


def srgb_icc():
    global _SRGB
    if _SRGB is None:
        try:
            from PySide6.QtGui import QColorSpace
            _SRGB = bytes(QColorSpace(QColorSpace.NamedColorSpace.SRgb).iccProfile())
        except Exception:  # noqa: BLE001
            _SRGB = b""
    return _SRGB


def export_meta(src_path, info):
    """Metadata for an exported file: the scan's date plus what the user
    typed (film stock, camera, photographer)."""
    import unicodedata

    def ascii_(t):            # EXIF/TIFF text is plain ASCII: "Ilford Delta" not "Ilförd Délta"
        t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
        return " ".join(t.split())

    ex = read_exif_basic(src_path)
    date = ascii_(ex.get("taken") or ex.get("datetime") or "")
    film, camera, artist = (ascii_(info.get(k, "")) for k in ("film", "camera", "artist"))
    desc = " - ".join(v for v in (film, camera) if v)
    return dict(date=date, film=film, camera=camera, artist=artist, description=desc,
                software=ascii_(f"{ORG_NAME} {APP_NAME} {APP_VERSION}"))


def save_jpeg(path, arr_u8, quality, meta):
    """JPEG with embedded sRGB profile and EXIF (Pillow), or Qt as a fallback."""
    try:
        from PIL import Image
        im = Image.fromarray(arr_u8, "RGB")
        exif = Image.Exif()
        if meta.get("description"):
            exif[0x010E] = meta["description"]
        if meta.get("camera"):
            exif[0x0110] = meta["camera"]
        if meta.get("artist"):
            exif[0x013B] = meta["artist"]
        exif[0x0131] = meta.get("software", "")
        if meta.get("date"):
            exif[0x0132] = meta["date"]
            exif.get_ifd(0x8769)[0x9003] = meta["date"]
        im.save(path, "JPEG", quality=int(quality), icc_profile=srgb_icc() or None,
                exif=exif.tobytes(), subsampling=0 if quality >= 90 else 2, optimize=False)
        return True
    except ImportError:
        q = to_qimage(arr_u8)
        try:
            from PySide6.QtGui import QColorSpace
            q.setColorSpace(QColorSpace(QColorSpace.NamedColorSpace.SRgb))
        except Exception:  # noqa: BLE001
            pass
        return q.save(path, "JPEG", int(quality))


def save_tiff(path, arr_u16, meta):
    extra = []
    if meta.get("artist"):
        extra.append((315, "s", 0, meta["artist"], True))
    if meta.get("camera"):
        extra.append((272, "s", 0, meta["camera"], True))
    icc = srgb_icc()
    if icc:
        extra.append((34675, "B", len(icc), icc, True))
    kw = dict(photometric="rgb", software=meta.get("software", ""), extratags=extra)
    if meta.get("description"):
        kw["description"] = meta["description"]
    if meta.get("date"):
        kw["datetime"] = meta["date"]
    try:
        tifffile.imwrite(path, arr_u16, metadata=None, **kw)
    except TypeError:          # older tifffile without some keywords
        tifffile.imwrite(path, arr_u16, photometric="rgb", extratags=extra)


# --------------------------------------------------------------------------
# Sidecars: each frame's edits saved next to its scan
# --------------------------------------------------------------------------
SIDECAR_EXT = ".negconv.json"


def _sidecar_fallback(path):
    import hashlib
    from PySide6.QtCore import QStandardPaths
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    h = hashlib.sha1(os.path.abspath(path).encode("utf-8")).hexdigest()[:20]
    return os.path.join(base or os.path.expanduser("~"), "sidecars", h + ".json")


def trash_name():
    return "Recycle Bin" if sys.platform == "win32" else "Trash"


def move_to_trash(path):
    """Move a file to the system Trash / Recycle Bin. True when it's gone from
    its folder (or wasn't there). Qt's own (native on Mac and Windows) first,
    then send2trash (the freedesktop.org Trash on Linux)."""
    if not os.path.lexists(path):
        return True
    try:
        if QFile.moveToTrash(path) and not os.path.lexists(path):
            return True
    except Exception:
        pass
    try:
        from send2trash import send2trash
        send2trash(path)
    except Exception:
        return False
    return not os.path.lexists(path)


def delete_scan_files(path, permanently=False):
    """Remove a scan and its saved edits. Returns True if the scan is gone."""
    gone = (lambda p: _remove(p)) if permanently else move_to_trash
    if not gone(path):
        return False
    side = path + SIDECAR_EXT
    if not gone(side):
        _remove(side)
    _remove(_sidecar_fallback(path))
    return True


def _remove(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def save_sidecar(frame):
    p = frame.params
    data = {
        "app": APP_NAME, "version": APP_VERSION, "file": frame.name,
        "params": {**asdict(p), "crop": list(p.crop), "spots": [list(map(float, sp)) for sp in p.spots]},
        "levels": None if frame.levels is None else {
            "hi": [float(v) for v in frame.levels.hi], "lo": [float(v) for v in frame.levels.lo],
            "gain": float(frame.levels.gain)},
        "auto_cmy": list(map(float, frame.auto_cmy)), "locked": frame.locked, "skip": frame.skip,
        "distort": list(frame.distort) if frame.distort else None,
    }
    text = json.dumps(data, indent=1)
    for target in (frame.path + SIDECAR_EXT, _sidecar_fallback(frame.path)):
        try:
            os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
            tmp = target + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(tmp, target)
            return target
        except OSError:
            continue
    return None


def load_sidecar(path):
    for target in (path + SIDECAR_EXT, _sidecar_fallback(path)):
        try:
            with open(target, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            continue
    return None


def apply_sidecar(frame, data):
    """Restore saved edits. Returns True if levels were restored too."""
    known = {f for f in Params.__dataclass_fields__}
    pd = {k: v for k, v in (data.get("params") or {}).items() if k in known}
    if "crop" in pd:
        pd["crop"] = tuple(float(v) for v in pd["crop"])
    if "spots" in pd:
        pd["spots"] = [list(map(float, sp)) for sp in pd["spots"]]
    pd.setdefault("crop_auto", False)        # older saves: treat the crop as yours
    frame.params = Params(**pd)
    frame.skip = bool(data.get("skip", False))
    frame.locked = data.get("locked")
    if data.get("auto_cmy"):
        frame.auto_cmy = tuple(float(v) for v in data["auto_cmy"])
    lv = data.get("levels")
    if lv:
        frame.levels = Levels(hi=np.array(lv["hi"], np.float32), lo=np.array(lv["lo"], np.float32),
                              gain=float(lv.get("gain", 1.0)))
        return True
    return False


# --------------------------------------------------------------------------
# Workers
# --------------------------------------------------------------------------

class Loader(QThread):
    loaded = Signal(object, object)          # frame, error or None

    def __init__(self, frames, use_auto_crop, mode="color", lens=None, distort=None):
        super().__init__()
        self.frames = frames
        self.use_auto_crop = use_auto_crop
        self.mode = mode
        self.lens = lens or {}          # "HxW" -> falloff coef to apply
        self.distort = distort or {}    # roll ("folder|HxW") or size ("HxW") -> correction
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    def run(self):
        from concurrent.futures import ThreadPoolExecutor
        workers = max(1, min(4, os.cpu_count() or 2, len(self.frames)))
        with ThreadPoolExecutor(max_workers=workers) as pool:   # LibRaw runs in parallel
            list(pool.map(self._one, self.frames))
        prune_preview_cache()

    def _one(self, f):
        if not self._cancel.is_set():
            try:
                raw = cached_preview(f.path)
                saved = load_sidecar(f.path)
                mode = (saved or {}).get("params", {}).get("mode", self.mode)
                crop_raw = auto_crop(raw, mode)
                env = lens_envelope(raw, crop_raw) if mode != "slide" else None
                dmeas = measure_distortion(raw, crop_raw)
                k = dkey(raw)
                D = self.distort.get(os.path.dirname(os.path.abspath(f.path)) + "|" + k) or self.distort.get(k)
                D = tuple(D) if distort_active(D) else None
                geom = undistort(raw, D)
                crop = auto_crop_corrected(raw, D, Params(mode=mode)) if D else crop_raw
                dust = detect_dust(geom, crop)
                preview = undistort(lens_correct(raw, self.lens.get(shape_key(raw))), D)
                # everything computed: swap it in at once (the frame may be on screen)
                f.raw_preview, f.env, f.dmeas, f.dust, f.distort = raw, env, dmeas, dust, D
                f.preview = preview
                f.thumb_src = downscale(preview, THUMB_SRC_MAX)
                f.roll_cache = None
                if saved:                       # pick up where you left off
                    f.touched = True
                    restored = apply_sidecar(f, saved)
                    old = saved.get("distort")
                    old = tuple(old) if old else None
                    if old != D:                # spots were placed under another correction
                        H, W = raw.shape[:2]
                        p = f.params
                        p.spots = [[*remap_point(u, v, old, D, H, W), r] for u, v, r in p.spots]
                        if p.base_at:
                            p.base_at = list(remap_point(p.base_at[0], p.base_at[1], old, D, H, W))
                    p = f.params
                    if self.use_auto_crop and p.crop_auto and D != old:
                        p.crop = auto_crop_corrected(raw, D, p)
                        restored = False
                    if not restored:
                        trims = (p.c - f.auto_cmy[0], p.m - f.auto_cmy[1], p.y - f.auto_cmy[2])
                        recalc(f)
                        if p.mode == "color":
                            p.c, p.m, p.y = (round(min(max(a + t, 0.5), 2.0), 2)
                                             for a, t in zip(f.auto_cmy, trims))
                else:
                    f.params.mode = self.mode
                    f.params.crop = crop if self.use_auto_crop else FULL
                    recalc(f)
                self.loaded.emit(f, None)
            except Exception as e:  # noqa: BLE001
                f.preview = None
                self.loaded.emit(f, str(e))


REPO = "computersandrew/Negative-Converter"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"


def release_url(url):
    """The update notice only ever links to this project's own release pages,
    whatever the update check returned."""
    url = str(url or "")
    return url if url.startswith(f"https://github.com/{REPO}/releases/") else RELEASES_URL


def open_web_link(url):
    """Open a link from release notes in the browser: web pages only, never
    local files or other kinds of link."""
    if url.scheme() in ("https", "http"):
        QDesktopServices.openUrl(url)


def version_tuple(v):
    """'v1.3.10' -> (1, 3, 10); anything unparsable sorts lowest."""
    import re
    nums = re.findall(r"\d+", str(v).split("-")[0].split("+")[0])
    return tuple(int(n) for n in nums[:4]) or (0,)


class UpdateChecker(QThread):
    """Asks GitHub for the latest release (one small HTTPS request; nothing
    about you or your photos is sent)."""
    result = Signal(object, object)      # dict(tag, version, url, notes) or None, error or None

    def run(self):
        import ssl
        import urllib.request
        try:
            try:
                import certifi
                ctx = ssl.create_default_context(cafile=certifi.where())
            except ImportError:
                ctx = ssl.create_default_context()
            req = urllib.request.Request(
                f"https://api.github.com/repos/{REPO}/releases/latest",
                headers={"Accept": "application/vnd.github+json",
                         "User-Agent": f"NegativeConverter/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
                data = json.loads(r.read().decode("utf-8"))
            tag = str(data.get("tag_name", ""))
            self.result.emit(dict(tag=tag, version=tag.lstrip("vV"),
                                  url=release_url(data.get("html_url")),
                                  notes=data.get("body") or ""), None)
        except Exception as e:  # noqa: BLE001 - offline, rate limited, ...
            self.result.emit(None, str(e))


def user_data_dirs():
    """Folders where the app keeps settings, saved-edit backups and the preview cache."""
    from PySide6.QtCore import QStandardPaths
    out = []
    for loc in (QStandardPaths.StandardLocation.AppDataLocation,
                QStandardPaths.StandardLocation.AppLocalDataLocation,
                QStandardPaths.StandardLocation.CacheLocation):
        d = QStandardPaths.writableLocation(loc)
        if d and d not in out:
            out.append(d)
    return out


def remove_user_data(settings):
    """Delete settings, saved-edit backups and the preview cache. The
    .negconv.json files next to your scans are left alone."""
    import shutil
    settings.clear()
    settings.sync()
    path = settings.fileName()
    if path and os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass
    for d in user_data_dirs():
        shutil.rmtree(d, ignore_errors=True)
        parent = os.path.dirname(d)                 # ".../RPI Photo Club" if now empty
        try:
            if os.path.basename(parent) == ORG_NAME and not os.listdir(parent):
                os.rmdir(parent)
        except OSError:
            pass


def install_kind():
    """How this copy was installed: 'source', 'windows', 'mac', 'appimage',
    'deb', 'rpm' or 'linux'."""
    if not getattr(sys, "frozen", False):
        return "source"
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "mac"
    if os.environ.get("APPIMAGE"):
        return "appimage"
    if os.path.realpath(sys.executable).startswith("/opt/negative-converter/"):
        if os.path.exists("/var/lib/dpkg/info/negative-converter.list"):
            return "deb"
        return "rpm"
    return "linux"


def fit_megapixels(w, h, max_mp):
    """Size that fits within max_mp megapixels (0 = no limit)."""
    if not max_mp or w * h <= max_mp * 1e6:
        return w, h
    k = math.sqrt(max_mp * 1e6 / (w * h))
    return max(1, int(w * k)), max(1, int(h * k))


def resize_u16(arr, w, h):
    """High-quality downscale of a uint16 RGB array via Qt's RGBA64 path."""
    H, W = arr.shape[:2]
    rgba = np.empty((H, W, 4), np.uint16)
    rgba[..., :3] = arr
    rgba[..., 3] = 65535
    q = QImage(rgba.data, W, H, W * 8, QImage.Format.Format_RGBA64)
    q = q.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                 Qt.TransformationMode.SmoothTransformation)
    bpl = q.bytesPerLine()
    buf = np.frombuffer(q.constBits(), np.uint16, count=bpl // 2 * h)
    return buf.reshape(h, bpl // 2)[:, : w * 4].reshape(h, w, 4)[..., :3].copy()


class Reprocessor(QThread):
    """Recomputes loaded frames for a new distortion correction: the
    corrected preview, dust map and automatic crop. It only computes; the
    main thread applies the results on top of the frames' current edits, so
    nothing you change meanwhile is lost."""
    done = Signal(object, object)            # frame, results dict

    def __init__(self, frames, dmap, lens):
        super().__init__()
        self.jobs = [(f, copy_params(f.params)) for f in frames]
        self.dmap, self.lens = dmap, lens
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    def run(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 2, len(self.jobs)))) as pool:
            list(pool.map(self._one, self.jobs))

    def _one(self, job):
        f, p = job
        if self._cancel.is_set():
            return
        try:
            raw = f.raw_preview
            k = dkey(raw)
            D = self.dmap.get(os.path.dirname(os.path.abspath(f.path)) + "|" + k) or self.dmap.get(k)
            D = tuple(D) if distort_active(D) else None
            geom = undistort(raw, D)
            crop_raw = auto_crop(geom, p.mode)
            self.done.emit(f, dict(
                D=D, dust=detect_dust(geom, crop_raw),
                preview=undistort(lens_correct(raw, self.lens.get(shape_key(raw))), D),
                crop=auto_crop_corrected(raw, D, p),
                geom_of=(p.rot, p.mirror, p.angle, p.mode)))
        except Exception as e:  # noqa: BLE001
            self.done.emit(f, dict(error=str(e)))


class FullLoader(QThread):
    """Reads one frame's full-resolution scan for zooming."""
    loaded = Signal(object, object, float)      # frame, array, scale

    def __init__(self, frame):
        super().__init__()
        self.frame = frame

    def run(self):
        try:
            arr, scale = read_array(self.frame.path, preview=False)
            if distort_active(self.frame.distort):
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=max(1, min(8, os.cpu_count() or 2))) as pool:
                    arr = undistort(arr, self.frame.distort, pool)
            self.loaded.emit(self.frame, arr, float(scale))
        except Exception:  # noqa: BLE001
            self.loaded.emit(self.frame, None, 1.0)


class TileWorker(QThread):
    done = Signal(int, object, object, object)   # request id, frame, QImage, box

    def __init__(self, req, frame, full, scale, p, lv, coef, spots, box, out_w):
        super().__init__()
        self.args = (req, frame, full, scale, p, lv, coef, spots, box, out_w)

    def run(self):
        req, frame, full, scale, p, lv, coef, spots, box, out_w = self.args
        try:
            out, real = render_tile(full, scale, p, lv, coef, spots, box, out_w)
            self.done.emit(req, frame, None if out is None else to_qimage(out), real)
        except Exception:  # noqa: BLE001
            self.done.emit(req, frame, None, box)


# Export sizes: one click each, several at once go into their own subfolders.
EXPORT_TIERS = (
    # key, button label, quality, max megapixels (0 = full size), subfolder, what it's for
    ("standard", "Standard", 85, 12.0, "Standard", "12 MP JPEG · about 5 MB · sharing, web"),
    ("large", "Large", 92, 24.0, "Large", "24 MP JPEG · about 20 MB · prints"),
    ("full", "Full res", 92, 0.0, "Full res", "Full size · JPEG about 35 MB, 16-bit TIFF about 250 MB"),
)


def export_tiers(keys, full_fmt="jpg"):
    """The export settings for the chosen sizes (keys from EXPORT_TIERS)."""
    chosen = [t for t in EXPORT_TIERS if t[0] in keys] or [EXPORT_TIERS[0]]
    sub = len(chosen) > 1
    return [dict(key=k, fmt=full_fmt if k == "full" else "jpg", quality=q, max_mp=mp,
                 sub=folder if sub else None) for k, _, q, mp, folder, _ in chosen]


class Exporter(QThread):
    progress = Signal(int, str)
    finished_all = Signal(list, list)

    def __init__(self, jobs, outdir, fmt="jpg", quality=92, max_mp=0.0, info=None, tiers=None):
        super().__init__()
        self.jobs, self.outdir = jobs, outdir
        # each output for every image; one scan decode serves them all
        self.tiers = tiers or [dict(fmt=fmt, quality=int(quality), max_mp=float(max_mp), sub=None)]
        self.info = info or {}
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    def run(self):
        from concurrent.futures import ThreadPoolExecutor
        cores = os.cpu_count() or 2
        # a few frames at once (each holds a full-size scan, ~300 MB), and
        # every frame's strips spread over the remaining cores
        job_workers = max(1, min(len(self.jobs), 3 if cores >= 8 else 2 if cores >= 4 else 1))
        done, errors = [None] * len(self.jobs), []
        lock = threading.Lock()
        count = [0]

        def one(i):
            job = list(self.jobs[i])
            job += [None, [], None][len(job) - 3:]
            path, p, lv, coef, spots, D = job[:6]
            out = job[6] if len(job) > 6 else None
            name = os.path.basename(path)
            if self._cancel.is_set():
                return
            try:
                done[i] = self._export_one(path, p, lv, coef, spots or [], D, out)
            except Exception as e:  # noqa: BLE001
                if not self._cancel.is_set():
                    with lock:
                        errors.append(f"{name}: {e}")
            with lock:
                count[0] += 1
                nxt = next((os.path.basename(j[0]) for j in self.jobs[count[0]:count[0] + 1]), "")
                self.progress.emit(count[0], nxt)

        self.progress.emit(0, os.path.basename(self.jobs[0][0]) if self.jobs else "")
        try:
            with ThreadPoolExecutor(max_workers=max(1, min(8, cores))) as strips, \
                    ThreadPoolExecutor(max_workers=job_workers) as frames:
                self._strips = strips
                list(frames.map(one, range(len(self.jobs))))
        except Exception as e:  # noqa: BLE001 - never leave the progress dialog hanging
            errors.append(str(e))
        self.progress.emit(len(self.jobs), "")
        self.results = done                 # per job: the file written, or None
        self.finished_all.emit([d for d in done if d], errors)

    def _decode(self, path, p):
        """Full-size scan, or LibRaw's 2x2 half-size one when the export is
        capped at a quarter of the pixels anyway (about twice as fast to
        decode and four times less to convert, at no visible cost)."""
        arr, scale = read_array(path, preview=False) if not self._can_halve(path, p) \
            else read_array(path, preview=True)
        return arr, scale

    def _can_halve(self, path, p):
        caps = [t["max_mp"] for t in self.tiers]
        if not all(caps) or os.path.splitext(path)[1].lower() not in RAW_EXTS or rawpy is None:
            return False
        try:
            with rawpy.imread(path) as raw:
                H, W = raw.sizes.height, raw.sizes.width
                if raw.sizes.flip in (5, 6):        # portrait camera orientation
                    H, W = W, H
        except Exception:  # noqa: BLE001
            return False
        if p.rot % 2:
            H, W = W, H
        w, h = int(W * p.crop[2]), int(H * p.crop[3])
        nw, _ = fit_megapixels(w, h, max(caps))
        return nw * 2 <= w

    def _export_one(self, path, p, lv, coef, spots, D=None, out_stem=None):
        arr, scale = self._decode(path, p)
        arr = undistort(arr, D, getattr(self, "_strips", None))
        raw_hw = arr.shape[:2]
        arr = np.ascontiguousarray(orient(arr, p.rot, p.mirror))
        FH, FW = arr.shape[:2]
        x0, y0, x1, y1 = crop_box(arr.shape, p.crop)
        w, h = x1 - x0, y1 - y0

        def region(bx0, by0, bx1, by1):
            """Linear, lens-corrected, straightened pixels for a box given in
            crop coordinates."""
            gx0, gy0, gx1, gy1 = x0 + bx0, y0 + by0, x0 + bx1, y0 + by1
            if p.angle:
                reg = straighten_region(arr, p.angle, (gx0, gy0, gx1, gy1), scale)
            else:
                reg = arr[gy0:gy1, gx0:gx1].astype(np.float32) / np.float32(scale)
            if coef is not None:
                reg *= falloff_gain_box(FH, FW, gy0, gy1, gx0, gx1, coef)
            return reg

        # heal spots first, as small patches pasted in while rendering
        patches = []
        for u, v, rn in spots:
            x, y, r = raw_to_work(u, v, rn, raw_hw, p, (x0, y0))
            r = max(r, 1.0)
            reach = int(r * 1.6 * 3.8 + 6)
            bx0, by0 = max(0, int(x) - reach), max(0, int(y) - reach)
            bx1, by1 = min(w, int(x) + reach + 1), min(h, int(y) + reach + 1)
            if bx1 - bx0 < 4 or by1 - by0 < 4:
                continue
            reg = region(bx0, by0, bx1, by1)
            box = heal(reg, x - bx0, y - by0, r)
            if box:
                tx0, ty0, tx1, ty1 = box
                patches.append((bx0 + tx0, by0 + ty0, reg[ty0:ty1, tx0:tx1].copy()))

        want16 = any(t["fmt"] == "tif" for t in self.tiers)
        want8 = any(t["fmt"] != "tif" for t in self.tiers)
        out16 = np.empty((h, w, 3), np.uint16) if want16 else None
        out8 = np.empty((h, w, 3), np.uint8) if want8 else None
        step = 128

        def strip(r0):
            if self._cancel.is_set():
                return
            r1 = min(h, r0 + step)
            chunk = region(0, r0, w, r1)
            for px, py, patch in patches:
                ph, pw = patch.shape[:2]
                a, b = max(py, r0), min(py + ph, r1)
                if a < b:
                    chunk[a - r0:b - r0, px:px + pw] = patch[a - py:b - py, :w - px]
            y = render(chunk, lv, p)
            if out8 is not None:
                out8[r0:r1] = (y * np.float32(255) + np.float32(0.5)).astype(np.uint8)
            if out16 is not None:
                y *= np.float32(65535)
                y += np.float32(0.5)
                out16[r0:r1] = y.astype(np.uint16)

        pool = getattr(self, "_strips", None)
        if pool is not None:
            list(pool.map(strip, range(0, h, step)))
        else:
            for r0 in range(0, h, step):
                strip(r0)
        if self._cancel.is_set():
            raise RuntimeError("cancelled")
        arr = None                       # free the full-size scan before resizing / saving

        meta = export_meta(path, self.info)
        stem = out_stem or os.path.splitext(os.path.basename(path))[0]
        first = None
        for t in self.tiers:
            if self._cancel.is_set():
                raise RuntimeError("cancelled")
            folder = os.path.join(self.outdir, t["sub"]) if t.get("sub") else self.outdir
            os.makedirs(folder, exist_ok=True)
            nw, nh = fit_megapixels(w, h, t["max_mp"])
            ext = ".tif" if t["fmt"] == "tif" else ".jpg"
            # a fixed name (auto-export) overwrites that image's own earlier file
            dest = os.path.join(folder, stem + ext) if out_stem else \
                unique_path(os.path.join(folder, stem + ext))
            if t["fmt"] == "tif":
                img = resize_u16(out16, nw, nh) if (nw, nh) != (w, h) else out16
                save_tiff(dest, img, meta)
            else:
                img = out8
                if (nw, nh) != (w, h):
                    q = to_qimage(out8).scaled(nw, nh, Qt.AspectRatioMode.IgnoreAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation)
                    q = q.convertToFormat(QImage.Format.Format_RGB888)
                    bpl = q.bytesPerLine()
                    img = np.frombuffer(q.constBits(), np.uint8, count=bpl * nh) \
                        .reshape(nh, bpl)[:, :nw * 3].reshape(nh, nw, 3).copy()
                if not save_jpeg(dest, img, t["quality"], meta):
                    raise RuntimeError("could not write JPEG")
            img = None
            first = first or dest
        return first


class ExportDialog(QDialog):
    """Sizes (Standard / Large / Full res, one or several), metadata and the
    new output folder."""

    def __init__(self, parent, count, default_parent, settings, auto=False):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Auto-Export" if auto else "Export")
        self.setMinimumWidth(600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(14)

        head = QLabel("Export each new frame" if auto else
                      f"Export {count} image{'s' if count != 1 else ''}")
        head.setObjectName("dlghead")
        lay.addWidget(head)
        bar = QFrame()
        bar.setObjectName("redrule")
        lay.addWidget(bar)

        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(12)
        lay.addLayout(g)

        # sizes: click one or several
        g.addWidget(self._lab("Size"), 0, 0, Qt.AlignmentFlag.AlignTop)
        saved = settings.value("exp_tiers", None)
        if saved is None:                          # carry over the old size setting
            mp = settings.value("exp_mp", 0.0, type=float)
            saved = "full" if not mp else "standard" if mp <= 14 else "large"
        keys = set(str(saved).split(","))
        sizes, caps = QHBoxLayout(), QHBoxLayout()
        sizes.setSpacing(8)
        caps.setSpacing(8)
        self.tier_btns, self.tier_caps = {}, {}
        for i, (key, label, q, mp, _, what) in enumerate(EXPORT_TIERS):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(key in keys)
            b.setToolTip(what)
            b.toggled.connect(lambda on, k=key: self._tier_toggled(k, on))
            cap = QLabel()
            cap.setObjectName("muted")
            cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tier_btns[key], self.tier_caps[key] = b, cap
            sizes.addWidget(b, 1)
            caps.addWidget(cap, 1)
        if not any(b.isChecked() for b in self.tier_btns.values()):
            self.tier_btns["standard"].setChecked(True)
        g.addLayout(sizes, 0, 1, 1, 2)
        g.addLayout(caps, 1, 1, 1, 2)

        g.addWidget(self._lab("Full res as"), 2, 0)
        fr = QHBoxLayout()
        fr.setSpacing(8)
        self.full_jpg = QPushButton("JPEG")
        self.full_tif = QPushButton("TIFF 16-bit")
        self._full_group = QButtonGroup(self)
        for b in (self.full_jpg, self.full_tif):
            b.setCheckable(True)
            self._full_group.addButton(b)
            fr.addWidget(b, 1)
        (self.full_tif if settings.value("exp_fullfmt", settings.value("exp_fmt", "jpg")) == "tif"
         else self.full_jpg).setChecked(True)
        self._full_group.buttonToggled.connect(lambda *_: self._sizes_changed())
        fr.addStretch(1)
        g.addLayout(fr, 2, 1, 1, 2)

        self.size_note = QLabel()
        self.size_note.setObjectName("muted")
        self.size_note.setWordWrap(True)
        g.addWidget(self.size_note, 3, 1, 1, 2)

        g.addWidget(self._lab("Save in"), 4, 0)
        self.parent_dir = QLineEdit(settings.value("exp_parent", default_parent))
        g.addWidget(self.parent_dir, 4, 1)
        browse = button("Choose…", self._browse)
        g.addWidget(browse, 4, 2)

        g.addWidget(self._lab("New folder"), 5, 0)
        self.folder = QLineEdit(f"Converted {datetime.now():%Y-%m-%d %H%M}")
        g.addWidget(self.folder, 5, 1, 1, 2)

        g.addWidget(self._lab("Film stock"), 6, 0)
        self.film = QLineEdit(settings.value("exp_film", ""))
        self.film.setPlaceholderText("e.g. Kodak Portra 400")
        g.addWidget(self.film, 6, 1, 1, 2)
        g.addWidget(self._lab("Camera"), 7, 0)
        self.camera = QLineEdit(settings.value("exp_camera", ""))
        self.camera.setPlaceholderText("e.g. Pentax K1000")
        g.addWidget(self.camera, 7, 1, 1, 2)
        g.addWidget(self._lab("Photographer"), 8, 0)
        self.artist = QLineEdit(settings.value("exp_artist", ""))
        self.artist.setPlaceholderText("optional")
        g.addWidget(self.artist, 8, 1, 1, 2)
        note = QLabel("Saved into every file with the sRGB colour profile and the scan's date.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        g.addWidget(note, 9, 1, 1, 2)

        self.open_after = QCheckBox("Open folder when done")
        self.open_after.setChecked(settings.value("exp_open", True, type=bool))
        g.addWidget(self.open_after, 10, 1, 1, 2)
        self.open_after.setVisible(not auto)
        g.setColumnStretch(1, 1)

        self._sizes_changed()

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = button("Cancel", self.reject)
        ok = button("Start" if auto else "Export", self.accept, "primary")
        ok.setDefault(True)
        cancel.setFixedWidth(110)
        ok.setFixedWidth(110)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addSpacing(6)
        lay.addLayout(row)
        self._auto = auto

    @staticmethod
    def _lab(t):
        lab = QLabel(t)
        lab.setObjectName("muted")
        return lab

    def _tier_toggled(self, key, on):
        if not on and not any(b.isChecked() for b in self.tier_btns.values()):
            self.tier_btns[key].setChecked(True)   # always at least one size
            return
        self._sizes_changed()

    def tier_keys(self):
        return [k for k, *_ in EXPORT_TIERS if self.tier_btns[k].isChecked()]

    def full_fmt(self):
        return "tif" if self.full_tif.isChecked() else "jpg"

    def _sizes_changed(self):
        keys = self.tier_keys()
        full = "full" in keys
        self.full_jpg.setEnabled(full)
        self.full_tif.setEnabled(full)
        tif = self.full_fmt() == "tif"
        self.tier_caps["standard"].setText("12 MP JPEG · ~5 MB")
        self.tier_caps["large"].setText("24 MP JPEG · ~20 MB")
        self.tier_caps["full"].setText("16-bit TIFF · ~250 MB" if tif else "Full JPEG · ~35 MB")
        self.size_note.setText(
            ("Each size goes into its own subfolder. " if len(keys) > 1 else "") +
            "File sizes are typical for a 35 mm camera scan.")

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Save exports in", self.parent_dir.text())
        if d:
            self.parent_dir.setText(d)

    def accept(self):
        parent = self.parent_dir.text().strip()
        name = "".join(ch for ch in self.folder.text().strip()
                       if ch.isalnum() or ch in " ._-").strip() or "Converted"
        if not os.path.isdir(parent):
            QMessageBox.warning(self, "Export", "Choose a folder that exists to save in.")
            return
        dest = os.path.join(parent, name)
        n = 2
        while os.path.exists(dest):
            dest = os.path.join(parent, f"{name} {n}")
            n += 1
        try:
            os.makedirs(dest)
        except OSError as e:
            QMessageBox.warning(self, "Export", f"Couldn't create the folder:\n{e}")
            return
        self.dest = dest
        s = self.settings
        s.setValue("exp_tiers", ",".join(self.tier_keys()))
        s.setValue("exp_fullfmt", self.full_fmt())
        s.setValue("exp_parent", parent)
        if not self._auto:
            s.setValue("exp_open", self.open_after.isChecked())
        s.setValue("exp_film", self.film.text().strip())
        s.setValue("exp_camera", self.camera.text().strip())
        s.setValue("exp_artist", self.artist.text().strip())
        super().accept()

    def options(self):
        return dict(tiers=export_tiers(self.tier_keys(), self.full_fmt()),
                    info=dict(film=self.film.text().strip(), camera=self.camera.text().strip(),
                              artist=self.artist.text().strip()))


# --------------------------------------------------------------------------
# Contact sheet
# --------------------------------------------------------------------------

SHEET_PAGES = {"letter": ("Letter", 8.5, 11.0), "a4": ("A4", 8.27, 11.69),
               "tabloid": ("Tabloid / 11×17", 11.0, 17.0)}
SHEET_DPI = 300


def sheet_layout(n, cols, page_w, page_h, dpi=SHEET_DPI, cell_ratio=2 / 3):
    """Pixel layout of a contact sheet page: returns dict with margins,
    header height, cell size and how many rows fit per page."""
    m = int(0.4 * dpi)
    head = int(0.62 * dpi)
    foot = int(0.25 * dpi)
    gap = int(0.06 * dpi)
    label = int(0.16 * dpi)
    W, H = int(page_w * dpi), int(page_h * dpi)
    cw = (W - 2 * m - (cols - 1) * gap) / cols
    ch = cw * cell_ratio + label
    rows = max(1, int((H - 2 * m - head - foot + gap) // (ch + gap)))
    per = rows * cols
    pages = max(1, -(-n // per))
    return dict(W=W, H=H, m=m, head=head, foot=foot, gap=gap, label=label,
                cw=cw, ch=ch, img_h=cw * cell_ratio, rows=rows, per=per, pages=pages)


def frame_aspect(frame):
    """Height / width of the frame as cropped and displayed."""
    H, W = frame.preview.shape[:2]
    if frame.params.rot % 2:
        H, W = W, H
    return (H * frame.params.crop[3]) / max(W * frame.params.crop[2], 1)


def sheet_cell_ratio(frames):
    """Cell shape for a sheet: the roll's typical frame shape (portrait rolls
    get tall cells so their frames aren't shrunk)."""
    if not frames:
        return 2 / 3
    return float(min(max(np.median([frame_aspect(f) for f in frames]), 0.45), 1.6))


def frame_print(frame, max_side):
    """The frame as converted (crop, healing and all), max_side px long."""
    out = render_u8(work_image(frame), frame.levels, frame.params)
    q = to_qimage(out)
    if max(q.width(), q.height()) > max_side:
        q = q.scaled(max_side, max_side, Qt.AspectRatioMode.KeepAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    return q


def paint_sheet_page(painter, L, items, page_no, opts):
    """items: [(number, name, QImage)] for this page."""
    dark = opts["background"] == "black"
    bg, fg, mut = (QColor("#111111"), QColor("#F2F2F2"), QColor("#9A9A9A")) if dark else \
        (QColor("#FFFFFF"), QColor("#111111"), QColor("#6B6B6B"))
    W, H, m = L["W"], L["H"], L["m"]
    painter.fillRect(QRectF(0, 0, W, H), bg)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    def font(px, bold=False):
        f = QFont()
        f.setFamilies(FONT_STACK)
        f.setPixelSize(max(6, int(px)))
        f.setBold(bold)
        return f
    dpi = SHEET_DPI
    # header: title, details, accent rule
    painter.setPen(fg)
    painter.setFont(font(0.2 * dpi, True))
    painter.drawText(QRectF(m, m, W - 2 * m, 0.28 * dpi),
                     Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, opts["title"])
    painter.setFont(font(0.085 * dpi))
    painter.setPen(mut)
    right = opts["subtitle"] + (f"   ·   page {page_no + 1} of {L['pages']}" if L["pages"] > 1 else "")
    painter.drawText(QRectF(m, m, W - 2 * m, 0.28 * dpi),
                     Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right)
    painter.fillRect(QRectF(m, m + 0.36 * dpi, W - 2 * m, max(2, 0.018 * dpi)), QColor(opts["accent"]))
    # frames
    top = m + L["head"]
    painter.setFont(font(0.075 * dpi))
    for i, (num, name, img) in enumerate(items):
        r, c = divmod(i, opts["cols"])
        x = m + c * (L["cw"] + L["gap"])
        y = top + r * (L["ch"] + L["gap"])
        if img is not None and not img.isNull():
            s = min(L["cw"] / img.width(), L["img_h"] / img.height())
            w, h = img.width() * s, img.height() * s
            painter.drawImage(QRectF(x + (L["cw"] - w) / 2, y + (L["img_h"] - h) / 2, w, h), img)
        if opts["labels"]:
            painter.setPen(fg)
            lab = f"{num:02d}" + (f"   {name}" if opts["names"] else "")
            painter.drawText(QRectF(x, y + L["img_h"] + 0.02 * dpi, L["cw"], L["label"]),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                             painter.fontMetrics().elidedText(lab, Qt.TextElideMode.ElideMiddle, int(L["cw"])))
    # footer
    painter.setPen(mut)
    painter.setFont(font(0.07 * dpi))
    painter.drawText(QRectF(m, H - m - L["foot"] + 0.05 * dpi, W - 2 * m, L["foot"]),
                     Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                     f"{ORG_NAME}  ·  {APP_NAME} {APP_VERSION}")
    painter.drawText(QRectF(m, H - m - L["foot"] + 0.05 * dpi, W - 2 * m, L["foot"]),
                     Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                     datetime.now().strftime("%Y-%m-%d"))


def make_contact_sheet(frames, path_base, opts, progress=None):
    """Render the frames onto contact sheet page(s). opts: title, subtitle,
    cols, page, landscape, background, labels, names, fmt ("pdf"/"jpg"),
    accent. Returns the list of files written. progress(i) may return False
    to cancel."""
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter
    _, pw, ph = SHEET_PAGES[opts["page"]]
    if opts["landscape"]:
        pw, ph = ph, pw
    L = sheet_layout(len(frames), opts["cols"], pw, ph, cell_ratio=sheet_cell_ratio(frames))
    side = int(max(L["cw"], L["img_h"]) * 1.15)
    items = []
    for i, f in enumerate(frames):
        if progress and progress(i) is False:
            return []
        items.append((i + 1, f.name, frame_print(f, side)))
    pages = [items[k:k + L["per"]] for k in range(0, len(items), L["per"])] or [[]]
    written = []
    if opts["fmt"] == "pdf":
        path = path_base + ".pdf"
        pdf = QPdfWriter(path)
        pdf.setResolution(SHEET_DPI)
        size = {"letter": QPageSize.PageSizeId.Letter, "a4": QPageSize.PageSizeId.A4,
                "tabloid": QPageSize.PageSizeId.Tabloid}[opts["page"]]
        pdf.setPageLayout(QPageLayout(QPageSize(size), QPageLayout.Orientation.Landscape
                                      if opts["landscape"] else QPageLayout.Orientation.Portrait,
                                      QMarginsF(0, 0, 0, 0)))
        pdf.setTitle(opts["title"])
        pdf.setCreator(f"{APP_NAME} {APP_VERSION}")
        painter = QPainter(pdf)
        # map our 300-dpi layout onto the device whatever its exact pixel size
        sx = pdf.width() / L["W"]
        for n, page in enumerate(pages):
            if n:
                pdf.newPage()
            painter.resetTransform()
            painter.scale(sx, sx)
            paint_sheet_page(painter, L, page, n, opts)
        painter.end()
        written.append(path)
    else:
        for n, page in enumerate(pages):
            img = QImage(L["W"], L["H"], QImage.Format.Format_RGB888)
            painter = QPainter(img)
            paint_sheet_page(painter, L, page, n, opts)
            painter.end()
            path = path_base + (f" {n + 1}" if len(pages) > 1 else "") + ".jpg"
            img.setDotsPerMeterX(int(SHEET_DPI / 0.0254))
            img.setDotsPerMeterY(int(SHEET_DPI / 0.0254))
            if not img.save(path, "JPG", 92):
                raise OSError(f"couldn't write {path}")
            written.append(path)
    return written


class ContactSheetDialog(QDialog):
    """Title, layout and format of a contact sheet."""

    def __init__(self, parent, count, default_dir, default_title, settings, cell_ratio=2 / 3):
        super().__init__(parent)
        self.settings = settings
        self.cell_ratio = cell_ratio
        self.setWindowTitle("Contact Sheet")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(14)
        head = QLabel(f"Contact sheet of {count} image{'s' if count != 1 else ''}")
        head.setObjectName("dlghead")
        lay.addWidget(head)
        bar = QFrame()
        bar.setObjectName("redrule")
        lay.addWidget(bar)
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(12)
        lay.addLayout(g)
        lab = ExportDialog._lab

        g.addWidget(lab("Title"), 0, 0)
        self.title = QLineEdit(default_title)
        g.addWidget(self.title, 0, 1, 1, 2)
        g.addWidget(lab("Details"), 1, 0)
        self.subtitle = QLineEdit(settings.value("cs_sub", ""))
        self.subtitle.setPlaceholderText("e.g. Portra 400 · Pentax K1000 · Troy, NY")
        g.addWidget(self.subtitle, 1, 1, 1, 2)

        g.addWidget(lab("Format"), 2, 0)
        self.fmt = QComboBox()
        self.fmt.addItem("PDF", "pdf")
        self.fmt.addItem("JPEG (one per page)", "jpg")
        self.fmt.setCurrentIndex(max(0, self.fmt.findData(settings.value("cs_fmt", "pdf"))))
        g.addWidget(self.fmt, 2, 1, 1, 2)

        g.addWidget(lab("Page"), 3, 0)
        self.page = QComboBox()
        for k, (name, _, _) in SHEET_PAGES.items():
            self.page.addItem(name, k)
        self.page.setCurrentIndex(max(0, self.page.findData(settings.value("cs_page", "letter"))))
        g.addWidget(self.page, 3, 1)
        self.landscape = QCheckBox("Landscape")
        self.landscape.setChecked(settings.value("cs_land", False, type=bool))
        g.addWidget(self.landscape, 3, 2)

        g.addWidget(lab("Columns"), 4, 0)
        self.cols = QComboBox()
        for n in range(3, 11):
            self.cols.addItem(str(n), n)
        cols = settings.value("cs_cols", 0, type=int)
        if not cols:      # first sheet: fewest columns that fit the roll on one Letter page
            cols = next((c for c in range(5, 9)
                         if sheet_layout(count, c, 8.5, 11.0, cell_ratio=cell_ratio)["pages"] == 1), 6)
        self.cols.setCurrentIndex(max(0, self.cols.findData(cols)))
        g.addWidget(self.cols, 4, 1)
        self.fit = QLabel()
        self.fit.setObjectName("muted")
        g.addWidget(self.fit, 4, 2)

        g.addWidget(lab("Background"), 5, 0)
        self.bg = QComboBox()
        self.bg.addItem("Black (like film)", "black")
        self.bg.addItem("White (saves ink)", "white")
        self.bg.setCurrentIndex(max(0, self.bg.findData(settings.value("cs_bg", "black"))))
        g.addWidget(self.bg, 5, 1, 1, 2)

        g.addWidget(lab("Labels"), 6, 0)
        self.labels = QCheckBox("Frame numbers")
        self.labels.setChecked(settings.value("cs_labels", True, type=bool))
        self.names = QCheckBox("File names")
        self.names.setChecked(settings.value("cs_names", True, type=bool))
        g.addWidget(self.labels, 6, 1)
        g.addWidget(self.names, 6, 2)
        self.labels.toggled.connect(self.names.setEnabled)
        self.names.setEnabled(self.labels.isChecked())

        g.addWidget(lab("Save in"), 7, 0)
        self.dir = QLineEdit(default_dir)
        g.addWidget(self.dir, 7, 1)
        g.addWidget(button("Choose…", self._browse), 7, 2)
        self.open_after = QCheckBox("Open when done")
        self.open_after.setChecked(settings.value("cs_open", True, type=bool))
        g.addWidget(self.open_after, 8, 1, 1, 2)
        g.setColumnStretch(1, 1)

        self.count = count
        for w in (self.page, self.cols):
            w.currentIndexChanged.connect(self._update_fit)
        self.landscape.toggled.connect(self._update_fit)
        self._update_fit()

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = button("Cancel", self.reject)
        ok = button("Make Sheet", self.accept, "primary")
        ok.setDefault(True)
        cancel.setFixedWidth(110)
        ok.setFixedWidth(120)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addSpacing(6)
        lay.addLayout(row)

    def _update_fit(self):
        _, pw, ph = SHEET_PAGES[self.page.currentData()]
        if self.landscape.isChecked():
            pw, ph = ph, pw
        L = sheet_layout(self.count, self.cols.currentData(), pw, ph, cell_ratio=self.cell_ratio)
        pages = L["pages"]
        self.fit.setText(f"{L['per']} per page · {pages} page{'s' if pages != 1 else ''}")

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Save contact sheet in", self.dir.text())
        if d:
            self.dir.setText(d)

    def accept(self):
        if not os.path.isdir(self.dir.text().strip()):
            QMessageBox.warning(self, "Contact Sheet", "Choose a folder that exists to save in.")
            return
        s = self.settings
        s.setValue("cs_sub", self.subtitle.text().strip())
        s.setValue("cs_fmt", self.fmt.currentData())
        s.setValue("cs_page", self.page.currentData())
        s.setValue("cs_land", self.landscape.isChecked())
        s.setValue("cs_cols", self.cols.currentData())
        s.setValue("cs_bg", self.bg.currentData())
        s.setValue("cs_labels", self.labels.isChecked())
        s.setValue("cs_names", self.names.isChecked())
        s.setValue("cs_open", self.open_after.isChecked())
        super().accept()

    def path_base(self):
        title = self.title.text().strip() or "Contact sheet"
        name = "".join(ch for ch in title if ch.isalnum() or ch in " ._-").strip() or "Contact sheet"
        base = os.path.join(self.dir.text().strip(), f"{name} contact sheet")
        cand, n = base, 2
        ext = "." + self.fmt.currentData()
        while os.path.exists(cand + ext) or os.path.exists(cand + " 1" + ext):
            cand = f"{base} {n}"
            n += 1
        return cand

    def options(self):
        return dict(title=self.title.text().strip() or "Contact sheet",
                    subtitle=self.subtitle.text().strip(), cols=self.cols.currentData(),
                    page=self.page.currentData(), landscape=self.landscape.isChecked(),
                    background=self.bg.currentData(), labels=self.labels.isChecked(),
                    names=self.names.isChecked() and self.labels.isChecked(),
                    fmt=self.fmt.currentData(), accent=RPI_RED)


class PasteDialog(QDialog):
    """Choose which settings to paste, and onto which images."""

    GROUPS = [
        ("tone", "Tone", "Contrast, Density, Saturation / Tone", True),
        ("look", "Look", "Standard / Frontier / Soft print curve", True),
        ("colour", "Colour adjustments", "C/M/Y trims, added on top of each image's own Auto WB", True),
        ("lock", "Lock colour to this frame",
         "Use this frame's film reading and white balance for all of them. "
         "Best for one roll shot in the same light", False),
        ("film", "Film type", "Color negative / Black & white / Slide", True),
        ("rotation", "Rotation, flip & straighten", "", False),
        ("dust", "Dust removal level", "The automatic dust setting (not hand-healed spots)", True),
        ("crop", "Crop", "Same crop box on every image", False),
    ]

    def __init__(self, parent, src_name, n_selected, n_all, settings):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Paste Settings")
        self.setMinimumWidth(500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)
        head = QLabel(f"Paste settings from {src_name}")
        head.setObjectName("dlghead")
        lay.addWidget(head)
        rule = QFrame()
        rule.setObjectName("redrule")
        lay.addWidget(rule)

        self.boxes = {}
        for key, label, hint, default in self.GROUPS:
            cb = QCheckBox(label.replace("&", "&&"))
            cb.setChecked(settings.value(f"paste_{key}", default, type=bool))
            lay.addWidget(cb)
            if hint:
                h = QLabel(hint)
                h.setObjectName("muted")
                h.setWordWrap(True)
                h.setContentsMargins(25, 0, 0, 4)
                lay.addWidget(h)
            self.boxes[key] = cb
        self.boxes["lock"].toggled.connect(self._lock_toggled)
        self._lock_toggled(self.boxes["lock"].isChecked())

        lay.addSpacing(6)
        to = QLabel("Paste to")
        to.setObjectName("muted")
        lay.addWidget(to)
        self.r_sel = QRadioButton(f"Selected images ({n_selected})")
        self.r_all = QRadioButton(f"All other images ({n_all})")
        self.r_sel.setEnabled(n_selected > 0)
        (self.r_sel if n_selected > 1 else self.r_all).setChecked(True)
        lay.addWidget(self.r_sel)
        lay.addWidget(self.r_all)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = button("Cancel", self.reject)
        ok = button("Paste", self.accept, "primary")
        ok.setDefault(True)
        cancel.setFixedWidth(110)
        ok.setFixedWidth(110)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addSpacing(8)
        lay.addLayout(row)

    def _lock_toggled(self, on):
        # locking already carries this frame's colour, so the trims option is moot
        self.boxes["colour"].setEnabled(not on)

    def accept(self):
        for key, cb in self.boxes.items():
            self.settings.setValue(f"paste_{key}", cb.isChecked())
        super().accept()

    def options(self):
        o = {k: cb.isChecked() and cb.isEnabled() for k, cb in self.boxes.items()}
        o["selected"] = self.r_sel.isChecked()
        return o


# --------------------------------------------------------------------------
# Widgets
# --------------------------------------------------------------------------

class ImageView(QWidget):
    """Preview with an optional crop editor and a spot-healing brush."""
    cropEdited = Signal()
    cropApply = Signal()                       # double-click inside the crop box
    healAdd = Signal(float, float, float)      # x, y, radius in image pixels
    healRemove = Signal(float, float)
    basePicked = Signal(float, float)          # x, y in image pixels (film-base picker)
    viewChanged = Signal()                     # zoom or pan changed
    ZOOMS = {1: 3.0, 2: 10.0, 3: 16.0}         # single / double / triple click

    def __init__(self):
        super().__init__()
        self.heal_mode = False
        self.brush = 6.0                       # radius in image pixels
        self.spots_px = []                     # [(x, y, r, manual)] for drawing
        self._cursor = None
        self.setMouseTracking(True)
        self._pix: QPixmap | None = None
        self.zoom = 1.0                        # 1 = fit to window
        self.center = (0.5, 0.5)               # view centre, fractions of the image
        self.hires = None                      # (QPixmap, box) from the full-res scan
        self._press = None
        self._panned = False
        self._clicks = 0
        self._click_pos = None
        self._click_timer = QTimer(self, singleShot=True)
        self._click_timer.timeout.connect(self._clicks_done)
        self.message = "Add images or drop RAW files here"
        self.crop_mode = False
        self.crop = FULL
        self.ratio: float | None = None
        self._drag = None
        self.pick_mode = False                 # film-base picker
        self.base_marker = None                # (x, y) image px of the picked base
        self.before_pix: QPixmap | None = None  # the frame without your edits
        self.show_before = False               # held \ : whole view shows "before"
        self.split: float | None = None        # before/after divider, fraction of image width
        self._split_drag = False
        self.setMinimumSize(360, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_pixmap(self, pix):
        self._pix = pix
        self.update()

    def image_rect(self) -> QRectF:
        if not self._pix:
            return QRectF()
        W, H = self.width(), self.height()
        pw, ph = self._pix.width(), self._pix.height()
        s = min(W / pw, H / ph) * self.zoom
        w, h = pw * s, ph * s
        if self.zoom <= 1.0:
            return QRectF((W - w) / 2, (H - h) / 2, w, h)
        cx, cy = self._clamped_center(w, h)
        return QRectF(W / 2 - cx * w, H / 2 - cy * h, w, h)

    def _clamped_center(self, w, h):
        W, H = self.width(), self.height()
        cx, cy = self.center
        cx = 0.5 if w <= W else min(max(cx, W / 2 / w), 1 - W / 2 / w)
        cy = 0.5 if h <= H else min(max(cy, H / 2 / h), 1 - H / 2 / h)
        return cx, cy

    # --- zoom ---
    def visible_box(self):
        """Visible part of the image as fractions (x0, y0, x1, y1)."""
        r = self.image_rect()
        if r.width() <= 0:
            return (0, 0, 1, 1)
        x0 = max(0.0, -r.x() / r.width())
        y0 = max(0.0, -r.y() / r.height())
        x1 = min(1.0, (self.width() - r.x()) / r.width())
        y1 = min(1.0, (self.height() - r.y()) / r.height())
        return (x0, y0, x1, y1)

    def zoom_to(self, level, pos=None):
        if not self._pix:
            return
        r = self.image_rect()
        if pos is None:
            pos = QPointF(self.width() / 2, self.height() / 2)
        u = (pos.x() - r.x()) / max(r.width(), 1)
        v = (pos.y() - r.y()) / max(r.height(), 1)
        self.zoom = float(level)
        if level > 1.0:
            nr = self.image_rect()
            # keep the clicked point under the cursor
            self.center = ((self.width() / 2 - (pos.x() - u * nr.width())) / nr.width(),
                           (self.height() / 2 - (pos.y() - v * nr.height())) / nr.height())
            self.center = self._clamped_center(nr.width(), nr.height())
        else:
            self.center = (0.5, 0.5)
            self.hires = None
        self.update()
        self.viewChanged.emit()

    def reset_zoom(self):
        self.zoom, self.center, self.hires = 1.0, (0.5, 0.5), None
        self.update()

    def set_hires(self, pix, box):
        self.hires = (pix, box) if pix is not None else None
        self.update()

    def _clicks_done(self):
        n, pos = self._clicks, self._click_pos
        self._clicks = 0
        if self.zoom > 1.0 and n == 1:
            self.zoom_to(1.0)
        else:
            self.zoom_to(self.ZOOMS[min(n, 3)], pos)

    def mouseDoubleClickEvent(self, e):
        if self.crop_mode and self._pix and e.button() == Qt.MouseButton.LeftButton \
                and self.crop != FULL and self._crop_hit(e.position()) == "move":
            self._drag = None
            self.cropApply.emit()
            return
        self.mousePressEvent(e)          # count it like any other click

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(BG))
        if not self._pix:
            p.setPen(QColor(MUTED))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.message)
            return
        r = self.image_rect()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.zoom < 6)
        p.drawPixmap(r, self._pix, QRectF(self._pix.rect()))
        if self.zoom > 1.0 and self.hires is not None:
            hp, (bx0, by0, bx1, by1) = self.hires
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawPixmap(QRectF(r.x() + bx0 * r.width(), r.y() + by0 * r.height(),
                                (bx1 - bx0) * r.width(), (by1 - by0) * r.height()),
                         hp, QRectF(hp.rect()))
        if self.before_pix is not None and (self.show_before or self.split is not None):
            p.save()
            if not self.show_before:
                sx = r.x() + self.split * r.width()
                p.setClipRect(QRectF(0, 0, max(0.0, sx), self.height()))
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.zoom < 6)
            p.drawPixmap(r, self.before_pix, QRectF(self.before_pix.rect()))
            p.restore()
            self._label(p, r, "BEFORE", left=True)
            if self.split is not None and not self.show_before:
                sx = r.x() + self.split * r.width()
                p.setPen(QPen(QColor(255, 255, 255, 220), 2))
                top, bot = max(r.top(), 0), min(r.bottom(), self.height())
                p.drawLine(QPointF(sx, top), QPointF(sx, bot))
                p.setBrush(QColor(accent()))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRect(QRectF(sx - 5, (top + bot) / 2 - 18, 10, 36))
                self._label(p, r, "AFTER", left=False)
        if self.base_marker is not None and (self.pick_mode or self.crop_mode):
            k = r.width() / self._pix.width()
            bx, by = r.x() + self.base_marker[0] * k, r.y() + self.base_marker[1] * k
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(0, 0, 0, 200), 4))
            p.drawEllipse(QPointF(bx, by), 9, 9)
            p.setPen(QPen(QColor(accent()), 2))
            p.drawEllipse(QPointF(bx, by), 9, 9)
        if self.zoom > 1.0:
            p.setPen(QColor(TEXT))
            p.fillRect(QRectF(10, 10, 64, 24), QColor(0, 0, 0, 150))
            p.drawText(QRectF(10, 10, 64, 24), Qt.AlignmentFlag.AlignCenter, f"{self.zoom:g}×")
        if self.crop_mode:
            x, y, w, h = self.crop
            cr = QRectF(r.x() + x * r.width(), r.y() + y * r.height(),
                        w * r.width(), h * r.height())
            shade = QColor(0, 0, 0, 160)
            p.fillRect(QRectF(r.left(), r.top(), r.width(), cr.top() - r.top()), shade)
            p.fillRect(QRectF(r.left(), cr.bottom(), r.width(), r.bottom() - cr.bottom()), shade)
            p.fillRect(QRectF(r.left(), cr.top(), cr.left() - r.left(), cr.height()), shade)
            p.fillRect(QRectF(cr.right(), cr.top(), r.right() - cr.right(), cr.height()), shade)
            p.setPen(QPen(QColor(255, 255, 255, 70), 1))
            for t in (1 / 3, 2 / 3):
                p.drawLine(int(cr.left() + cr.width() * t), int(cr.top()),
                           int(cr.left() + cr.width() * t), int(cr.bottom()))
                p.drawLine(int(cr.left()), int(cr.top() + cr.height() * t),
                           int(cr.right()), int(cr.top() + cr.height() * t))
            p.setPen(QPen(QColor(accent()), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(cr)
            # handles: corners and edge midpoints (every edge can be dragged along its length)
            hs = 10
            for hx, hy in self._handle_points(cr):
                box = QRectF(hx - hs / 2, hy - hs / 2, hs, hs)
                p.fillRect(box.adjusted(-1, -1, 1, 1), QColor(0, 0, 0, 200))
                p.fillRect(box, QColor(accent()))
        if self.heal_mode:
            k = r.width() / self._pix.width()
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for x, y, rad, manual in self.spots_px:
                p.setPen(QPen(QColor(255, 255, 255, 200) if manual else QColor(255, 200, 0, 170), 1))
                p.drawEllipse(QRectF(r.x() + (x - rad) * k, r.y() + (y - rad) * k, 2 * rad * k, 2 * rad * k))
            if self._cursor is not None:
                cx, cy = self._cursor.x(), self._cursor.y()
                rad = self.brush * k
                p.setPen(QPen(QColor(accent()), 2))
                p.drawEllipse(QRectF(cx - rad, cy - rad, 2 * rad, 2 * rad))

    def _label(self, p, r, text, left):
        fm = p.fontMetrics()
        w = fm.horizontalAdvance(text) + 16
        x = max(r.x(), 0) + 10 if left else min(r.right(), self.width()) - w - 10
        y = max(r.y(), 0) + (44 if self.zoom > 1.0 and left else 10)
        p.fillRect(QRectF(x, y, w, 22), QColor(0, 0, 0, 160))
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(x, y, w, 22), Qt.AlignmentFlag.AlignCenter, text)

    def _near_split(self, pos):
        if self.split is None or self.show_before or not self._pix:
            return False
        r = self.image_rect()
        return abs(pos.x() - (r.x() + self.split * r.width())) <= 10 and r.top() <= pos.y() <= r.bottom()

    # --- healing brush ---
    def _to_image(self, pos):
        r = self.image_rect()
        k = self._pix.width() / max(r.width(), 1)
        return (pos.x() - r.x()) * k, (pos.y() - r.y()) * k

    def wheelEvent(self, e):
        if self.heal_mode and self._pix:
            step = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
            self.brush = min(max(self.brush * step, 1.5), 80.0)
            self.update()
            e.accept()
        else:
            super().wheelEvent(e)

    def leaveEvent(self, _):
        self._cursor = None
        self.update()

    # --- crop interaction ---
    def _norm(self, pos):
        r = self.image_rect()
        nx = (pos.x() - r.x()) / max(r.width(), 1)
        ny = (pos.y() - r.y()) / max(r.height(), 1)
        return min(max(nx, 0.0), 1.0), min(max(ny, 0.0), 1.0)

    def mousePressEvent(self, e):
        if self.pick_mode and self._pix:
            if e.button() == Qt.MouseButton.LeftButton:
                x, y = self._to_image(e.position())
                if 0 <= x < self._pix.width() and 0 <= y < self._pix.height():
                    self.basePicked.emit(x, y)
            return
        if self._near_split(e.position()) and e.button() == Qt.MouseButton.LeftButton:
            self._split_drag = True
            return
        if self.heal_mode and self._pix:
            x, y = self._to_image(e.position())
            if not (0 <= x < self._pix.width() and 0 <= y < self._pix.height()):
                return
            alt = bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
            if e.button() == Qt.MouseButton.RightButton or alt:
                self.healRemove.emit(x, y)
            elif e.button() == Qt.MouseButton.LeftButton:
                self.healAdd.emit(x, y, self.brush)
            return
        if not self.crop_mode and self._pix and e.button() == Qt.MouseButton.LeftButton:
            self._press = (e.position(), self.center)
            self._panned = False
            return
        if not (self.crop_mode and self._pix) or e.button() != Qt.MouseButton.LeftButton:
            return
        nx, ny = self._norm(e.position())
        hit = self._crop_hit(e.position())
        if hit == "move" and self.crop == FULL:
            hit = None                     # no crop yet: dragging inside draws one
        self._drag = (hit or "new", nx, ny, self.crop)

    def mouseMoveEvent(self, e):
        if self._split_drag:
            r = self.image_rect()
            self.split = min(max((e.position().x() - r.x()) / max(r.width(), 1), 0.0), 1.0)
            self.update()
            return
        if self.pick_mode:
            return
        if self._press is None and not self._drag and not self.heal_mode and not self.crop_mode:
            self.setCursor(Qt.CursorShape.SizeHorCursor if self._near_split(e.position())
                           else Qt.CursorShape.ArrowCursor)
        if self.heal_mode:
            self._cursor = e.position()
            self.update()
            return
        if self._press is not None:
            start, c0 = self._press
            d = e.position() - start
            if abs(d.x()) + abs(d.y()) > 4:
                self._panned = True
            if self._panned and self.zoom > 1.0:
                r = self.image_rect()
                self.center = (c0[0] - d.x() / r.width(), c0[1] - d.y() / r.height())
                self.center = self._clamped_center(r.width(), r.height())
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.update()
            return
        if not self._drag:
            if self.crop_mode and self._pix:
                self.setCursor(self.CROP_CURSORS.get(self._crop_hit(e.position()),
                                                     Qt.CursorShape.CrossCursor))
            return
        mode, sx, sy, start = self._drag
        nx, ny = self._norm(e.position())
        if mode == "move":
            x, y, w, h = start
            x = min(max(x + nx - sx, 0.0), 1.0 - w)
            y = min(max(y + ny - sy, 0.0), 1.0 - h)
            self.crop = (x, y, w, h)
        elif mode == "new":
            rect = self._rect_from(sx, sy, nx, ny)
            if rect[2] > 0.02 and rect[3] > 0.02:
                self.crop = rect
        else:
            mods = e.modifiers()
            self.crop = self._resized(start, mode, nx - sx, ny - sy,
                                      keep=bool(mods & Qt.KeyboardModifier.ShiftModifier),
                                      centred=bool(mods & Qt.KeyboardModifier.AltModifier))
        self.update()

    def mouseReleaseEvent(self, e):
        if self._split_drag:
            self._split_drag = False
            return
        if self._press is not None:
            self._press = None
            if self._panned:
                self.setCursor(Qt.CursorShape.ArrowCursor)
                self.viewChanged.emit()
            else:
                self._clicks += 1
                self._click_pos = e.position()
                self._click_timer.start(QApplication.styleHints().mouseDoubleClickInterval())
            return
        if self._drag:
            self._drag = None
            self.cropEdited.emit()

    CROP_CURSORS = {
        "l": Qt.CursorShape.SizeHorCursor, "r": Qt.CursorShape.SizeHorCursor,
        "t": Qt.CursorShape.SizeVerCursor, "b": Qt.CursorShape.SizeVerCursor,
        "tl": Qt.CursorShape.SizeFDiagCursor, "br": Qt.CursorShape.SizeFDiagCursor,
        "tr": Qt.CursorShape.SizeBDiagCursor, "bl": Qt.CursorShape.SizeBDiagCursor,
        "move": Qt.CursorShape.SizeAllCursor,
    }
    CROP_GRAB = 10          # px either side of an edge that still grabs it
    CROP_MIN = 0.02         # smallest crop side, fraction of the image

    def _crop_widget_rect(self):
        r = self.image_rect()
        x, y, w, h = self.crop
        return QRectF(r.x() + x * r.width(), r.y() + y * r.height(), w * r.width(), h * r.height())

    @staticmethod
    def _handle_points(cr):
        xs = (cr.left(), cr.center().x(), cr.right())
        ys = (cr.top(), cr.center().y(), cr.bottom())
        return [(xs[i], ys[j]) for j in range(3) for i in range(3) if (i, j) != (1, 1)]

    def _crop_hit(self, pos):
        """Which part of the crop box is under the pointer: an edge ("l", "r",
        "t", "b"), a corner ("tl", ...), "move" (inside), or None (outside)."""
        cr = self._crop_widget_rect()
        g = self.CROP_GRAB
        # a small box gets a smaller grab zone so its inside stays reachable
        g = min(g, max(3.0, cr.width() / 4), max(3.0, cr.height() / 4))
        px, py = pos.x(), pos.y()
        in_x = cr.left() - g <= px <= cr.right() + g
        in_y = cr.top() - g <= py <= cr.bottom() + g
        if not (in_x and in_y):
            return None
        side = ("l" if abs(px - cr.left()) <= g else "r" if abs(px - cr.right()) <= g else "")
        vert = ("t" if abs(py - cr.top()) <= g else "b" if abs(py - cr.bottom()) <= g else "")
        if side or vert:
            return vert + side
        return "move"

    def _resized(self, start, handle, dx, dy, keep=False, centred=False):
        """The crop box after dragging an edge or corner by (dx, dy), in
        fractions of the image. Holds the chosen aspect ratio (or, with Shift,
        the box's own proportions); Alt/Option resizes about the centre."""
        x, y, w, h = start
        m = self.CROP_MIN
        r = self.image_rect()
        aspect = r.width() / max(r.height(), 1)     # image width / height in pixels

        def axis(lo, size, d, grab_lo, grab_hi):
            """New (anchor, fraction of the box before the anchor, size wanted)."""
            if not (grab_lo or grab_hi):
                return lo + size / 2, 0.5, size, False
            if centred:
                grow = -d if grab_lo else d
                return lo + size / 2, 0.5, size + 2 * grow, True
            if grab_lo:
                return lo + size, 1.0, size - d, True
            return lo, 0.0, size + d, True

        ax, fx, nw, mx = axis(x, w, dx, "l" in handle, "r" in handle)
        ay, fy, nh, my = axis(y, h, dy, "t" in handle, "b" in handle)

        def room(a, f):
            return a if f == 1.0 else 1.0 - a if f == 0.0 else 2 * min(a, 1.0 - a)

        maxw, maxh = room(ax, fx), room(ay, fy)
        ratio = None
        if self.ratio:
            ratio = self.ratio if w * aspect >= h else 1 / self.ratio
        elif keep:
            ratio = (w * aspect) / max(h, 1e-9)
        if ratio:
            rn = ratio / aspect                      # width / height in image fractions
            if mx and my:
                nw = max(nw, nh * rn)
            elif my:
                nw = nh * rn
            nw = max(nw, m, m * rn)
            nh = nw / rn
            k = min(1.0, maxw / nw, maxh / nh)
            nw, nh = nw * k, nh * k
        else:
            nw = min(max(nw, m), maxw)
            nh = min(max(nh, m), maxh)
        return (ax - fx * nw, ay - fy * nh, nw, nh)

    def _rect_from(self, x0, y0, x1, y1):
        r = self.image_rect()
        pw, ph = r.width(), r.height()
        dx, dy = (x1 - x0) * pw, (y1 - y0) * ph
        if self.ratio:
            sx = 1 if dx >= 0 else -1
            sy = 1 if dy >= 0 else -1
            adx, ady = abs(dx), abs(dy)
            if adx >= ady:
                ady = adx / self.ratio
            else:
                adx = ady / self.ratio
            availx = ((1 - x0) if sx > 0 else x0) * pw
            availy = ((1 - y0) if sy > 0 else y0) * ph
            k = min(1.0, availx / adx if adx else 1.0, availy / ady if ady else 1.0)
            dx, dy = sx * adx * k, sy * ady * k
        x1, y1 = x0 + dx / pw, y0 + dy / ph
        return (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))

    def fit_ratio(self):
        if not (self.ratio and self._pix):
            return
        x, y, w, h = self.crop
        pw, ph = self._pix.width(), self._pix.height()
        cw, ch = w * pw, h * ph
        if cw >= ch:
            nw, nh = cw, cw / self.ratio
            if nh > ch:
                nw, nh = ch * self.ratio, ch
        else:
            nw, nh = ch / self.ratio, ch
            if nw > cw:
                nw, nh = cw, cw * self.ratio
        nw, nh = nw / pw, nh / ph
        self.crop = (x + (w - nw) / 2, y + (h - nh) / 2, nw, nh)
        self.update()


class HistogramWidget(QWidget):
    """RGB histogram of the converted preview. The corner triangles light up
    when shadows (left) or highlights (right) are clipping; click to show
    clipped areas on the image (same as J)."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(240, 64)
        self.hist = None
        self.clip_lo = self.clip_hi = 0.0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Histogram — click (or press J) to show clipped areas")

    def set_data(self, hist, clip_lo, clip_hi):
        self.hist, self.clip_lo, self.clip_hi = hist, clip_lo, clip_hi
        self.update()

    def mousePressEvent(self, _):
        self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#0E0E0E"))
        p.setPen(QPen(QColor(LINE), 1))
        p.drawRect(0, 0, w - 1, h - 1)
        if self.hist is None:
            return
        from PySide6.QtGui import QPolygonF
        from PySide6.QtCore import QPointF
        n = self.hist.shape[1]
        peak = max(float(np.percentile(self.hist[:, 1:-1], 99.5)), 1.0)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        for c, col in enumerate(("#B4141E", "#1E9632", "#2846C8")):
            pts = [QPointF(1, h - 1)]
            for i in range(n):
                v = min(self.hist[c, i] / peak, 1.0)
                pts.append(QPointF(1 + (w - 2) * i / (n - 1), h - 1 - v * (h - 6)))
            pts.append(QPointF(w - 1, h - 1))
            p.setBrush(QColor(col))
            p.drawPolygon(QPolygonF(pts))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        for on, x0 in ((self.clip_lo > 0.002, 3), (self.clip_hi > 0.002, w - 13)):
            p.setBrush(QColor(accent()) if on else QColor("#3A3A3A"))
            tri = [QPointF(x0, 3), QPointF(x0 + 10, 3), QPointF(x0 + (0 if x0 < 10 else 10), 13)]
            p.drawPolygon(QPolygonF(tri))


def panel():
    f = QFrame()
    f.setObjectName("panel")
    return f


def button(text, slot=None, name=None):
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # keys go to shortcuts, not buttons
    if name:
        b.setObjectName(name)
    if slot:
        b.clicked.connect(slot)
    return b


# --------------------------------------------------------------------------
# Watch Folder: open scans as a tethering app (EOS Utility, ...) saves them
# --------------------------------------------------------------------------

WATCH_DEPTH = 2          # raw files in subfolders this deep count too (dated folders)
WATCH_POLL_MS = 700
TWIN_WAIT = 3.0          # a JPEG waits this long for its raw twin (RAW+JPEG shooting)
AUTO_EXPORT_QUIET = 2.5  # auto-export a frame once it has stopped changing this long
AUTO_REEXPORT_IDLE = 20.0  # frames already exported are redone (roll-wide changes, your
                           # edits) once no new scan has arrived for this long


def _pkey(path):
    return os.path.normcase(os.path.abspath(path))


def watch_scan(root):
    """The scans in a watched folder, as {path: (size, mtime)}: raw files in it
    and its subfolders (up to WATCH_DEPTH), other images only directly in it
    (so exports, which go into a new subfolder, never come back in)."""
    out = {}

    def walk(d, depth):
        try:
            it = os.scandir(d)
        except OSError:
            return
        with it:
            for e in it:
                if e.name.startswith((".", "~")):
                    continue
                try:
                    if e.is_dir(follow_symlinks=False):
                        if depth < WATCH_DEPTH:
                            walk(e.path, depth + 1)
                        continue
                    ext = os.path.splitext(e.name)[1].lower()
                    if ext in RAW_EXTS or (ext in IMG_EXTS and depth == 0):
                        st = e.stat()
                        out[e.path] = (st.st_size, st.st_mtime)
                except OSError:
                    continue
    walk(root, 0)
    return out


def _has_raw_twin(path, paths):
    """IMG_0001.JPG next to IMG_0001.CR3 (RAW+JPEG): the raw is the scan."""
    d, n = os.path.split(path)
    stem = os.path.splitext(n)[0].lower()
    for q in paths:
        qd, qn = os.path.split(q)
        qs, qe = os.path.splitext(qn)
        if qe.lower() in RAW_EXTS and qs.lower() == stem and _pkey(qd) == _pkey(d):
            return True
    return False


def watch_existing(root):
    """Scans already in a folder, oldest first, leaving out RAW+JPEG twins."""
    seen = watch_scan(root)
    keep = [p for p in seen if seen[p][0] > 0 and not (
        os.path.splitext(p)[1].lower() in (".jpg", ".jpeg") and _has_raw_twin(p, seen))]
    return sorted(keep, key=lambda p: (seen[p][1], p))


class FolderWatch:
    """Finds new scans in a folder once they are completely written: a file
    counts after its size and time have stayed the same for two looks in a row
    (a tethering app writes a raw over a second or so) and it can be opened."""

    def __init__(self, root, known=()):
        self.root = root
        self.known = {_pkey(p) for p in known}   # open already, or left out on purpose
        self.pending = {}                        # key -> [(size, mtime), steady looks, steady since]

    def poll(self, now=None):
        now = time.time() if now is None else now
        seen = watch_scan(self.root)
        keys = {}
        ready = []
        for path, sig in sorted(seen.items(), key=lambda kv: (kv[1][1], kv[0])):
            k = _pkey(path)
            keys[k] = path
            if k in self.known:
                continue
            pend = self.pending.get(k)
            if sig[0] <= 0 or pend is None or pend[0] != sig:
                self.pending[k] = [sig, 0, None]           # new, empty or still being written
                continue
            pend[1] += 1
            if pend[1] < 2:
                continue
            if pend[2] is None:
                pend[2] = now
            if os.path.splitext(path)[1].lower() in (".jpg", ".jpeg"):
                if _has_raw_twin(path, seen):
                    self.known.add(k)                      # the raw is the scan
                    del self.pending[k]
                    continue
                if now - pend[2] < TWIN_WAIT:
                    continue                               # give its raw a moment to land
            try:
                with open(path, "rb") as fh:               # Windows: still locked by the writer
                    fh.read(1)
            except OSError:
                continue
            self.known.add(k)
            del self.pending[k]
            ready.append(path)
        for k in list(self.pending):
            if k not in keys:
                del self.pending[k]                        # deleted or renamed before it settled
        return ready


def club_logo(size, dpr=1.0):
    """The RPI Photo Club logo (logo.png, bundled with the app) at size px,
    sharp on high-DPI screens; the app icon if the file is missing."""
    here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    pm = QPixmap(os.path.join(here, "logo.png"))
    if pm.isNull():
        return QApplication.windowIcon().pixmap(size, size)
    pm = pm.scaled(round(size * dpr), round(size * dpr), Qt.AspectRatioMode.KeepAspectRatio,
                   Qt.TransformationMode.SmoothTransformation)
    pm.setDevicePixelRatio(dpr)
    return pm


class ValueEdit(QLineEdit):
    """A number you can type into: shows the value like a label, and on
    click selects it so you can type a new one. Enter (or clicking away)
    applies it, Esc puts the old value back."""

    def __init__(self, on_commit, width=None):
        super().__init__()
        self.setObjectName("value")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if width:
            self.setFixedWidth(width)
        self._on_commit = on_commit
        self._shown = ""
        self.editingFinished.connect(self._commit)

    def show_value(self, text):
        self._shown = text
        if not self.hasFocus():
            self.setText(text)

    def _commit(self):
        txt = self.text().strip()
        if txt and txt != self._shown:
            self._on_commit(txt)
        self.setText(self._shown)

    def event(self, e):
        # Enter / Esc belong to this field while typing, not the window's shortcuts
        if e.type() == QEvent.Type.ShortcutOverride and \
                e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            e.accept()
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clearFocus()                # -> editingFinished -> commit
            return
        if e.key() == Qt.Key.Key_Escape:
            self.setText(self._shown)
            self.clearFocus()
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        QTimer.singleShot(0, self.selectAll)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.setText(self._shown)


class AdjustSlider(QWidget):
    """A flat slider for one adjustment. The default value sits in the middle
    (each half of the track covers its own side of the range), there's a soft
    stop at the default, Shift-drag moves five times finer, and a double-click
    resets. Colour sliders draw their two colours along the track; the others
    fill from the middle to the value. It never takes keyboard focus or the
    scroll wheel, so shortcuts and panel scrolling keep working."""
    pressed = Signal()
    moved = Signal(float)
    released = Signal()
    reset = Signal()

    PAD = 7          # room at each end for the handle

    def __init__(self, lo, hi, default, colors=None, decimals=2, parent=None):
        super().__init__(parent)
        self.lo, self.hi, self.default = lo, hi, default
        self.decimals = decimals
        self.colors = colors              # (low end, high end) or None
        self.value = default
        self._drag = None
        self.setFixedHeight(24)
        self.setMinimumWidth(90)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    # value <-> position along the track (0..1), default at 0.5
    def pos_of(self, v):
        v = min(max(v, self.lo), self.hi)
        if v <= self.default:
            return 0.5 * (v - self.lo) / max(self.default - self.lo, 1e-9)
        return 0.5 + 0.5 * (v - self.default) / max(self.hi - self.default, 1e-9)

    SNAP_PX = 4      # soft stop: this close to the middle mark gives the default

    def value_at(self, t):
        t = min(max(t, 0.0), 1.0)
        if abs(t - 0.5) * max(self._track()[1], 1) <= self.SNAP_PX:
            return self.default
        if t <= 0.5:
            v = self.lo + (self.default - self.lo) * t / 0.5
        else:
            v = self.default + (self.hi - self.default) * (t - 0.5) / 0.5
        return round(min(max(v, self.lo), self.hi), self.decimals)

    def set_value(self, v):
        if v != self.value:
            self.value = v
            self.update()

    def _track(self):
        return self.PAD, self.width() - 2 * self.PAD

    def paintEvent(self, e):
        from PySide6.QtGui import QLinearGradient
        p = QPainter(self)
        x0, w = self._track()
        cy = self.height() // 2
        on = self.isEnabled()
        if self.colors:
            g = QLinearGradient(x0, 0, x0 + w, 0)
            g.setColorAt(0.0, QColor(self.colors[0]))
            g.setColorAt(0.5, QColor("#4A4A4A"))
            g.setColorAt(1.0, QColor(self.colors[1]))
            p.fillRect(QRectF(x0, cy - 2, w, 4), g)
        else:
            p.fillRect(QRectF(x0, cy - 2, w, 4), QColor(LINE))
        mid = x0 + w * 0.5
        hx = x0 + w * self.pos_of(self.value)
        if not self.colors and on and abs(hx - mid) > 0.5:
            p.fillRect(QRectF(min(mid, hx), cy - 2, abs(hx - mid), 4), QColor(accent()))
        p.fillRect(QRectF(mid - 0.5, cy - 6, 1, 12), QColor(MUTED))          # the default
        handle = QRectF(hx - 3, cy - 8, 6, 16)
        p.fillRect(handle.adjusted(-1, -1, 1, 1), QColor(BG))
        p.fillRect(handle, QColor(TEXT if on else MUTED))
        p.end()

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.isEnabled():
            return
        x0, w = self._track()
        hx = x0 + w * self.pos_of(self.value)
        px = e.position().x()
        self.pressed.emit()
        if abs(px - hx) > 6:                  # clicked the track: jump there
            v = self.value_at((px - x0) / max(w, 1))
            self.value = v
            self.update()
            self.moved.emit(v)
        self._drag = (px, self.pos_of(self.value))

    def mouseMoveEvent(self, e):
        if not self._drag:
            return
        x0, w = self._track()
        sx, st = self._drag
        dx = e.position().x() - sx
        if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            dx /= 5
        v = self.value_at(st + dx / max(w, 1))
        if v != self.value:
            self.value = v
            self.update()
            self.moved.emit(v)

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = None
            self.released.emit()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._drag = None
            self.reset.emit()

    def wheelEvent(self, e):
        e.ignore()                           # let the panel scroll


def parse_number(text):
    """A typed value: '1.2', '+0.3', '-1,5', '2°' -> float, or None."""
    t = text.strip().replace("°", "").replace(",", ".").replace("−", "-").replace("–", "-")
    try:
        v = float(t)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


class WatchDialog(QDialog):
    """Folder to watch, whether to open what's already there, and auto-export."""

    def __init__(self, parent, start_dir):
        super().__init__(parent)
        self.setWindowTitle("Watch Folder")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(14)
        head = QLabel("Watch a folder")
        head.setObjectName("dlghead")
        lay.addWidget(head)
        bar = QFrame()
        bar.setObjectName("redrule")
        lay.addWidget(bar)
        info = QLabel("New scans saved into this folder open here as they arrive, and the newest "
                      "one is shown so you can check it before the next shot. Point your tethering "
                      "app (for example EOS Utility's Remote Shooting, under Preferences → "
                      "Destination Folder) at the same folder. Raw files in its subfolders count "
                      "too. With RAW+JPEG, only the raw is opened.")
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        self.path = QLineEdit(start_dir)
        self.path.editingFinished.connect(self._count)
        row.addWidget(self.path, 1)
        row.addWidget(button("Choose…", self._browse))
        lay.addLayout(row)
        self.existing = QCheckBox()
        lay.addWidget(self.existing)
        self.auto = QCheckBox("Export each frame when it's ready")
        self.auto.setToolTip("Each new frame is exported once its corrections settle, and exported "
                             "again (same file) whenever it changes — you choose the format and "
                             "folder next")
        lay.addWidget(self.auto)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = button("Cancel", self.reject)
        ok = button("Start Watching", self.accept, "primary")
        ok.setDefault(True)
        cancel.setFixedWidth(110)
        ok.setFixedWidth(150)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addSpacing(6)
        lay.addLayout(row)
        self.found = []
        self._count()

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Folder to watch", self.path.text())
        if d:
            self.path.setText(d)
            self._count()

    def _count(self):
        d = self.path.text().strip()
        self.found = watch_existing(d) if os.path.isdir(d) else []
        n = len(self.found)
        self.existing.setText(f"Also open the {n} scan{'s' if n != 1 else ''} already in it" if n
                              else "No scans in it yet")
        self.existing.setEnabled(n > 0)
        if not n:
            self.existing.setChecked(False)

    def accept(self):
        d = self.path.text().strip()
        if not os.path.isdir(d):
            QMessageBox.warning(self, "Watch Folder", "Choose a folder that exists to watch.")
            return
        self._count()
        self.folder = os.path.abspath(d)
        super().accept()


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    STEPS = {  # attr: (step, min, max)
        "contrast": (0.05, 0.40, 2.50),
        "density": (0.05, 0.40, 1.60),
        "saturation": (0.05, 0.00, 2.00),
        "tone": (0.05, -1.00, 1.00),
        "c": (0.01, 0.50, 2.00),
        "m": (0.01, 0.50, 2.00),
        "y": (0.01, 0.50, 2.00),
    }

    def __init__(self):
        super().__init__()
        self.settings = QSettings(ORG_NAME, APP_NAME)
        self.frames: list[Frame] = []
        self.cur = -1
        self.loaders: list[Loader] = []
        self._redistort = False
        self._watch: FolderWatch | None = None
        self._watched: list = []             # frames that arrived while watching
        self._watch_timer = QTimer(self, interval=WATCH_POLL_MS)
        self._watch_timer.timeout.connect(self._watch_tick)
        self._auto = None                    # auto-export: dict(dest, opts) while on
        self._auto_out, self._auto_done, self._auto_seen = {}, {}, {}
        self._auto_exporter = None
        self.exporter: Exporter | None = None
        self.crop_mode = False
        self.undo_stack: list = []
        self.redo_stack: list = []
        self._undo_key = None
        self._undo_time = 0.0
        self.clipboard = None
        self._dirty = set()
        self._tile_timer = QTimer(self, singleShot=True, interval=120)
        self._tile_timer.timeout.connect(self._request_tile)
        self._tile_req = 0
        self._tile_workers = []
        self._full = None                 # (frame, array, scale) for zooming the current frame
        self._full_loader = None
        self._save_timer = QTimer(self, singleShot=True, interval=800)
        self._save_timer.timeout.connect(self.save_edits)
        self.lens = {}                      # "HxW" -> learned falloff coef
        self.settings.beginGroup("lens")
        for k in self.settings.childKeys():
            try:
                self.lens[k] = np.array(json.loads(self.settings.value(k)), np.float32).reshape(3, 3)
            except (TypeError, ValueError):
                pass
        self.settings.endGroup()
        self.roll_distort = {}              # "folder|HxW" -> correction learned for that roll
        self.distort = {}                   # "HxW" -> last correction learned for that scan size
        self.settings.beginGroup("distort")
        for k in self.settings.childKeys():
            try:
                v = json.loads(self.settings.value(k))
                if isinstance(v, list) and len(v) == 3:
                    self.distort[k] = tuple(float(x) for x in v)
            except (TypeError, ValueError):
                pass
        self.settings.endGroup()
        self.settings.beginGroup("distortroll")
        for k in self.settings.childKeys():
            try:
                v = json.loads(self.settings.value(k))
                self.roll_distort[v["roll"]] = tuple(float(x) for x in v["D"])
            except (TypeError, ValueError, KeyError):
                pass
        self.settings.endGroup()

        self._render_timer = QTimer(self, singleShot=True, interval=10)
        self._render_timer.timeout.connect(self._refresh_now)
        self._thumb_timer = QTimer(self, singleShot=True, interval=250)
        self._thumb_timer.timeout.connect(lambda: self._update_thumb(self.current()))

        self.base_mode = False              # film-base picker active
        self._roll_timer = QTimer(self, singleShot=True, interval=300)
        self._roll_timer.timeout.connect(self._apply_roll)
        self._updater = None
        self.update_info = None

        self.setWindowTitle(f"{ORG_NAME} — {APP_NAME}")
        self.setAcceptDrops(True)
        self._build_ui()
        self._update_controls()
        self.resize(1440, 960)
        QApplication.instance().installEventFilter(self)     # hold \ for "before"
        self._restore_update_banner()
        QTimer.singleShot(2500, self._maybe_check_updates)
        if not self.settings.value("rightpane", True, type=bool):
            self.toggle_pane("right")
        self._thumbs_toggled(self.cb_thumbs.isChecked())
        self.status("Press H for keyboard shortcuts", 0)

    # ---------- UI ----------
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # RPI bar
        bar = QFrame()
        bar.setObjectName("brandbar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(18, 0, 18, 0)
        t1 = QLabel("RPI PHOTO CLUB")
        t1.setObjectName("brand")
        t2 = QLabel("NEGATIVE CONVERTER")
        t2.setObjectName("brandsub")
        bl.addWidget(t1)
        bl.addSpacing(14)
        bl.addWidget(t2)
        bl.addStretch(1)
        self.watch_label = QLabel("")
        self.watch_label.setObjectName("brandsub")
        self.watch_label.setVisible(False)
        bl.addWidget(self.watch_label)
        bl.addSpacing(18)
        self.count_label = QLabel("")
        self.count_label.setObjectName("brandsub")
        bl.addWidget(self.count_label)
        bl.addSpacing(18)
        self.update_btn = button("", self.show_update, "brandbtn")
        self.update_btn.setVisible(False)
        self.update_btn.setToolTip("A newer version is out — click for what's new and the download")
        bl.addWidget(self.update_btn)
        bl.addSpacing(8)
        self.theme_btn = button("THEME", self.show_theme_menu, "brandbtn")
        bl.addWidget(self.theme_btn)
        bl.addSpacing(8)
        about = button("ABOUT", self.show_about, "brandbtn")
        bl.addWidget(about)
        outer.addWidget(bar)

        # film-type tabs
        strip = QFrame()
        strip.setObjectName("tabstrip")
        tl = QHBoxLayout(strip)
        tl.setContentsMargins(12, 0, 18, 0)
        tl.setSpacing(0)
        self.tabs = QTabBar()
        self.tabs.setObjectName("modetabs")
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for _, label in MODES:
            self.tabs.addTab(label.replace("&", "&&"))
        self.default_mode = self.settings.value("mode", "color")
        if self.default_mode not in MODE_NAMES:
            self.default_mode = "color"
        self.tabs.setCurrentIndex([m for m, _ in MODES].index(self.default_mode))
        self.tabs.currentChanged.connect(self._tab_changed)
        tl.addWidget(self.tabs)
        tl.addStretch(1)
        self.mode_hint = QLabel("")
        self.mode_hint.setObjectName("muted")
        tl.addWidget(self.mode_hint)
        outer.addWidget(strip)

        body = QHBoxLayout()
        body.setContentsMargins(12, 12, 12, 12)
        body.setSpacing(12)
        outer.addLayout(body, 1)

        # thumbnails
        self.thumbs = QListWidget()
        self.thumbs.setViewMode(QListView.ViewMode.IconMode)
        self.thumbs.setIconSize(QSize(160, 160))
        self.thumbs.setGridSize(QSize(180, 184))
        self.thumbs.setMovement(QListView.Movement.Static)
        self.thumbs.setResizeMode(QListView.ResizeMode.Adjust)
        self.thumbs.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.thumbs.setFixedWidth(392)
        self.thumbs.setUniformItemSizes(True)
        self.thumbs.currentRowChanged.connect(self.select)
        self.thumbs.itemSelectionChanged.connect(self._update_controls)
        body.addWidget(self.thumbs)
        self.collapse_l = button("‹", lambda: self.toggle_pane("left"), "collapser")
        self.collapse_l.setToolTip("Hide / show thumbnails (F7, Tab for both)")
        body.addWidget(self.collapse_l)

        # center
        center = QVBoxLayout()
        center.setSpacing(8)
        trow = QHBoxLayout()
        self.title = QLabel("No images")
        self.title.setObjectName("title")
        self.title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        trow.addWidget(self.title, 1)
        self.hist = HistogramWidget()
        self.hist.clicked.connect(self.toggle_clipping)
        trow.addWidget(self.hist)
        center.addLayout(trow)
        self.clip_view = False
        self.view = ImageView()
        self.view.healAdd.connect(self._heal_add)
        self.view.healRemove.connect(self._heal_remove)
        self.view.basePicked.connect(self._base_picked)
        self.view.cropApply.connect(lambda: self.crop_mode and self.toggle_crop())
        self.view.viewChanged.connect(lambda: self._tile_timer.start())
        center.addWidget(self.view, 1)
        crow = QHBoxLayout()
        crow.setSpacing(8)
        self.aspect = QComboBox()
        for label, r in [("Free", None), ("3:2", 1.5), ("4:3", 4 / 3), ("5:4", 1.25),
                         ("7:6", 7 / 6), ("1:1", 1.0), ("16:9", 16 / 9), ("XPan", 65 / 24)]:
            self.aspect.addItem(label, r)
        self.aspect.currentIndexChanged.connect(self._aspect_changed)
        self.aspect.setVisible(False)
        self.aspect.setFixedWidth(110)
        crow.addWidget(self.aspect)
        self.crop_btn = button("Edit Crop", self.toggle_crop)
        crow.addWidget(self.crop_btn, 1)
        self.crop_cancel = button("Cancel", self.cancel_crop)
        self.crop_cancel.setVisible(False)
        self.crop_cancel.setFixedWidth(110)
        crow.addWidget(self.crop_cancel)
        self.compare_btn = button("Before / After", self.toggle_split)
        self.compare_btn.setCheckable(True)
        self.compare_btn.setFixedWidth(150)
        self.compare_btn.setToolTip("Split view: your edits on the right, without them on the left. "
                                    "Drag the divider. (V; hold \\ to see the whole frame before)")
        crow.addWidget(self.compare_btn)
        center.addLayout(crow)
        body.addLayout(center, 1)

        # right controls
        side = QVBoxLayout()
        side.setSpacing(10)
        sidew = QWidget()
        sidew.setObjectName("root")
        sidew.setLayout(side)
        side.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidget(sidew)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedWidth(372)
        sidew.setFixedWidth(360)
        rcol = QVBoxLayout()            # adjustments scroll; navigation/export stay pinned
        rcol.setSpacing(10)
        rcol.setContentsMargins(0, 0, 0, 0)
        rcol.addWidget(scroll, 1)
        self.collapse_r = button("›", lambda: self.toggle_pane("right"), "collapser")
        self.collapse_r.setToolTip("Hide / show controls (F8, Tab for both)")
        body.addWidget(self.collapse_r)
        self.right_pane = QWidget()
        self.right_pane.setObjectName("root")
        self.right_pane.setLayout(rcol)
        body.addWidget(self.right_pane)

        p1 = panel(); g = QGridLayout(p1); g.setContentsMargins(14, 10, 14, 10); g.setSpacing(8)
        g.addWidget(button("Add Images", self.add_dialog), 0, 0)
        g.addWidget(button("Clear Images", self.clear), 0, 1)
        self.skip_btn = button("Skip Image", self.toggle_skip)
        g.addWidget(self.skip_btn, 1, 0)
        self.watch_btn = button("Watch Folder…", self.toggle_watch)
        self.watch_btn.setToolTip("Open new scans as your tethering app saves them (Ctrl+Shift+O)")
        g.addWidget(self.watch_btn, 1, 1)
        self.reset_btn = button("Reset Settings", self.reset_settings)
        self.reset_btn.setToolTip("Back to how the image first opened — every selected image if "
                                  "you've selected several (Ctrl+Z to undo)")
        g.addWidget(self.reset_btn, 2, 0)
        rb = button("Reset All", self.reset_all)
        rb.setToolTip("Every image back to how it first opened (Ctrl+Z to undo)")
        g.addWidget(rb, 2, 1)
        g.addWidget(button("Copy Settings", self.copy_settings), 3, 0)
        self.paste_btn = button("Paste Settings", self.paste_settings)
        g.addWidget(self.paste_btn, 3, 1)
        self.del_btn = button("Delete Image…", self.delete_images)
        self.del_btn.setToolTip(f"Move the selected scans and their saved edits to the {trash_name()} "
                                "(Delete or Ctrl/Cmd+Backspace)")
        g.addWidget(self.del_btn, 4, 0, 1, 2)
        side.addWidget(p1)

        p2 = panel(); v2 = QVBoxLayout(p2); v2.setContentsMargins(14, 12, 14, 12); v2.setSpacing(10)
        h = QHBoxLayout(); h.setSpacing(8)
        h.addWidget(button("L", lambda: self.rotate(1), "square"))
        h.addWidget(button("R", lambda: self.rotate(-1), "square"))
        h.addStretch(1)
        h.addWidget(button("Mirror", self.mirror))
        auto = button("Auto Level", self.auto_straighten)
        auto.setToolTip("Straighten the frame from the film's edges")
        h.addWidget(auto)
        v2.addLayout(h)
        h = QHBoxLayout(); h.setSpacing(10)
        lab = QLabel("Straighten")
        lab.setFixedWidth(self.LABEL_W)
        h.addWidget(lab)
        self.angle_slider = AdjustSlider(-10.0, 10.0, 0.0, decimals=1)
        self.angle_slider.setToolTip("Straighten (, / . for 0.1°)\nDrag (Shift for fine), click the track to "
                                     "jump, double-click to reset")
        self.angle_slider.pressed.connect(self._angle_pressed)
        self.angle_slider.moved.connect(self._angle_moved)
        self.angle_slider.released.connect(self._angle_released)
        self.angle_slider.reset.connect(lambda: self.set_value("angle", "0"))
        h.addWidget(self.angle_slider, 1)
        self.angle_label = ValueEdit(lambda txt: self.set_value("angle", txt), width=58)
        self.angle_label.setFixedHeight(self.ROW_H)
        self.angle_label.setToolTip("Click to type an angle (−10° to +10°)")
        h.addWidget(self.angle_label)
        v2.addLayout(h)
        side.addWidget(p2)

        self.value_labels = {}
        p3 = panel(); g = QGridLayout(p3); g.setContentsMargins(14, 10, 14, 10)
        g.setVerticalSpacing(4); g.setHorizontalSpacing(10); g.setColumnStretch(1, 1)
        self.stepper_widgets = {}
        self.sliders = {}
        self._slider_row(g, 0, "contrast", "Contrast", tip="Contrast (Q / A)")
        self._slider_row(g, 1, "density", "Density", tip="Density: right is darker (W / S)")
        self._slider_row(g, 2, "saturation", "Saturation", tip="Saturation (E / D)")
        self._slider_row(g, 3, "tone", "Tone", ("#7F9BB8", "#B8875A"),   # B&W only, in place of Saturation
                         tip="Right: warmer (sepia). Left: cooler (selenium) (E / D)")
        lab = QLabel("Look")
        lab.setFixedWidth(self.LABEL_W)
        g.addWidget(lab, 4, 0)
        self.look = QComboBox()
        for k, name in LOOK_NAMES:
            self.look.addItem(name, k)
        self.look.setToolTip("Print curve. Standard ≈ lab scan / Negative Lab Pro, Frontier = punchier, "
                             "Soft = flatter with lifted blacks (L cycles)")
        self.look.currentIndexChanged.connect(self._look_changed)
        g.addWidget(self.look, 4, 1, 1, 2)
        side.addWidget(p3)

        p4 = panel(); g = QGridLayout(p4); g.setContentsMargins(14, 10, 14, 10)
        g.setVerticalSpacing(4); g.setHorizontalSpacing(10); g.setColumnStretch(1, 1)
        cmy = [("c", "Cyan", "#E8251F", "#29ABE2", "Right: more cyan. Left: more red (C / Shift+C)"),
               ("m", "Magenta", "#139A3B", "#ED1E79", "Right: more magenta. Left: more green (M / Shift+M)"),
               ("y", "Yellow", "#1A3FF0", "#FFF200", "Right: more yellow. Left: more blue (Y / Shift+Y)")]
        for row, (attr, name, low, high, tip) in enumerate(cmy):
            self._slider_row(g, row, attr, name, (low, high), tip)
        btns = QHBoxLayout(); btns.setSpacing(8)
        for text, slot in (("Auto WB", self.auto_wb), ("Recalc", self.recalc), ("Reset WB", self.reset_wb)):
            btns.addWidget(button(text, slot))
        g.setRowMinimumHeight(3, 4)
        g.addLayout(btns, 4, 0, 1, 3)
        self.cmy_panel = p4
        side.addWidget(p4)

        p5 = panel(); g = QGridLayout(p5); g.setContentsMargins(14, 10, 14, 10); g.setSpacing(8)
        self.cb_autocrop = QCheckBox("Auto Crop")
        self.cb_autocrop.setChecked(self.settings.value("autocrop", True, type=bool))
        self.cb_autocrop.toggled.connect(self._autocrop_toggled)
        self.cb_thumbs = QCheckBox("Show Thumbnails")
        self.cb_thumbs.setChecked(self.settings.value("thumbs", True, type=bool))
        self.cb_thumbs.toggled.connect(self._thumbs_toggled)
        self.thumbs.setVisible(self.cb_thumbs.isChecked())
        self.cb_lens = QCheckBox("Fix Lens Falloff")
        self.cb_lens.setChecked(self.settings.value("lensfix", True, type=bool))
        self.cb_lens.setToolTip("Removes the bright, tinted corners caused by the scanning lens's "
                                "vignetting. Learned from your own frames.")
        self.cb_lens.toggled.connect(self._lens_toggled)
        self.cb_autoexp = QCheckBox("Auto Exposure")
        self.cb_autoexp.setChecked(self.settings.value("autoexp", True, type=bool))
        self.cb_autoexp.setToolTip("Brings thin, under-exposed negatives (flash shots) up to a "
                                   "normal brightness. Density still adjusts from there.")
        self.cb_autoexp.toggled.connect(self._autoexp_toggled)
        globals()["AUTO_EXPOSURE"] = self.cb_autoexp.isChecked()
        self.cb_distort = QCheckBox("Fix Distortion")
        self.cb_distort.setChecked(self.settings.value("distortfix", True, type=bool))
        self.cb_distort.setToolTip("Straightens the frame edges bowed by the scanning lens (barrel or "
                                   "pincushion) and squares up keystone from a camera that isn't quite "
                                   "parallel to the film. Learned from the frame edges of your scans.")
        self.cb_distort.toggled.connect(self._distort_toggled)
        g.addWidget(self.cb_autocrop, 0, 0); g.addWidget(self.cb_lens, 0, 1)
        g.addWidget(self.cb_autoexp, 1, 0); g.addWidget(self.cb_distort, 1, 1)
        h = QHBoxLayout()
        lab = QLabel("Dust")
        lab.setObjectName("muted")
        h.addWidget(lab)
        self.dust = QComboBox()
        for k, name in DUST_LEVELS:
            self.dust.addItem(name, k)
        self.dust.setToolTip("Automatic dust removal. Low = only opaque specks; higher levels catch "
                             "more but can take out small highlights. Off by default.")
        self.dust.currentIndexChanged.connect(self._dust_changed)
        h.addWidget(self.dust, 1)
        h.addSpacing(8)
        self.heal_btn = button("Spot Heal", self.toggle_heal)
        self.heal_btn.setCheckable(True)
        self.heal_btn.setToolTip("Click dust to remove it, scroll to size the brush, "
                                 "right-click (or Alt-click) a spot to undo it (P)")
        h.addWidget(self.heal_btn, 1)
        g.addLayout(h, 2, 0, 1, 2)
        self.cb_roll = QCheckBox("Roll Analysis")
        self.cb_roll.setChecked(self.settings.value("rollanalysis", False, type=bool))
        self.cb_roll.setToolTip("Read the film base and colour balance from the whole roll instead of "
                                "each frame alone, so frames shot in the same light come out matching. "
                                "A roll = the scans in one folder with the same film type. Auto Exposure "
                                "still evens out each frame's brightness; turn it off to print the roll "
                                "at one exposure, like a lab. Your C/M/Y and Density tweaks still apply.")
        self.cb_roll.toggled.connect(self._roll_toggled)
        self.base_btn = button("Pick Film Base", self.toggle_base_pick)
        self.base_btn.setCheckable(True)
        self.base_btn.setToolTip("Click the clear film between frames or along the edge to measure the "
                                 "film base exactly — more accurate colour, especially on thin "
                                 "negatives. Applies to the whole roll when Roll Analysis is on. "
                                 "(O; Shift+O goes back to automatic)")
        g.addWidget(self.cb_roll, 3, 0)
        g.addWidget(self.base_btn, 3, 1)
        g.addWidget(self.cb_thumbs, 4, 0)
        side.addWidget(p5)

        side.addStretch(1)

        p6 = panel(); g = QGridLayout(p6); g.setContentsMargins(14, 12, 14, 12); g.setSpacing(10)
        p6.setFixedWidth(360)
        self.prev_btn = button("Previous Image", self.prev)
        self.next_btn = button("Next Image", self.next)
        g.addWidget(self.prev_btn, 0, 0); g.addWidget(self.next_btn, 0, 1)
        g.addWidget(button("Export Selection", self.export_selection), 1, 0)
        g.addWidget(button("Export All", self.export_all), 1, 1)
        g.addWidget(button("Contact Sheet…", self.contact_sheet), 2, 0, 1, 2)
        rcol.addWidget(p6)

        self.setCentralWidget(root)
        self.statusBar().setSizeGripEnabled(False)

        self._install_keys()

    KEYS = [  # (keys, description) -- shown in the H / F1 cheat-sheet
        ("C  /  Shift+C", "More / less cyan"),
        ("M  /  Shift+M", "More / less magenta"),
        ("Y  /  Shift+Y", "More / less yellow"),
        ("Q  /  A", "Contrast + / –"),
        ("W  /  S", "Density + / –"),
        ("E  /  D", "Saturation + / –  (Tone in Black & white)"),
        ("[  /  ]", "Rotate left / right"),
        ("F", "Flip (mirror)"),
        (",  /  .", "Straighten – / + 0.1°"),
        ("Return", "Edit crop / apply crop"),
        ("Esc", "Cancel crop"),
        ("B", "Auto WB"),
        ("L", "Cycle Look (Standard / Frontier / Soft)"),
        ("P", "Spot Heal (click dust · scroll = size · right-click = undo)"),
        ("J", "Show clipping (red = highlights, blue = shadows)"),
        ("\\  (hold)", "See the frame without your edits"),
        ("V", "Before / after split view (drag the divider)"),
        ("O  /  Shift+O", "Pick film base / back to automatic"),
        ("Click / double / triple", "Zoom 3× / 10× / 16× (click again to fit, drag to pan)"),
        ("Z  /  0", "Cycle zoom / fit"),
        ("Tab  ·  F7  ·  F8", "Hide panels: both · thumbnails · controls"),
        ("N", "Recalc"),
        ("X", "Skip / unskip image"),
        ("Delete  /  Ctrl+Backspace", f"Delete image (moves the scan to the {trash_name()})"),
        ("1  /  2  /  3", "Color negative / Black & white / Slide"),
        ("Ctrl+Shift+C  /  Ctrl+Shift+V", "Copy / paste settings"),
        ("Ctrl+Z  /  Ctrl+Shift+Z", "Undo / redo"),
        ("Ctrl+A", "Select all thumbnails"),
        ("Space  /  Shift+Space", "Next / previous image"),
        ("Page Down  /  Page Up", "Next / previous image"),
        ("Ctrl+O", "Add images"),
        ("Ctrl+Shift+O", "Watch a folder / stop watching"),
        ("Ctrl+E  /  Ctrl+Shift+E", "Export selection / export all"),
        ("Ctrl+Shift+P", "Contact sheet"),
        ("H  or  F1", "This list"),
        ("I", "About"),
    ]

    def _install_keys(self):
        def key(seq, fn, repeat=False):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setAutoRepeat(repeat)
            sc.activated.connect(fn)

        def stepper(attr, sign):
            return lambda: self.step(attr, sign * self.STEPS[attr][0])

        # colour: letter = more of that colour, Shift+letter = less
        for letter, attr in (("C", "c"), ("M", "m"), ("Y", "y")):
            key(letter, stepper(attr, +1), True)
            key(f"Shift+{letter}", stepper(attr, -1), True)
        for up, down, attr in (("Q", "A", "contrast"), ("W", "S", "density"),
                               ("E", "D", "saturation")):
            key(up, stepper(attr, +1), True)
            key(down, stepper(attr, -1), True)
        key("[", lambda: self.rotate(1))
        key("]", lambda: self.rotate(-1))
        key("F", self.mirror)
        key(Qt.Key.Key_Return, self.toggle_crop)
        key(Qt.Key.Key_Enter, self.toggle_crop)
        key(Qt.Key.Key_Escape, lambda: (self.crop_mode and self.cancel_crop()) or
            (self.base_mode and self.toggle_base_pick(False)) or
            (self.view.heal_mode and self.toggle_heal(False)) or
            (self.view.zoom > 1.0 and self.zoom_fit()))
        key("O", self.toggle_base_pick)
        key("Shift+O", self.clear_base)
        key("V", self.toggle_split)
        key("Ctrl+Shift+P", self.contact_sheet)
        key("B", self.auto_wb)
        key("N", self.recalc)
        key("X", self.toggle_skip)
        key(QKeySequence.StandardKey.Delete, self.delete_images)
        key("Ctrl+Backspace", self.delete_images)
        key(Qt.Key.Key_Space, self.next)
        key("Shift+Space", self.prev)
        key(Qt.Key.Key_PageDown, self.next)
        key(Qt.Key.Key_PageUp, self.prev)
        key(QKeySequence.StandardKey.Open, self.add_dialog)
        key("Ctrl+Shift+O", self.toggle_watch)
        key("Ctrl+E", self.export_selection)
        key("Ctrl+Shift+E", self.export_all)
        key("H", self.show_keys)
        for i in range(3):
            key(str(i + 1), lambda i=i: self.set_mode_key(i))
        key("Ctrl+Shift+C", self.copy_settings)
        key("Ctrl+Shift+V", self.paste_settings)
        key(QKeySequence.StandardKey.Undo, self.undo)
        key("Ctrl+Shift+Z", self.redo)
        key(QKeySequence.StandardKey.SelectAll, self.select_all)
        key(Qt.Key.Key_F1, self.show_keys)
        key("I", self.show_about)
        key(",", lambda: self.step_angle(-0.1), True)
        key(".", lambda: self.step_angle(+0.1), True)
        key("L", self.cycle_look)
        key("P", self.toggle_heal)
        key("J", self.toggle_clipping)
        key("Z", self.cycle_zoom)
        key("0", self.zoom_fit)
        key(Qt.Key.Key_Tab, lambda: self.toggle_pane("both"))
        key(Qt.Key.Key_F7, lambda: self.toggle_pane("left"))
        key(Qt.Key.Key_F8, lambda: self.toggle_pane("right"))

    def show_about(self):
        box = QMessageBox(self)
        box.setWindowTitle(f"About {APP_NAME}")
        box.setIconPixmap(club_logo(112, self.devicePixelRatioF()))
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(
            f"<div style='font-size:18px;font-weight:bold'>{APP_NAME}</div>"
            f"<div style='color:{MUTED}'>Version {APP_VERSION}</div><br>"
            f"Made for the <b>RPI Photo Club</b><br><br>"
            f"<table cellspacing=0 cellpadding=2>"
            f"<tr><td style='color:{MUTED};padding-right:12px'>Design &amp; code</td>"
            f"<td style='white-space:nowrap'><b>Andrew Dieu</b>, ECSE&nbsp;'29</td></tr>"
            f"<tr><td style='color:{MUTED};padding-right:12px'>A little help</td>"
            f"<td style='white-space:nowrap'><b>Claude</b> by Anthropic</td></tr></table>"
            f"<p style='margin-top:10px;color:{MUTED}'>Inspired by Filmomat SmartConvert and the Fuji&nbsp;Frontier.<br>"
            f"Built with Qt for Python, LibRaw/rawpy, NumPy, tifffile and Pillow.<br>"
            f"Free software under the GNU GPL v3 or later: "
            f"<a href='https://github.com/{REPO}'>source code</a>.</p>")
        whats_new = box.addButton("What's New", QMessageBox.ButtonRole.ActionRole)
        check = box.addButton("Check for Updates", QMessageBox.ButtonRole.ActionRole)
        unins = box.addButton("Uninstall…", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        auto = QCheckBox("Check for updates automatically")
        auto.setToolTip("Once a day at most: asks GitHub for the latest release. "
                        "Nothing about you or your photos is sent.")
        auto.setChecked(self.settings.value("upd/auto", True, type=bool))
        box.setCheckBox(auto)
        box.exec()
        self.settings.setValue("upd/auto", auto.isChecked())
        if box.clickedButton() is whats_new:
            self.show_changelog()
        elif box.clickedButton() is check:
            self.check_updates(manual=True)
        elif box.clickedButton() is unins:
            self.uninstall()

    def show_changelog(self):
        here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        try:
            with open(os.path.join(here, "CHANGELOG.md"), encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            text = "# Changelog\n\nThe changelog file wasn't found next to the app."
        dlg = QDialog(self)
        dlg.setWindowTitle(f"What's New — {APP_NAME} {APP_VERSION}")
        dlg.resize(680, 720)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(18, 18, 18, 18)
        view = QTextBrowser()
        view.setObjectName("changelog")
        view.setOpenExternalLinks(True)
        view.setMarkdown(text)
        lay.addWidget(view, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        ok = button("Close", dlg.accept, "primary")
        ok.setFixedWidth(110)
        row.addWidget(ok)
        lay.addLayout(row)
        dlg.exec()

    def show_keys(self):
        mod = "Cmd" if sys.platform == "darwin" else "Ctrl"
        rows = "".join(
            f"<tr><td style='padding:3px 18px 3px 0;color:{accent()};font-weight:bold'>"
            f"{k.replace('Ctrl', mod)}</td><td style='padding:3px 0'>{d}</td></tr>"
            for k, d in self.KEYS)
        box = QMessageBox(self)
        box.setWindowTitle("Keyboard shortcuts")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(f"<table>{rows}</table>")
        box.exec()

    LABEL_W = 84     # adjustment labels: one column width in every panel
    ROW_H = 28

    DEFAULTS = {"contrast": 1.0, "density": 1.0, "saturation": 1.0, "tone": 0.0, "c": 1.0, "m": 1.0, "y": 1.0}

    def _slider_row(self, g, row, attr, name, colors=None, tip="", label_color=None):
        """Label | slider | typed value, for one adjustment."""
        lab = QLabel(name)
        lab.setFixedWidth(self.LABEL_W)
        lab.setFixedHeight(self.ROW_H)
        if label_color:
            lab.setStyleSheet(f"color:{label_color};")
        _, lo, hi = self.STEPS[attr]
        sl = AdjustSlider(lo, hi, self.DEFAULTS[attr], colors)
        sl.setToolTip(tip + ("\n" if tip else "") + "Drag (Shift for fine), click the track to jump, "
                      "double-click to reset")
        sl.pressed.connect(lambda a=attr: self._slider_pressed(a))
        sl.moved.connect(lambda v, a=attr: self._slider_moved(a, v))
        sl.reset.connect(lambda a=attr: self.set_value(a, f"{self.DEFAULTS[a]:g}"))
        val = ValueEdit(lambda txt, a=attr: self.set_value(a, txt))
        val.setFixedWidth(58)
        val.setFixedHeight(self.ROW_H)
        val.setToolTip(f"Click to type a value ({lo:g} to {hi:g})")
        self.value_labels[attr] = val
        self.sliders[attr] = sl
        self.stepper_widgets[attr] = [lab, sl, val]
        g.addWidget(lab, row, 0)
        g.addWidget(sl, row, 1)
        g.addWidget(val, row, 2)

    def _slider_frame(self, attr):
        f = self._ready_frame()
        if not f:
            return None
        bw = f.params.mode == "bw"
        if (attr == "tone" and not bw) or (bw and attr in ("saturation", "c", "m", "y")):
            return None
        return f

    def _slider_pressed(self, attr):
        f = self._slider_frame(attr)
        if f:
            self._push_undo([f])           # one undo step per drag

    def _slider_moved(self, attr, v):
        f = self._slider_frame(attr)
        if not f:
            return
        setattr(f.params, attr, v)
        self.value_labels[attr].show_value(f"{v:+.2f}" if attr == "tone" and v else f"{v:.2f}")
        self.schedule_refresh()

    # ---------- helpers ----------
    def current(self) -> Frame | None:
        if 0 <= self.cur < len(self.frames):
            return self.frames[self.cur]
        return None

    def status(self, msg, ms=5000):
        self.statusBar().showMessage(msg, ms)

    def schedule_refresh(self):
        self._render_timer.start()

    def _refresh_now(self):
        f = self.current()
        self._update_controls()
        if f is None:
            self.view.set_pixmap(None)
            return
        if f.error:
            self.view.message = f"Couldn't open {f.name}\n{f.error}"
            self.view.set_pixmap(None)
            return
        if not f.ready:
            self.view.message = f"Loading {f.name}…"
            self.view.set_pixmap(None)
            return
        p = f.params
        if self.base_mode:                       # show the scan itself, uncropped
            work = work_image(f, crop=False, heal_spots=False)
            ref = float(np.percentile(work[::4, ::4], 99.7)) or 1.0
            neg = (_srgb(np.clip(work / np.float32(ref), 0, 1)) * 255 + 0.5).astype(np.uint8)
            self.view.before_pix = None
            self.view.base_marker = None
            if p.base_at:
                x, y, _ = raw_to_work(p.base_at[0], p.base_at[1], 0, f.preview.shape[:2], p)
                self.view.base_marker = (x, y)
            self.view.set_pixmap(QPixmap.fromImage(to_qimage(np.ascontiguousarray(neg))))
            return
        work = work_image(f, crop=not self.crop_mode)
        out = render_u8(work, f.levels, p)
        if (self.view.show_before or self.view.split is not None) and not self.crop_mode:
            before = work_image(f, crop=True, heal_spots=False)
            self.view.before_pix = QPixmap.fromImage(to_qimage(render_u8(before, f.levels, before_params(f))))
        else:
            self.view.before_pix = None
        self.view.base_marker = None
        if self.crop_mode and p.base_at:
            x, y, _ = raw_to_work(p.base_at[0], p.base_at[1], 0, f.preview.shape[:2], p)
            self.view.base_marker = (x, y)
        # histogram + clipping
        sm = out[::2, ::2].reshape(-1, 3)
        hist = np.stack([np.bincount(sm[:, c] >> 2, minlength=64) for c in range(3)]).astype(np.float32)
        lo_mask = out.max(axis=2) <= 2          # crushed to black (no detail left)
        hi_mask = out.max(axis=2) >= 254        # a channel blown out
        self.hist.set_data(hist, float(lo_mask.mean()), float(hi_mask.mean()))
        if self.clip_view:
            out = out.copy()
            out[hi_mask] = (255, 40, 40)
            out[lo_mask] = (40, 90, 255)
        self.view.set_pixmap(QPixmap.fromImage(to_qimage(out)))
        if self.view.heal_mode:
            self._update_heal_overlay(f)
        if self.view.zoom > 1.0:
            self.view.hires = None
            self._tile_timer.start()
        self._thumb_timer.start()

    def _update_controls(self):
        f = self.current()
        n = len(self.frames)
        if f:
            t = f"Image {self.cur + 1} of {n}: {f.name}"
            if f.skip:
                t += "   —   SKIPPED"
            if f.locked == ROLL:
                t += "   ·   roll analysis"
            elif f.locked:
                t += f"   ·   colour locked to {f.locked}"
            if f.params.base is not None and f.params.mode != "slide":
                t += "   ·   film base picked"
            self.title.setText(t)
        else:
            self.title.setText("No images")
        self.count_label.setText(f"{n} IMAGE{'S' if n != 1 else ''}" if n else "")
        self.prev_btn.setEnabled(self.cur > 0)
        self.next_btn.setEnabled(0 <= self.cur < n - 1)
        p = f.params if f else Params()
        for attr, lab in self.value_labels.items():
            v = getattr(p, attr)
            lab.show_value(f"{v:+.2f}" if attr == "tone" and v else f"{v:.2f}")
            self.sliders[attr].set_value(v)
            self.sliders[attr].setEnabled(f is not None and f.ready)
        mode = p.mode if f else self.default_mode
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex([m for m, _ in MODES].index(mode))
        self.tabs.blockSignals(False)
        self._apply_mode_ui(mode)
        self.paste_btn.setEnabled(self.clipboard is not None)
        self.base_btn.setEnabled(mode != "slide")
        if f and f.raw_preview is not None:
            H, W = f.raw_preview.shape[:2]
            self.cb_distort.setToolTip(
                "Straightens frame edges bowed by the scanning lens and squares up keystone from a "
                "camera that isn't quite parallel to the film, learned from your scans' frame edges."
                "\n\nThis scan: " + ("corrected — " + distortion_summary(f.distort, H, W) if f.distort
                                       else "no correction"))
        self.base_btn.setChecked(self.base_mode)
        self.base_btn.setText("Film Base ✓" if (f and p.base is not None and mode != "slide")
                              else "Pick Film Base")
        self.skip_btn.setText("Unskip Image" if f and f.skip else "Skip Image")
        nsel = len({i.row() for i in self.thumbs.selectedIndexes()})
        self.reset_btn.setText(f"Reset {nsel} Images" if nsel > 1 else "Reset Settings")
        self.del_btn.setText(f"Delete {nsel} Images…" if nsel > 1 else "Delete Image…")
        self.del_btn.setEnabled(bool(self.frames))
        a = p.angle
        self.angle_slider.set_value(a)
        self.angle_slider.setEnabled(f is not None and f.ready)
        self.angle_label.show_value("0.0°" if not a else
                                    f"{a:+.1f}°" if round(a, 1) == round(a, 2) else f"{a:+.2f}°")
        for combo, val in ((self.look, p.look), (self.dust, p.dust)):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(val)))
            combo.blockSignals(False)

    def _make_thumb(self, f: Frame) -> QIcon:
        size = 160
        pm = QPixmap(size, size)
        pm.fill(QColor(BG))
        painter = QPainter(pm)
        if f.thumb_src is not None and f.levels is not None:
            p = f.params
            img = work_image(f, src=f.thumb_src, heal_spots=False)
            q = to_qimage(render_u8(img, f.levels, p)).scaled(
                size, size, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            painter.drawImage((size - q.width()) // 2, (size - q.height()) // 2, q)
            if f.skip:
                font = QFont()
                font.setFamilies(FONT_STACK)
                font.setBold(True)
                font.setPixelSize(44)
                painter.setFont(font)
                painter.setPen(QColor(accent()))
                painter.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "SKIP")
        else:
            painter.setPen(QColor(accent()) if f.error else QColor(MUTED))
            painter.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter,
                             "ERROR" if f.error else "Loading…")
        painter.end()
        icon = QIcon()
        for mode in (QIcon.Mode.Normal, QIcon.Mode.Selected, QIcon.Mode.Active):
            icon.addPixmap(pm, mode)       # no blue "selected" tint
        return icon

    def _update_thumb(self, f: Frame | None):
        if f is None or f not in self.frames:
            return
        item = self.thumbs.item(self.frames.index(f))
        if item:
            item.setIcon(self._make_thumb(f))

    # ---------- files ----------
    def add_dialog(self):
        start = self.settings.value("lastdir", os.path.expanduser("~"))
        exts = " ".join(f"*{e} *{e.upper()}" for e in sorted(ALL_EXTS))
        paths, _ = QFileDialog.getOpenFileNames(self, "Add negative scans", start,
                                                f"Scans ({exts});;All files (*)")
        if paths:
            self.settings.setValue("lastdir", os.path.dirname(paths[0]))
            self.add_files(paths)

    def add_files(self, paths):
        new = []
        for p in paths:
            if os.path.isdir(p):
                for n in sorted(os.listdir(p)):
                    if os.path.splitext(n)[1].lower() in ALL_EXTS and not n.startswith("."):
                        new.append(Frame(os.path.join(p, n)))
            elif os.path.splitext(p)[1].lower() in ALL_EXTS:
                new.append(Frame(p))
        if not new:
            self.status("No supported image files found")
            return
        for f in new:
            self.frames.append(f)
            item = QListWidgetItem(self._make_thumb(f), "")
            item.setToolTip(f.name)
            item.setSizeHint(QSize(176, 180))
            self.thumbs.addItem(item)
        loader = Loader(new, self.cb_autocrop.isChecked(), self.default_mode,
                        dict(self.lens) if self.cb_lens.isChecked() else {}, self._distort_map())
        loader.loaded.connect(self._on_loaded)
        loader.finished.connect(self._loader_finished)
        self.loaders.append(loader)
        loader.start()
        if self.cur < 0:
            self.thumbs.setCurrentRow(len(self.frames) - len(new))
        self._update_controls()
        self.status(f"Loading {len(new)} image{'s' if len(new) != 1 else ''}…")

    def _loader_finished(self):
        """A batch finished loading (runs on the main thread)."""
        ld = self.sender()
        if ld in self.loaders:
            self.loaders.remove(ld)
        self._learn_lens()
        if self._learn_distortion():          # frames are being redone; the roll waits for them
            return
        self._fit_frame_sizes()
        if self.cb_roll.isChecked():
            self._roll_timer.start()

    def _on_loaded(self, f: Frame, err):
        if f not in self.frames:
            return
        if err:
            f.error = err
            self.status(f"{f.name}: {err}", 10000)
        self._update_thumb(f)
        if f is self.current():
            self.schedule_refresh()
        if all(x.ready or x.error for x in self.frames):
            self.status("All images loaded")

    def clear(self):
        self.save_edits()
        if self.crop_mode:
            self.cancel_crop()
        if self.base_mode:
            self.toggle_base_pick(False)
        for ld in self.loaders:
            ld.cancel()                   # stop decoding scans nobody will see
        self._full = None                 # free the full-size scan kept for zooming
        self.view.reset_zoom()
        self.frames = []
        self.cur = -1
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.clipboard = None
        self.thumbs.clear()
        self.view.message = "Add images or drop RAW files here"
        self.schedule_refresh()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_files([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    # ---------- delete ----------
    def delete_images(self):
        """Delete the selected images (or the current one): the scans and their
        saved edits go to the Trash / Recycle Bin, and leave the session."""
        rows = sorted({i.row() for i in self.thumbs.selectedIndexes()})
        picked = [self.frames[r] for r in rows if r < len(self.frames)] if len(rows) > 1 else \
            ([self.current()] if self.current() else [])
        frames = [f for f in picked if f.ready or f.error]
        if not frames:
            if picked:
                self.status("Wait for the image to finish loading, then delete it")
            return
        n, T = len(frames), trash_name()
        s = "s" if n != 1 else ""
        names = ", ".join(f.name for f in frames[:4]) + (f" and {n - 4} more" if n > 4 else "")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Delete")
        box.setText(f"Move {n} image{s} to the {T}?")
        box.setInformativeText(
            f"{names}\n\nThe scan file{s} and saved edits are removed from the folder. You can put them back "
            f"from the {T}. Copies you've already exported aren't touched."
            + (f"\n\n{len(picked) - n} still loading won't be deleted." if len(picked) > n else ""))
        go = box.addButton(f"Move to {T}", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is not go:
            return
        for f in frames:
            self._dirty.discard(f)            # never write edits back for a deleted scan
        gone, stuck = [], []
        for f in frames:
            (gone if delete_scan_files(f.path) else stuck).append(f)
        removed_permanently = 0
        if stuck:
            k = len(stuck)
            ask = QMessageBox(self)
            ask.setIcon(QMessageBox.Icon.Warning)
            ask.setWindowTitle("Delete")
            ask.setText(f"{k} file{'s' if k != 1 else ''} couldn't be moved to the {T}.")
            ask.setInformativeText(
                ", ".join(f.name for f in stuck[:4]) + (f" and {k - 4} more" if k > 4 else "") +
                f"\n\nThis happens on some network drives and memory cards. Delete "
                f"{'them' if k != 1 else 'it'} permanently instead? This can't be undone.")
            perm = ask.addButton("Delete Permanently", QMessageBox.ButtonRole.DestructiveRole)
            keep = ask.addButton("Keep", QMessageBox.ButtonRole.RejectRole)
            ask.setDefaultButton(keep)
            ask.exec()
            if ask.clickedButton() is perm:
                for f in stuck:
                    if delete_scan_files(f.path, permanently=True):
                        gone.append(f)
                        removed_permanently += 1
            for f in stuck:
                if f not in gone:
                    self._dirty.add(f)        # still there: keep saving its edits
        if gone:
            self._remove_frames(gone)
        trashed = len(gone) - removed_permanently
        parts = []
        if trashed:
            parts.append(f"Moved {trashed} image{'s' if trashed != 1 else ''} to the {T}")
        if removed_permanently:
            parts.append(f"deleted {removed_permanently} permanently")
        if len(gone) < n:
            parts.append(f"kept {n - len(gone)}")
        self.status(" · ".join(parts) if parts else "Nothing deleted", 8000)

    def _remove_frames(self, frames):
        """Take frames out of the session (after their files were deleted)."""
        cur = self.current()
        if cur in frames:
            if self.crop_mode:
                self.cancel_crop()
            if self.base_mode:
                self.toggle_base_pick(False)
            if self.view.heal_mode:
                self.toggle_heal(False)
            self._full = None
            self.view.reset_zoom()
        rows = sorted((self.frames.index(f) for f in frames if f in self.frames), reverse=True)
        first = rows[-1] if rows else 0
        self.thumbs.blockSignals(True)
        for r in rows:
            self.thumbs.takeItem(r)
            del self.frames[r]
        self.thumbs.blockSignals(False)
        if self.clipboard and self.clipboard.get("frame") in frames:
            self.clipboard = None
        if self._watch is not None:
            for f in frames:
                self._watch.known.discard(_pkey(f.path))   # a new scan of that name may come in
        self.cur = -1
        if self.frames:
            row = self.frames.index(cur) if cur in self.frames else min(first, len(self.frames) - 1)
            self.thumbs.setCurrentRow(row, QItemSelectionModel.SelectionFlag.ClearAndSelect)
            if self.cur != row:
                self.select(row)
        else:
            self.thumbs.clear()
            self.view.message = "Add images or drop RAW files here"
        self._reroll()
        self._update_controls()
        self.schedule_refresh()

    # ---------- watch folder ----------
    def toggle_watch(self):
        if self._watch is not None:
            self.stop_watch()
            return
        start = self.settings.value("watchdir", "") or self.settings.value("lastdir", os.path.expanduser("~"))
        dlg = WatchDialog(self, start)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        folder = dlg.folder
        auto = None
        if dlg.auto.isChecked():
            ed = ExportDialog(self, 0, folder, self.settings, auto=True)
            if ed.exec() != QDialog.DialogCode.Accepted:
                return
            auto = dict(dest=ed.dest, opts=ed.options())
        self.settings.setValue("watchdir", folder)
        existing = dlg.found if dlg.existing.isChecked() else []
        known = set(watch_scan(folder)) | {f.path for f in self.frames}
        self._watch = FolderWatch(folder, known)
        self._watched = []
        self._auto = auto
        self._auto_out, self._auto_done, self._auto_seen = {}, {}, {}
        if existing:
            self._watch_add(existing, follow=False)
        self._watch_timer.start()
        name = os.path.basename(folder.rstrip("/\\")) or folder
        self.watch_label.setText("WATCHING  " + name.upper() + ("  ·  AUTO-EXPORT" if auto else ""))
        self.watch_label.setToolTip(folder + (f"\nExporting to {auto['dest']}" if auto else ""))
        self.watch_label.setVisible(True)
        self.watch_btn.setText("Stop Watching")
        self.watch_btn.setCheckable(True)
        self.watch_btn.setChecked(True)
        self.status(f"Watching {folder} — new scans open as they arrive", 10000)

    def stop_watch(self):
        self._watch_timer.stop()
        self._watch = None
        self._auto = None
        self.watch_label.setVisible(False)
        self.watch_btn.setChecked(False)
        self.watch_btn.setCheckable(False)
        self.watch_btn.setText("Watch Folder…")
        self.status("Stopped watching the folder", 6000)

    def _watch_tick(self):
        w = self._watch
        if w is None:
            return
        if not os.path.isdir(w.root):
            self.status(f"Can't see {w.root} — still watching for it to come back", 2000)
            return
        ready = w.poll()
        if ready:
            self._watch_add(ready)
        self._auto_tick()

    def _watch_add(self, paths, follow=True):
        """Open newly arrived scans; show the newest unless you're busy with
        an earlier frame or a crop, heal or film-base pick."""
        open_now = {_pkey(f.path) for f in self.frames}
        paths = [p for p in paths if _pkey(p) not in open_now]
        if not paths:
            return
        follow = follow and (self.cur < 0 or self.cur == len(self.frames) - 1) and \
            not (self.crop_mode or self.base_mode or self.view.heal_mode) and \
            len(self.thumbs.selectedIndexes()) <= 1
        n0 = len(self.frames)
        self.add_files(paths)
        added = self.frames[n0:]
        self._watched.extend(added)
        self._watch_arrival = time.time()
        if follow and added:
            self.thumbs.setCurrentRow(len(self.frames) - 1,
                                      QItemSelectionModel.SelectionFlag.ClearAndSelect)
            self.thumbs.scrollToItem(self.thumbs.item(len(self.frames) - 1))
        names = ", ".join(os.path.basename(p) for p in paths[:3]) + (" …" if len(paths) > 3 else "")
        self.status(f"New scan{'s' if len(paths) != 1 else ''}: {names}", 6000)

    # ---------- auto-export while watching ----------
    def _frame_sig(self, f):
        """Everything an export depends on: re-export when it changes."""
        lens = self._lens_for(f)
        return repr((f.params, f.levels, f.distort, None if lens is None else np.asarray(lens).tolist()))

    def _auto_tick(self):
        """Export watched frames once their corrections have settled (nothing
        loading or being redone, and no change for a moment). A frame that
        changes later (the roll's colour and corrections firm up as frames
        arrive, or you edit it) is exported again into the same file, once
        there's a pause between scans, so shooting isn't slowed by re-exports."""
        a = self._auto
        if a is None or self.loaders or self._roll_timer.isActive() or \
                (self._auto_exporter is not None and self._auto_exporter.isRunning()):
            return
        now = time.time()
        idle = now - getattr(self, "_watch_arrival", 0.0) >= AUTO_REEXPORT_IDLE
        todo = []
        for f in self._watched:
            if f not in self.frames or not f.ready or f.error or f.skip or \
                    (self.crop_mode and f is self.current()):
                continue
            sig = self._frame_sig(f)
            seen = self._auto_seen.get(f)
            if seen is None or seen[0] != sig:
                self._auto_seen[f] = (sig, now)
                continue
            if now - seen[1] >= AUTO_EXPORT_QUIET and self._auto_done.get(f) != sig and \
                    (f not in self._auto_done or idle):   # new frames first; redos in a pause
                todo.append((f, sig))
        if not todo:
            return
        outs = [(os.path.join(a["dest"], t["sub"]) if t.get("sub") else a["dest"],
                 ".tif" if t["fmt"] == "tif" else ".jpg") for t in a["opts"]["tiers"]]
        jobs = []
        for f, _ in todo:
            out = self._auto_out.get(f)
            if out is None:                  # a name of its own, kept for re-exports
                stem = os.path.splitext(os.path.basename(f.path))[0]
                out, n = stem, 2
                taken = set(self._auto_out.values())
                while out in taken or any(os.path.exists(os.path.join(d, out + e)) for d, e in outs):
                    out, n = f"{stem} {n}", n + 1
                self._auto_out[f] = out
            jobs.append((f.path, copy_params(f.params), f.levels, self._lens_for(f),
                         active_spots(f), f.distort, out))
        ex = Exporter(jobs, a["dest"], **a["opts"])

        def finished(done, errors, ex=ex, todo=todo):
            for (f, sig), res in zip(todo, getattr(ex, "results", [None] * len(todo))):
                self._auto_done[f] = sig     # also on failure: retried when the frame changes
            if errors:
                self.status("Auto-export: " + "; ".join(errors), 10000)
            elif done:
                self.status(f"Auto-exported {', '.join(os.path.basename(d) for d in done[:3])}"
                            + (" …" if len(done) > 3 else ""), 5000)
        ex.finished_all.connect(finished)
        self._auto_exporter = ex
        ex.start()

    # ---------- navigation ----------
    def select(self, row):
        if self.crop_mode:
            self.cancel_crop()
        if self.base_mode:
            self.toggle_base_pick(False)
        if self.view.heal_mode:
            self.view.spots_px = []
        self.view.reset_zoom()
        if self._full and (row < 0 or row >= len(self.frames) or self._full[0] is not self.frames[row]):
            self._full = None             # only keep one full-size scan in memory
        self.cur = row
        self.schedule_refresh()

    def prev(self):
        if self.cur > 0:
            self.thumbs.setCurrentRow(self.cur - 1)

    def next(self):
        if self.cur < len(self.frames) - 1:
            self.thumbs.setCurrentRow(self.cur + 1)

    # ---------- adjustments ----------
    def _ready_frame(self):
        f = self.current()
        return f if f and f.ready else None

    def step(self, attr, delta):
        f = self._ready_frame()
        if not f:
            return
        if f.params.mode == "bw":
            if attr == "saturation":
                attr, delta = "tone", math.copysign(self.STEPS["tone"][0], delta)
            elif attr in ("c", "m", "y"):
                self.status("C/M/Y don't apply to black & white — use Tone (E / D)")
                return
        elif attr == "tone":
            return
        self._push_undo([f], key=(id(f), attr))
        _, lo, hi = self.STEPS[attr]
        v = round(getattr(f.params, attr) + delta, 2)
        setattr(f.params, attr, min(max(v, lo), hi))
        self.schedule_refresh()

    def set_value(self, attr, text):
        """A value typed into one of the number fields."""
        f = self._ready_frame()
        if not f:
            return
        v = parse_number(text)
        names = {"contrast": "Contrast", "density": "Density", "saturation": "Saturation",
                 "tone": "Tone", "c": "C", "m": "M", "y": "Y", "angle": "Straighten"}
        if v is None:
            self.status(f"{names[attr]}: type a number, e.g. 1.15")
            return
        lo, hi = (-10.0, 10.0) if attr == "angle" else self.STEPS[attr][1:]
        nv = round(min(max(v, lo), hi), 2)
        if nv != round(v, 2):
            self.status(f"{names[attr]} goes from {lo:g} to {hi:g} — set to {nv:g}", 6000)
        if attr == "angle":
            if nv == f.params.angle:
                return
            self._push_undo([f])
            f.params.angle = nv
            self._after_geometry(f)
            return
        if (attr == "tone") != (f.params.mode == "bw") and attr not in ("contrast", "density"):
            if attr in ("c", "m", "y"):
                self.status("C/M/Y don't apply to black & white — use Tone")
            return
        if nv == getattr(f.params, attr):
            return
        self._push_undo([f])
        setattr(f.params, attr, nv)
        self.schedule_refresh()

    def rotate(self, k):
        f = self._ready_frame()
        if not f:
            return
        self._push_undo([f])
        f.params.rot = (f.params.rot + k) % 4
        f.params.crop = rot_rect(f.params.crop, k)
        if self.crop_mode:
            self.view.crop = rot_rect(self.view.crop, k)
        self.schedule_refresh()

    def mirror(self):
        f = self._ready_frame()
        if not f:
            return
        self._push_undo([f])
        f.params.mirror = not f.params.mirror
        f.params.rot = (-f.params.rot) % 4
        f.params.crop = mirror_rect(f.params.crop)
        if self.crop_mode:
            self.view.crop = mirror_rect(self.view.crop)
        self.schedule_refresh()

    def auto_wb(self):
        f = self._ready_frame()
        if not f:
            return
        p = f.params
        if p.mode == "bw":
            return
        self._push_undo([f])
        img = work_image(f, heal_spots=False)
        p.c, p.m, p.y = auto_wb(img, f.levels, p)
        if f.locked != ROLL:          # on a roll the difference stays a trim of this frame
            f.auto_cmy = (p.c, p.m, p.y)
        self.schedule_refresh()

    def recalc(self):
        f = self._ready_frame()
        if not f:
            return
        self._push_undo([f])
        recalc(f)
        self._reroll()
        self.status("Recalculated the roll's reading" if self.cb_roll.isChecked() else
                    "Recalculated levels and white balance for the current crop")
        self.schedule_refresh()

    def reset_wb(self):
        f = self._ready_frame()
        if not f:
            return
        self._push_undo([f])
        f.params.c = f.params.m = f.params.y = 1.0
        self.schedule_refresh()

    def _selected_ready(self):
        """The selected thumbnails (when several are), else the current frame."""
        rows = sorted({i.row() for i in self.thumbs.selectedIndexes()})
        frames = [self.frames[r] for r in rows if r < len(self.frames) and self.frames[r].ready]
        if len(frames) > 1:
            return frames
        f = self._ready_frame()
        return [f] if f else []

    def reset_settings(self):
        """Reset the selected images (or the current one) to how they first opened."""
        self._reset_frames(self._selected_ready())

    def reset_all(self):
        frames = [f for f in self.frames if f.ready]
        if not frames:
            return
        n = len(frames)
        if QMessageBox.question(
                self, "Reset All",
                f"Reset all {n} image{'s' if n != 1 else ''} to their original settings?\n\n"
                "Tone, colour, look, crop, rotation, straightening, dust spots and film-base picks "
                "go back to how each image first opened. Film type and Skip marks are kept. "
                "You can undo this (Ctrl+Z).",
                QMessageBox.StandardButton.Reset | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Reset:
            return
        self._reset_frames(frames)

    def _reset_frames(self, frames):
        if not frames:
            return
        if self.crop_mode:
            self.cancel_crop()
        self._push_undo(frames)              # one undo step for all of them
        on = self.cb_autocrop.isChecked()
        for f in frames:
            f.params = Params(mode=f.params.mode)
            init_frame(f, on)
            self._update_thumb(f)
        self._fit_frame_sizes(frames)
        self._reroll()
        n = len(frames)
        self.status(f"Reset {n} image{'s' if n != 1 else ''} to their original settings "
                    "(Ctrl+Z to undo)" if n > 1 else f"Reset {frames[0].name} (Ctrl+Z to undo)", 6000)
        self.schedule_refresh()

    def toggle_skip(self):
        f = self.current()
        if not f:
            return
        self._push_undo([f])
        f.skip = not f.skip
        self._update_thumb(f)
        self._update_controls()

    def _autocrop_toggled(self, on):
        self.settings.setValue("autocrop", on)
        f = self._ready_frame()
        if f and not self.crop_mode:
            self._push_undo([f])
            init_frame(f, on)
            self._fit_frame_sizes([f])
            self._reroll()
            self.schedule_refresh()

    # ---------- straighten / look / exposure / dust ----------
    def _angle_pressed(self):
        f = self._ready_frame()
        if f:
            self._push_undo([f])
            self._angle_drag = f

    def _angle_moved(self, v):
        f = getattr(self, "_angle_drag", None)
        if f is None or f is not self.current():
            return
        f.params.angle = v
        self.angle_label.show_value("0.0°" if not v else f"{v:+.1f}°")
        self.schedule_refresh()               # preview turns live; crop and levels follow on release

    def _angle_released(self):
        f, self._angle_drag = getattr(self, "_angle_drag", None), None
        if f is not None and f in self.frames:
            self._after_geometry(f)

    def step_angle(self, delta):
        f = self._ready_frame()
        if not f:
            return
        self._push_undo([f], key=(id(f), "angle"))
        f.params.angle = round(min(max(f.params.angle + delta, -10.0), 10.0), 2)
        self._after_geometry(f)

    def auto_straighten(self):
        f = self._ready_frame()
        if not f:
            return
        p = f.params
        a = auto_straighten_angle(orient(geom_source(f), p.rot, p.mirror))
        if a is None:
            self.status("No clear film edge to straighten against — drag the Straighten slider (or press , and .)")
            return
        self._push_undo([f])
        p.angle = a
        self._after_geometry(f)
        self.status(f"Straightened by {a:+.2f}°")

    def _after_geometry(self, f):
        """Straightening moves the frame edges: redo the crop (if Auto Crop is
        on) and re-read levels from the new picture area."""
        if self.cb_autocrop.isChecked() and not self.crop_mode:
            init_frame(f, True)
            self._fit_frame_sizes([f])
        else:
            if not f.locked:
                img = work_image(f, heal_spots=False)
                f.levels = replace(analyze(img, f.params.mode, frame_base(f)), gain=f.levels.gain)
        if f.locked == ROLL or self.cb_roll.isChecked():
            self._roll_timer.start()          # the picture area changed: refresh the roll
        self.schedule_refresh()

    def _look_changed(self):
        """The Look goes to the selected thumbnails (or the current image) —
        the same ones whichever look you pick."""
        look = self.look.currentData()
        frames = [f for f in self._selected_ready() if f.params.look != look]
        if not frames:
            return
        self._push_undo(frames)
        for f in frames:
            f.params.look = look
            if f is not self.current():
                self._update_thumb(f)
        n = len(frames)
        if n > 1 or frames[0] is not self.current():
            self.status(f"Look: {self.look.currentText()} on {n} image{'s' if n != 1 else ''}", 5000)
        self.schedule_refresh()

    def cycle_look(self):
        self.look.setCurrentIndex((self.look.currentIndex() + 1) % self.look.count())

    def _autoexp_toggled(self, on):
        self.settings.setValue("autoexp", on)
        globals()["AUTO_EXPOSURE"] = on
        for f in self.frames:
            if f.ready and not f.locked:
                f.levels = replace(f.levels, gain=auto_gain(work_image(f, heal_spots=False), f.levels, f.params))
                self._dirty.add(f)
                self._update_thumb(f)
        self._save_timer.start()
        self._reroll()
        self.schedule_refresh()

    def _dust_changed(self):
        rows = sorted({i.row() for i in self.thumbs.selectedIndexes()})
        frames = [self.frames[r] for r in rows if self.frames[r].ready] or \
                 ([self.current()] if self._ready_frame() else [])
        if not frames:
            return
        lvl = self.dust.currentData()
        self._push_undo(frames)
        for f in frames:
            f.params.dust = lvl
        n = len(frames)
        found = len(active_spots(self.current())) - len(self.current().params.spots) if self.current() else 0
        self.status(f"Dust removal {dict(DUST_LEVELS)[lvl]} on {n} image{'s' if n != 1 else ''}"
                    + (f" — {found} specks on this frame" if lvl != "off" else ""), 6000)
        self.schedule_refresh()

    def toggle_heal(self, on=None):
        if on is None or not isinstance(on, bool):
            on = not self.view.heal_mode
        if on and self.crop_mode:
            self.cancel_crop()
        self.view.heal_mode = on
        self.heal_btn.setChecked(on)
        self.view.setCursor(Qt.CursorShape.BlankCursor if on else Qt.CursorShape.ArrowCursor)
        if on:
            self.status("Spot Heal: click dust to remove · scroll to size the brush · "
                        "right-click or Alt-click a spot to undo · P or Esc to finish", 0)
        else:
            self.status("Spot Heal off", 2000)
        self.schedule_refresh()

    def _work_geometry(self, f):
        o = straighten(orient(f.preview, f.params.rot, f.params.mirror), f.params.angle)
        x0, y0, _, _ = crop_box(o.shape, f.params.crop)
        return f.preview.shape[:2], (x0, y0)

    def _update_heal_overlay(self, f):
        raw_hw, xy = self._work_geometry(f)
        manual = [tuple(sp) for sp in f.params.spots]
        pts = []
        for u, v, rn in active_spots(f):
            x, y, r = raw_to_work(u, v, rn, raw_hw, f.params, xy)
            pts.append((x, y, max(r, 1.5), (u, v, rn) in manual))
        self.view.spots_px = pts
        self.view.update()

    def _heal_add(self, x, y, r):
        f = self._ready_frame()
        if not f:
            return
        raw_hw, xy = self._work_geometry(f)
        self._push_undo([f])
        f.params.spots.append(list(work_to_raw(x, y, r, raw_hw, f.params, xy)))
        self.schedule_refresh()

    def _heal_remove(self, x, y):
        f = self._ready_frame()
        if not f or not f.params.spots:
            return
        raw_hw, xy = self._work_geometry(f)
        best, bd = None, None
        for i, (u, v, rn) in enumerate(f.params.spots):
            sx, sy, sr = raw_to_work(u, v, rn, raw_hw, f.params, xy)
            d = math.hypot(sx - x, sy - y)
            if d <= max(sr * 1.5, 8) and (bd is None or d < bd):
                best, bd = i, d
        if best is None:
            self.status("Right-click a hand-healed spot to remove it (auto dust: change the Dust level)")
            return
        self._push_undo([f])
        del f.params.spots[best]
        self.schedule_refresh()

    def toggle_clipping(self):
        self.clip_view = not self.clip_view
        self.status("Clipping shown: red = highlights, blue = shadows (J to hide)" if self.clip_view
                    else "Clipping hidden", 4000)
        self.schedule_refresh()

    # ---------- roll analysis ----------
    def _roll_toggled(self, on):
        self.settings.setValue("rollanalysis", on)
        frames = [f for f in self.frames if f.ready]
        if not frames:
            return
        self._push_undo(frames)
        if on:
            for f in frames:
                if f.locked and f.locked != ROLL:
                    f.locked = None          # roll analysis replaces "lock to frame"
            self._apply_roll()
            self.status("Roll analysis on: each roll shares one film base and colour reading "
                        "(C/M/Y and Density still adjust each frame)", 8000)
        else:
            for f in frames:
                if f.locked == ROLL:
                    relevel(f)
                    self._update_thumb(f)
            self.status("Roll analysis off: every frame reads its own colour and exposure", 6000)
            self.schedule_refresh()

    def _reroll(self):
        """Something changed a frame's picture area or reading: refresh the roll."""
        if self.cb_roll.isChecked():
            self._apply_roll()

    def _apply_roll(self):
        if not self.cb_roll.isChecked():
            return
        groups = {}
        for f in self.frames:
            if f.ready and f.locked in (None, ROLL):
                groups.setdefault(roll_key(f), []).append(f)
        cur = self.current()
        for (mode, _), fs in groups.items():
            pool = [f for f in fs if not f.skip] or fs
            src = cur if (cur in fs and cur.params.base is not None) else \
                next((f for f in fs if f.params.base is not None), None)
            base = src.params.base if src and mode != "slide" else None
            if mode != "slide":
                for f in fs:
                    f.params.base = base
                    if f is not src:
                        f.params.base_at = None
            lv, cmy = analyze_roll(pool, base)
            apply_roll(fs, lv, cmy, roll_n(pool))
            for f in fs:
                self._dirty.add(f)
                self._update_thumb(f)
        self._save_timer.start()
        self.schedule_refresh()

    # ---------- film base picker ----------
    def toggle_base_pick(self, on=None):
        if on is None or not isinstance(on, bool):
            on = not self.base_mode
        f = self._ready_frame()
        if on and (not f or f.params.mode == "slide"):
            self.status("The film-base picker is for negatives (a slide's rebate is black)")
            on = False
        if on:
            if self.crop_mode:
                self.cancel_crop()
            if self.view.heal_mode:
                self.toggle_heal(False)
            self.view.reset_zoom()
        self.base_mode = on
        self.view.pick_mode = on
        self.view.setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.ArrowCursor)
        self.base_btn.setChecked(on)
        if on:
            self.status("Click the clear film base — the strip between frames or along the edge, "
                        "not the holder. Esc cancels.", 0)
        else:
            self.status("", 1)
        self.schedule_refresh()

    def _base_targets(self, f):
        if self.cb_roll.isChecked():
            return [g for g in self.frames if g.ready and roll_key(g) == roll_key(f)
                    and g.locked in (None, ROLL)]
        return [f]

    def _base_picked(self, x, y):
        f = self._ready_frame()
        if not f:
            return
        p = f.params
        u, v, _ = work_to_raw(x, y, 0, f.preview.shape[:2], p)
        if not (0 <= u <= 1 and 0 <= v <= 1):
            return
        base = sample_base(f, u, v)
        why = "Click on the film" if base is None else check_base_pick(f, u, v, base)
        if why:
            self.status(why, 8000)
            return
        targets = self._base_targets(f)
        self._push_undo(targets)
        for t in targets:
            t.params.base = list(base)
            t.params.base_at = [u, v] if t is f else None
        self.toggle_base_pick(False)
        if self.cb_roll.isChecked():
            self._apply_roll()
        else:
            relevel(f)
        n = len(targets)
        self.status(f"Film base set from {f.name}" + (f" for {n} frames of the roll" if n > 1 else "")
                    + "  (Shift+O goes back to automatic)", 8000)
        self._update_thumb(f)
        self.schedule_refresh()

    def clear_base(self):
        f = self._ready_frame()
        if not f or f.params.base is None:
            self.status("No film base picked — the black point is automatic")
            return
        targets = [t for t in self._base_targets(f) if t.params.base is not None] or [f]
        self._push_undo(targets)
        for t in targets:
            t.params.base = t.params.base_at = None
        if self.cb_roll.isChecked():
            self._apply_roll()
        else:
            relevel(f)
        self._update_thumb(f)
        self.status("Film base back to automatic", 5000)
        self.schedule_refresh()

    # ---------- before / after ----------
    def toggle_split(self, on=None):
        if on is None or not isinstance(on, bool):
            on = self.view.split is None
        if on and (self.crop_mode or self.base_mode):
            on = False
        self.view.split = 0.5 if on else None
        self.compare_btn.setChecked(on)
        self.status("Before / after: left = without your edits, right = with them. Drag the divider "
                    "· V to close" if on else "", 6000 if on else 1)
        self._refresh_now()

    def eventFilter(self, obj, e):
        t = e.type()
        if t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and e.key() == Qt.Key.Key_Backslash \
                and not e.isAutoRepeat() and self.isActiveWindow() \
                and QApplication.activeModalWidget() is None:
            show = t == QEvent.Type.KeyPress and not (self.crop_mode or self.base_mode)
            if show != self.view.show_before:
                self.view.show_before = show
                self._refresh_now()
            return True
        return super().eventFilter(obj, e)

    # ---------- contact sheet ----------
    def contact_sheet(self):
        rows = sorted({i.row() for i in self.thumbs.selectedIndexes()})
        frames = [self.frames[r] for r in rows] if len(rows) > 1 else \
            [f for f in self.frames if not f.skip]
        frames = [f for f in frames if f.ready]
        if not frames:
            self.status("Nothing ready for a contact sheet")
            return
        folder = os.path.dirname(frames[0].path)
        dlg = ContactSheetDialog(self, len(frames), self.settings.value("cs_dir", folder) or folder,
                                 os.path.basename(folder) or "Contact sheet", self.settings,
                                 sheet_cell_ratio(frames))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self.settings.setValue("cs_dir", dlg.dir.text().strip())
        opts = dlg.options()
        opts["accent"] = accent()
        prog = QProgressDialog("Making contact sheet…", "Cancel", 0, len(frames), self)
        prog.setWindowTitle("Contact Sheet")
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(300)

        def tick(i):
            prog.setValue(i)
            QApplication.processEvents()
            return not prog.wasCanceled()
        try:
            files = make_contact_sheet(frames, dlg.path_base(), opts, tick)
        except Exception as e:  # noqa: BLE001
            prog.close()
            QMessageBox.warning(self, "Contact Sheet", f"Couldn't make the contact sheet:\n{e}")
            return
        prog.close()
        if not files:
            self.status("Contact sheet cancelled")
            return
        self.status(f"Saved {os.path.basename(files[0])}" +
                    (f" and {len(files) - 1} more page(s)" if len(files) > 1 else ""), 10000)
        if dlg.open_after.isChecked():
            QDesktopServices.openUrl(QUrl.fromLocalFile(files[0]))

    # ---------- updates ----------
    def _restore_update_banner(self):
        try:
            info = json.loads(self.settings.value("upd/latest", "") or "null")
        except ValueError:
            info = None
        if info and version_tuple(info.get("version")) > version_tuple(APP_VERSION):
            self.update_info = info
            self._show_update_banner()

    def _maybe_check_updates(self):
        if not self.settings.value("upd/auto", True, type=bool):
            return
        last = float(self.settings.value("upd/last", 0) or 0)
        if time.time() - last >= 20 * 3600:
            self.check_updates(manual=False)

    def check_updates(self, manual=False):
        if self._updater is not None and self._updater.isRunning():
            return
        self._update_manual = manual
        self._updater = UpdateChecker()
        self._updater.result.connect(self._update_result)
        self._updater.start()
        if manual:
            self.status("Checking for updates…")

    def _update_result(self, info, err):
        manual = getattr(self, "_update_manual", False)
        if err or not info:
            if manual:
                QMessageBox.information(self, "Check for Updates",
                                        f"Couldn't reach GitHub to check for updates.\n\n{err}")
            return
        self.settings.setValue("upd/last", time.time())
        if version_tuple(info["version"]) > version_tuple(APP_VERSION):
            self.update_info = info
            self.settings.setValue("upd/latest", json.dumps(info))
            self._show_update_banner(force=manual)
            if manual:
                self.show_update()
        else:
            self.settings.setValue("upd/latest", "")
            self.update_btn.setVisible(False)
            if manual:
                QMessageBox.information(self, "Check for Updates",
                                        f"You're up to date — {APP_NAME} {APP_VERSION} is the latest version.")

    def _show_update_banner(self, force=False):
        info = self.update_info
        if not info:
            return
        if not force and self.settings.value("upd/skip", "") == info["version"]:
            return
        self.update_btn.setText(f"UPDATE {info['version']} AVAILABLE")
        self.update_btn.setVisible(True)

    def show_update(self):
        info = self.update_info
        if not info:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Update Available")
        dlg.resize(620, 560)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        head = QLabel(f"{APP_NAME} {info['version']} is available")
        head.setObjectName("dlghead")
        lay.addWidget(head)
        bar = QFrame()
        bar.setObjectName("redrule")
        lay.addWidget(bar)
        lay.addWidget(QLabel(f"You have version {APP_VERSION}. Download the installer for your "
                             "computer from the release page and run it — your edits and settings "
                             "carry over."))
        view = QTextBrowser()
        view.setObjectName("changelog")
        view.setOpenLinks(False)
        view.anchorClicked.connect(open_web_link)
        view.setMarkdown(info.get("notes") or "")
        lay.addWidget(view, 1)
        row = QHBoxLayout()
        skip = button("Skip This Version", lambda: dlg.done(2))
        row.addWidget(skip)
        row.addStretch(1)
        row.addWidget(button("Later", dlg.reject))
        dl = button("Download", dlg.accept, "primary")
        dl.setDefault(True)
        dl.setFixedWidth(120)
        row.addWidget(dl)
        lay.addLayout(row)
        r = dlg.exec()
        if r == QDialog.DialogCode.Accepted:
            QDesktopServices.openUrl(QUrl(release_url(info.get("url"))))
        elif r == 2:
            self.settings.setValue("upd/skip", info["version"])
            self.update_btn.setVisible(False)

    # ---------- uninstall ----------
    def uninstall(self):
        import subprocess
        kind = install_kind()
        if kind == "windows":
            here = os.path.dirname(sys.executable)
            unins = sorted(n for n in os.listdir(here) if n.lower().startswith("unins")
                           and n.lower().endswith(".exe"))
            if unins:
                if QMessageBox.question(
                        self, "Uninstall", f"Close {APP_NAME} and open its uninstaller?\n\n"
                        "It will ask whether to also remove your settings and preview cache. "
                        "Your photos and the .negconv.json edit files next to them are never "
                        "touched.") != QMessageBox.StandardButton.Yes:
                    return
                self.save_edits()
                subprocess.Popen([os.path.join(here, unins[-1])], close_fds=True)
                self.close()
                return
        if kind == "mac":
            app = "/Applications/Utilities/Uninstall Negative Converter.app"
            if os.path.isdir(app):
                if QMessageBox.question(
                        self, "Uninstall", f"Close {APP_NAME} and open the uninstaller?\n\n"
                        "It removes the app (asking for your password) and can also remove your "
                        "settings and preview cache. Your photos and the .negconv.json edit files "
                        "next to them are never touched.") != QMessageBox.StandardButton.Yes:
                    return
                self.save_edits()
                subprocess.Popen(["open", app])
                self.close()
                return
        how = {
            "deb": "Remove it like any other package:\n\n    sudo apt remove negative-converter",
            "rpm": "Remove it like any other package:\n\n    sudo dnf remove negative-converter",
            "appimage": "Delete the AppImage file:\n\n    " + os.environ.get("APPIMAGE", ""),
            "mac": "Drag Negative Converter from Applications to the Trash.",
            "windows": "Use Settings → Apps → Installed apps → Negative Converter → Uninstall.",
            "source": "You're running from source: delete the project folder.",
        }.get(kind, "Delete the app's folder.")
        box = QMessageBox(self)
        box.setWindowTitle("Uninstall")
        box.setText(f"To uninstall {APP_NAME}:\n\n{how}\n\nYou can also remove your settings, "
                    "saved-edit backups and preview cache now. Your photos and the .negconv.json "
                    "edit files next to them are never touched.")
        wipe = box.addButton("Remove Settings and Cache", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is wipe:
            if QMessageBox.question(self, "Remove Settings and Cache",
                                    "Remove all settings, saved-edit backups and the preview cache, "
                                    f"then quit {APP_NAME}?") == QMessageBox.StandardButton.Yes:
                self.save_edits()
                self._wipe_on_quit = True
                self.close()

    # ---------- saving edits ----------
    def save_edits(self):
        failed = 0
        for f in list(self._dirty):
            if f in self.frames and f.ready and save_sidecar(f) is None:
                failed += 1
        self._dirty.clear()
        if failed:
            self.status(f"Couldn't save edits for {failed} image(s)", 8000)

    def closeEvent(self, e):
        if self.exporter is not None and self.exporter.isRunning():
            if QMessageBox.question(self, "Quit", "An export is still running. Stop it and quit?") \
                    != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.exporter.cancel()
        self.save_edits()
        self.shutdown_threads()
        if getattr(self, "_wipe_on_quit", False):
            remove_user_data(self.settings)
        super().closeEvent(e)

    def shutdown_threads(self):
        for ld in list(self.loaders):
            ld.cancel()
        self._watch_timer.stop()
        if self._auto_exporter is not None:
            self._auto_exporter.cancel()
        threads = list(self.loaders) + [self.exporter, self._auto_exporter, self._full_loader, self._updater] + \
            list(self._tile_workers)
        for t in threads:
            if t is not None and t.isRunning():
                t.wait(15000)

    # ---------- lens falloff ----------
    def _lens_for(self, f):
        if not self.cb_lens.isChecked() or f.raw_preview is None:
            return None
        return self.lens.get(shape_key(f.raw_preview))

    def _learn_lens(self):
        """After a batch loads: (re)learn the falloff per scan size from every
        loaded negative, remember it, and re-apply if it changed."""
        groups = {}
        for f in self.frames:
            if f.env is not None and f.raw_preview is not None:
                groups.setdefault(shape_key(f.raw_preview), []).append(f.env)
        changed, used = [], 0
        for key, envs in groups.items():
            coef, n = learn_falloff(envs)
            if coef is None or n < 2:
                continue
            old = self.lens.get(key)
            self.lens[key] = coef
            self.settings.setValue(f"lens/{key}", json.dumps(coef.tolist()))
            if old is None or np.abs(falloff_at_corner(old) - falloff_at_corner(coef)).max() > 0.01:
                changed.append(key)
                used += n
        if changed and self.cb_lens.isChecked():
            self._apply_lens(changed)
            self.status(f"Lens falloff corrected (learned from {used} frames)", 8000)

    def _apply_lens(self, keys=None):
        on = self.cb_lens.isChecked()
        for f in self.frames:
            if f.raw_preview is None or f.levels is None:
                continue
            key = shape_key(f.raw_preview)
            if keys is not None and key not in keys:
                continue
            f.preview = undistort(lens_correct(f.raw_preview, self.lens.get(key) if on else None), f.distort)
            f.thumb_src = downscale(f.preview, THUMB_SRC_MAX)
            if f.locked:
                pass                          # keeps the locked frame's colour reading
            elif f.touched:                   # keep the user's adjustments, refresh levels
                p = f.params
                img = work_image(f, heal_spots=False)
                f.levels = analyze(img, p.mode, frame_base(f))
                f.levels.gain = auto_gain(img, f.levels, p)
            else:
                recalc(f)
            self._update_thumb(f)
        self._reroll()
        self.schedule_refresh()

    # ---------- frame size: trim leftover gap between frames ----------
    def _fit_frame_sizes(self, only=None):
        """Every frame on a roll is the same size. Where the roll's frames
        agree on a standard film shape, trim automatic crops that are still
        longer than that, but only where the extra is clear film."""
        if not self.cb_autocrop.isChecked():
            return
        groups = {}
        for f in self.frames:
            if f.ready and f.raw_preview is not None and f.params.mode != "slide":
                groups.setdefault(roll_key(f), []).append(f)
        for fs in groups.values():
            shapes = []
            for f in fs:
                H, W = f.preview.shape[:2]
                if f.params.rot % 2:
                    H, W = W, H
                shapes.append((f.params.crop[2] * W, f.params.crop[3] * H))
            ratio = roll_frame_ratio(shapes)
            if ratio is None:
                continue
            for f in fs:
                p = f.params
                if (only is not None and f not in only) or not p.crop_auto or \
                        (self.crop_mode and f is self.current()):
                    continue
                key = (id(f.preview), f.distort, tuple(p.crop), ratio, p.rot, p.mirror, p.angle)
                cached = getattr(f, "_fit_cache", None)
                if cached and cached[0] == key:
                    new = cached[1]
                else:
                    img = straighten(orient(geom_source(f), p.rot, p.mirror), p.angle)
                    new = fit_frame_length(img, p.crop, ratio)
                    f._fit_cache = (key, new)
                if new != tuple(p.crop):
                    p.crop = new
                    if not f.locked:
                        relevel(f)
                    self._dirty.add(f)
                    self._update_thumb(f)
                    if f is self.current():
                        self.schedule_refresh()
        self._save_timer.start()

    # ---------- scan distortion ----------
    def _distort_map(self):
        """Corrections to apply: per roll where learned, else the last one
        learned for that scan size (usually the same copy setup)."""
        return {**self.distort, **self.roll_distort} if self.cb_distort.isChecked() else {}

    def _learn_distortion(self):
        """After a batch loads: learn the scan setup's distortion per scan size
        from the frame edges, remember it, and redo the frames if it changed.
        Returns True if frames are being redone."""
        groups = {}
        for f in self.frames:
            if f.dmeas is not None and f.raw_preview is not None:
                groups.setdefault(droll(f), []).append(f.dmeas)
        msgs = []
        for rkey, ms in groups.items():
            D, n = learn_distortion(ms)
            size = rkey.rsplit("|", 1)[1]
            if D is None or (n < 2 and size in self.distort):
                continue                     # one frame alone: trust the setup learned before
            H, W = ms[0]["shape"]
            if not distort_close(self.roll_distort.get(rkey), D, H, W):
                msgs.append(f"{distortion_summary(D, H, W)} (learned from {n} frame{'s' if n != 1 else ''})")
            self.roll_distort[rkey] = D
            self.distort[size] = D           # the starting guess for the next roll of this size
            self.settings.setValue(f"distort/{size}", json.dumps(list(D)))
            import hashlib
            self.settings.setValue("distortroll/" + hashlib.sha1(rkey.encode("utf-8")).hexdigest()[:20],
                                   json.dumps({"roll": rkey, "D": list(D)}))
        if self.cb_distort.isChecked() and self._apply_distortion():
            self.status("Correcting scan distortion: " + ("; ".join(msgs) or "updated"), 10000)
            return True
        return False

    def _apply_distortion(self):
        """Redo the frames whose distortion correction should change (in the
        background: same as loading, from the cached previews)."""
        dmap = self._distort_map()
        todo = []
        for f in self.frames:
            if not f.ready or f.raw_preview is None:
                continue
            want = dmap.get(droll(f)) or dmap.get(dkey(f.raw_preview))
            want = tuple(want) if distort_active(want) else None
            if want is None and f.distort is None:
                continue
            if want is None or f.distort is None or \
                    not distort_close(want, f.distort, *f.raw_preview.shape[:2]):
                todo.append(f)
        if not todo:
            return False
        if any(isinstance(t, Reprocessor) and t.isRunning() for t in self.loaders):
            self._redistort = True           # one redo at a time: this follows when it ends
            return True
        if self.crop_mode:
            self.cancel_crop()
        rp = Reprocessor(todo, dmap, dict(self.lens) if self.cb_lens.isChecked() else {})
        rp.done.connect(self._reprocessed)
        rp.finished.connect(self._reprocess_finished)
        self.loaders.append(rp)              # counts as loading (and is stopped on quit)
        rp.start()
        return True

    def _reprocessed(self, f, r):
        """Apply a frame's new distortion correction on top of its current edits."""
        if f not in self.frames or "error" in r or f.raw_preview is None:
            return
        H, W = f.raw_preview.shape[:2]
        p, old, D = f.params, f.distort, r["D"]
        p.spots = [[*remap_point(u, v, old, D, H, W), rad] for u, v, rad in p.spots]
        if p.base_at:
            p.base_at = list(remap_point(p.base_at[0], p.base_at[1], old, D, H, W))
        f.distort, f.dust, f.preview = D, r["dust"], r["preview"]
        f.thumb_src = downscale(f.preview, THUMB_SRC_MAX)
        f.roll_cache = None
        if self.cb_autocrop.isChecked() and p.crop_auto and not (self.crop_mode and f is self.current()):
            if r["geom_of"] == (p.rot, p.mirror, p.angle, p.mode):
                p.crop = r["crop"]
            else:                            # you rotated it meanwhile
                p.crop = auto_crop_corrected(f.raw_preview, f.distort, p)
        if not f.locked:                     # locked frames keep their reading
            relevel(f)
        self._dirty.add(f)
        self._update_thumb(f)
        if f is self.current():
            self.schedule_refresh()

    def _reprocess_finished(self):
        rp = self.sender()
        if rp in self.loaders:
            self.loaders.remove(rp)
        if self._redistort:                  # the correction changed again meanwhile
            self._redistort = False
            if self._apply_distortion():
                return
        self._full = None                    # zoom re-reads the scan with the new correction
        self._fit_frame_sizes()
        self._save_timer.start()
        self.schedule_refresh()
        if self.cb_roll.isChecked():
            self._roll_timer.start()

    def _distort_toggled(self, on):
        self.settings.setValue("distortfix", on)
        if self._apply_distortion():
            self.status("Scan distortion correction " + ("on" if on else "off") + " — redoing the frames…", 6000)
        elif on and not self.distort:
            self.status("Distortion will be learned from the frame edges once scans are loaded", 8000)

    def _lens_toggled(self, on):
        self.settings.setValue("lensfix", on)
        self._apply_lens()
        if on and not self.lens:
            self.status("Lens falloff will be learned once a few thin negatives are loaded", 8000)

    # ---------- film type ----------
    MODE_HINTS = {"color": "Auto WB balances each frame",
                  "bw": "Tone: + warm   – cool",
                  "slide": "No inversion · colours kept as shot"}

    def _apply_mode_ui(self, mode):
        bw = mode == "bw"
        for w in self.stepper_widgets["saturation"]:
            w.setVisible(not bw)
        for w in self.stepper_widgets["tone"]:
            w.setVisible(bw)
        self.cmy_panel.setVisible(not bw)
        self.mode_hint.setText(self.MODE_HINTS[mode])

    def _tab_changed(self, idx):
        if self.base_mode:
            self.toggle_base_pick(False)
        mode = MODES[idx][0]
        self.default_mode = mode
        self.settings.setValue("mode", mode)
        rows = sorted({i.row() for i in self.thumbs.selectedIndexes()})
        frames = [self.frames[r] for r in rows] or ([self.current()] if self.current() else [])
        frames = [f for f in frames if f.ready and f.params.mode != mode]
        if frames:
            self._push_undo(frames)
            for f in frames:
                f.params.mode = mode
                recalc(f)
                self._update_thumb(f)
            self._reroll()
        n = len(frames)
        name = MODE_NAMES[mode]
        msg = f"Set {n} image{'s' if n != 1 else ''} to {name}. " if n else ""
        self.status(msg + f"New images open as {name}. (Select thumbnails to switch several.)", 8000)
        self.schedule_refresh()

    def set_mode_key(self, idx):
        self.tabs.setCurrentIndex(idx)

    # ---------- undo ----------
    def _push_undo(self, frames, key=None):
        now = time.monotonic()
        if key is not None and key == self._undo_key and now - self._undo_time < 1.2:
            self._undo_time = now          # held key / repeated clicks = one step
            return
        self._undo_key, self._undo_time = key, now
        for f in frames:
            f.touched = True
            self._dirty.add(f)
        self._save_timer.start()
        self.undo_stack.append([snapshot(f) for f in frames])
        del self.undo_stack[:-200]
        self.redo_stack.clear()

    def _swap(self, src, dst, verb):
        if not src:
            self.status(f"Nothing to {verb}")
            return
        group = src.pop()
        frames = [snap[0] for snap in group if snap[0] in self.frames]
        dst.append([snapshot(f) for f in frames])
        for snap in group:
            if snap[0] in self.frames:
                restore(snap)
                self._dirty.add(snap[0])
                self._update_thumb(snap[0])
        self._save_timer.start()
        self._undo_key = None
        self.status(f"{verb.capitalize()}: {len(frames)} image{'s' if len(frames) != 1 else ''}")
        self.schedule_refresh()

    def undo(self):
        if self.crop_mode:
            self.cancel_crop()
        self._swap(self.undo_stack, self.redo_stack, "undo")

    def redo(self):
        self._swap(self.redo_stack, self.undo_stack, "redo")

    # ---------- copy / paste ----------
    def copy_settings(self):
        f = self._ready_frame()
        if not f:
            return
        self.clipboard = dict(frame=f, name=f.name, params=copy_params(f.params),
                              auto_cmy=f.auto_cmy, levels=f.levels)
        self.status(f"Copied settings from {f.name} — select thumbnails and Paste "
                    "(Ctrl/Cmd+Shift+V)", 8000)
        self._update_controls()

    def paste_settings(self):
        clip = self.clipboard
        if not clip or clip["frame"] not in self.frames:
            self.status("Copy settings from a frame first (Ctrl/Cmd+Shift+C)")
            return
        src = clip["frame"]
        rows = sorted({i.row() for i in self.thumbs.selectedIndexes()})
        selected = [self.frames[r] for r in rows if self.frames[r] is not src and self.frames[r].ready]
        everyone = [f for f in self.frames if f is not src and f.ready]
        if not everyone:
            self.status("No other images to paste to")
            return
        dlg = PasteDialog(self, clip["name"], len(selected), len(everyone), self.settings)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        o = dlg.options()
        targets = selected if (o["selected"] and selected) else everyone
        self._push_undo(targets)
        sp = clip["params"]
        for t in targets:
            p = t.params
            changed = False
            if o["rotation"] and (p.rot, p.mirror, p.angle) != (sp.rot, sp.mirror, sp.angle):
                p.crop = reorient_crop(p.crop, p.rot, p.mirror, sp.rot, sp.mirror)
                p.rot, p.mirror, p.angle = sp.rot, sp.mirror, sp.angle
                changed = True
            if o["crop"]:
                p.crop = sp.crop
                p.crop_auto = False
                changed = True
            if (o["film"] or o["lock"]) and p.mode != sp.mode:
                p.mode = sp.mode
                changed = True
            if o["colour"] and not o["lock"] and p.base != sp.base:
                p.base, p.base_at = (list(sp.base) if sp.base else None), None
                changed = True
            if o["lock"]:
                t.levels, t.auto_cmy, t.locked = clip["levels"], clip["auto_cmy"], clip["name"]
                p.c, p.m, p.y = sp.c, sp.m, sp.y
            else:
                if changed:
                    recalc(t)
                if o["colour"] and p.mode != "bw":
                    lo, hi = self.STEPS["c"][1:]
                    p.c, p.m, p.y = (round(min(max(a + (b - c), lo), hi), 2)
                                     for a, b, c in zip(t.auto_cmy, (sp.c, sp.m, sp.y), clip["auto_cmy"]))
            if o["tone"]:
                p.contrast, p.density = sp.contrast, sp.density
                p.saturation, p.tone = sp.saturation, sp.tone
            if o.get("look"):
                p.look = sp.look
            if o.get("dust"):
                p.dust = sp.dust
            self._update_thumb(t)
        if not o["lock"]:
            self._reroll()
        n = len(targets)
        self.status(f"Pasted settings from {clip['name']} to {n} image{'s' if n != 1 else ''}"
                    " — Ctrl/Cmd+Z undoes", 8000)
        self.schedule_refresh()

    def select_all(self):
        self.thumbs.selectAll()

    def _thumbs_toggled(self, on):
        self.settings.setValue("thumbs", on)
        self.thumbs.setVisible(on)
        self.collapse_l.setText("‹" if on else "›")

    # ---------- panes / theme / zoom ----------
    def toggle_pane(self, which):
        if which == "left":
            self.cb_thumbs.setChecked(not self.thumbs.isVisible())
        elif which == "right":
            on = not self.right_pane.isVisible()
            self.right_pane.setVisible(on)
            self.collapse_r.setText("›" if on else "‹")
            self.settings.setValue("rightpane", on)
        else:                                    # both: hide if either is showing
            show = not (self.thumbs.isVisible() or self.right_pane.isVisible())
            self.cb_thumbs.setChecked(show)
            if self.right_pane.isVisible() != show:
                self.toggle_pane("right")
        QTimer.singleShot(0, lambda: self.view.viewChanged.emit())

    def show_theme_menu(self):
        menu = QMenu(self)
        current = self.settings.value("theme", THEMES[0][0])
        for name, acc, dark in THEMES:
            pm = QPixmap(14, 14)
            pm.fill(QColor(acc))
            act = menu.addAction(QIcon(pm), name)
            act.setCheckable(True)
            act.setChecked(name == current)
            act.triggered.connect(lambda _=False, n=name: self.apply_theme(n))
        menu.exec(self.theme_btn.mapToGlobal(self.theme_btn.rect().bottomLeft()))

    def apply_theme(self, name):
        for n, acc, dark in THEMES:
            if n == name:
                globals()["ACCENT"] = acc
                QApplication.instance().setStyleSheet(build_style(acc, dark).replace("__ARROW__", _arrow_image()))
                self.settings.setValue("theme", name)
                for f in self.frames:
                    self._update_thumb(f)
                self.hist.update()
                self.schedule_refresh()
                self.status(f"Theme: {name}", 3000)
                return

    def cycle_zoom(self):
        levels = [1.0, 3.0, 10.0, 16.0]
        z = self.view.zoom
        nxt = next((lv for lv in levels if lv > z + 1e-6), 1.0)
        self.view.zoom_to(nxt)

    def zoom_fit(self):
        self.view.zoom_to(1.0)

    def _request_tile(self):
        """Zoomed in: draw the visible area from the full-resolution scan."""
        f = self._ready_frame()
        if not f or self.view.zoom <= 1.0 or self.crop_mode:
            return
        if self._full is None or self._full[0] is not f:
            if self._full_loader and self._full_loader.isRunning():
                return
            self.status("Loading full resolution for zoom…", 0)
            ld = FullLoader(f)
            ld.loaded.connect(self._full_loaded)
            self._full_loader = ld
            ld.start()
            return
        _, arr, scale = self._full
        x0, y0, x1, y1 = self.view.visible_box()
        mx, my = (x1 - x0) * 0.15, (y1 - y0) * 0.15          # a margin for small pans
        box = (max(0.0, x0 - mx), max(0.0, y0 - my), min(1.0, x1 + mx), min(1.0, y1 + my))
        r = self.view.image_rect()
        dpr = self.view.devicePixelRatioF()
        out_w = int((box[2] - box[0]) * r.width() * dpr) + 1
        self._tile_req += 1
        tw = TileWorker(self._tile_req, f, arr, scale, copy_params(f.params), f.levels,
                        self._lens_for(f), active_spots(f), box, out_w)
        tw.done.connect(self._tile_done)
        tw.finished.connect(lambda t=tw: self._tile_workers.remove(t) if t in self._tile_workers else None)
        self._tile_workers.append(tw)
        tw.start()

    def _full_loaded(self, f, arr, scale):
        if arr is None:
            self.status("Couldn't load the full-resolution scan for zoom", 6000)
            return
        if f is not self.current():
            self._request_tile()          # you moved on while it loaded: load this frame instead
            return
        if f is self.current():
            self._full = (f, arr, scale)
            self.status(f"Zoom: {self.view.zoom:g}× — click to fit, double/triple-click for 10× / 16×", 4000)
            self._request_tile()

    def _tile_done(self, req, f, qimg, box):
        if req != self._tile_req or f is not self.current() or self.view.zoom <= 1.0 or qimg is None:
            return
        self.view.set_hires(QPixmap.fromImage(qimg), box)

    # ---------- crop ----------
    def toggle_crop(self):
        f = self._ready_frame()
        if not f:
            return
        if not self.crop_mode:
            self.crop_mode = True
            self.view.crop_mode = True
            self.view.crop = f.params.crop
            self.crop_btn.setText("Apply Crop")
            self.aspect.setVisible(True)
            self.crop_cancel.setVisible(True)
            self.status("Drag the edges or corners to crop, drag inside to move (Shift keeps the shape, "
                        f"{'Option' if sys.platform == 'darwin' else 'Alt'} resizes from the centre). "
                        "Return or double-click applies, Esc cancels.", 0)
        else:
            self._push_undo([f])
            f.params.crop = self.view.crop
            f.params.crop_auto = False
            self._end_crop()
            relevel(f)
            self._reroll()
        self.schedule_refresh()

    def cancel_crop(self):
        self._end_crop()
        self.schedule_refresh()

    def _end_crop(self):
        self.crop_mode = False
        self.view.crop_mode = False
        self.view.setCursor(Qt.CursorShape.ArrowCursor)
        self.statusBar().clearMessage()
        self.crop_btn.setText("Edit Crop")
        self.aspect.setVisible(False)
        self.crop_cancel.setVisible(False)

    def _aspect_changed(self):
        self.view.ratio = self.aspect.currentData()
        self.view.fit_ratio()

    # ---------- export ----------
    def export_selection(self):
        rows = sorted({i.row() for i in self.thumbs.selectedIndexes()}) or (
            [self.cur] if self.cur >= 0 else [])
        self._export([self.frames[r] for r in rows])

    def export_all(self):
        self._export([f for f in self.frames if not f.skip])

    def _export(self, frames):
        frames = [f for f in frames if f.ready]
        if not frames:
            self.status("Nothing ready to export")
            return
        if self.exporter and self.exporter.isRunning():
            self.status("An export is already running")
            return
        dlg = ExportDialog(self, len(frames), os.path.dirname(frames[0].path), self.settings)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        d, opts, open_after = dlg.dest, dlg.options(), dlg.open_after.isChecked()
        jobs = [(f.path, copy_params(f.params), f.levels, self._lens_for(f), active_spots(f), f.distort)
                for f in frames]
        prog = QProgressDialog("Exporting…", "Cancel", 0, len(jobs), self)
        prog.setWindowTitle("Export")
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(0)
        ex = Exporter(jobs, d, **opts)
        ex.progress.connect(lambda i, name: (prog.setValue(i),
                                             prog.setLabelText(f"Exporting {name}" if name else "Done")))
        prog.canceled.connect(ex.cancel)

        def finished(done, errors):
            prog.close()
            msg = f"Exported {len(done)} image{'s' if len(done) != 1 else ''} to {d}"
            self.status(msg, 10000)
            if errors:
                QMessageBox.warning(self, "Export", msg + "\n\nProblems:\n" + "\n".join(errors))
            if open_after and done:
                QDesktopServices.openUrl(QUrl.fromLocalFile(d))
        ex.finished_all.connect(finished)
        self.exporter = ex
        ex.start()


# --------------------------------------------------------------------------

def build_style(acc=RPI_RED, dark="#B00017"):
    return f"""
* {{ font-family: "Helvetica Neue", "Helvetica", "Nimbus Sans", "Nimbus Sans L", "TeX Gyre Heros", "Liberation Sans", "Arial"; font-size: 13px; color: {TEXT}; }}
QMainWindow, QWidget#root, QDialog, QMessageBox, QProgressDialog {{ background: {BG}; }}
QFrame#brandbar {{ background: {acc}; min-height: 46px; max-height: 46px; }}
QLabel#brand {{ color: #FFFFFF; font-size: 16px; font-weight: bold; letter-spacing: 2px; }}
QLabel#brandsub {{ color: #FFFFFF; font-size: 13px; letter-spacing: 2px; }}
QPushButton#brandbtn {{ background: transparent; border: 1px solid #FFFFFF; color: #FFFFFF;
                       padding: 3px 10px; font-size: 12px; letter-spacing: 2px; min-height: 14px; }}
QPushButton#brandbtn:hover {{ background: #FFFFFF; color: {acc}; }}
QPushButton#brandbtn:pressed {{ background: #FFFFFF; color: {acc}; }}
QFrame#tabstrip {{ background: {BG}; border-bottom: 1px solid {LINE}; }}
QTabBar#modetabs::tab {{ background: transparent; color: {MUTED}; border: none;
                        border-bottom: 3px solid transparent; padding: 11px 18px 8px 18px;
                        margin-right: 6px; font-size: 12px; font-weight: bold; letter-spacing: 2px; }}
QTabBar#modetabs::tab:hover {{ color: {TEXT}; }}
QTabBar#modetabs::tab:selected {{ color: #FFFFFF; border-bottom: 3px solid {acc}; }}
QRadioButton {{ spacing: 10px; }}
QRadioButton::indicator {{ width: 12px; height: 12px; border: 1px solid #8C8C8C; border-radius: 0px; background: {BG}; }}
QRadioButton::indicator:checked {{ background: {acc}; border-color: {acc}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: #5A5A5A; }}
QLabel#title {{ font-size: 14px; padding: 2px; }}
QLabel#value {{ font-size: 14px; }}
QLineEdit#value {{ font-size: 14px; background: transparent; border: 1px solid transparent;
    padding: 1px 2px; }}
QLineEdit#value:hover {{ border-color: #5C5C5C; }}
QLineEdit#value:focus {{ border-color: {acc}; background: {BG}; }}
QLabel#muted {{ color: {MUTED}; }}
QFrame#panel {{ border: 1px solid {LINE}; background: {BG}; }}
QFrame#panel QLabel {{ border: none; }}
QPushButton {{ background: {BG}; border: 1px solid #5C5C5C; border-radius: 0px;
              padding: 6px 12px; min-height: 18px; }}
QPushButton:hover {{ border-color: {acc}; }}
QPushButton:pressed {{ background: {acc}; border-color: {acc}; color: #FFFFFF; }}
QPushButton:disabled {{ color: #5A5A5A; border-color: #2E2E2E; }}
QPushButton#step {{ min-width: 34px; max-width: 34px; min-height: 32px; max-height: 32px;
                   padding: 0px; font-size: 18px; background: #2A2A2A; border-color: #2A2A2A; }}
QPushButton#step:hover {{ border-color: {acc}; }}
QPushButton#small {{ min-width: 28px; max-width: 28px; min-height: 22px; padding: 2px 0px; font-size: 15px; }}
QPushButton:checked {{ background: {acc}; border-color: {acc}; color: #FFFFFF; }}
QScrollArea {{ background: {BG}; border: none; }}
QPushButton#collapser {{ min-width: 12px; max-width: 12px; padding: 0px; border: 1px solid {BG};
                       background: {BG}; color: {MUTED}; font-size: 14px; }}
QPushButton#collapser:hover {{ background: #222222; color: #FFFFFF; border-color: {acc}; }}
QMenu {{ background: {BG}; border: 1px solid #5C5C5C; padding: 4px; }}
QMenu::item {{ padding: 6px 20px 6px 10px; }}
QMenu::item:selected {{ background: {acc}; color: #FFFFFF; }}
QMenu::indicator {{ width: 0px; }}
QPushButton#square {{ min-width: 38px; max-width: 38px; min-height: 26px; padding: 6px 0px; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid #8C8C8C; background: {BG}; border-radius: 0px; }}
QCheckBox::indicator:hover {{ border-color: {acc}; }}
QCheckBox::indicator:checked {{ background: {acc}; border-color: {acc}; }}
QListWidget {{ background: {BG}; border: 1px solid {LINE}; outline: none; padding: 6px; }}
QListWidget::item {{ border: 3px solid transparent; border-radius: 0px; }}
QListWidget::item:selected {{ border: 3px solid {acc}; background: transparent; }}
QComboBox {{ background: {BG}; border: 1px solid #5C5C5C; border-radius: 0px; padding: 5px 10px; }}
QComboBox:hover {{ border-color: {acc}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url(__ARROW__); width: 10px; height: 6px; }}
QComboBox QAbstractItemView {{ background: {BG}; border: 1px solid #5C5C5C;
                              selection-background-color: {acc}; outline: none; }}
QProgressBar {{ border: 1px solid #5C5C5C; border-radius: 0px; background: {BG}; text-align: center; }}
QProgressBar::chunk {{ background: {acc}; }}
QStatusBar {{ background: {BG}; border-top: 1px solid {LINE}; }}
QStatusBar QLabel, QStatusBar {{ color: {MUTED}; }}
QLabel#dlghead {{ font-size: 18px; font-weight: bold; }}
QFrame#redrule {{ background: {acc}; min-height: 4px; max-height: 4px; }}
QPushButton#primary {{ background: {acc}; border-color: {acc}; color: #FFFFFF; font-weight: bold; }}
QPushButton#primary:hover {{ background: {dark}; border-color: {dark}; }}
QLineEdit, QDoubleSpinBox {{ background: {BG}; border: 1px solid #5C5C5C; border-radius: 0px;
                             padding: 5px 8px; selection-background-color: {acc}; }}
QLineEdit:focus, QDoubleSpinBox:focus {{ border-color: {acc}; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0px; border: none; }}
QSlider::groove:horizontal {{ height: 4px; background: #3A3A3A; border-radius: 0px; }}
QSlider::sub-page:horizontal {{ background: {acc}; }}
QSlider::handle:horizontal {{ background: #FFFFFF; width: 12px; height: 18px; margin: -7px 0; border-radius: 0px; }}
QSlider::sub-page:horizontal:disabled {{ background: #4A4A4A; }}
QSlider::handle:horizontal:disabled {{ background: #6A6A6A; }}
QTextBrowser#changelog {{ background: {BG}; border: 1px solid {LINE}; padding: 10px; font-size: 13px; }}
QToolTip {{ background: {BG}; color: {TEXT}; border: 1px solid {acc}; }}
QScrollBar:vertical {{ background: {BG}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #444; min-height: 30px; border-radius: 0px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
"""


STYLE = build_style()


def _arrow_image() -> str:
    """Write a tiny flat down-arrow PNG for combo boxes and return its path."""
    import tempfile
    from PySide6.QtGui import QPolygonF
    from PySide6.QtCore import QPointF
    pm = QPixmap(20, 12)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(TEXT))
    p.drawPolygon(QPolygonF([QPointF(0, 0), QPointF(20, 0), QPointF(10, 12)]))
    p.end()
    path = os.path.join(tempfile.gettempdir(), "rpi_negconv_arrow.png")
    pm.save(path)
    return path.replace("\\", "/")


def accept_license_once(settings):
    """Linux packages (AppImage / .deb) have no install wizard, so the
    license agreement is shown on first launch instead. Returns False if the
    user declines."""
    if not sys.platform.startswith("linux") or not getattr(sys, "frozen", False):
        return True
    if settings.value("license_accepted", "") == APP_VERSION.split(".")[0]:
        return True
    here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(here, "LICENSE.txt"), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return True
    dlg = QDialog()
    dlg.setWindowTitle(f"{APP_NAME} — License Agreement")
    dlg.resize(620, 560)
    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(22, 20, 22, 20)
    lay.setSpacing(12)
    head = QLabel("License Agreement")
    head.setObjectName("dlghead")
    lay.addWidget(head)
    bar = QFrame()
    bar.setObjectName("redrule")
    lay.addWidget(bar)
    lay.addWidget(QLabel("Please read the following license agreement. You must accept it to use "
                         f"{APP_NAME}."))
    view = QTextBrowser()
    view.setObjectName("changelog")
    view.setPlainText(text)
    lay.addWidget(view, 1)
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(button("Decline", dlg.reject))
    row.addWidget(button("I Accept", dlg.accept, "primary"))
    lay.addLayout(row)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    settings.setValue("license_accepted", APP_VERSION.split(".")[0])
    return True


def smoke_test(app):
    """Open the main window, convert a synthetic negative, export it, quit.
    Exit code 0 means the packaged app (Qt, NumPy, rawpy, Pillow, tifffile)
    works."""
    import tempfile
    try:
        w = MainWindow()
        w.show()
        app.processEvents()
        assert rawpy is not None and tifffile is not None, "rawpy/tifffile missing"
        here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        assert os.path.exists(os.path.join(here, "logo.png")), "logo.png missing from the app"
        neg = np.zeros((300, 400, 3), np.float32)
        neg[:] = (0.75, 0.45, 0.25)                      # orange mask
        neg[60:240, 80:320] *= np.linspace(0.15, 0.9, 240, dtype=np.float32)[None, :, None]
        tmp = tempfile.mkdtemp()
        src = os.path.join(tmp, "smoke.tif")
        tifffile.imwrite(src, (neg * 65535).astype(np.uint16))
        f = Frame(src)
        f.preview = f.raw_preview = load_preview(src)
        init_frame(f, True)
        out = render_u8(work_image(f), f.levels, f.params)
        assert out.shape[2] == 3 and 20 < out.mean() < 235, f"bad render {out.mean()}"
        ex = Exporter([(src, f.params, f.levels)], tmp, "jpg", 90, 0)
        res = {}
        ex.finished_all.connect(lambda d, e: res.update(d=d, e=e))
        ex.start()
        t0 = time.time()
        while not res and time.time() - t0 < 60:
            app.processEvents()
            time.sleep(0.02)
        ex.wait()
        assert res.get("d") and not res.get("e"), f"export failed: {res}"
        # 1.3.5 features: roll analysis, film base, contact sheet, update check
        g = Frame(src)
        g.preview = g.raw_preview = f.preview * np.float32(0.8)
        init_frame(g, True)
        lv, cmy = analyze_roll([f, g])
        apply_roll([f, g], lv, cmy)
        assert np.allclose(f.levels.hi, g.levels.hi) and f.locked == ROLL
        b = sample_base(f, 0.5, 0.5)
        assert b is not None and len(b) == 3
        sheets = make_contact_sheet([f, g], os.path.join(tmp, "sheet"), dict(
            title="Smoke", subtitle="", cols=4, page="letter", landscape=False, background="black",
            labels=True, names=True, fmt="pdf", accent=RPI_RED))
        sheets += make_contact_sheet([f, g], os.path.join(tmp, "sheet"), dict(
            title="Smoke", subtitle="", cols=4, page="a4", landscape=True, background="white",
            labels=True, names=False, fmt="jpg", accent=RPI_RED))
        assert all(os.path.getsize(x) > 10_000 for x in sheets), sheets
        # scan distortion: warp a clean synthetic frame by a known amount, learn it back
        Ht, Wt = 600, 900
        ideal = np.full((Ht, Wt, 3), 0.02, np.float32)
        ideal[60:Ht - 60, 70:Wt - 70] = (0.7, 0.45, 0.3)
        truth = (0.03, 0.004, -0.006)
        yy, xx = np.mgrid[0:Ht, 0:Wt].astype(np.float32)
        ix, iy = distort_inverse(xx, yy, truth, Ht, Wt)
        warped = bilinear(ideal, ix.astype(np.float32), iy.astype(np.float32))
        near = (75 / Wt, 65 / Ht, (Wt - 150) / Wt, (Ht - 130) / Ht)   # roughly where the frame is
        learned, nfit = learn_distortion([measure_distortion(warped, near)])
        assert learned and nfit == 1 and all(abs(x - t) < 0.006 for x, t in zip(learned, truth)), learned
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(2) as pool:
            fixed = undistort((warped * 65535).astype(np.uint16), learned, pool)
        assert fixed.dtype == np.uint16 and fixed.shape == warped.shape
        import certifi
        assert os.path.exists(certifi.where()), "certifi CA bundle missing"
        upd = UpdateChecker()
        got = {}
        upd.result.connect(lambda info, err: got.update(info=info, err=err))
        upd.start()
        t0 = time.time()
        while not got and time.time() - t0 < 15:
            app.processEvents()
            time.sleep(0.05)
        upd.wait(5000)
        net = (f"latest release {got['info']['version']}" if got.get("info")
               else f"update check unavailable ({got.get('err', 'timeout')})")
        print(f"smoke test ok: {APP_NAME} {APP_VERSION}, Qt {qVersion()}, "
              f"numpy {np.__version__}, exported {os.path.basename(res['d'][0])}, "
              f"roll + base ok, contact sheets {len(sheets)}, distortion {learned} (truth {truth}), {net}")
        w.close()
        return 0
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"smoke test FAILED: {e}")
        return 1


def main():
    if (sys.platform.startswith("linux") and "QT_QPA_PLATFORM" not in os.environ
            and os.environ.get("XDG_SESSION_TYPE") == "wayland"):
        os.environ["QT_QPA_PLATFORM"] = "wayland;xcb"   # fall back to X11 if Wayland fails
    app = QApplication(sys.argv)
    app.setDesktopFileName("negative-converter")         # matches the .desktop file (Linux icon)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(FONT_STACK)
    font.setPixelSize(13)
    app.setFont(font)
    theme = QSettings(ORG_NAME, APP_NAME).value("theme", THEMES[0][0])
    acc, dark = next(((a, d) for n, a, d in THEMES if n == theme), THEMES[0][1:])
    globals()["ACCENT"] = acc
    app.setStyleSheet(build_style(acc, dark).replace("__ARROW__", _arrow_image()))
    here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    icon_path = os.path.join(here, "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    if "--smoke-test" in sys.argv:          # used by the build to check the packaged app starts
        sys.exit(smoke_test(app))
    if not accept_license_once(QSettings(ORG_NAME, APP_NAME)):
        sys.exit(0)
    w = MainWindow()
    w.show()
    # however the app quits (Cmd+Q, logout...), save edits and stop background work first
    app.aboutToQuit.connect(w.save_edits)
    app.aboutToQuit.connect(w.shutdown_threads)
    files = [a for a in sys.argv[1:] if os.path.exists(a)]
    if files:
        w.add_files(files)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
