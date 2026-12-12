# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a sketch shape starts, typed (the user, engine batch 1, 2026-12-06: "being able to type the location of
where I want to start a sketch feature would be nice, like in AutoCAD and Fusion 360").

FreeCAD's sketch tools have boxes for the start's x and y as well as for sizes ("on-view parameters"), but
show only the sizes by default (Sketcher/Tools `OnViewParameterVisibility` 1, "Only dimensional"). Studio
shows both once; after that the setting is the user's (FreeCAD's Sketcher preferences page).
"""

import unittest
import uuid

import FreeCAD

from studio.services import sketch_typing
from studio.services.settings import Settings

TEST_PARENT = "User parameter:BaseApp/Preferences/Mod/Studio/Tests"


class PositionBoxes(unittest.TestCase):
    def setUp(self):
        name = "SketchTyping" + uuid.uuid4().hex[:8]
        self.addCleanup(lambda: FreeCAD.ParamGet(TEST_PARENT).RemGroup(name))
        self.path = f"{TEST_PARENT}/{name}/Tools"
        self.tools = FreeCAD.ParamGet(self.path)
        self.settings = Settings(f"{TEST_PARENT}/{name}/Studio")

    def show(self):
        return sketch_typing.show_position_boxes(self.path, self.settings)

    def visibility(self):
        return self.tools.GetInt("OnViewParameterVisibility", 1)  # FreeCAD's default: sizes only

    def test_positions_and_sizes_are_shown(self):
        self.assertTrue(self.show())
        self.assertEqual(self.visibility(), sketch_typing.POSITIONS_AND_SIZES)

    def test_once_then_the_users(self):
        self.show()
        self.tools.SetInt("OnViewParameterVisibility", 1)  # the user chose sizes only
        self.assertFalse(self.show())
        self.assertEqual(self.visibility(), 1)

    def test_kept_if_already_so(self):
        self.tools.SetInt("OnViewParameterVisibility", sketch_typing.POSITIONS_AND_SIZES)
        self.assertFalse(self.show(), "nothing to write")
        self.assertEqual(self.visibility(), sketch_typing.POSITIONS_AND_SIZES)


class LineChain(unittest.TestCase):
    """Lines go on from where the last one ended (engine batch 3): FreeCAD's `LineChain`, on once, then the user's."""

    def setUp(self):
        name = "LineChain" + uuid.uuid4().hex[:8]
        self.addCleanup(lambda: FreeCAD.ParamGet(TEST_PARENT).RemGroup(name))
        self.path = f"{TEST_PARENT}/{name}/Tools"
        self.tools = FreeCAD.ParamGet(self.path)
        self.settings = Settings(f"{TEST_PARENT}/{name}/Studio")

    def chain(self):
        return sketch_typing.chain_lines(self.path, self.settings)

    def test_turned_on(self):
        self.assertFalse(self.tools.GetBool("LineChain", False), "FreeCAD's default: off")
        self.assertTrue(self.chain())
        self.assertTrue(self.tools.GetBool("LineChain", False))

    def test_once_then_the_users(self):
        self.chain()
        self.tools.SetBool("LineChain", False)
        self.assertFalse(self.chain())
        self.assertFalse(self.tools.GetBool("LineChain", True))


class SectionView(unittest.TestCase):
    """A sketch opens sliced at its plane, as Inventor's Slice Graphics (engine batch 4: the chamber's section, on the
    XZ plane through the head, was hidden by the head's front half): FreeCAD's "Open sketch in section view mode", on
    once, then the user's."""

    def setUp(self):
        name = "SectionView" + uuid.uuid4().hex[:8]
        self.addCleanup(lambda: FreeCAD.ParamGet(TEST_PARENT).RemGroup(name))
        self.path = f"{TEST_PARENT}/{name}/General"
        self.general = FreeCAD.ParamGet(self.path)
        self.settings = Settings(f"{TEST_PARENT}/{name}/Studio")

    def slice(self):
        return sketch_typing.open_sliced(self.path, self.settings)

    def test_turned_on(self):
        self.assertFalse(self.general.GetBool("SectionView", False), "FreeCAD's default: off")
        self.assertTrue(self.slice())
        self.assertTrue(self.general.GetBool("SectionView", False))

    def test_once_then_the_users(self):
        self.slice()
        self.general.SetBool("SectionView", False)
        self.assertFalse(self.slice())
        self.assertFalse(self.general.GetBool("SectionView", True))
