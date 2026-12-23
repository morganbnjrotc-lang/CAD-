# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library in the app (PLAN 5.11, 5.12; docs/adr/0029, 0030; studio.shell.library).

Library (Assemble) opens its panel: a part by size goes beside the design with nothing picked, one at each point
of a picked sketch, or on a picked face; a screw on a face with Make its hole cuts its hole there, its head flush.
Save to Library keeps the picked part in My Parts.
"""

import os
import shutil
import tempfile
import unittest

import FreeCAD
import FreeCADGui
import Part
from PySide import QtWidgets  # FreeCAD's PySide shim

from StudioTests import console
from StudioTests.gui.sketch_input import settle
from StudioTests.test_library import _Design
from studio.services import assembly, holes_for
from studio.services import library as service
from studio.shell import library

V = FreeCAD.Vector


def thread_drawings(part):
    """How many threaded holes' threads Part Design draws on `part` (each a switch on the part's own node, holding
    FreeCAD's thread texture)."""
    from pivy import coin

    root, found = part.ViewObject.RootNode, 0
    for i in range(root.getNumChildren()):
        child = root.getChild(i)
        if not child.isOfType(coin.SoSwitch.getClassTypeId()):
            continue
        search = coin.SoSearchAction()
        search.setType(coin.SoTexture2.getClassTypeId())
        search.setInterest(coin.SoSearchAction.ALL)
        search.apply(child)
        paths = search.getPaths()
        names = [paths.get(k).getTail().filename.getValue().getString() for k in range(paths.getLength())]
        found += any("ThreadOverlay" in name for name in names)
    return found


def drawn_box(part):
    """The box round what the app draws of `part` (its node, in the design)."""
    from pivy import coin

    action = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(800, 600))
    action.apply(part.ViewObject.RootNode)
    return action.getBoundingBox()


