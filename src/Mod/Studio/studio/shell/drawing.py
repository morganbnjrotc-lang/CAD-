# SPDX-License-Identifier: LGPL-2.1-or-later
"""Create Drawing in the app (PLAN 7, docs/adr/0045; studio.services.drawing).

Insert › Drawing on a part or an assembly (picked, or everything in view): a sheet opens with its views laid out, its
sizes on (all a shop needs for one part, the overall ones for several) and its title block filled in. The panel picks
the sheet, how many sizes go on and how their numbers are written, and saves a PDF.
A sheet metal part gets a second button, Draw Its Flat Pattern: a sheet of its own to cut and bend from.
OK keeps the drawing as one step to undo, Cancel takes it away. With a drawing open, or picked in the model tree, the
same button opens its panel again. While a drawing is in front the toolbar has Update Drawing, for when the part has
changed, and that panel (Sheet and Sizes).
"""

import json
import os

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.services import drawing as service
from studio.services import drawing_layout as layout
from studio.services import flat_drawing, flat_pattern
from studio.services import icons as icon_service
from studio.services.drawing_numbers import BEST, TWO, USUAL, Numbers
from studio.services.settings import Setting, Settings
from studio.shell import front

SHEET = Setting("Drawing/Sheet", "")  # none picked yet: Letter or A4, by the units
WORDS = {True: Setting("Drawing/WordsInches", ""), False: Setting("Drawing/WordsMillimeters", "")}
KEPT = ("DrawnBy", "Tolerances", "Angles", "Standard")  # the title block's words their next drawing has too
SIZES = (("None", "No sizes"), ("Basic", "Overall sizes"),
         ("Thorough", "Everything to make it"))
NUMBERS = {True: ((USUAL, "Three decimals: .125"), (TWO, "Two decimals: .12"), (BEST, "Best fit: .125 [1/8]")),
           False: ((USUAL, "Up to two decimals: 12.7"), (BEST, "Best fit: 12.7 [1/2]"))}
NUMBERS_TIP = {
    True: "Three decimals: what a shop expects. Two decimals: as many drafting classes ask; the title block's looser .XX "
          "tolerance goes for them. Best fit: three, and after a size that is close to a fraction or to a whole or "
          "half millimeter, that in brackets, where there is room",
    False: "Best fit: a size that is close to a fraction of an inch has that after it in brackets, where there is room"}
_panel = None


def current_panel():
    """The open Drawing panel, or None; one whose dialog was closed some other way is dropped here."""
    global _panel
    if _panel is not None and not _panel.open():
        _panel = None
    return _panel


def _shown_drawing():
    """The drawing picked, or the one whose sheet is in front; else None."""
    for pick in FreeCADGui.Selection.getSelection():
        if service.is_drawing(pick):
            return pick
    return front.drawing()


def update():
    """Update Drawing, on the toolbar while a drawing is in front: laid out again, as one step to undo."""
    page = front.drawing()
    if page is None or current_panel() is not None:
        return
    doc = page.Document
    doc.openTransaction("Update Drawing")
    try:
        service.lay_out(page)
        doc.recompute()
    except Exception as e:  # noqa: BLE001 (as it was, whatever it is)
        doc.abortTransaction()
        if not isinstance(e, ValueError):  # its part is gone
            raise
        QtWidgets.QMessageBox.information(FreeCADGui.getMainWindow(), "Update Drawing", str(e))
        return
    doc.commitTransaction()


def _whole_part(obj):
    """What a pick in it stands for: the part it is in."""
    body = obj if obj.TypeId == "PartDesign::Body" else obj.getParentGeoFeatureGroup()
    return body if body is not None and body.TypeId == "PartDesign::Body" else obj


def sources():
    """What to draw: the parts picked, or everything in view."""
    doc = FreeCAD.ActiveDocument
    if doc is None:
        return []
    found = []
    for pick in FreeCADGui.Selection.getSelection():
        part = _whole_part(pick)
        if part not in found and _drawable(part):
            found.append(part)
    return found or [o for o in doc.RootObjects if getattr(o, "Visibility", False) and _drawable(o)]


def _drawable(obj):
    if not (obj.isDerivedFrom("Part::Feature") or obj.isDerivedFrom("App::Part") or obj.isDerivedFrom("App::Link")):
        return False
    try:
        return service.shape_of(obj) is not None
    except Exception:  # noqa: BLE001 (nothing in it, or a link to a file that is gone)
        return False


def _is_one_part(there):
    return len(there) == 1 and len(service.shape_of(there[0]).Solids) == 1


def can_start():
    return current_panel() is None and FreeCAD.ActiveDocument is not None and not FreeCADGui.Control.activeDialog()


def _in_inches():
    from studio.shell import units

    current = units.current()
    return current is not None and current.units == "inches"


