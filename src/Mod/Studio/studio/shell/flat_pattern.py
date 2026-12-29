# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat Pattern in the app (PLAN 6, docs/adr/0044; studio.services.unfold and flat_pattern).

Sheet Metal › Flat Pattern on a part (picked, the active one, or the design's only one): the part opens out flat in the
view, every bend at once, and the panel says how big a piece of metal it takes. The slider folds and unfolds it by
hand; the K factor is under it for a shop that gives its own. Save DXF writes the file a laser shop cuts from, in the
design's units; Add to Design keeps the flat piece beside the part, following it. Close leaves the design as it was.
"""

import os
import time

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.services import flat_dxf, flat_pattern
from studio.services import icons as icon_service
from studio.services import metals

SHOWN = "StudioUnfolding"
SECONDS = 1.4
STEPS = 200
METAL = (0.62, 0.68, 0.76)
UP, DOWN = (0.05, 0.4, 0.95), (0.85, 0.2, 0.1)  # a bend's line, as the DXF's layers are
RIM = (0.15, 0.17, 0.2)
_panel = None


def current_panel():
    return _panel


def _bodies(doc):
    return [obj for obj in doc.Objects if obj.TypeId == "PartDesign::Body"]


def target():
    """The part to lay flat: the one picked, the active one, or the design's only one; else None."""
    doc = FreeCAD.ActiveDocument
    if doc is None or FreeCADGui.ActiveDocument is None:
        return None
    for pick in FreeCADGui.Selection.getSelection():
        body = pick.getParentGeoFeatureGroup()
        obj = body if body is not None and body.TypeId == "PartDesign::Body" else pick
        if hasattr(obj, "Shape") and not flat_pattern.is_flat_pattern(obj) and obj.Shape.Solids:
            return obj
    view = FreeCADGui.ActiveDocument.ActiveView
    active = view.getActiveObject("pdbody") if hasattr(view, "getActiveObject") else None
    if active is not None:
        return active
    bodies = _bodies(doc)
    return bodies[0] if len(bodies) == 1 else None


def can_start():
    return _panel is None and not FreeCADGui.Control.activeDialog() and target() is not None


def start():
    source = target()
    if source is None:
        return None
    try:
        sheet = flat_pattern.sheet(source, metals.k_for(source))
    except ValueError as e:
        QtWidgets.QMessageBox.information(FreeCADGui.getMainWindow(), "Flat Pattern", f"{e}\n\n"
                                          "It works on one thickness of metal, flat but for plain round bends.")
        return None
    panel = Panel(source, sheet)
    dialog = FreeCADGui.Control.showDialog(panel)
    if dialog is not None:
        dialog.setAutoCloseOnDeletedDocument(True)
        dialog.setDocumentName(panel.doc.Name)
    panel.play()
    return panel


def _ease(x):
    return x * x * (3 - 2 * x)


def _legend(bends):
    """What the lines drawn on it mean."""
    said = []
    for up, color, name in ((True, UP, "blue"), (False, DOWN, "red")):
        count = sum(bend.up == up for bend in bends)
        if count:
            shade = "#" + "".join(f"{round(c * 255):02x}" for c in color)
            ink = f"<span style='color:{shade}'>▬</span>"
            way = "up" if up else "down"
            said.append(f"{ink} The {name} line is where it bends {way}." if count == 1
                        else f"{ink} The {name} lines are where it bends {way}.")
    return "<br>".join(said)


class _Drawing:
    """The sheet drawn partway flat in place of the part."""

    def __init__(self, source):
        from pivy import coin

        self.source = source
        self.view = FreeCADGui.getDocument(source.Document.Name).ActiveView
        self.was_shown = source.Visibility
        self.root = coin.SoSeparator()
        self.root.setName(SHOWN)
        place = source.getGlobalPlacement() if hasattr(source, "getGlobalPlacement") else source.Placement
        # the shape carries its own placement, the design's frame the rest
        frame = place.multiply(source.Shape.Placement.inverse())
        move = coin.SoTransform()
        move.translation = tuple(frame.Base)
        move.rotation = frame.Rotation.Q
        self.root.addChild(move)
        paint = coin.SoMaterial()
        paint.diffuseColor = METAL
        paint.specularColor = (0.25, 0.25, 0.25)
        paint.shininess = 0.4
        self.root.addChild(paint)
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.creaseAngle = 0.6
        self.root.addChild(hints)
        self.points = coin.SoCoordinate3()
        self.root.addChild(self.points)
        behind = coin.SoPolygonOffset()  # the lines on it show whole
        self.root.addChild(behind)
        self.faces = coin.SoIndexedFaceSet()
        self.root.addChild(self.faces)
        self.indexed = None
        lines = coin.SoSeparator()
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        lines.addChild(light)
        self.rim = coin.SoIndexedLineSet()
        for child in (self._pen(RIM, 1.5), self.rim, self._pen(None, 3)):
            lines.addChild(child)
        self.colors = coin.SoBaseColor()
        lines.addChild(self.colors)
        binding = coin.SoMaterialBinding()
        binding.value = coin.SoMaterialBinding.PER_FACE
        lines.addChild(binding)
        self.ends = coin.SoCoordinate3()
        lines.addChild(self.ends)
        self.bends = coin.SoLineSet()
        self.bends.numVertices.setNum(0)
        lines.addChild(self.bends)
        self.root.addChild(lines)
        self.view.getSceneGraph().addChild(self.root)
        source.Visibility = False

    @staticmethod
    def _pen(color, width):
        from pivy import coin

        pen = coin.SoGroup()
        style = coin.SoDrawStyle()
        style.lineWidth = width
        pen.addChild(style)
        if color is not None:
            paint = coin.SoBaseColor()
            paint.rgb = color
            pen.addChild(paint)
        return pen

    def show(self, sheet, part):
        points, triangles = sheet.skin(part)
        self.points.point.setValues(0, len(points), [tuple(p) for p in points])
        if self.indexed is not triangles and self.indexed != len(triangles):
            flat = [i for t in triangles for i in (*t, -1)]
            self.faces.coordIndex.setValues(0, len(flat), flat)
            self.indexed = len(triangles)
            rim = [i for pair in sheet.outline() for i in (*pair, -1)]
            self.rim.coordIndex.setValues(0, len(rim), rim)
        bends = sheet.bend_lines(part)
        self.ends.point.setValues(0, 2 * len(bends), [tuple(p) for line in bends for p in (line.start, line.end)])
        self.colors.rgb.setValues(0, len(bends), [UP if line.up else DOWN for line in bends])
        if self.bends.numVertices.getNum() != len(bends):
            self.bends.numVertices.setValues(0, len(bends), [2] * len(bends))

    def close(self):
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:  # noqa: BLE001 (the view closed)
            pass
        try:
            self.source.Visibility = self.was_shown
        except ReferenceError:  # it went with the design
            pass


class Panel:
    def __init__(self, source, sheet):
        global _panel
        _panel = self
        self.source, self.doc = source, source.Document
        self.sheet = sheet
        self.flat = None
        self._timer = QtCore.QTimer()
        self._timer.setTimerType(QtCore.Qt.PreciseTimer)
        self._timer.timeout.connect(self._next)
        self._from = self._to = self._began = 0.0
        self.form = self._build()
        self.drawing = _Drawing(source)
        self._lay_flat()
        self._draw(0.0)

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        form = QtWidgets.QWidget()
        form.setObjectName("StudioFlatPatternPanel")
        form.setWindowTitle("Flat Pattern")
        form.setWindowIcon(QtGui.QIcon(icon_service.icon_path("flat-pattern")))
        rows = QtWidgets.QVBoxLayout(form)
        self.what = QtWidgets.QLabel(objectName="flatWhat", wordWrap=True)
        rows.addWidget(self.what)
        self.legend = QtWidgets.QLabel(objectName="flatLegend", wordWrap=True)
        rows.addWidget(self.legend)
        self.problem = QtWidgets.QLabel(objectName="flatProblem", wordWrap=True)
        self.problem.setStyleSheet("color: #C0392B")
        rows.addWidget(self.problem)
        folding = QtWidgets.QHBoxLayout()
        folding.addWidget(QtWidgets.QLabel("Folded"))
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, objectName="flatSlider")
        self.slider.setRange(0, STEPS)
        self.slider.setToolTip("Drag to fold and unfold it")
        self.slider.valueChanged.connect(self._slid)
        folding.addWidget(self.slider, 1)
        folding.addWidget(QtWidgets.QLabel("Flat"))
        rows.addLayout(folding)
        self.play_button = QtWidgets.QPushButton("Fold", objectName="flatPlay")
        self.play_button.clicked.connect(self.play)
        rows.addWidget(self.play_button)
        fields = QtWidgets.QFormLayout()
        self.k = QtWidgets.QDoubleSpinBox(objectName="flatK")
        self.k.setRange(0.0, 1.0)
        self.k.setSingleStep(0.01)
        self.k.setDecimals(3)
        self.k.setValue(self.sheet.k)
        self.k.setToolTip("How much a bend uses up: how far through the metal the line that doesn't stretch is. "
                          "0.44 suits most steel and aluminum; your metal shop may give its own")
        self.k.valueChanged.connect(self._k_changed)
        fields.addRow("K factor", self.k)
        rows.addLayout(fields)
        self.save_button = QtWidgets.QPushButton("Save DXF…", objectName="flatSave")
        self.save_button.setToolTip("The file a laser, plasma or waterjet shop cuts from: the outline and holes, and "
                                    "the lines to bend on, each on its own layer")
        self.save_button.clicked.connect(self.ask_and_save)
        rows.addWidget(self.save_button)
        self.add_button = QtWidgets.QPushButton("Add to Design", objectName="flatAdd")
        self.add_button.setToolTip("Keeps the flat piece beside the part. It follows the part as that changes")
        self.add_button.clicked.connect(self.add)
        rows.addWidget(self.add_button)
        self.note = QtWidgets.QLabel(objectName="flatNote", wordWrap=True)
        rows.addWidget(self.note)
        rows.addStretch(1)
        return form

    def _lay_flat(self):
        self.flat = self.sheet.flat()
        box = self.flat.face.BoundBox

        def said(length):
            text, factor, unit = FreeCAD.Units.Quantity(length, FreeCAD.Units.Length).getUserPreferred()
            exact = "/" not in text and unit and factor  # 1/8 in is 0.125, not 0.12
            return f"{round(length / factor, 3):g} {unit}" if exact else text

        metal, made_of = metals.of(self.source), ""
        if metal is not None:
            made_of = f" ({metal.metal}, {metal.name})"
        count = len(self.sheet.bends)
        self.what.setText(f"<b>{self.source.Label}</b> laid flat is <b>{said(box.XLength)} × {said(box.YLength)}</b>, "
                          f"{said(self.sheet.thickness)} thick{made_of}, with {count} bend{'' if count == 1 else 's'}.")
        self.legend.setText(_legend(self.sheet.bends))
        self.legend.setVisible(count > 0)
        self.problem.setText("Laid flat it overlaps itself, so it can't be cut from one piece." if self.flat.overlaps
                             else "")
        self.problem.setVisible(self.flat.overlaps)
        self.save_button.setEnabled(not self.flat.overlaps)

    # -- folding -----------------------------------------------------------------------------------------------

    def part(self):
        return self.slider.value() / STEPS

    def _draw(self, part):
        self.drawing.show(self.sheet, part)
        self.play_button.setText("Fold" if part > 0.5 else "Unfold")

    def play(self):
        """Unfolds it, or folds it back."""
        self._from = self.part()
        self._to = 0.0 if self._from > 0.5 else 1.0
        self._began = time.perf_counter()
        self._timer.start(16)

    def playing(self):
        return self._timer.isActive()

    def _next(self):
        done = min((time.perf_counter() - self._began) / SECONDS, 1.0)
        if done >= 1.0:
            self._timer.stop()
        self._set(self._from + (self._to - self._from) * _ease(done))

    def _set(self, part):
        self.slider.blockSignals(True)
        self.slider.setValue(round(part * STEPS))
        self.slider.blockSignals(False)
        self._draw(part)

    def _slid(self, value):
        self._timer.stop()
        self._draw(value / STEPS)

    def _k_changed(self, value):
        self.sheet = flat_pattern.sheet(self.source, value)
        self._lay_flat()
        self._draw(self.part())

    # -- what to do with it ------------------------------------------------------------------------------------

    def ask_and_save(self):
        folder = os.path.dirname(self.doc.FileName) if self.doc.FileName else ""
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            FreeCADGui.getMainWindow(), "Save the flat pattern", os.path.join(folder, f"{self.source.Label} flat.dxf"),
            "DXF drawing (*.dxf)")
        if path:
            self.save(path)

    def save(self, path):
        from studio.shell import units

        current = units.current()
        inches = current is not None and current.units == "inches"
        try:
            flat_dxf.save(self.flat, path, inches)
        except OSError as e:
            self.note.setText(f"It couldn't be saved there: {e.strerror}.")
            return
        self.note.setText(f"Saved {os.path.basename(path)}, in {'inches' if inches else 'millimeters'}. "
                          "Tell the shop the unit: a DXF doesn't say.")

    def add(self):
        self.doc.openTransaction("Flat Pattern")
        made = flat_pattern.make(self.source, self.k.value())
        FlatPatternView(made.ViewObject)
        self.doc.recompute()
        self.doc.commitTransaction()
        self.note.setText(f"Added “{made.Label}” beside the part.")
        self.add_button.setEnabled(False)
        return made

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close

    def accept(self):
        return self.reject()

    def reject(self):
        self._close()
        return True

    def autoClosedOnDeletedDocument(self):
        self._close(dialog=False)

    def _close(self, dialog=True):
        global _panel
        self._timer.stop()
        self.drawing.close()
        if _panel is self:
            _panel = None
        if dialog:
            FreeCADGui.Control.closeDialog()


# -- the model tree --------------------------------------------------------------------------------------------
class FlatPatternView:
    def __init__(self, vobj):
        vobj.Proxy = self
        self.Object = vobj.Object
        vobj.signalChangeIcon()

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return icon_service.icon_path("flat-pattern")

    def dumps(self):
        return None

    def loads(self, state):
        return None


class _Watch:
    def slotCreatedDocument(self, doc):
        from studio.shell import opened

        opened.when_read(doc.Name, self.restored)

    def restored(self, doc):
        for obj in doc.Objects:
            if flat_pattern.is_flat_pattern(obj) and getattr(obj, "ViewObject", None) is not None \
                    and not isinstance(obj.ViewObject.Proxy, FlatPatternView):
                FlatPatternView(obj.ViewObject)


_watch = None


def install_once():
    global _watch
    if _watch is None:
        _watch = _Watch()
        FreeCAD.addDocumentObserver(_watch)
    return _watch
