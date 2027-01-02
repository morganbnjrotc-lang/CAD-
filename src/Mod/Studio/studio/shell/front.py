# SPDX-License-Identifier: LGPL-2.1-or-later
"""The drawing whose sheet is the window in front. Loads nothing of FreeCAD's: the toolbar asks every so often."""

import FreeCAD


def drawing():
    """That drawing (studio.services.drawing), or None: a 3D view is in front, a sheet made some other way, no window."""
    import StudioGui

    doc = FreeCAD.ActiveDocument
    title = StudioGui.front_window() if doc is not None else ""  # a sheet's window is called as its page is
    return next((page for page in doc.getObjectsByLabel(title) if page.TypeId == "TechDraw::DrawPage"
                 and hasattr(page, "SheetSize")), None) if title else None
