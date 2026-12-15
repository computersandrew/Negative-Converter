# The user manual

`docs/Negative-Converter-<version>-Manual.pdf` is built from the files in this
folder. **Every new version gets an updated manual**, committed together with the
version bump, so the release attaches it automatically.

| File | What it is |
|---|---|
| `content1.py`, `content2.py`, `content3.py` | The text, chapter by chapter (1–8, 9–15, 16–20). `HISTORY` in `content3.py` is the version-history table. |
| `framework.py` | Styles, page layout, cover, contents, and helpers (`K()` for keys, `table()`, `fig()`, `tip()`). |
| `build.py` | Builds the PDF for the version in `negconvert.py`. |
| `screenshots.py` | Retakes every screenshot from the current app and processes them into `img/`. |
| `img/` | The processed screenshots and logos used in the PDF. |

## Updating the manual for a new version

1. **Bump the version** in `negconvert.py` and add its `CHANGELOG.md` section as usual.
2. **Update the text** for anything that changed: new controls, changed behaviour, new
   shortcuts (the shortcut list is `KEYS` in `content3.py`), changed sizes or limits.
   Search the content files for the feature's name to find every mention.
3. **Add a row to `HISTORY`** in `content3.py` (newest first). `build.py` refuses to
   build without one, and also checks that the changelog and `APP_VERSION` agree.
4. **If the interface changed, retake the screenshots:**

       pip install -r docs/manual/requirements.txt
       python docs/manual/screenshots.py <folder with ~10 colour-negative scans>

   It runs the app off-screen, so nothing appears on your screen. Check `img/tour.jpg`.
   If the window layout moved, adjust `TOUR_MARKS` in `screenshots.py` so the numbered
   markers sit beside the areas the chapter 4 table describes.
5. **Build:**

       python docs/manual/build.py

   Read through the PDF, at least the pages that changed.
6. **Swap the PDF in `docs/`:** delete the previous version's PDF (it stays attached to
   its own release), keep the new one, and update the link at the top of the main
   `README.md`.
7. **Commit everything with the version bump.** The release job attaches
   `docs/Negative-Converter-<version>-Manual.pdf` and lists its checksum. A manual
   pushed after its version was released is attached by
   `.github/workflows/attach-manual.yml`, without rebuilding the installers.

The PDF uses Liberation Sans and Liberation Mono when they're installed (they match
Helvetica's and Courier's metrics), and falls back to the PDF's built-in Helvetica and
Courier otherwise.
