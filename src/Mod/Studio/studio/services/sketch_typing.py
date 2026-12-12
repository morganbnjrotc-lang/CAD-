# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a sketch shape starts, typed (the user, engine batch 1, 2026-12-06: "being able to type the location of
where I want to start a sketch feature would be nice, like in AutoCAD and Fusion 360").

FreeCAD's sketch tools have boxes for the start's x and y as well as for sizes ("on-view parameters"): a
typed x or y becomes a dimension from the sketch's axis (0: on the axis). By default it shows only the
sizes (`OnViewParameterVisibility` 1, "Only dimensional"). Studio shows both, once: after that the setting
is the user's (FreeCAD's Sketcher preferences, "On-View-Parameters"). Letters still reach Studio's keys
until a number is typed (FreeCAD's DrawSketchKeyboardManager), so X for construction works as before.

Lines also go on from where the last one ended (the user, engine batch 3, 2026-12-11: "the line tool should continue
point to point until a complete section of the sketch or the user hits escape"): FreeCAD's Line, changed for A&B CAD
(CORE_PATCHES.md), does it when `LineChain` is on. Studio turns it on, once, as the boxes.
"""

import FreeCAD

from studio.services.settings import Setting, Settings

TOOLS = "User parameter:BaseApp/Preferences/Mod/Sketcher/Tools"
POSITIONS_AND_SIZES = 2  # FreeCAD's "Positional and dimensional"
POSITION_BOXES_SET = Setting("Sketch/PositionBoxesSet", False)
LINE_CHAIN_SET = Setting("Sketch/LineChainSet", False)


def show_position_boxes(tools: str = TOOLS, settings: Settings | None = None) -> bool:
    """Has the sketch tools show the start's position boxes; True if the setting was written."""
    settings = settings or Settings()
    if settings.get(POSITION_BOXES_SET):
        return False
    settings.set(POSITION_BOXES_SET, True)
    group = FreeCAD.ParamGet(tools)
    if group.GetInt("OnViewParameterVisibility", 1) == POSITIONS_AND_SIZES:
        return False
    group.SetInt("OnViewParameterVisibility", POSITIONS_AND_SIZES)
    return True


def chain_lines(tools: str = TOOLS, settings: Settings | None = None) -> bool:
    """Has Line go on from each line's end (FreeCAD's `LineChain`, A&B CAD's); True if the setting was written."""
    settings = settings or Settings()
    if settings.get(LINE_CHAIN_SET):
        return False
    settings.set(LINE_CHAIN_SET, True)
    group = FreeCAD.ParamGet(tools)
    if group.GetBool("LineChain", False):
        return False
    group.SetBool("LineChain", True)
    return True


GENERAL = "User parameter:BaseApp/Preferences/Mod/Sketcher/General"
SECTION_VIEW_SET = Setting("Sketch/SectionViewSet", False)


def open_sliced(general: str = GENERAL, settings: Settings | None = None) -> bool:
    """Has new sketches open sliced at their plane, what is in front of it hidden, as Inventor's Slice Graphics (engine
    batch 4: a section on the XZ plane through the head was hidden by the head's front half). FreeCAD's "Open sketch
    in section view mode"; on once, then the user's. True if the setting was written."""
    settings = settings or Settings()
    if settings.get(SECTION_VIEW_SET):
        return False
    settings.set(SECTION_VIEW_SET, True)
    group = FreeCAD.ParamGet(general)
    if group.GetBool("SectionView", False):
        return False
    group.SetBool("SectionView", True)
    return True
