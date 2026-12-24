# SPDX-License-Identifier: LGPL-2.1-or-later
"""Keyboard shortcuts in the shell (studio.shell.shortcuts), docs/adr/0008-keymap-contexts.md.

Studio claims the keys its keymap binds through an application-wide event filter (as FreeCAD's own
ShortcutManager does), so a shortcut works before its command's module is loaded and never fights
FreeCAD's menu actions. Key events are sent straight to widgets, so the tests don't depend on which
window Windows considers active. The command service is a fake that records what would run.
"""

import types
import unittest
import uuid

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.interaction.keymap import Keymap
from studio.services.commands import CommandCatalog
from studio.services.settings import Settings
from studio.shell.shortcuts import EditContextObserver, ShortcutHandler, chord_from_event

from ..test_keymap import CATALOG

TEST_PARENT = "User parameter:BaseApp/Preferences/Mod/Studio/Tests"


class FakeService:
    def __init__(self):
        self.ran = []
        self.catalog = CommandCatalog(CATALOG)

    def run(self, name):
        self.ran.append(name)


def key_event(kind, key, modifiers=QtCore.Qt.NoModifier, text=""):
    return QtGui.QKeyEvent(kind, key, modifiers, text)


def press(widget, key, modifiers=QtCore.Qt.NoModifier, text=""):
    """What Qt does for a key press: ShortcutOverride first, then KeyPress if nobody took it as a
    shortcut. Returns whether the override was accepted (the key was claimed)."""
    override = key_event(QtCore.QEvent.ShortcutOverride, key, modifiers, text)
    override.ignore()
    QtWidgets.QApplication.sendEvent(widget, override)
    QtWidgets.QApplication.sendEvent(widget, key_event(QtCore.QEvent.KeyPress, key, modifiers, text))
    QtWidgets.QApplication.sendEvent(widget, key_event(QtCore.QEvent.KeyRelease, key, modifiers, text))
    return override.isAccepted()


def settle():
    for _ in range(3):
        QtWidgets.QApplication.processEvents()


class Chords(unittest.TestCase):
    def test_key_events_become_keymap_text(self):
        Qt = QtCore.Qt
        cases = [
            ((Qt.Key_E, Qt.NoModifier), "E"),
            ((Qt.Key_F, Qt.ShiftModifier), "Shift+F"),
            ((Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier), "Ctrl+Shift+Z"),
            ((Qt.Key_F11, Qt.NoModifier), "F11"),
            ((Qt.Key_Escape, Qt.NoModifier), "Esc"),
            ((Qt.Key_Backtab, Qt.ShiftModifier), "Shift+Tab"),  # Qt reports Shift+Tab as Backtab
            ((Qt.Key_3, Qt.KeypadModifier), "3"),
        ]
        for (key, modifiers), expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(chord_from_event(key_event(QtCore.QEvent.KeyPress, key, modifiers)), expected)

    def test_modifier_keys_alone_are_not_chords(self):
        for key in (QtCore.Qt.Key_Shift, QtCore.Qt.Key_Control, QtCore.Qt.Key_Alt, QtCore.Qt.Key_Meta):
            with self.subTest(key=key):
                self.assertIsNone(chord_from_event(key_event(QtCore.QEvent.KeyPress, key)))


def detach_session_handler(testcase):
    """Take the session's real handler (installed when Studio activates) out of the way, so a
    test's synthetic key presses can't run real commands."""
    from studio.shell import shortcuts

    session = shortcuts._handler  # never create it here: SessionShortcuts checks Studio did
    if session is not None:
        session.remove()
        testcase.addCleanup(session.install)


