# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Pipe tool in the app, like Fusion's (PLAN 4.6, docs/adr/0018; studio.services.pipe makes the feature).

Pick a path (a 3D spline or a sketch: all of it; a model's edge: that edge) and press Pipe (on the toolbar
for a 3D spline, and under Create), or press it first and pick the path. The panel sets the section (circle,
square or triangle), its size, hollow and the wall, and whether it adds to the part or cuts a channel; every
change shows straight away, and picking another path moves the pipe there. OK keeps it as one undo step and
hides a 3D spline or sketch path, as Extrude hides its sketch; Cancel takes it away. Double-click it in the
model tree to change it. Sizes start at 1/4 in (wall 1/32 in) in inches, 6 mm (wall 1 mm) in millimeters.
"""

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.services import icons as icon_service
from studio.services import pipe as pipe_service
from studio.services import spline3d as spline_service

INCH = 25.4
_panel = None


def current_panel():
    """The open Pipe panel, or None. A panel whose dialog was closed some other way (closing its document,
    another dialog) is dropped here."""
    global _panel
    if _panel is not None and not _panel.open():
        _panel.forget()
        _panel = None
    return _panel


def _whole(obj):
    """Whether a pick on `obj` takes all of it as the path: a 3D spline or a sketch."""
    return obj.TypeId == "Sketcher::SketchObject" or isinstance(getattr(obj, "Proxy", None),
                                                                 spline_service.SplineFeature)


def path_of(obj, sub):
    """(path, subs) for a pick of `sub` on `obj`: all of a 3D spline or sketch, or a feature's edge; else None."""
    if obj is None or obj.getParentGeoFeatureGroup() is None:
        return None
    if _whole(obj):
        return obj, []
    if (sub or "").startswith("Edge") and obj.isDerivedFrom("PartDesign::Feature"):
        return obj, [sub]
    return None


def picked():
    """(path, subs) for the one path picked (a 3D spline or a sketch, or edges of one feature), or None."""
    paths = []
    for pick in FreeCADGui.Selection.getSelectionEx():
        for sub in ("",) if _whole(pick.Object) else (pick.SubElementNames or ("",)):
            path = path_of(pick.Object, sub)
            if path is None:
                return None
            if paths and paths[-1][0] == path[0] and path[1]:
                paths[-1][1].extend(path[1])  # another edge of the same feature
            else:
                paths.append(path)
    return paths[0] if len(paths) == 1 else None


def _active_body():
    gui = FreeCADGui.ActiveDocument
    return gui.ActiveView.getActiveObject("pdbody") if gui is not None and hasattr(gui.ActiveView, "getActiveObject") \
        else None


def can_start():
    return (current_panel() is None and FreeCADGui.ActiveDocument is not None and not FreeCADGui.Control.activeDialog()
            and (picked() is not None or _active_body() is not None))


def start():
    """Opens the Pipe panel on the picked path, or waiting for one."""
    if not can_start():
        return None
    path = picked()
    FreeCADGui.Selection.clearSelection()
    panel = PipePanel(path=path, body=path[0].getParentGeoFeatureGroup() if path else _active_body())
    FreeCADGui.Control.showDialog(panel)
    return panel


def _icon():
    return QtGui.QIcon(icon_service.icon_path("pipe"))


def _first_sizes():
    """(size, wall) a new pipe starts with: 1/4 in and 1/32 in, or 6 mm and 1 mm."""
    from studio.shell import units

    current = units.current()
    inches = current is not None and current.units == "inches"
    return (INCH / 4, INCH / 32) if inches else (6.0, 1.0)


class _Picks:
    """Hears paths picked while the panel is open."""

    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, point):
        if current_panel() is not self.panel:
            return
        target = FreeCAD.getDocument(doc).getObject(obj)
        if target is None or self.panel.after_it(target):
            return
        path = path_of(target, sub)
        if path is not None:
            QtCore.QTimer.singleShot(0, lambda: self.panel.use_path(*path))


