# SPDX-License-Identifier: LGPL-2.1-or-later
"""Linked parts whose file changed on disk, in the app (PLAN 5.3, docs/adr/0021; studio.services.linked_files
does the work).

When the app comes back to the front (another app or window may have saved a linked file meanwhile), and when
a design opens or comes to the front, Studio looks at the open designs' linked files. A linked part whose file
changed gets a badge on its icon in the model tree, its tooltip saying why (FreeCAD's ViewProvider::setBadge
through StudioGui, docs/CORE_PATCHES.md), and a bar at the top of the view names the design's changed files:
Update reloads them and the parts follow, keeping where they were placed, their joints and their colors.
A linked design with changes made here and not saved asks first, as updating replaces them with the file's.
The bar put away (×) stays away until the file is saved again; the badge stays until the part is updated.
"""

import os

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import linked_files as service

BADGE = os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "badges", "out-of-date.svg")
MARGIN = 10  # from the top of the view


def tooltip(path):
    return f"{os.path.basename(path)} was saved elsewhere since it was opened here: Update brings the change"


def message(paths):
    names = [os.path.basename(path) for path in paths]
    if len(names) == 1:
        return f"{names[0]} was saved elsewhere. Its parts here are out of date."
    return f"{', '.join(names[:-1])} and {names[-1]} were saved elsewhere. Their parts here are out of date."


def _set_badge(part, pixmap, tip):
    from studio.shell import badges  # one badge per icon: out of date shown before grounded

    return badges.put(part, "out-of-date", pixmap, tip)


class Bar(QtWidgets.QFrame):
    """At the top of the view: the changed files, Update, and × to put it away."""

    def __init__(self, area):
        super().__init__(area)
        self.setObjectName("StudioOutOfDate")
        self._area = area
        self.files = []
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 6, 6)
        layout.setSpacing(10)
        self.label = QtWidgets.QLabel()
        self.update_button = QtWidgets.QPushButton("Update")
        self.update_button.setToolTip("Reload the changed files: the parts keep their places, joints and colors")
        self.close_button = QtWidgets.QToolButton()
        self.close_button.setText("×")
        self.close_button.setToolTip("Not now (the parts keep their badge)")
        self.close_button.setAutoRaise(True)
        for widget in (self.label, self.update_button, self.close_button):
            layout.addWidget(widget)
        area.installEventFilter(self)
        self.hide()

    def show_files(self, files):
        self.files = list(files)
        if not self.files:
            self.hide()
            return
        self.label.setText(message(self.files))
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()

    def place(self):
        """Centered at the top of the open design's view, below the design tabs."""
        room = self._area.viewport().geometry()
        width = min(self.sizeHint().width(), room.width() - 2 * MARGIN)
        self.setGeometry(room.x() + (room.width() - width) // 2, room.y() + MARGIN, width, self.sizeHint().height())

    def eventFilter(self, watched, event):
        if watched is self._area and event.type() == QtCore.QEvent.Resize and self.isVisible():
            self.place()
        return False

    def restyle(self, p):
        """Light or dark (appearance.follow): a panel with the accent's Update button."""
        if p is None:
            self.setStyleSheet("")
            return
        self.setStyleSheet(
            f"#StudioOutOfDate {{ background: {p.panel}; border: 1px solid {p.border}; border-radius: 8px; }}"
            f"#StudioOutOfDate QLabel {{ color: {p.text}; background: transparent; }}"
            f"#StudioOutOfDate QPushButton {{ background: {p.accent}; color: {p.on_accent}; border: none;"
            f" border-radius: 5px; padding: 4px 14px; }}"
            f"#StudioOutOfDate QToolButton {{ color: {p.muted}; background: transparent; border: none;"
            f" font-size: 15px; padding: 0 6px; }}"
            f"#StudioOutOfDate QToolButton:hover {{ color: {p.text}; }}")


class Watch(QtCore.QObject):
    """Looks at the open designs' linked files when the app comes back or a design opens or comes to the
    front; badges the out-of-date parts and shows the bar for the design in front."""

    def __init__(self, bar, set_badge=_set_badge):
        super().__init__(bar)
        self.bar = bar
        self._set_badge = set_badge
        self._badged = {}  # (design, part) names -> the changed file
        self._put_away = {}  # file -> its save date when the bar was put away
        self._pending = False
        bar.update_button.clicked.connect(self.update)
        bar.close_button.clicked.connect(self.put_away)

    def schedule(self):
        if not self._pending:
            self._pending = True
            QtCore.QTimer.singleShot(0, self.check)

    def app_state_changed(self, state):
        if state == QtCore.Qt.ApplicationActive:
            self.schedule()

    def check(self):
        self._pending = False
        changed = {}
        for doc in FreeCAD.listDocuments().values():
            found = service.changed(doc)
            if found:
                changed[doc.Name] = found
        now = {(name, link.Name): path for name, files in changed.items()
               for path, links in files.items() for link in links}
        for part in set(self._badged) - set(now):
            if part[0] in FreeCAD.listDocuments():
                self._set_badge(part, "", "")
        for part, path in now.items():
            if self._badged.get(part) != path:
                self._set_badge(part, BADGE, tooltip(path))
        self._badged = now
        # the design in front (FreeCAD's active document can be a linked one, opened hidden, once another closes)
        gui = FreeCADGui.activeDocument()
        files = sorted(changed.get(gui.Document.Name, {})) if gui is not None else []
        self.bar.show_files([path for path in files if self._put_away.get(path) != service.saved_date(path)])

    def put_away(self):
        for path in self.bar.files:
            self._put_away[path] = service.saved_date(path)
        self.bar.hide()

    def update(self):
        """Update: reloads the bar's files, asking first for one with changes here not saved."""
        main = FreeCADGui.getMainWindow()
        files = []
        for path in self.bar.files:
            linked = service.loaded(path)
            gui = FreeCADGui.getDocument(linked.Name) if linked is not None else None
            if gui is not None and gui.Modified:
                answer = QtWidgets.QMessageBox.question(
                    main, "Update",
                    f"{linked.Label} has changes made here that aren't saved. Updating replaces them with the "
                    f"file's.\n\nUpdate anyway?",
                    QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel, QtWidgets.QMessageBox.Cancel)
                if answer != QtWidgets.QMessageBox.Yes:
                    continue
            files.append(path)
        if files:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                for path in files:
                    service.update(path)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        self.check()

    # FreeCADGui document observer: a design opened, closed or brought to the front
    def slotCreatedDocument(self, gui_document):
        self.schedule()

    def slotDeletedDocument(self, gui_document):
        self.schedule()

    def slotActivateDocument(self, gui_document):
        self.schedule()


_watch = None


def install_once():
    global _watch
    if _watch is None:
        from studio.shell import appearance

        area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
        bar = Bar(area)
        _watch = Watch(bar)
        QtWidgets.QApplication.instance().applicationStateChanged.connect(_watch.app_state_changed)
        FreeCADGui.addDocumentObserver(_watch)
        if appearance.current() is not None:
            appearance.current().follow(bar.restyle)
    return _watch


def current():
    return _watch
