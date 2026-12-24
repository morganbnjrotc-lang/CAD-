# SPDX-License-Identifier: LGPL-2.1-or-later
"""The material list open from the start (engine batch 11, step 54, POLISH #183): studio.services.materials.

Modify › Material showed a box saying Default and a button with no words; the materials came only after a click on
it, which FreeCAD then remembers. Studio opens the list once; after that, open or closed is the user's.
"""

import unittest
import uuid

import FreeCAD

from studio.services import materials
from studio.services.settings import Settings

TEST_PARENT = "User parameter:BaseApp/Preferences/Mod/Studio/Tests"


class MaterialList(unittest.TestCase):
    def setUp(self):
        name = "MaterialList" + uuid.uuid4().hex[:8]
        self.addCleanup(lambda: FreeCAD.ParamGet(TEST_PARENT).RemGroup(name))
        self.path = f"{TEST_PARENT}/{name}/TreeWidget"
        self.tree = FreeCAD.ParamGet(self.path)
        self.settings = Settings(f"{TEST_PARENT}/{name}/Studio")

    def open_list(self):
        return materials.open_list(self.path, self.settings)

    def test_opened(self):
        self.assertFalse(self.tree.GetBool("WidgetExpanded", False), "FreeCAD's default: closed")
        self.assertTrue(self.open_list())
        self.assertTrue(self.tree.GetBool("WidgetExpanded", False))

    def test_once_then_the_users(self):
        self.open_list()
        self.tree.SetBool("WidgetExpanded", False)
        self.assertFalse(self.open_list())
        self.assertFalse(self.tree.GetBool("WidgetExpanded", True))
