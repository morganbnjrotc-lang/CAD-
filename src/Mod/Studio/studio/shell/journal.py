# SPDX-License-Identifier: LGPL-2.1-or-later
"""The journal in the app (studio.services.journal writes it; the user, 2026-12-09: "is there any way that you can
log what I do in the cad software so if something goes wrong you can better help fix it").

At startup a session's file is begun in the journal folder (FreeCAD's user data folder, Studio/Journal), files older
than 30 days go (the user's pick), and the file says what the app is (its build, units, screen scale) and whether
the session before ended with the app closing (a crash's report is in FreeCAD's CrashReports folder). Then it
gets the document's side (studio.services.journal.Recorder), panels opening and closing, and FreeCAD's warnings and
errors (StudioGui.on_console: Python tracebacks too, the pieces of one joined as one entry), and how long the app
didn't answer when it was a second or more (studio.services.journal.Busy, ticked by a timer every 0.1 s).

**Mark a problem** (F9, and ☰ › Journal; the user's pick): a picture of the window as it is, then a note asked
for (Esc keeps no mark), and a copy of the open design, all next to the journal and named by the time.

Nothing leaves the computer. ☰ › Journal › Keep a journal turns it off (from now on, and at the next start).
"""

import os

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.services import journal as service
from studio.services.settings import Setting, Settings

ON = Setting("Journal/On", True)
MARKED = "Marked in the journal: your note, a picture of the window and a copy of the design"


class _Panels:
    """FreeCADGui document observer: a panel (or a sketch) opening and closing."""

    def __init__(self, owner):
        self._owner = owner

    def slotInEdit(self, view_provider):
        self._owner.write("panel", f"{_what(view_provider)} opened")

    def slotResetEdit(self, view_provider):
        self._owner.write("panel", f"{_what(view_provider)} closed")


_OWN_NAMES = {"Sketcher::SketchObject": "Sketch", "Assembly::AssemblyObject": "Assembly"}


def _what(view_provider):
    obj = getattr(view_provider, "Object", None)
    if obj is None:
        return "a panel"
    from studio.services.new_features import PLAIN

    kind = PLAIN.get(obj.TypeId) or _OWN_NAMES.get(obj.TypeId) or obj.TypeId.split("::")[-1]
    return f"{kind} ({obj.Name})"


class Session:
    """This session's journal, while it is on."""

    def __init__(self, folder=None):
        self.folder = folder or service.folder()
        service.prune(self.folder)
        self.book = service.Journal(self.folder)
        self.on = True
        self._pending = []  # console messages of one round, joined (a traceback comes in pieces)
        self._closed = False
        self._recorder = service.Recorder(self.write)
        self._panels = _Panels(self)
        self._busy = service.Busy(self.write, every=0.1)
        self._ticks = QtCore.QTimer()
        self._ticks.setInterval(100)
        self._ticks.timeout.connect(self._busy.tick)

    def start(self):
        self.write("app", _about())
        before = service.unfinished_before(self.book)
        if before:
            self.write("note", f"the session before ({before}) didn't end with the app closing: a crash? "
                               f"FreeCAD's crash reports: {os.path.join(FreeCAD.getUserAppDataDir(), 'CrashReports')}")
        FreeCAD.addDocumentObserver(self._recorder)
        FreeCADGui.addDocumentObserver(self._panels)
        self._busy.tick()  # from now
        self._ticks.start()
        try:
            import StudioGui

            StudioGui.on_console(self.console)
        except (ImportError, AttributeError) as exc:
            self.write("note", f"FreeCAD's warnings and errors aren't in this journal ({exc})")
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.close)

    def write(self, kind, text):
        if self.on and not self._closed:
            try:
                self.book.write(kind, text)
            except OSError:
                pass  # a full disk or a locked file is never in the way

    def console(self, kind, source, text):
        if not self._pending:
            QtCore.QTimer.singleShot(0, self._flush)
        self._pending.append((kind, source, text))

    def _flush(self):
        pending, self._pending = self._pending, []
        entries = []  # [kind, source, text, times]
        for kind, source, text in pending:
            last = entries[-1] if entries else None
            if last and kind == last[0] == "error" and source == last[1] and last[2].startswith("Traceback"):
                last[2] += text  # a traceback comes in pieces: one entry
            elif last and (kind, source, text) == tuple(last[:3]):
                last[3] += 1  # the same again: counted
            else:
                entries.append([kind, source, text, 1])
        for kind, source, text, times in entries:
            text = text.rstrip()
            if times > 1:
                text += f" ({times} times)"
            if text:
                self.write(kind, f"{source}: {text}" if source else text)

    def close(self):
        if not self._closed:
            self._ticks.stop()
            self._flush()
            self.write("end", service.CLOSED)  # before _closed: it is the last line
            self._closed = True

    def mark_problem(self, ask=None):
        """F9: a picture of the window, a note (`ask()` gives it; None keeps no mark), a copy of the design."""
        base = self.book.problem_base()
        files = []
        main = FreeCADGui.getMainWindow()
        try:
            if main.grab().save(base + ".png", "PNG"):
                files.append(base + ".png")
        except Exception:  # noqa: BLE001
            pass
        note = (ask or _ask)()
        if note is None:
            for path in files:
                _remove(path)
            return False
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            on, self.on = self.on, False  # the copy isn't the user's save
            try:
                doc.saveCopy(base + ".FCStd")
                files.append(base + ".FCStd")
            except Exception as exc:  # noqa: BLE001
                self.on = on
                self.write("note", f"no copy of {doc.Label}: {exc}")
            self.on = on
        self.book.mark(note, files)
        main.statusBar().showMessage(MARKED, 6000)
        return True

