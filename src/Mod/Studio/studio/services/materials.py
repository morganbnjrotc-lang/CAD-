# SPDX-License-Identifier: LGPL-2.1-or-later
"""The material list open from the start (engine batch 11, step 54, POLISH #183).

Modify › Material and Appearance pick from FreeCAD's material tree, which starts folded into a box saying Default
and a button with no words: the materials came only after a click on it. FreeCAD remembers whether it was open
(`WidgetExpanded`); Studio opens it once, and after that it's the user's.
"""

import FreeCAD

from studio.services.settings import Setting, Settings

TREE = "User parameter:BaseApp/Preferences/Mod/Material/TreeWidget"
LIST_OPENED = Setting("Materials/ListOpened", False)


def open_list(tree: str = TREE, settings: Settings | None = None) -> bool:
    """Has the material tree show its list from the start; True if the setting was written."""
    settings = settings or Settings()
    if settings.get(LIST_OPENED):
        return False
    settings.set(LIST_OPENED, True)
    group = FreeCAD.ParamGet(tree)
    if group.GetBool("WidgetExpanded", False):
        return False
    group.SetBool("WidgetExpanded", True)
    return True