class LibraryPanel(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.other = assembly.new_part(self.doc)  # a design of parts
        self.other.newObject("PartDesign::AdditiveBox", "Shape")
        self.doc.recompute()
        self.other.Placement.Base = V(0, 80, 0)
        self.doc.recompute()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(50)

    def close(self):
        panel = library.current_panel()
        if panel is not None:
            panel.reject()
        FreeCADGui.Selection.clearSelection()
        super().close()
        settle(50)

    def open_panel(self):
        FreeCADGui.runCommand("Studio_Library", 0)
        settle()
        panel = library.current_panel()
        self.assertIsNotNone(panel)
        return panel

    def choose(self, panel, item, size, hole="No"):
        panel.item.setCurrentText(item)
        panel.size.setCurrentText(size)
        panel.hole.setCurrentText(hole)

    def test_in_assemble(self):
        from studio.viewmodels.tool_groups import MODEL

        tools = [tool.command for tool in dict(MODEL)["Assemble"]]
        self.assertIn("Studio_Library", tools)
        self.assertIn("Studio_SaveToLibrary", tools)

    def test_beside_the_design_with_nothing_picked(self):
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6")
        steps = self.doc.UndoCount
        (screw,) = panel.insert()
        self.assertEqual(screw.Label, "Socket head screw M6 x 20 mm")
        self.assertEqual(self.doc.UndoCount, steps + 1)

    def test_close_after_inserting(self):
        """Engine batch 7, step 31: two bearings inserted, the second with nothing picked; the panel's Close clicked:
        the Library closes."""
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6")
        panel.insert()
        settle(300)
        FreeCADGui.Selection.clearSelection()
        settle(100)
        panel.insert()
        settle(300)
        close = [b.button(QtWidgets.QDialogButtonBox.Close) for b in FreeCADGui.getMainWindow().findChildren(
            QtWidgets.QDialogButtonBox)]
        close = [b for b in close if b is not None and b.isVisible()]
        self.assertEqual(len(close), 1, "one Close showing")
        close[0].click()
        for _ in range(30):
            settle(100)
            if not FreeCADGui.Control.activeDialog():
                break
        self.assertFalse(FreeCADGui.Control.activeDialog(), "closed")
        self.assertIsNone(library.current_panel())

    def test_a_spot_on_a_copy_is_the_copys(self):
        """The engine's exhaust tappet is the intake one's copy (Clone, a link): a click on its foot was taken as the
        original's, and the spring put there was held to the intake tappet (POLISH #148, engine batch 10)."""
        copy = assembly.another(self.plate)
        made = assembly.assembly_of(self.doc)
        top = copy.Placement.multVec(V(30, 20, 10))  # the copy's top face, its middle
        face = next(n for n, f in enumerate(copy.Shape.Faces, 1) if f.BoundBox.ZMin > copy.Shape.BoundBox.ZMax - 1e-6)
        # as a click gives it: through the copy, then the part's last feature (FreeCAD names a body's face so)
        tip = self.plate.Tip.Name
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{copy.Name}.{tip}.Face{face}", top.x, top.y, top.z)
        settle()
        (spot,) = library.spots()
        self.assertEqual(spot[2], copy)
        self.assertTrue((spot[0] - top).Length < 1e-3, spot[0])

    def test_a_face_picked_without_a_point_is_its_middle(self):
        """A face picked with no point (by a script, or as the engine's checking added its second foot) comes with
        (0, 0, 0) from FreeCAD: the second spring went to the origin (POLISH #163, engine batch 10)."""
        top = next(n for n, f in enumerate(self.plate.Shape.Faces, 1)
                   if f.BoundBox.ZMin > self.plate.Shape.BoundBox.ZMax - 1e-6)
        FreeCADGui.Selection.addSelection(self.doc.Name, self.plate.Name, f"Face{top}")
        settle()
        (spot,) = library.spots()
        middle = self.plate.Shape.Faces[top - 1].CenterOfMass
        self.assertTrue((spot[0] - middle).Length < 1e-6, spot[0])

    def test_one_at_each_point_of_a_picked_sketch(self):
        sketch = self.plate.newObject("Sketcher::SketchObject", "Spots")
        sketch.AttachmentSupport = [(self.plate.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        for x in (10, 30, 50):
            sketch.addGeometry(Part.Point(V(x, 20, 0)))
        self.doc.recompute()
        FreeCADGui.Selection.addSelection(sketch)
        settle()
        panel = self.open_panel()
        self.choose(panel, "Dowel pin", "4 mm")
        made = panel.insert()
        self.assertEqual(sorted(round(p.Shape.BoundBox.Center.x) for p in made), [10, 30, 50])

    def test_a_screw_on_a_face_cuts_its_hole_flush(self):
        made = assembly.assembly_of(self.doc)
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{self.plate.Name}.Shape.Face6", 30, 20, 10)
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M5", hole="Threaded")
        panel.length.setProperty("rawValue", 8.0)
        (screw,) = panel.insert()
        (hole,) = holes_for.holes_for(screw)
        self.assertTrue(hole.Threaded)
        self.assertEqual(hole.HoleCutType, "Counterbore")
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 10, places=4, msg="flush")
        self.assertAlmostEqual(screw.Shape.BoundBox.Center.x, 30, places=4)

    def sketch_of_points(self):
        sketch = self.plate.newObject("Sketcher::SketchObject", "Spots")
        sketch.AttachmentSupport = [(self.plate.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        for x in (10, 30, 50):
            sketch.addGeometry(Part.Point(V(x, 20, 0)))
        self.doc.recompute()
        return sketch

    def test_where_it_goes_follows_the_pick(self):
        panel = self.open_panel()
        self.assertIn("beside the design", panel.where.text())
        FreeCADGui.Selection.addSelection(self.sketch_of_points())
        settle()
        self.assertIn("Goes at 3 picked spots", panel.where.text())
        FreeCADGui.Selection.clearSelection()
        settle()
        self.assertIn("beside the design", panel.where.text())

    def test_pins_where_undone_screws_were(self):
        """The user's steps, 2026-12-04: pins at a sketch's points, then screws there by mistake with clearance
        holes, Ctrl+Z, then pins with their holes there: they wouldn't go (FreeCAD's joint code crashed on a screw
        Ctrl+Z had taken away, and left the step half made), and the panel still said where the pick had been."""
        sketch = self.sketch_of_points()
        FreeCADGui.Selection.addSelection(sketch)
        settle()
        panel = self.open_panel()
        self.choose(panel, "Dowel pin", "6 mm")
        self.assertEqual(len(panel.insert()), 3)
        self.choose(panel, "Socket head screw", "M6", hole="Clearance")
        self.assertEqual(len(panel.insert()), 3)
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(300)
        picked = bool(FreeCADGui.Selection.getSelection())
        said_after_undo = panel.where.text()
        result_after_undo = panel.said.text()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(sketch)
        settle()
        self.choose(panel, "Dowel pin", "6 mm", hole="Yes")
        pins = panel.insert()
        self.assertEqual(len(pins), 3, panel.said.text())
        self.assertIsNone(FreeCAD.getActiveTransaction())
        holes = [o for o in self.doc.Objects if o.TypeId == "PartDesign::Hole"]
        self.assertEqual(len(holes), 3)
        self.assertTrue(all(h.isValid() for h in holes))
        self.assertIn("Goes at 3 picked spots" if picked else "beside the design", said_after_undo,
                      "after Ctrl+Z the panel said where the parts would go")
        self.assertEqual(result_after_undo, "", "after Ctrl+Z, \"Inserted 3: Socket head screw...\" isn't true any more")

    def test_the_pick_stays_through_an_insert_and_its_ctrl_z(self):
        """Polish #25 (the user's try-outs, 2026-12-04 and -05): an insert that made holes dropped the sketch's pick,
        so the next went beside the design; the user's way is screws by mistake, Ctrl+Z, then pins at the same
        points. And the result line was under the Insert button, cut off in the app's short panel.

        The picks went as the first screw of the session read FreeCAD's thread tables, through a scratch design:
        FreeCAD drops every pick when a design closes."""
        from studio.services import shaft_threads

        shaft_threads._tables.clear()  # as in a new session: the thread tables not read yet
        sketch = self.sketch_of_points()
        FreeCADGui.Selection.addSelection(sketch)
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6", hole="Clearance")
        self.assertEqual(len(panel.insert()), 3, panel.said.text())
        settle(200)
        self.assertIn("Goes at 3 picked spots", panel.where.text(), "after the insert")
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(300)
        self.assertIn("Goes at 3 picked spots", panel.where.text(), "after its Ctrl+Z")
        rows = panel.form.layout()
        button = panel.form.findChild(QtWidgets.QPushButton, "libraryInsert")
        self.assertLess(rows.indexOf(panel.said), rows.indexOf(button), "what was inserted, above the button")

    def test_what_was_inserted_in_one_short_line(self):
        """Above the button, a line naming every part (four screws: four lines) pushed Insert out of the app's short
        panel (the try-out's pictures, 2026-12-05). Parts alike are counted."""
        FreeCADGui.Selection.addSelection(self.sketch_of_points())
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6", hole="Clearance")
        panel.length.setProperty("rawValue", 16.0)
        self.assertEqual(len(panel.insert()), 3, panel.said.text())
        self.assertEqual(panel.said.text(), "Inserted 3: Socket head screw M6 x 16 mm")

    def test_threads_go_with_their_holes_on_ctrl_z(self):
        """The user's screws with threaded holes, then Ctrl+Z (2026-12-05): the holes went, but the plate still drew
        their threads, and they showed in the pin holes cut there next ("the threads remain after I did an undo").
        FreeCAD's hole hangs its thread's drawing on its part and took it down when deleted, never on Ctrl+Z."""
        FreeCADGui.Selection.addSelection(self.sketch_of_points())
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6", hole="Threaded")
        self.assertEqual(len(panel.insert()), 3, panel.said.text())
        settle(300)
        self.assertEqual(thread_drawings(self.plate), 3, "each threaded hole draws its thread")
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(300)
        self.assertFalse([o for o in self.doc.Objects if o.TypeId == "PartDesign::Hole"])
        self.assertEqual(thread_drawings(self.plate), 0, "the holes are gone, their threads with them")
        FreeCADGui.runCommand("Std_Redo", 0)
        settle(300)
        self.assertEqual(thread_drawings(self.plate), 3, "back with the holes on redo")

    def assertDrawnWhole(self, part):
        drawn, shape = drawn_box(part), part.Shape.BoundBox
        self.assertFalse(drawn.isEmpty(), f"nothing of {part.Label} drawn")
        low, high = drawn.getMin().getValue(), drawn.getMax().getValue()
        for n, (a, b) in enumerate(((shape.XMin, shape.XMax), (shape.YMin, shape.YMax), (shape.ZMin, shape.ZMax))):
            what = f"{part.Label} drawn {'XYZ'[n]} {low[n]:.2f} to {high[n]:.2f}, its shape {a:.2f} to {b:.2f}"
            self.assertAlmostEqual(low[n], a, delta=0.5, msg=what)
            self.assertAlmostEqual(high[n], b, delta=0.5, msg=what)

    def test_a_screw_is_drawn_whole(self):
        """The user saw no screw, only two flat discs where it should be (2026-12-05: "the screw is not physically
        appearing"): nothing of its solid was drawn (its last feature, Studio's Thread, had no view made for it), and
        its sketches, drawn filled, were left showing."""
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6")
        (screw,) = panel.insert()
        settle(200)
        self.assertDrawnWhole(screw)
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(300)
        FreeCADGui.runCommand("Std_Redo", 0)
        settle(300)
        self.assertDrawnWhole(screw)

    def test_a_screw_saved_before_is_drawn_whole_when_opened(self):
        """Polish #30 and #37: screws saved before 2026-12-06 have a Thread without its view (FreeCAD then draws their
        solid plainly, but no thread, no icon, no panel); opened again, the Thread gets its view. The fix-up waited
        for FreeCAD's finish-restore signal, which never reaches Python's observers."""
        (screw,) = service.insert(self.doc, "Socket head screw", "M6", 16)
        self.doc.recompute()
        thread = next(f for f in screw.Group if f.Name.startswith("Thread"))
        thread.ViewObject.Proxy = None  # as the library made them before
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "old screw.FCStd")
        self.doc.saveAs(path)
        name = screw.Name
        FreeCAD.closeDocument(self.doc.Name)
        settle(100)
        self.doc = FreeCAD.openDocument(path)
        settle(500)
        screw = self.doc.getObject(name)
        self.assertDrawnWhole(screw)
        from studio.shell import shaft_threads as threads_shell

        thread = next(f for f in screw.Group if f.Name.startswith("Thread"))
        self.assertIsInstance(thread.ViewObject.Proxy, threads_shell.ThreadView, "its icon and panel")
        self.assertIsNotNone(threads_shell.overlay(thread), "its thread drawn on the shank")

    def test_ctrl_z_after_holes_in_a_part_with_joints_says_nothing_wrong(self):
        """The play test's steps (2026-12-06): screws through a top plate into the base, then a pin through both, then
        Ctrl+Z: "Broken link" in red for each screw's joint. The panel recomputed after closing its undo step, so the
        screws' joints, renamed to follow the plates, weren't put back with them."""
        top = assembly.new_part(self.doc)
        box = top.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 60, 40, 10
        self.doc.recompute()
        top.Placement.Base = V(0, 0, 10)
        self.doc.recompute()
        spots = top.newObject("Sketcher::SketchObject", "Spots")
        spots.AttachmentSupport = [(top.Origin.OriginFeatures[3], "")]
        spots.MapMode = "FlatFace"
        spots.AttachmentOffset = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        for x in (10, 50):
            spots.addGeometry(Part.Point(V(x, 20, 0)))
        pin_spot = top.newObject("Sketcher::SketchObject", "PinSpot")
        pin_spot.AttachmentSupport = [(top.Origin.OriginFeatures[3], "")]
        pin_spot.MapMode = "FlatFace"
        pin_spot.AttachmentOffset = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        pin_spot.addGeometry(Part.Point(V(30, 20, 0)))
        self.doc.recompute()
        FreeCADGui.Selection.addSelection(spots)
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6", hole="Threaded")
        panel.length.setProperty("rawValue", 12.0)  # through the top plate into the base
        self.assertEqual(len(panel.insert()), 2, panel.said.text())
        settle(200)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(pin_spot)
        settle()
        self.choose(panel, "Dowel pin", "6 mm", hole="Yes")
        panel.length.setProperty("rawValue", 20.0)  # through both
        self.assertEqual(len(panel.insert()), 1, panel.said.text())
        settle(200)

        def undo():
            FreeCADGui.runCommand("Std_Undo", 0)
            settle(300)
            self.doc.recompute()

        said = console.said_during(undo)
        self.assertNotIn("Broken link", said, said[-500:])
        self.assertNotIn("missing element", said, said[-500:])

    def test_screws_and_pins_cut_their_holes_to_start(self):
        """The user, 2026-12-05: "the default for dowel pins and screws should be yes to cut"."""
        panel = self.open_panel()
        panel.item.setCurrentText("Socket head screw")
        settle()
        self.assertEqual(panel.hole.currentText(), "Threaded")
        self.assertTrue(panel.flush.isEnabled(), "a socket head: counterbored or not")
        panel.item.setCurrentText("Countersunk screw")
        settle()
        self.assertEqual(panel.hole.currentText(), "Threaded")
        self.assertEqual([panel.hole.itemText(n) for n in range(panel.hole.count())], ["Threaded", "Clearance", "No"])
        self.assertFalse(panel.flush.isEnabled(), "a countersunk head is always flush")
        panel.item.setCurrentText("Dowel pin")
        settle()
        self.assertEqual(panel.hole.currentText(), "Yes")
        panel.item.setCurrentText("Washer")
        settle()
        self.assertEqual(panel.hole.currentText(), "No")
        self.assertFalse(panel.hole.isEnabled())

    def test_nuts_go_on_the_picked_screws_in_their_size(self):
        """The user, 2026-12-05: washers and nuts "default to the appropriate size when going onto a fastener", and
        "clamp down like they would in real life". Screws at a sketch's points, then Hex nut: the screws' size, each
        nut on its screw, run down tight under the plate."""
        FreeCADGui.Selection.addSelection(self.sketch_of_points())
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6", hole="Threaded")
        panel.length.setProperty("rawValue", 16.0)  # 12 mm out of the 10 mm plate, its head flush
        self.assertEqual(len(panel.insert()), 3, panel.said.text())
        settle(200)
        panel.item.setCurrentText("Hex nut")
        settle(200)
        self.assertEqual(panel.size.currentText(), "M6", "the screws' size")
        self.assertIn("on 3 screws", panel.where.text())
        nuts = panel.insert()
        self.assertEqual(len(nuts), 3, panel.said.text())
        self.assertEqual(sorted(round(n.Shape.BoundBox.Center.x) for n in nuts), [10, 30, 50])
        for nut in nuts:
            self.assertAlmostEqual(nut.Shape.BoundBox.ZMax, 0, places=4, msg="tight under the plate")

    def test_a_nut_goes_on_a_picked_parts_own_thread(self):
        """Engine batch 8: the flywheel's nut on the crankshaft's threaded end, a part of the design's own. Its round
        face picked, Hex nut: the thread's size, said to go on it, run down tight against the wheel on it."""
        shaft, hub = self.threaded_shaft()
        face = next(f"Shaft.Face{n}" for n, f in enumerate(shaft.Group[0].Shape.Faces, 1)
                    if f.Surface.TypeId == "Part::GeomCylinder")
        FreeCADGui.Selection.addSelection(self.doc.Name, shaft.Name, face)
        settle()
        panel = self.open_panel()
        panel.item.setCurrentText("Hex nut")
        settle(200)
        self.assertEqual(panel.size.currentText(), "3/8", "the thread's size")
        self.assertEqual(panel.where.text(), f"Goes on {shaft.Label}'s thread, run down tight")
        nuts = panel.insert()
        self.assertEqual(len(nuts), 1, panel.said.text())
        self.assertAlmostEqual(nuts[0].Shape.BoundBox.ZMin, 12.7 + 0.5 * service.IN, places=4, msg="on the wheel")

    def test_a_part_that_fits_nothing_where_it_was_put_is_said_loose(self):
        """Engine batch 9: 16 typed into Teeth made a 120-tooth gear (the field's 20 kept); its 5 mm bore was too big
        for the crankshaft's 4 mm stub, so it went in at the spot joined to nothing, and the panel said only
        "Inserted 1". A gear that fits is joined, and nothing more is said."""
        self.stub(2.0)
        stub = next(f for f in self.plate.Group if f.Name.startswith("Stub"))
        end = next(f"{stub.Name}.Face{n}" for n, f in enumerate(stub.Shape.Faces, 1)
                   if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.z - 18) < 1e-6)
        made = assembly.assembly_of(self.doc)
        for teeth, loose in ((120, True), (16, False)):
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{self.plate.Name}.{end}", 30, 20, 18)
            settle()
            panel = library.current_panel() or self.open_panel()
            self.choose(panel, "Spur gear", "module 1")
            panel.teeth.setValue(teeth)
            (gear,) = panel.insert()
            said = panel.said.text()
            self.assertTrue(said.startswith(f"Inserted 1: Spur gear module 1, {teeth} teeth"), said)
            if loose:
                self.assertIn("Not joined: it fits nothing at the picked spot", said)
            else:
                self.assertNotIn("Not joined", said)
                self.assertEqual(service.loose([gear]), [])

    def test_a_panel_closed_without_close_says_nothing_wrong(self):
        """The clamp try's log (2026-12-06): "Internal C++ object (QComboBox) already deleted", from the Library's
        watchers after its panel was closed other than by its Close button (FreeCAD can close a task's panel without
        asking it), at each pick and Ctrl+Z after."""
        self.open_panel()
        FreeCADGui.Control.closeDialog()
        settle(100)

        def after():
            FreeCADGui.Selection.addSelection(self.other)
            settle(100)
            FreeCADGui.Selection.clearSelection()
            settle(100)
            self.doc.openTransaction("Move")
            self.other.Placement.Base = V(1, 2, 3)
            self.doc.commitTransaction()
            self.doc.undo()
            settle(100)

        said = console.said_during(after)
        self.assertNotIn("already deleted", said, said[-600:])
        self.assertIsNone(library.current_panel())

    def test_a_failure_puts_everything_back_and_says_so(self):
        """Not only a refusal (a ValueError): anything that goes wrong part way (FreeCAD's joint code crashed with
        "Access violation" for the user) leaves nothing half made and no undo step open."""
        FreeCADGui.Selection.addSelection(self.sketch_of_points())
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6", hole="Clearance")
        original, calls = holes_for.make, []

        def second_fails(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise OSError("Access violation")
            return original(*args, **kwargs)

        holes_for.make = second_fails
        self.addCleanup(setattr, holes_for, "make", original)
        parts, steps = len(assembly.parts(self.doc)), self.doc.UndoCount
        self.assertEqual(panel.insert(), [])
        self.assertEqual(len(assembly.parts(self.doc)), parts, "nothing half made")
        self.assertEqual([o for o in self.doc.Objects if o.TypeId == "PartDesign::Hole"], [])
        self.assertIsNone(FreeCAD.getActiveTransaction(), "no undo step left open")
        self.assertEqual(self.doc.UndoCount, steps)
        self.assertIn("Access violation", panel.said.text())

    def test_inch_pins_start_at_an_inch_length(self):
        panel = self.open_panel()
        panel.item.setCurrentText("Dowel pin")
        panel.size.setCurrentText("1/4 in")
        settle()
        self.assertAlmostEqual(float(panel.length.property("rawValue")), 0.75 * 25.4, places=6)
        panel.size.setCurrentText("6 mm")
        settle()
        self.assertAlmostEqual(float(panel.length.property("rawValue")), 20, places=6)
        panel.length.setProperty("rawValue", 12.0)
        panel.size.setCurrentText("8 mm")
        settle()
        self.assertAlmostEqual(float(panel.length.property("rawValue")), 12, places=6, msg="the user's length kept")

    def test_save_to_library_and_back(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        original = service.folder
        service.folder = lambda: folder
        self.addCleanup(setattr, service, "folder", original)
        FreeCADGui.Selection.addSelection(self.other)
        settle()
        self.assertTrue(FreeCADGui.Command.get("Studio_SaveToLibrary").isActive())
        FreeCADGui.runCommand("Studio_SaveToLibrary", 0)
        settle()
        FreeCADGui.Selection.clearSelection()
        panel = self.open_panel()
        panel.item.setCurrentText(library.OWN)
        self.assertEqual([panel.size.itemText(n) for n in range(panel.size.count())], [self.other.Label])
        made = panel.insert()
        self.assertEqual(len(made), 1)


if __name__ == "__main__":
    unittest.main()