def start():
    if not can_start():
        return None
    page = _shown_drawing()
    if page is None:
        flat = next((pick for pick in FreeCADGui.Selection.getSelection() if flat_pattern.is_flat_pattern(pick)), None)
        if flat is not None:
            return start_flat(flat)
        there = sources()
        if not there:
            QtWidgets.QMessageBox.information(FreeCADGui.getMainWindow(), "Drawing",
                                              "There is nothing to draw yet: make a part first.")
            return None
        panel = DrawingPanel(there)
    else:
        panel = DrawingPanel(page=page)
    FreeCADGui.Control.showDialog(panel)
    return panel


def start_flat(source):
    """A drawing of `source`'s flat pattern: a sheet metal part, or its flat pattern in the design."""
    try:
        panel = DrawingPanel([source], flat=True)
    except ValueError as e:
        QtWidgets.QMessageBox.information(FreeCADGui.getMainWindow(), "Drawing", str(e))
        return None
    FreeCADGui.Control.showDialog(panel)
    return panel


def _their_words(settings, inches):
    try:
        return {name: str(text) for name, text in json.loads(settings.get(WORDS[inches])).items() if name in KEPT}
    except (ValueError, AttributeError):  # none yet
        return {}


class DrawingPanel:
    def __init__(self, there=(), page=None, flat=False):
        """A new drawing of `there`, of its flat pattern (`flat`), or the one on `page`."""
        global _panel
        _panel = self
        self.new = page is None
        self.settings = Settings()
        self.doc = there[0].Document if self.new else page.Document
        self.doc_name = self.doc.Name
        self.doc.openTransaction("Drawing" if self.new else "Edit Drawing")
        FreeCADGui.Selection.clearSelection()
        if self.new:
            inches = _in_inches()
            sheet = self.settings.get(SHEET)
            if sheet not in layout.SHEETS:
                sheet = "Letter" if inches else "A4"
            words = _their_words(self.settings, inches)
            if flat:
                page = self._make_flat(there[0], sheet, inches, words)
            else:
                page = service.make(there, sheet=sheet, inches=inches, words=words,
                                    sizes="Thorough" if _is_one_part(there) else "Basic")
            self.doc.recompute()
        self.page = page
        page.ViewObject.show()
        self.form = self._build()
        self._say()

    def _make_flat(self, source, sheet, inches, words):
        global _panel
        try:
            page = flat_drawing.make(source, sheet=sheet, inches=inches, words=words)
        except ValueError:
            self.doc.abortTransaction()
            _panel = None
            raise
        from studio.shell.flat_pattern import FlatPatternView

        for obj in page.MadeWith:
            if flat_pattern.is_flat_pattern(obj):
                FlatPatternView(obj.ViewObject)
            obj.ViewObject.ShowInTree = False  # they come and go with the drawing
        return page

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        form = QtWidgets.QWidget()
        form.setObjectName("StudioDrawingPanel")
        form.setWindowTitle("Drawing")
        form.setWindowIcon(QtGui.QIcon(icon_service.icon_path("drawing")))
        rows = QtWidgets.QFormLayout(form)
        self.what = QtWidgets.QLabel(objectName="drawingWhat", wordWrap=True)
        rows.addRow(self.what)
        self.sheet = QtWidgets.QComboBox(objectName="drawingSheet")
        for sheet in layout.SHEETS.values():
            self.sheet.addItem(sheet.said, sheet.name)
        self.sheet.setToolTip("The paper. Letter and A4 fit a home printer")
        self.sheet.setCurrentIndex(self.sheet.findData(self.page.SheetSize))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        rows.addRow("Sheet", self.sheet)
        self.sizes = QtWidgets.QComboBox(objectName="drawingSizes")
        for level, said in SIZES:
            self.sizes.addItem(said, level)
        self.sizes.setToolTip("Overall sizes: how long, deep and high it is. Everything to make it: its holes "
                              "and where they are, rounded corners, steps and pockets too")
        self.sizes.setCurrentIndex(self.sizes.findData(self.page.Sizes))
        self.sizes.currentIndexChanged.connect(self._sizes_changed)
        rows.addRow("Sizes", self.sizes)
        self.numbers = QtWidgets.QComboBox(objectName="drawingNumbers")
        for kind, said in NUMBERS[self.page.Inches]:
            self.numbers.addItem(said, kind)
        self.numbers.setToolTip(NUMBERS_TIP[self.page.Inches])
        self.numbers.setCurrentIndex(self.numbers.findData(Numbers.of(self.page).kind))
        self.numbers.currentIndexChanged.connect(self._numbers_changed)
        rows.addRow("Numbers", self.numbers)
        self.fit_button = QtWidgets.QPushButton("Update Drawing", objectName="drawingFit")
        self.fit_button.setToolTip("Measures the part again and fits the views to the sheet at the largest scale that will "
                                   "go, after the part has changed or views were moved. It is on the toolbar, too, while "
                                   "a drawing is in front")
        self.fit_button.clicked.connect(self.lay_out)
        rows.addRow(self.fit_button)
        self.flat_button = QtWidgets.QPushButton("Draw Its Flat Pattern", objectName="drawingFlat")
        self.flat_button.setToolTip("Keeps this drawing and makes another: the metal laid flat to cut, with a line where "
                                    "each bend goes and which way it bends")
        self.flat_button.clicked.connect(self.draw_flat)
        self.flat_button.setVisible(self._bends())
        rows.addRow(self.flat_button)
        self.save_button = QtWidgets.QPushButton("Save PDF…", objectName="drawingSave")
        self.save_button.setToolTip("A file to print or send, at true size")
        self.save_button.clicked.connect(self.ask_and_save)
        rows.addRow(self.save_button)
        self.note = QtWidgets.QLabel(objectName="drawingNote", wordWrap=True)
        rows.addRow(self.note)
        return form

    def _say(self):
        self.numbers.setEnabled(self.page.Sizes != "None" or service.is_flat(self.page))  # else there are none
        scale = next(iter(service.views(self.page).values())).Scale
        size = "full size" if scale == 1 else f"{round(scale)} times its size" if scale > 1 \
            else f"1/{round(1 / scale)} of its size"
        left = self.page.SizesLeftOut
        missing = f" <b>{left} size{'s aren' if left > 1 else ' isn'}’t on it:</b> try a larger sheet, or add " \
                  f"{'them' if left > 1 else 'it'} by hand." if left else ""
        if getattr(self.page, "Plain", ()):
            missing += " No room for every fraction or mm size in brackets: a larger sheet has more."
        changed = "<b>The part has changed</b> since this was drawn: some sizes may be missing or wrong. Press Update " \
                  "Drawing.<br><br>" if service.out_of_date(self.page) else ""
        self.what.setText(f"{changed}<b>{self.page.Label}</b>: drawn at {layout.said(scale)}, {size}. Click a word in the title "
                          f"block to change it. The tolerances there, how far off a size may be, go for every size "
                          f"on the sheet; yours are on your next drawing too.{missing}")

    def _bends(self):
        """Whether it draws one sheet metal part with a bend in it, folded."""
        there = self.page.DrawingOf
        return not service.is_flat(self.page) and len(there) == 1 and flat_drawing.can(there[0])

    # -- changes -----------------------------------------------------------------------------------------------

    def _sheet_changed(self, *_):
        name = self.sheet.currentData()
        self.settings.set(SHEET, name)
        service.lay_out(self.page, sheet=name)
        self._done()

    def _sizes_changed(self, *_):
        service.set_sizes(self.page, self.sizes.currentData())
        self._done()

    def _numbers_changed(self, *_):
        service.set_numbers(self.page, self.numbers.currentData())
        self._done()

    def lay_out(self):
        service.lay_out(self.page)
        self._done()

    def draw_flat(self):
        """This drawing kept, and one of the flat pattern started."""
        source = self.page.DrawingOf[0]
        self.accept()
        QtCore.QTimer.singleShot(0, lambda: start_flat(source))

    def _done(self):
        self.doc.recompute()
        self._say()

    def ask_and_save(self):
        folder = os.path.dirname(self.doc.FileName) if self.doc.FileName else ""
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            FreeCADGui.getMainWindow(), "Save the drawing", os.path.join(folder, f"{self.page.Label}.pdf"),
            "PDF (*.pdf)")
        if path:
            self.save(path)

    def save(self, path):
        import TechDrawGui

        before = os.path.getmtime(path) if os.path.exists(path) else None
        try:
            TechDrawGui.exportPageAsPdf(self.page, path)
        except Exception as e:  # noqa: BLE001 (TechDraw's own error)
            self.note.setText(f"It couldn't be saved there: {e}")
            return
        saved = os.path.exists(path) and os.path.getmtime(path) != before
        self.note.setText(f"Saved {os.path.basename(path)}. Print it at 100 % (“actual size”) for a true scale." if saved
                          else "It couldn't be saved there. Is that file open in another program?")

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        self.doc.recompute()
        said, usual = self.page.Template.EditableTexts, service.usual(self.page.Inches)
        theirs = {name: said[name] for name in KEPT if said.get(name, usual[name]) != usual[name]}
        self.settings.set(WORDS[self.page.Inches], json.dumps(theirs) if theirs else "")
        self.doc.commitTransaction()
        self._close()
        return True

    def reject(self):
        name = self.page.Name
        self.doc.abortTransaction()
        left = self.doc.getObject(name)
        if self.new and left is not None:  # a word changed in the title block kept what was made up to then
            self.doc.openTransaction("Cancel Drawing")
            service.remove(left)
            self.doc.commitTransaction()
        self.doc.recompute()
        self._close()
        return True

    def open(self):
        """Whether its dialog is still up, on a design still open."""
        return self.doc_name in FreeCAD.listDocuments() and bool(FreeCADGui.Control.activeDialog())

    def _close(self):
        global _panel
        if _panel is self:
            _panel = None
        FreeCADGui.Control.closeDialog()
