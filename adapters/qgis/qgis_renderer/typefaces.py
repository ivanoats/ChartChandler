# SPDX-License-Identifier: GPL-3.0-only
"""Family names for each supported runtime. The launcher checks the font files before QGIS starts."""
import sys

# A new or changed font needs a new set name. Finished jobs name the set that drew them.
LINUX_SET = "liberation-2.1.5"

if sys.platform == "darwin":
    SANS, SERIF = "Avenir Next", "Georgia"
    REPORT = {}  # Mac jobs have never declared a set. Absence identifies the original pair.
else:
    SANS, SERIF = "Liberation Sans", "Liberation Serif"
    REPORT = {"typefaces": LINUX_SET}
