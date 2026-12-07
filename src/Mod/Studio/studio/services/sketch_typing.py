# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a sketch shape starts, typed (the user, engine batch 1, 2026-12-06: "being able to type the location of
where I want to start a sketch feature would be nice, like in AutoCAD and Fusion 360").

FreeCAD's sketch tools have boxes for the start's x and y as well as for sizes ("on-view parameters"): a
typed x or y becomes a dimension from the sketch's axis (0: on the axis). By default it shows only the
sizes (`OnViewParameterVisibility` 1, "Only dimensional"). Studio shows both, once: after that the setting
is the user's (FreeCAD's Sketcher preferences, "On-View-Parameters"). Letters still reach Studio's keys
until a number is typed (FreeCAD's DrawSketchKeyboardManager), so X for construction works as before.
"""

import FreeCAD

from studio.services.settings import Setting, Settings

TOOLS = "User parameter:BaseApp/Preferences/Mod/Sketcher/Tools"
POSITIONS_AND_SIZES = 2  # FreeCAD's "Positional and dimensional"
POSITION_BOXES_SET = Setting("Sketch/PositionBoxesSet", False)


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
