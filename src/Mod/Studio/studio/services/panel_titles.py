# SPDX-License-Identifier: LGPL-2.1-or-later
"""The titles of a feature's panels (POLISH #44).

FreeCAD titles a feature's panel with its own word and "Parameters" ("Pad Parameters" for Extrude, "Thickness
Parameters" for Shell, "Mirror parameters"). The user, 2026-12-07: "Pad is still showing up on the extrude menu".
`title` gives the panel the tool's name, as the toolbar and the model tree name it (studio.services.new_features);
a tool FreeCAD already names as Studio does just loses "Parameters" ("Fillet Parameters" → "Fillet"). Other boxes
("Preview") keep theirs.
"""

from studio.services.new_features import PLAIN

SUFFIX = " parameters"


def title(freecad_title: str, kind: str):
    """The title for a box of the panel of a feature of type `kind`, or None to keep FreeCAD's."""
    if not freecad_title.lower().endswith(SUFFIX):
        return None
    return PLAIN.get(kind) or freecad_title[: -len(SUFFIX)]
