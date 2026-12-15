# Negative Converter: notes for working on this repo

Film-negative converter for the RPI Photo Club, by Andrew Dieu (ECSE '29). Single-file
PySide6 app (`negconvert.py`), installers built by GitHub Actions
(`.github/workflows/build.yml`).

## Commits

- Author **and** committer must be `Andrew Dieu <computersandrew@users.noreply.github.com>`:
  `git -c user.name="Andrew Dieu" -c user.email="computersandrew@users.noreply.github.com" commit --author="Andrew Dieu <computersandrew@users.noreply.github.com>"`.
  Never commit as Claude or add a Claude co-author line.
- Push or publish only after Andrew approves. Push a version branch first so CI
  builds and install-tests it, then fast-forward `main`, which publishes the release.

## Every new version

A release is: bump `APP_VERSION` in `negconvert.py`, add the `CHANGELOG.md` section,
**update the user manual** (see `docs/manual/README.md`: text, the `HISTORY` row,
screenshots if the interface changed, rebuild, swap the PDF in `docs/`, update the
README link), all in the version's commit. The release job warns when a version has
no manual.

## CI notes

- Pushes that only change `docs/`, `README.md` or `CLAUDE.md` skip the build.
- Any other push to `main` rebuilds the installers and refreshes the current
  version's release (new binaries and checksums). To change workflows without
  rebuilding a published release, put `[skip ci]` in the commit message.
- Before pushing, run `QT_QPA_PLATFORM=offscreen python negconvert.py --smoke-test`.