class PipePanel:
    def __init__(self, path=None, body=None, pipe=None):
        """A new pipe along `path` ((object, subs), or the one picked next) in `body`, or `pipe` edited."""
        global _panel
        _panel = self
        self.pipe = pipe
        self.new = pipe is None
        self.body = body if self.new else pipe.getParentGeoFeatureGroup()
        self.doc = self.body.Document if self.body is not None else FreeCAD.ActiveDocument
        self.doc_name = self.doc.Name
        self.doc.openTransaction("Pipe" if self.new else "Edit Pipe")
        self.form = self._build()
        self._picks = _Picks(self)
        FreeCADGui.Selection.addObserver(self._picks)
        if self.new and path is not None:
            self.use_path(*path)
        self._show()

    # -- the form ----------------------------------------------------------------------------------------

    def _build(self):
        form = QtWidgets.QWidget()
        form.setObjectName("StudioPipePanel")
        form.setWindowTitle("Pipe")
        form.setWindowIcon(_icon())
        layout = QtWidgets.QFormLayout(form)
        self.path_label = QtWidgets.QLabel(objectName="pipePath", wordWrap=True)
        layout.addRow("Path", self.path_label)
        self.section = QtWidgets.QComboBox(objectName="pipeSection")
        self.section.addItems(list(pipe_service.SECTIONS))
        size, wall = _first_sizes()
        if not self.new:
            self.section.setCurrentText(self.pipe.Section)
            size, wall = self.pipe.Size.Value, self.pipe.Wall.Value
        self.section.currentTextChanged.connect(self._changed)
        layout.addRow("Section", self.section)
        self.size_label = QtWidgets.QLabel("Diameter")
        self.size = self._length("pipeSize", size)
        layout.addRow(self.size_label, self.size)
        self.hollow = QtWidgets.QCheckBox("Hollow: a tube", objectName="pipeHollow")
        self.hollow.setChecked(not self.new and bool(self.pipe.Hollow))
        self.hollow.toggled.connect(self._changed)
        layout.addRow(self.hollow)
        self.wall = self._length("pipeWall", wall)
        layout.addRow("Wall", self.wall)
        self.added = QtWidgets.QRadioButton("Pipe: added to the part", objectName="pipeAdded")
        self.cut = QtWidgets.QRadioButton("Pipe Cut: a channel cut into it", objectName="pipeCut")
        (self.cut if not self.new and self.pipe.TypeId == pipe_service.CUT else self.added).setChecked(True)
        self.cut.toggled.connect(self._cut_changed)
        layout.addRow(self.added)
        layout.addRow(self.cut)
        self.problem = QtWidgets.QLabel(objectName="pipeProblem", wordWrap=True)
        self.problem.setStyleSheet("color: #C0392B")
        layout.addRow(self.problem)
        return form

    def _length(self, name, value):
        field = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox")
        field.setObjectName(name)
        field.setProperty("unit", "mm")
        field.setProperty("minimum", 0.0)
        field.setProperty("rawValue", value)
        field.valueChanged.connect(lambda _quantity: self._changed())
        return field

    def _settings(self):
        return dict(section=self.section.currentText(), size=float(self.size.property("rawValue")),
                    hollow=self.hollow.isChecked(), wall=float(self.wall.property("rawValue")))

    def _show(self):
        self.size_label.setText("Diameter" if self.section.currentText() == "Circle" else "Side")
        self.wall.setEnabled(self.hollow.isChecked())
        if self.pipe is None:
            self.path_label.setText("Pick the path: a 3D spline, a sketch or a model's edge")
            return
        link, subs = self.pipe.Path
        self.path_label.setText(f"{', '.join(subs)} of {link.Label}" if subs else link.Label)
        self.problem.setText("" if self.pipe.isValid() else self.pipe.getStatusString())

    # -- changes ---------------------------------------------------------------------------------------------

    def after_it(self, feature):
        """Whether `feature` is the pipe or comes after it (a path on it would make the pipe depend on itself)."""
        return self.pipe is not None and (feature == self.pipe or self.pipe in feature.OutListRecursive)

    def use_path(self, path, subs):
        """Along `path`'s `subs` (or all of it): the pipe made, or moved there."""
        try:
            if self.pipe is None:
                body = self.body or path.getParentGeoFeatureGroup()
                self.pipe = pipe_service.make(body, path, subs, cut=self.cut.isChecked(), **self._settings())
                self.body = body
                PipeView(self.pipe.ViewObject)
            else:
                pipe_service.path_wire(path, subs, self.body)
                self.pipe.Path = (path, list(subs))
        except ValueError as e:
            self.problem.setText(str(e))
            return
        self._recompute()

    def _changed(self, *_args):
        if self.pipe is None:
            self._show()
            return
        settings = self._settings()
        try:
            pipe_service.check(**settings)
        except ValueError as e:
            # Said here, and the pipe waits for numbers that make one: 1/32 typed into Wall goes through 1 in and 1/3 in
            # on the way, and each put the pipe in error (engine batch 8, the user's journal)
            self._show()
            self.problem.setText(str(e))
            return
        self.pipe.Section = settings["section"]
        self.pipe.Size = settings["size"]
        self.pipe.Hollow = settings["hollow"]
        if settings["wall"] > 0:
            self.pipe.Wall = settings["wall"]
        self._recompute()

    def _cut_changed(self, cut):
        if self.pipe is not None:
            self.pipe = pipe_service.set_cut(self.pipe, cut)
            PipeView(self.pipe.ViewObject)
            self._recompute()

    def _recompute(self):
        self.pipe.touch()
        self.doc.recompute()
        self._show()

    # -- the task dialog -----------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        if self.pipe is None:  # no path picked: nothing made
            return self.reject()
        self.doc.recompute()
        path = self.pipe.Path[0] if self.pipe.Path else None
        if path is not None and _whole(path):
            path.Visibility = False  # as Extrude hides its sketch
        self.doc.commitTransaction()
        self._close()
        return True

    def reject(self):
        self.doc.abortTransaction()  # a new pipe goes; an edited one is as it was
        self.doc.recompute()
        self._close()
        return True

    def open(self):
        """Whether its dialog is still up, on a document still open."""
        return self.doc_name in FreeCAD.listDocuments() and bool(FreeCADGui.Control.activeDialog())

    def forget(self):
        """Stops hearing picks."""
        if self._picks is not None:
            FreeCADGui.Selection.removeObserver(self._picks)
            self._picks = None

    def _close(self):
        global _panel
        if _panel is self:
            _panel = None
        self.forget()
        FreeCADGui.Control.closeDialog()
        gui = FreeCADGui.getDocument(self.doc_name)
        if gui is not None and gui.getInEdit() is not None:
            gui.resetEdit()


