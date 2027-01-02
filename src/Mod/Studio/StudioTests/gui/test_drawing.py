# SPDX-License-Identifier: LGPL-2.1-or-later
"""Create Drawing in the app (PLAN 7, docs/adr/0045; studio.shell.drawing)."""

import math
import os
import re
import tempfile
import time

import FreeCAD
import FreeCADGui
import Part

from StudioTests.gui.sketch_input import settle
from StudioTests.gui.test_sheet_metal import INCH, _Plate
from studio.services import drawing, drawing_layout, flange
from studio.services.settings import Settings
from studio.shell import drawing as shell
from studio.shell import window


class DrawingTool(_Plate):
    def setUp(self):
        super().setUp()
        self.body.Label = "Bracket"
        for setting in (shell.SHEET, *shell.WORDS.values()):
            self.addCleanup(Settings().set, setting, Settings().get(setting))
            Settings().reset(setting)

    def close(self):
        if shell.current_panel() is not None:
            shell.current_panel().reject()
            settle(50)
        super().close()

    def start(self):
        FreeCADGui.runCommand("Studio_Drawing", 0)
        panel = shell.current_panel()
        self.assertIsNotNone(panel, "no Drawing panel")
        end = time.perf_counter() + 5
        while not panel.form.isVisible() and time.perf_counter() < end:
            settle(20)
        settle(300)
        return panel

    def front_window(self):
        return FreeCADGui.getMainWindow().centralWidget().activeSubWindow().windowTitle().replace("[*]", "")

    def test_one_click(self):
        panel = self.start()
        page = panel.page
        self.assertEqual(self.front_window(), "Bracket drawing", "its sheet isn't in front")
        self.assertEqual(page.SheetSize, "Letter")
        self.assertEqual(sorted(round(d.getRawValue() / INCH, 3) for d in drawing.sizes(page)), [0.125, 2, 3])
        self.assertIn("2:1, 2 times its size", panel.what.text())
        for view in drawing.views(page).values():
            self.assertTrue(view.getVisibleEdges(), view.Label)
        panel.accept()
        settle(200)
        self.doc.undo()
        self.assertFalse([o for o in self.doc.Objects if o.Name.startswith(("Drawing", "Views", "Sheet", "Dim"))],
                         "one step to undo")

    def test_a_view_changed_while_it_is_being_drawn(self):
        """FreeCAD drew it as it was before and called it up to date, its sizes wrong (docs/CORE_PATCHES.md)."""
        page = drawing.make([self.body], sizes="Basic")
        for scale in (0.5, 3.0, 1.0):
            page.InLine.Scale = scale
            self.doc.recompute()
        self.plate.Width = 1.5 * INCH
        self.doc.recompute()
        settle(1500)
        for name, view in drawing.views(page).items():
            if name != "Picture":
                box = Part.makeCompound(view.getVisibleEdges(True)).BoundBox
                self.assertAlmostEqual(box.XLength, (1.5 if name == "Right" else 3) * INCH, 3, name)
        self.assertEqual(sorted(round(d.getRawValue() / INCH, 3) for d in drawing.sizes(page)), [0.125, 1.5, 3])

    def test_cancel_takes_it_away(self):
        before = len(self.doc.Objects)
        self.start().reject()
        settle(300)
        self.assertEqual(len(self.doc.Objects), before)

    def test_sheet_and_sizes(self):
        panel = self.start()
        panel.sheet.setCurrentIndex(panel.sheet.findData("Tabloid"))
        settle(300)
        self.assertAlmostEqual(panel.page.PageWidth, 431.8)
        panel.sizes.setCurrentIndex(0)
        settle(300)
        self.assertEqual(drawing.sizes(panel.page), [])
        panel.accept()
        settle(200)
        panel = self.start()
        self.assertFalse(panel.new, "the drawing in front gets its panel again")
        self.assertEqual(panel.sheet.currentData(), "Tabloid")

    def test_how_numbers_are_written(self):
        """PLAN 7.7: three decimals until someone says otherwise, on the next drawing too."""
        panel = self.start()
        self.assertEqual([panel.numbers.itemText(n) for n in range(panel.numbers.count())],
                         ["Three decimals: .125", "Two decimals: .12", "Best fit: .125 [1/8]"])
        said = lambda: {d.getText(True) for d in drawing.sizes(panel.page)}  # noqa: E731
        self.assertEqual(panel.numbers.currentIndex(), 0)
        self.assertEqual(said(), {"3.000", "2.000", ".125"})
        for n, expected in ((1, {"3.00", "2.00", ".12"}), (2, {"3.000", "2.000", ".125\n[1/8]"})):
            panel.numbers.setCurrentIndex(n)
            settle(300)
            self.assertEqual(said(), expected)
        panel.sizes.setCurrentIndex(0)
        self.assertFalse(panel.numbers.isEnabled(), "no sizes, no numbers")
        panel.sizes.setCurrentIndex(1)
        self.assertTrue(panel.numbers.isEnabled())
        panel.accept()
        settle(200)
        panel = self.start()
        self.assertEqual(panel.numbers.currentData(), "BestFit", "the drawing in front gets its panel again")
        panel.accept()
        settle(200)
        FreeCADGui.getMainWindow().centralWidget().activeSubWindow().close()
        settle(200)
        FreeCADGui.Selection.addSelection(self.body)
        panel = self.start()
        self.assertTrue(panel.new)
        self.assertEqual(panel.numbers.currentData(), "Usual", "a new one starts as ever")

    def test_a_number_on_two_lines(self):
        """Beside a view what it is close to is under it: as large as the layout has it, its line and arrows off it."""
        self.plate.Height = 1.5 * INCH
        self.doc.recompute()
        page = drawing.make([self.body], sizes="Basic", numbers="BestFit")
        self.doc.recompute()
        page.ViewObject.show()
        settle(1000)
        size = next(d for d in drawing.sizes(page) if d.Label == "High")
        self.assertEqual(size.getText(True), "1.500\n[1 1/2]")
        line = [sorted((p[1], q[1])) for p, q in self.lines_drawn(page)
                if max(abs(p[0] - size.X.Value), abs(q[0] - size.X.Value)) < 0.05]
        half = 0.75 * INCH * size.References2D[0][0].Scale
        below, above = max(y for _, y in line if y < 0), min(y for y, _ in line if y > 0)
        self.assertAlmostEqual(max(y for _, y in line), half, delta=0.1, msg=f"its arrows are at its ends: {line}")
        self.assertAlmostEqual(above, -below, delta=0.5)
        self.assertGreater(above - below, drawing_layout.LINE + 3, "through its words")
        self.assertLess(above - below, drawing_layout.high("a\nb") + 2)

    def test_thorough_sizes(self):
        """PLAN 7.3: they name what is drawn, which FreeCAD finds in the background."""
        for x, y in ((1, 0.5), (2, 1.5)):
            hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
            hole.Radius, hole.Height, hole.Placement.Base = INCH / 8, 30, FreeCAD.Vector(x * INCH, y * INCH, -5)
        self.doc.recompute()
        panel = self.start()
        self.assertEqual(panel.sizes.currentData(), "Thorough", "what a shop needs, for one part")
        for sheet in ("Tabloid", "Letter"):  # laid out again, the views drawn again
            panel.sheet.setCurrentIndex(panel.sheet.findData(sheet))
        settle(1500)
        found = sorted(round(d.getRawValue() / INCH, 3) for d in drawing.sizes(panel.page))
        self.assertEqual(found, [0.125, 0.25, 0.5, 1, 1.5, 2, 2, 3])
        self.assertTrue(all(d.isValid() for d in drawing.sizes(panel.page)))
        self.assertNotIn("on it:", panel.what.text())

    def test_what_a_chamfer_and_a_pocket_say(self):
        """PLAN 7.6: notes with a leader, there and gone with the rest of the drawing."""
        pocket = self.body.newObject("PartDesign::SubtractiveBox", "Pocket")
        pocket.Length, pocket.Width, pocket.Height = INCH, INCH / 2, INCH
        pocket.Placement.Base = FreeCAD.Vector(INCH / 2, INCH / 2, INCH / 16)
        self.doc.recompute()
        chamfer = self.body.newObject("PartDesign::Chamfer", "Chamfer")
        edge = next(n for n, e in enumerate(pocket.Shape.Edges, 1) if e.BoundBox.ZMin > 3 and e.BoundBox.XMin > 76)
        chamfer.Base, chamfer.Size = (pocket, [f"Edge{edge}"]), INCH / 32
        self.doc.recompute()
        self.assertTrue(chamfer.isValid(), chamfer.getStatusString())
        panel = self.start()
        settle(1000)
        notes = drawing.remarks(panel.page)
        self.assertEqual(sorted(note.Text for note in notes), [".031 X 45°", "↧.062"])
        said = self.exported(panel.page)
        for words in ("45°", "↧"):
            self.assertIn(words, said, "not drawn")
        panel.accept()
        settle(200)
        self.doc.undo()
        self.assertFalse([o.Name for o in self.doc.Objects if o.Name.startswith(("Drawing", "Note", "Dim"))])
        self.doc.redo()
        settle(500)
        page = next(o for o in self.doc.Objects if drawing.is_drawing(o))
        self.assertEqual(len(drawing.remarks(page)), 2)
        drawing.remove(page)
        self.assertFalse([o.Name for o in self.doc.Objects if o.Name.startswith(("Drawing", "Note", "Dim"))])

    def test_one_change_right_after_another(self):
        """A view drawn again while its last lines and faces are still being found in the background."""
        hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height, hole.Placement.Base = 2, 30, FreeCAD.Vector(INCH, INCH, -5)
        self.doc.recompute()
        panel = self.start()
        for wait in (0, 20, 60):
            for sheet, sizes in (("Tabloid", "None"), ("Letter", "Thorough")):
                panel.sheet.setCurrentIndex(panel.sheet.findData(sheet))
                settle(wait)
                panel.sizes.setCurrentIndex(panel.sizes.findData(sizes))
                settle(wait)
        settle(1000)
        self.assertTrue(all(d.isValid() for d in drawing.sizes(panel.page)))
        self.assertEqual(sum(d.Type == "Diameter" for d in drawing.sizes(panel.page)), 1)

    def test_the_design_closed_with_its_drawing_open(self):
        """The buttons' refresh asked the sheet's window about a design that was gone, and FreeCAD crashed
        (docs/CORE_PATCHES.md). The run fails on FreeCAD's own crash message."""
        self.start().accept()
        settle(300)
        self.assertEqual(self.front_window(), "Bracket drawing")
        name = self.doc.Name
        FreeCAD.closeDocument(name)
        settle(800)
        self.assertNotIn(name, FreeCAD.listDocuments())
        self.doc = FreeCAD.newDocument(name)  # for the clean-up

    def test_the_title_block_changed_while_the_panel_is_open(self):
        """FreeCAD's box for a title block's word opens and closes an undo step of its own (TemplateTextField.cpp)."""
        for keep in (True, False):
            with self.subTest(keep=keep):
                panel = self.start()
                page = panel.page
                name, before = page.Name, page.Template.EditableTexts["DrawnBy"]
                FreeCAD.setActiveTransaction("Edit field DrawnBy")
                texts = dict(page.Template.EditableTexts)
                texts["DrawnBy"] = "A shop"
                page.Template.EditableTexts = texts
                FreeCAD.closeActiveTransaction(not keep)
                settle(200)
                self.assertIsNotNone(self.doc.getObject(name), "the drawing went with the word")
                self.assertEqual(page.Template.EditableTexts["DrawnBy"], "A shop" if keep else before)
                panel.reject()
                settle(200)
                self.assertIsNone(self.doc.getObject(name), "Cancel left the drawing")

    def test_their_words_are_on_the_next_one(self):
        """Who draws and the tolerances they work to, said once; what is this part's own is not carried over."""
        panel = self.start()
        texts = dict(panel.page.Template.EditableTexts)
        texts.update(DrawnBy="Sam", Tolerances="TOLERANCES: .XXX ±.010", Angles="", DrawingNo="100")
        panel.page.Template.EditableTexts = texts
        panel.accept()
        settle(200)
        FreeCADGui.Selection.addSelection(self.body)
        panel = shell.DrawingPanel([self.body])
        said = panel.page.Template.EditableTexts
        FreeCADGui.Control.showDialog(panel)
        settle(200)
        self.assertEqual([said[name] for name in ("DrawnBy", "Tolerances", "Angles", "DrawingNo", "Units")],
                         ["Sam", "TOLERANCES: .XXX ±.010", "", "", "DIMENSIONS ARE IN INCHES"])

    def test_as_asme_has_it(self):
        """Every number level, its center lines under the mouse's way to the view, not in it (PLAN 7.5)."""
        hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height, hole.Placement.Base = INCH / 8, 30, FreeCAD.Vector(INCH, INCH, -5)
        self.doc.recompute()
        page = self.start().page
        styles = {(d.Type == "Diameter", d.ViewObject.StandardAndStyle) for d in drawing.sizes(page)}
        self.assertEqual(styles, {(True, "ASME Referencing"), (False, "ASME Inlined")})
        self.assertEqual({d.getText(True) for d in drawing.sizes(page)},
                         {"3.000", "2.000", ".125", "1.000", "⌀.250 THRU"})
        self.assertTrue(page.Marks)
        for size in drawing.sizes(page):
            if size.Type in ("DistanceX", "DistanceY"):  # FreeCAD pulled numbers moved off each other back to the middle
                along = size.X.Value if size.Type == "DistanceX" else size.Y.Value
                ends = [v.Point[size.Type == "DistanceY"] for v in map(size.References2D[0][0].getVertexBySelection,
                        size.References2D[0][1])] if len(size.References2D[0][1]) == 2 else ()
                if ends and abs(along - sum(ends) / 2 * size.References2D[0][0].Scale) > 0.1:
                    self.assertFalse(size.ViewObject.AllowSnap, size.getText(True))
        self.assertTrue(all(mark.ViewObject.ClickThrough for mark in page.Marks))

    def test_the_part_changed_since(self):
        """A new hole no size is for: the sheet says so above its frame, and its panel, until it is laid out again."""
        page = self.start().page
        shell.current_panel().accept()
        settle(200)
        hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height, hole.Placement.Base = INCH / 8, 30, FreeCAD.Vector(INCH, INCH, -5)
        self.doc.recompute()
        settle(300)
        self.assertIn("CLICK UPDATE DRAWING", page.Notes.Sign.Symbol)
        self.assertTrue(page.Notes.Sign.ViewObject.ClickThrough)
        panel = self.start()
        self.assertFalse(panel.new)
        self.assertIn("The part has changed", panel.what.text())
        panel.fit_button.click()
        settle(500)
        self.assertNotIn("The part has changed", panel.what.text())
        self.assertNotIn("CLICK UPDATE DRAWING", page.Notes.Sign.Symbol)
        self.assertIn("⌀.250 THRU", [d.getText(True) for d in drawing.sizes(page)])

    def on_the_toolbar(self):
        settle(600)  # it looks which window is in front every so often
        return [action.text() for action in window.current().tools.actions()]

    def test_update_drawing_on_the_toolbar(self):
        """Theirs (2027-01-02): one click there, and only there while a drawing is in front."""
        self.assertNotIn("Update Drawing", self.on_the_toolbar())
        page = self.start().page
        self.assertEqual(self.on_the_toolbar()[:2], ["Finish", "Cancel"], "its panel is open")
        shell.current_panel().accept()
        self.assertEqual(self.on_the_toolbar(), ["Update Drawing", "Sheet and Sizes", "Search"])
        hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height, hole.Placement.Base = INCH / 8, 30, FreeCAD.Vector(INCH, INCH, -5)
        self.doc.recompute()
        self.assertTrue(drawing.out_of_date(page))
        update = window.current().tools.actions()[0]
        self.assertTrue(update.isEnabled())
        update.trigger()
        settle(800)
        self.assertIsNone(shell.current_panel(), "no panel, it is done")
        self.assertFalse(drawing.out_of_date(page))
        self.assertIn("⌀.250 THRU", [d.getText(True) for d in drawing.sizes(page)])
        self.doc.undo()
        settle(300)
        page = next(o for o in self.doc.Objects if drawing.is_drawing(o))
        self.assertNotIn("⌀.250 THRU", [d.getText(True) for d in drawing.sizes(page)], "one step to undo")
        FreeCADGui.Selection.addSelection(self.body, "Edge1")
        self.assertEqual(self.on_the_toolbar()[0], "Update Drawing")
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.getMainWindow().centralWidget().activeSubWindow().close()
        self.assertNotIn("Update Drawing", self.on_the_toolbar())
        self.assertIn("New Sketch", self.on_the_toolbar())

    def test_what_has_no_room_for_its_fraction(self):
        """PLAN 7.7: the panel says so, and what helps."""
        panel = self.start()
        panel.numbers.setCurrentIndex(2)
        settle(300)
        self.assertEqual(list(panel.page.Plain), [])
        self.assertNotIn("larger sheet", panel.what.text())
        panel.page.Plain = ["Places"]
        panel._say()
        self.assertIn("No room for every fraction", panel.what.text())
        self.assertIn("larger sheet", panel.what.text())

    def bend_it(self):
        flange.make(self.body, self.plate, [self.edge(self.plate, 3, 1, 0.125)], length=INCH, radius=INCH / 8)
        self.doc.recompute()

    def test_its_flat_pattern(self):
        """PLAN 7.4: a sheet of its own from the first one's panel, each an undo step."""
        self.assertFalse(self.start().flat_button.isVisibleTo(shell.current_panel().form), "nothing bends")
        shell.current_panel().reject()
        settle(200)
        self.bend_it()
        self.start().flat_button.click()
        settle(1500)
        panel = shell.current_panel()
        self.assertIsNotNone(panel, "no panel for the flat pattern")
        page = panel.page
        self.assertEqual((page.Label, self.front_window()), ("Bracket flat pattern",) * 2)
        self.assertIn("UP 90° R.125", page.Labels.Symbol)
        self.assertTrue(page.FlatView.getHiddenEdges(), "no bend line")
        self.assertTrue(all(d.isValid() for d in drawing.sizes(page)))
        self.assertFalse(panel.flat_button.isVisibleTo(panel.form))
        panel.accept()
        settle(300)
        self.doc.undo()
        settle(300)
        there = [o.Label for o in self.doc.Objects if drawing.is_drawing(o)]
        self.assertEqual(there, ["Bracket drawing"])

    def test_a_flat_pattern_cancelled(self):
        self.bend_it()
        before = {o.Name for o in self.doc.Objects}
        panel = shell.start_flat(self.body)
        settle(500)
        panel.reject()
        settle(300)
        self.assertEqual({o.Name for o in self.doc.Objects}, before)

    def exported(self, page):
        import TechDrawGui

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "sheet.svg")
            TechDrawGui.exportPageAsSvg(page, path)
            with open(path, encoding="utf-8") as file:
                return file.read()

    def lines_drawn(self, page):
        """Every straight line on the sheet as it is exported, ((x, y), (x, y)): a view's from its middle, mm, y up."""
        said = re.findall(r'd="(M[^"]+)"', self.exported(page))
        found = []
        for a, b, c, d in re.findall(r"M(\S+),(\S+) L(\S+),(\S+) ", " ".join(said)):
            found.append(((float(a) / 10, -float(b) / 10), (float(c) / 10, -float(d) / 10)))
        return found

    def test_a_gap_where_a_size_leaves_the_part(self):
        """Its two lines start off the outline and run away from it, not over the part; with rounded corners too."""
        fillet = self.body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (self.plate, [f"Edge{n}" for n, e in enumerate(self.plate.Shape.Edges, 1)
                                    if abs(e.tangentAt(e.FirstParameter).z) > .99])
        fillet.Radius = 0.25 * INCH
        self.doc.recompute()
        self.assertTrue(fillet.isValid(), fillet.getStatusString())
        page = drawing.make([self.body], sizes="Basic")
        page.ViewObject.show()
        settle(1500)
        drawn = self.lines_drawn(page)
        self.assertEqual(len(drawing.sizes(page)), 3)
        for size in drawing.sizes(page):
            view = size.References2D[0][0]
            box = Part.makeCompound(view.getVisibleEdges(True)).BoundBox
            across = size.Type == "DistanceX"
            half, out = (box.XLength / 2, box.YLength / 2) if across else (box.YLength / 2, box.XLength / 2)
            where = size.Y.Value if across else size.X.Value
            side = math.copysign(1, where)
            lines = [line if across else tuple(p[::-1] for p in line) for line in drawn]
            starts = [side * a[1] for a, b in lines if abs(a[0] - b[0]) < .01 and abs(abs(a[0]) - half) < .05
                      and abs(where) + 1 < side * b[1] < abs(where) + 5]  # a little past its line
            with self.subTest(size=size.Label):
                self.assertEqual(len(starts), 2, lines)
                for start in starts:
                    self.assertGreater(start, out + 1, "no gap at the part")

    def test_center_lines_are_over_the_part_in_a_saved_drawing_too(self):
        """A part's faces are painted white: opened again, they were painted over its center lines, but in the holes."""
        hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height, hole.Placement.Base = INCH / 4, 30, FreeCAD.Vector(INCH, INCH, -5)
        self.doc.recompute()
        drawing.make([self.body], sizes="Basic")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for before in (False, True):  # as it is made now, as it was saved before this
            page = next(o for o in self.doc.Objects if drawing.is_drawing(o))
            for mark in page.Marks if before else ():
                mark.ViewObject.StackOrder = 0
            path = os.path.join(folder.name, f"saved{before}.FCStd")
            self.doc.saveAs(path)
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.openDocument(path)
            settle(300)
            self.assertFalse(FreeCADGui.getDocument(self.doc.Name).Modified, "opened, and asks to be saved")
            page = next(o for o in self.doc.Objects if drawing.is_drawing(o))
            page.ViewObject.show()
            settle(1500)
            painted = []  # in turn: a view's faces, center lines
            for group in re.findall(r"<g fill=[^>]*>", self.exported(page)):
                at = re.search(r'transform="matrix\(1,0,0,1,(\S+),(\S+)\)"', group)
                face = 'fill="#ffffff"' in group and at and next((name for name, view in drawing.views(page).items() if math.dist(
                    (float(at[1]) / 10, 215.9 - float(at[2]) / 10), drawing.center(view)) < 0.01), None)
                if face or 'stroke-width="0.25"' in group and "transform" in group:
                    painted.append(face or "center lines")
            with self.subTest(before=before):
                self.assertEqual(painted.count("center lines"), 3, painted)
                for name in ("Front", "Top", "Right"):
                    last = len(painted) - 1 - painted[::-1].index(name)
                    self.assertEqual(painted[last + 1:last + 2], ["center lines"], f"under the {name} view: {painted}")

    def test_a_pdf(self):
        panel = self.start()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "bracket.pdf")
            panel.save(path)
            with open(path, "rb") as file:
                self.assertEqual(file.read(4), b"%PDF")
        self.assertIn("Saved bracket.pdf", panel.note.text())
