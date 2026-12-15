"""Build the user manual PDF for the version in negconvert.py.

    python docs/manual/build.py            ->  docs/Negative-Converter-<version>-Manual.pdf

Needs reportlab and Pillow (pip install reportlab pillow). See README.md."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from framework import *  # noqa: E402,F403
from content1 import part1  # noqa: E402
from content2 import part2  # noqa: E402
from content3 import part3, HISTORY  # noqa: E402

# every released version should be in the manual's version history
changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
latest = re.search(r"^## (\d+\.\d+\.\d+)", changelog, re.M).group(1)
if latest != VERSION:
    sys.exit(f"CHANGELOG.md's newest section is {latest}, but negconvert.py says {VERSION}.")
if VERSION not in [v for v, _ in HISTORY]:
    sys.exit(f"Add {VERSION} to HISTORY in content3.py (the manual's version history) first.")

out = REPO / "docs" / f"Negative-Converter-{VERSION}-Manual.pdf"
doc = ManualDoc(str(out), title=f"Negative Converter {VERSION} User Manual", author="Andrew Dieu, RPI Photo Club",
                subject=f"User manual for Negative Converter, version {VERSION}", creator="RPI Photo Club")
story = [Spacer(1, 1), NextPageTemplate("body"), PageBreak()]
story += [P("CONTENTS", "kicker"), Paragraph("Contents", ST["H1"]), Spacer(1, 4)]
bar = Table([[""]], colWidths=[TEXT_W], rowHeights=[4])
bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), RED)]))
story += [bar, Spacer(1, 12), toc()]
story += part1() + part2() + part3()
doc.multiBuild(story)
print(f"{out}  ({doc.page} pages)")