# -- the model tree ----------------------------------------------------------------------------------------
class PipeView:
    """The view provider proxy of a Pipe or Pipe Cut: its icon, its path under it and its panel."""

    def __init__(self, vobj):
        vobj.Proxy = self
        self.Object = vobj.Object
        vobj.signalChangeIcon()  # the model tree drew the row before the proxy came

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return icon_service.icon_path("pipe")

    def claimChildren(self):
        path = getattr(self.Object, "Path", None)
        return [path[0]] if path and _whole(path[0]) else []

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        FreeCADGui.Control.showDialog(PipePanel(pipe=vobj.Object))
        return True

    def unsetEdit(self, vobj, mode=0):
        return True

    def doubleClicked(self, vobj):
        FreeCADGui.ActiveDocument.setEdit(vobj.Object.Name, 0)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None


class _Watch:
    def slotCreatedDocument(self, doc):
        from studio.shell import opened

        opened.when_read(doc.Name, self.restored)  # made, or being opened: FreeCAD tells nothing once it's read

    def restored(self, doc):
        for obj in doc.Objects:
            if isinstance(getattr(obj, "Proxy", None), pipe_service.PipeFeature):
                if getattr(obj, "ViewObject", None) is not None and not isinstance(obj.ViewObject.Proxy, PipeView):
                    PipeView(obj.ViewObject)


_watch = None


def install_once():
    global _watch
    if _watch is None:
        _watch = _Watch()
        FreeCAD.addDocumentObserver(_watch)
    return _watch
