# SPDX-License-Identifier: LGPL-2.1-or-later
"""A name the user types is theirs (POLISH #77).

FreeCAD keeps names (labels) unique in a design: a name already taken gets a number. The user named the engine's
head part "Head" and got "Head004", because each library screw has a feature called Head. Studio answers FreeCAD's
question "does the holder give the name up?" (FreeCAD.setLabelYield, a core edit in docs/CORE_PATCHES.md): yes for
anything inside a library part, which takes FreeCAD's next number instead. A name another of the user's things holds
is numbered as before.

Light on purpose: installed from Init.py at every start.
"""

import FreeCAD

LIBRARY_ITEM = "StudioLibraryItem"  # on a part made from the library (studio.services.library.ITEM)


def yields_label(holder, claimant):
    """Whether `holder` gives its name up to `claimant`, being renamed: yes when it is inside a library part."""
    part = holder.getParentGeoFeatureGroup()
    return part is not None and hasattr(part, LIBRARY_ITEM)


def install():
    FreeCAD.setLabelYield(yields_label)
