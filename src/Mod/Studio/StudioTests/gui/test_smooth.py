# SPDX-License-Identifier: LGPL-2.1-or-later
"""Nothing holds the app up while the user works (POLISH #199, core).

The user, 2026-12-28: "some of the menus are still stuttering". The first opening of a top bar menu drew its icons
(half a second for Create); FreeCAD asked the clipboard's owner whether Paste can run at every change; and the
auto-recovery file of a big design (3 s every 15 minutes in the user's) was written in the middle of what they did.
"""

import os
import unittest
import uuid

import FreeCAD
import FreeCADGui
import StudioGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from StudioTests.gui.sketch_input import settle


class _Counted(QtCore.QMimeData):
    asked = 0

    def hasFormat(self, kind):
        _Counted.asked += 1
        return super().hasFormat(kind)

    def formats(self):
        _Counted.asked += 1
        return super().formats()


class Smooth(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("Smooth" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)

    # -- the auto-recovery file --------------------------------------------------------------
    def due(self):
        self.assertTrue(StudioGui.recovery_file_due(self.doc.Name))

    def saved(self):
        return os.path.exists(os.path.join(self.doc.TransientDir, "fc_recovery_file.fcstd"))

    def test_the_recovery_file_waits_for_a_pause(self):
        self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.use()
        self.due()
        self.assertFalse(self.saved(), "written while the user works")
        for _ in range(4):
            settle(700)
            self.use()
        self.assertFalse(self.saved(), "written while the user works")
        for _ in range(80):
            settle(100)
            if self.saved():
                break
        self.assertTrue(self.saved(), "not written in the pause")

    @staticmethod
    def use():
        """A key pressed and let go in the main window."""
        main = FreeCADGui.getMainWindow()
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.postEvent(main, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Shift, QtCore.Qt.NoModifier))
        QtWidgets.QApplication.processEvents()

    # -- Paste -------------------------------------------------------------------------------
    def test_paste_asks_the_clipboard_only_when_it_changes(self):
        clipboard = QtWidgets.QApplication.clipboard()
        data = _Counted()
        data.setText("not a part")
        clipboard.setMimeData(data)
        if not clipboard.ownsClipboard():
            self.skipTest("Windows keeps the clipboard to itself while the screen is locked")
        settle(300)
        paste = FreeCADGui.Command.get("Std_Paste")
        self.assertFalse(paste.isActive())
        _Counted.asked = 0
        for _ in range(5):
            paste.isActive()
        self.assertEqual(_Counted.asked, 0)
        image = QtGui.QImage(4, 4, QtGui.QImage.Format_RGB32)
        image.fill(0)
        clipboard.setImage(image)
        settle(300)
        self.assertTrue(paste.isActive(), "an image can be pasted")
        clipboard.clear()

    # -- the menus ---------------------------------------------------------------------------
    def test_the_menus_are_ready_before_they_are_opened(self):
        from studio.shell import icons, tool_groups

        icons._tinted.clear()
        icons._one_color.clear()
        for step in tool_groups.current().ready_steps():
            step()
        drawn = len(icons._tinted), len(icons._one_color)
        self.assertGreater(drawn[0], 40)
        for button in tool_groups.current().buttons:
            button.menu().aboutToShow.emit()
        self.assertEqual((len(icons._tinted), len(icons._one_color)), drawn, "icons drawn as a menu opens")