class Handler(unittest.TestCase):
    def setUp(self):
        detach_session_handler(self)
        name = "Shortcuts" + uuid.uuid4().hex[:8]
        settings = Settings(root=f"{TEST_PARENT}/{name}")
        self.settings = settings
        self.addCleanup(lambda: FreeCAD.ParamGet(TEST_PARENT).RemGroup(name))
        self.service = FakeService()
        self.inactive = set()
        self.handler = ShortcutHandler(lambda: Keymap(self.service.catalog, settings), self.service,
                                       is_active=lambda command: command not in self.inactive)
        self.handler.install()
        self.addCleanup(self.handler.remove)
        main_window = FreeCADGui.getMainWindow()
        self.target = QtWidgets.QWidget(main_window)  # stands in for the 3D view
        self.addCleanup(self.target.deleteLater)

    def test_a_bound_key_runs_its_command(self):
        self.assertTrue(press(self.target, QtCore.Qt.Key_E, text="e"))
        settle()
        self.assertEqual(self.service.ran, ["PartDesign_Pad"])

    def test_shift_f_fits_all(self):
        press(self.target, QtCore.Qt.Key_F, QtCore.Qt.ShiftModifier, "F")
        settle()
        self.assertEqual(self.service.ran, ["Std_ViewFitAll"])

    def test_unbound_keys_are_left_alone(self):
        self.assertFalse(press(self.target, QtCore.Qt.Key_Q, text="q"))
        settle()
        self.assertEqual(self.service.ran, [])

    def test_typing_in_a_text_field_never_triggers_shortcuts(self):
        field = QtWidgets.QLineEdit(FreeCADGui.getMainWindow())
        self.addCleanup(field.deleteLater)
        press(field, QtCore.Qt.Key_E, text="e")  # the field itself claims printable keys (Qt's way)
        settle()
        self.assertEqual(self.service.ran, [])
        self.assertEqual(field.text(), "e")

    def test_a_slider_or_a_list_keeps_the_keys_it_moves_by(self):
        """Play's slider clicked, Home: the camera went to its home view (Home is Std_ViewHome's) and the slider
        stayed put (engine batch 10, step 47, POLISH #166). A slider, a list or a tree moves by Home, End, the
        arrows and Page Up/Down; elsewhere they are still the keymap's."""
        Keymap(self.service.catalog, self.settings).set_sequences("Std_ViewFitAll", ["Home"])  # as Std_ViewHome's
        main = FreeCADGui.getMainWindow()
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, main)
        slider.setRange(0, 100)
        slider.setValue(50)
        rows = QtWidgets.QListWidget(main)
        rows.addItems(["a", "b", "c"])
        rows.setCurrentRow(1)
        for widget in (slider, rows):
            self.addCleanup(widget.deleteLater)
        for widget in (slider, rows, self.target):
            widget.show()  # a hidden widget can't take the keyboard
        slider.setFocus()  # a click on it gives it the keyboard
        self.assertIs(main.focusWidget(), slider)
        self.assertFalse(press(slider, QtCore.Qt.Key_Home), "left to the slider")
        settle()
        self.assertEqual(slider.value(), 0)
        press(slider, QtCore.Qt.Key_End)
        settle()
        self.assertEqual(slider.value(), 100)
        rows.setFocus()
        press(rows, QtCore.Qt.Key_Home)
        settle()
        self.assertEqual(rows.currentRow(), 0)
        self.assertEqual(self.service.ran, [])
        self.target.setFocusPolicy(QtCore.Qt.StrongFocus)  # as the 3D view it stands in for
        self.target.setFocus()
        self.assertIs(main.focusWidget(), self.target)
        self.assertTrue(press(self.target, QtCore.Qt.Key_Home), "the view's, elsewhere")
        settle()
        self.assertEqual(self.service.ran, ["Std_ViewFitAll"])

    def test_a_table_typed_into_keeps_the_letters_and_return(self):
        """A spreadsheet's cell picked, Stroke typed: S opened the search for tools, and E would start Extrude, instead
        of the cell taking them (engine batch 11, step 53, POLISH #179). A table that starts editing at any key, as
        FreeCAD's spreadsheet does, keeps the keys that type and Return (its way to the next cell); Ctrl ones are
        still the keymap's."""
        Keymap(self.service.catalog, self.settings).set_sequences("Std_ViewFitAll", ["Return", "Ctrl+E"])
        main = FreeCADGui.getMainWindow()
        table = QtWidgets.QTableWidget(3, 2, main)
        table.setEditTriggers(QtWidgets.QAbstractItemView.AnyKeyPressed | QtWidgets.QAbstractItemView.DoubleClicked)
        self.addCleanup(table.deleteLater)
        self.addCleanup(table.hide)  # it lets the keyboard go: it would keep the next tests' keys till deleted
        table.show()  # a hidden widget can't take the keyboard
        table.setCurrentCell(0, 0)
        table.setFocus()  # a click on a cell gives it the keyboard
        self.assertIs(main.focusWidget(), table)
        self.assertFalse(press(table, QtCore.Qt.Key_Return, text="\r"), "Return left to the table")
        self.assertFalse(press(table, QtCore.Qt.Key_E, text="e"), "a letter left to the table")
        settle()
        self.assertEqual(table.state(), QtWidgets.QAbstractItemView.EditingState, "the cell isn't being typed in")
        self.assertEqual(self.service.ran, [])
        table.setFocus()  # back from the cell's box
        self.assertTrue(press(table, QtCore.Qt.Key_E, QtCore.Qt.ControlModifier, "\x05"), "Ctrl+E is the keymap's")
        settle()
        self.assertEqual(self.service.ran, ["Std_ViewFitAll"])

    def test_a_table_inside_a_zoomable_view_keeps_the_letters(self):
        """FreeCAD's spreadsheet zooms its table by holding it in a graphics view's scene: the view has the keyboard and
        hands the keys to the table. They're the table's as much as when it has the keyboard itself (engine batch 11,
        step 53, POLISH #179)."""
        Keymap(self.service.catalog, self.settings).set_sequences("Std_ViewFitAll", ["Return", "Ctrl+E"])
        main = FreeCADGui.getMainWindow()
        scene = QtWidgets.QGraphicsScene()
        view = QtWidgets.QGraphicsView(scene, main)
        table = QtWidgets.QTableWidget(3, 2)
        table.setEditTriggers(QtWidgets.QAbstractItemView.AnyKeyPressed | QtWidgets.QAbstractItemView.DoubleClicked)
        proxy = scene.addWidget(table)
        self.addCleanup(view.deleteLater)
        self.addCleanup(view.hide)
        view.show()
        table.setCurrentCell(0, 0)
        view.setFocus()
        scene.setFocusItem(proxy)  # a click on a cell
        settle()
        self.assertIs(main.focusWidget(), view)
        self.assertFalse(press(view, QtCore.Qt.Key_Return, text="\r"), "Return left to the table")
        self.assertFalse(press(view, QtCore.Qt.Key_E, text="e"), "a letter left to the table")
        settle()
        self.assertEqual(table.state(), QtWidgets.QAbstractItemView.EditingState, "the cell isn't being typed in")
        self.assertEqual(self.service.ran, [])
        press(view, QtCore.Qt.Key_X, text="x")  # the box accepts the override itself: a line edit keeps letters
        settle()
        self.assertEqual(self.service.ran, [])
        self.assertEqual(table.focusWidget().text(), "ex", "the letters typed in the cell's box")
        table.setFocus()  # back from the cell's box
        view.setFocus()
        self.assertTrue(press(view, QtCore.Qt.Key_E, QtCore.Qt.ControlModifier, "\x05"), "Ctrl+E is the keymap's")
        settle()
        self.assertEqual(self.service.ran, ["Std_ViewFitAll"])

    def test_contexts_change_what_keys_mean(self):
        self.handler.set_contexts(["SketcherWorkbench"])
        press(self.target, QtCore.Qt.Key_E, text="e")
        press(self.target, QtCore.Qt.Key_G, text="g")
        press(self.target, QtCore.Qt.Key_L, text="l")
        self.handler.set_contexts([])
        press(self.target, QtCore.Qt.Key_E, text="e")
        self.assertFalse(press(self.target, QtCore.Qt.Key_G, text="g"))
        settle()
        self.assertEqual(self.service.ran, ["Sketcher_ConstrainEqual", "Sketcher_CreateLine", "PartDesign_Pad"])

    def test_keys_freecads_menu_actions_also_have_are_claimed_and_run_once(self):
        # "V, F" is also on FreeCAD's View menu action. Studio claims both keys (so Qt never hands
        # them to that action) and runs the command itself, once (ADR 0008 point 7).
        self.assertTrue(press(self.target, QtCore.Qt.Key_V, text="v"))
        self.assertTrue(press(self.target, QtCore.Qt.Key_F, text="f"))
        settle()
        self.assertEqual(self.service.ran, ["Std_ViewFitAll"])

    def test_a_key_whose_command_is_inactive_goes_to_the_widget(self):
        # Like Qt with a disabled action: FreeCAD binds Esc to Std_ToggleNavigation, active only in
        # a rare editing mode; otherwise Esc must reach the tool or task panel, which cancel with it.
        # (Found by hand in the app, 2026-11-14: Esc didn't cancel tools.)
        self.inactive.add("PartDesign_Pad")
        self.assertFalse(press(self.target, QtCore.Qt.Key_E, text="e"))
        settle()
        self.assertEqual(self.service.ran, [])

    def test_the_last_key_of_a_sequence_is_not_claimed_for_an_inactive_command(self):
        self.handler.set_contexts(["SketcherWorkbench"])
        self.inactive.add("Sketcher_CreateLine")
        self.assertTrue(press(self.target, QtCore.Qt.Key_G, text="g"))  # could still become G, ...
        self.assertFalse(press(self.target, QtCore.Qt.Key_L, text="l"))
        settle()
        self.assertEqual(self.service.ran, [])

    def test_nothing_is_claimed_while_a_modal_dialog_is_open(self):
        dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
        dialog.setModal(True)
        dialog.show()
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        settle()
        self.assertFalse(press(self.target, QtCore.Qt.Key_E, text="e"))
        settle()
        self.assertEqual(self.service.ran, [])

    def test_windows_outside_the_main_window_are_left_alone(self):
        floating = QtWidgets.QWidget()  # e.g. a separate tool window
        self.addCleanup(floating.deleteLater)
        self.assertFalse(press(floating, QtCore.Qt.Key_E, text="e"))
        settle()
        self.assertEqual(self.service.ran, [])

    def test_a_failing_command_does_not_break_later_keys(self):
        def run(name):
            self.service.ran.append(name)
            raise RuntimeError("command failed")

        self.service.run = run
        press(self.target, QtCore.Qt.Key_E, text="e")
        settle()
        press(self.target, QtCore.Qt.Key_F, text="f")
        settle()
        self.assertEqual(self.service.ran, ["PartDesign_Pad", "Std_ViewFitSelection"])