def _ask():
    note, ok = QtWidgets.QInputDialog.getText(
        FreeCADGui.getMainWindow(), "Mark a problem",
        "What went wrong? (Enter marks it with your note, or none; Esc marks nothing)")
    return note if ok else None


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _about():
    version = FreeCAD.Version()
    build = f"FreeCAD {'.'.join(version[:3])}" + (f", build {version[3]}" if len(version) > 3 else "")
    parts = [build]
    try:
        from studio.shell import units

        if units.current() is not None and units.current().units:
            parts.append(f"units {units.current().units}")
    except Exception:  # noqa: BLE001
        pass
    screen = QtWidgets.QApplication.primaryScreen()
    if screen is not None:
        parts.append(f"screen {screen.size().width()}x{screen.size().height()} at {round(screen.devicePixelRatio() * 100)} %")
    return ", ".join(parts)


_session = None
_installed = False


def install_once():
    """Starts this session's journal unless the user turned it off, and adds ☰ › Journal (once)."""
    global _installed
    if _installed:
        return _session
    _installed = True
    if Settings().get(ON):
        _start()
    from studio.shell import window

    if window.current() is not None:
        window.current().extra_menus.append(_build_menu(FreeCADGui.getMainWindow()))
    return _session


def _start():
    global _session
    try:
        _session = Session()
        _session.start()
    except Exception as exc:  # noqa: BLE001 (the journal is never in the way of the app)
        FreeCAD.Console.PrintWarning(f"Studio: no journal this session ({exc})" + chr(10))
        _session = None


def _build_menu(parent=None):
    menu = QtWidgets.QMenu("Journal", parent)
    mark = menu.addAction("Mark a problem" + chr(9) + "F9")
    mark.triggered.connect(lambda: mark_problem())
    where = menu.addAction("Open the journal folder")
    where.triggered.connect(lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(service.folder())))
    menu.addSeparator()
    keep = menu.addAction("Keep a journal")
    keep.setCheckable(True)
    menu.aboutToShow.connect(lambda: keep.setChecked(_session is not None and _session.on))
    keep.toggled.connect(keep_journal)
    return menu


def keep_journal(on):
    """☰ › Journal › Keep a journal: on or off, now and at the next start."""
    Settings().set(ON, bool(on))
    if on and _session is None:
        _start()
    elif _session is not None:
        if not on:
            _session.write("note", "the journal turned off")
        _session.on = bool(on)
        if on:
            _session.write("note", "the journal turned on")


def current():
    return _session


def mark_problem():
    """Studio_MarkProblem (F9)."""
    if _session is not None and _session.on:
        _session.mark_problem()
    else:
        FreeCADGui.getMainWindow().statusBar().showMessage("The journal is off: ☰ › Journal › Keep a journal", 6000)