class SessionShortcuts(unittest.TestCase):
    """The handler Studio installs when its workbench activates, with the real keymap."""

    def test_studio_installs_it_and_shift_f_reaches_the_session_command_service(self):
        from studio.shell import app, shortcuts

        self.assertIsNotNone(shortcuts._handler, "not installed when Studio activated")
        # Fit All is only active with a 3D view (keys of inactive commands go to the widget).
        doc = FreeCAD.newDocument("StudioShortcutTest")
        self.addCleanup(settle)
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        settle()
        self.assertTrue(FreeCADGui.Command.get("Std_ViewFitAll").isActive(), "precondition")
        service = app.command_service()
        ran = []
        service.run = ran.append  # record instead of running
        self.addCleanup(delattr, service, "run")
        target = QtWidgets.QWidget(FreeCADGui.getMainWindow())
        self.addCleanup(target.deleteLater)

        self.assertTrue(press(target, QtCore.Qt.Key_F, QtCore.Qt.ShiftModifier, "F"))
        settle()

        self.assertEqual(ran, ["Std_ViewFitAll"])

    def test_esc_is_left_to_tools_and_task_panels(self):
        # FreeCAD binds Esc to Std_ToggleNavigation, which is inactive outside a rare editing mode.
        from studio.shell import app, shortcuts

        self.assertIsNotNone(shortcuts._handler)
        self.assertFalse(FreeCADGui.Command.get("Std_ToggleNavigation").isActive(), "precondition")
        service = app.command_service()
        ran = []
        service.run = ran.append
        self.addCleanup(delattr, service, "run")
        target = QtWidgets.QWidget(FreeCADGui.getMainWindow())
        self.addCleanup(target.deleteLater)

        self.assertFalse(press(target, QtCore.Qt.Key_Escape))
        settle()

        self.assertEqual(ran, [])


class EditContexts(unittest.TestCase):
    def test_editing_a_sketch_or_an_assembly_switches_context(self):
        contexts = []
        observer = EditContextObserver(lambda active: contexts.append(list(active)))

        def provider(type_id):
            return types.SimpleNamespace(Object=types.SimpleNamespace(TypeId=type_id))

        observer.slotInEdit(provider("Sketcher::SketchObject"))
        observer.slotResetEdit(provider("Sketcher::SketchObject"))
        observer.slotInEdit(provider("Assembly::AssemblyObject"))
        observer.slotInEdit(provider("PartDesign::Pad"))  # no context of its own
        self.assertEqual(contexts, [["SketcherWorkbench"], [], ["AssemblyWorkbench"], []])
