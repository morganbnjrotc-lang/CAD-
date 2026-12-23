# SPDX-License-Identifier: LGPL-2.1-or-later
"""The journal: what is done in the app, written to a text file on this computer, so that when something goes wrong
it can be followed back (the user, 2026-12-09: "is there any way that you can log what I do in the cad software so
if something goes wrong you can better help fix it").

Each session writes one file, named by when it started, in the journal folder (FreeCAD's user data folder,
`Studio/Journal`). A line holds its time, its kind and what happened; an entry of several lines (a traceback) is
indented under its first. Lines are on disk as soon as written, so a crash loses nothing before it. The file ends
with `CLOSED` when the app closes; the next session says when the one before didn't (`unfinished_before`).

`Recorder`, a FreeCAD document observer, writes the document's side: each undo step with what it made, deleted and
changed (the user's values, in the user's units: what a recompute works out is left out), a step cancelled, undo
and redo, files opened, saved and closed, and features that fail. The app adds panels opening and closing, FreeCAD's
warnings and errors, and the problems the user marks (F9: a note, a picture of the window, a copy of the design).
`Busy` says how long the app didn't answer, when it was a second or more: the lines before it say what ran.

Files older than `KEEP_DAYS` go (`prune`; the user's pick: 30 days). Nothing leaves the computer.
"""

import datetime
import os
import time

import FreeCAD

KEEP_DAYS = 30
FOLDER = ("Studio", "Journal")
CLOSED = "the app closed normally"
LONGEST = 80  # characters of a value
MOST_CHANGES = 12  # per undo step
_KINDS = (".txt", ".png", ".FCStd")
_KIND_WIDTH = 9
_INDENT = " " * (10 + _KIND_WIDTH + 1)

# What a step changed that is the user's: sizes, choices, links, a sketch's geometry and constraints. A shape, a
# feature's placement and other worked-out properties are left out (and properties FreeCAD marks Output or Hidden).
_TYPES = ("App::PropertyLength", "App::PropertyDistance", "App::PropertyAngle", "App::PropertyQuantity",
          "App::PropertyFloat", "App::PropertyInteger", "App::PropertyBool", "App::PropertyEnumeration",
          "App::PropertyString", "App::PropertyLink", "App::PropertyPercent", "App::PropertyVector",
          "Sketcher::PropertyConstraintList", "Part::PropertyGeometryList")
_PARTS = ("App::Part", "PartDesign::Body", "App::Link")  # whose Placement is where the user put them
# FreeCAD's bookkeeping: a body's list and tip, its origin, what a sketch or a feature works out for itself
_SKIP = {"Label2", "ExpressionEngine", "Visibility", "Shape", "AddSubShape", "Group", "Tip", "Origin",
         "OriginFeatures", "MakeInternals", "AllowMultiFace", "FullyConstrained", "ExternalGeo"}
_ORIGIN = {"App::Origin", "App::Line", "App::Plane", "App::Point"}  # a new part's origin, made with it
_SKIP_STATUS = {"Output", "Hidden", "Transient", "NoRecompute"}


def folder() -> str:
    return os.path.join(FreeCAD.getUserAppDataDir(), *FOLDER)


def value_text(value) -> str:
    """A property's value, short: a size in the user's units, a list counted, a link by name, text cut."""
    if hasattr(value, "getUserPreferred"):
        _shown, factor, unit = value.getUserPreferred()  # the user's unit, not the boxes' two decimals
        text = f"{value.Value / factor:.6g} {unit}".strip()
    elif isinstance(value, (list, tuple)) and value and all(_is_link(v) for v in value):
        text = ", ".join(value_text(v) for v in value)  # what a sketch is on, a feature's faces
    elif isinstance(value, (list, tuple)) and not _is_link(value):
        text = f"{len(value)} items"
    elif _is_link(value):
        obj, subs = value
        text = " ".join([obj.Name, *[s for s in subs if s]]) if obj is not None else "nothing"
    elif hasattr(value, "Name") and hasattr(value, "TypeId"):
        text = value.Name
    elif isinstance(value, float):
        text = f"{value:.6g}"
    else:
        text = str(value)
    return text if len(text) <= LONGEST else text[: LONGEST - 1] + "…"


def _is_link(value) -> bool:
    return (isinstance(value, tuple) and len(value) == 2 and hasattr(value[0], "TypeId")
            and isinstance(value[1], (list, tuple)))


class Journal:
    """One session's file. `now` gives the time (tests pass a clock)."""

    def __init__(self, where, now=datetime.datetime.now):
        self._now = now
        os.makedirs(where, exist_ok=True)
        self.folder = where
        self.started = now()
        name = f"{self.started:%Y-%m-%d %H-%M-%S}"
        self.path = os.path.join(where, name + ".txt")
        n = 2
        while os.path.exists(self.path):
            self.path = os.path.join(where, f"{name} ({n}).txt")
            n += 1
        self._append(f"Studio journal, session started {self.started:%Y-%m-%d %H:%M:%S}")

    def _append(self, text):
        with open(self.path, "a", encoding="utf-8") as f:  # opened each time: on disk at once
            f.write(text + "\n")

    def write(self, kind, text):
        lines = str(text).splitlines() or [""]
        entry = [f"{self._now():%H:%M:%S}  {kind:<{_KIND_WIDTH}} {lines[0]}"] + [_INDENT + line for line in lines[1:]]
        self._append("\n".join(entry))

    def problem_base(self) -> str:
        """The path, without its extension, for a problem's picture and copy of the design marked now."""
        return os.path.join(self.folder, f"{self._now():%Y-%m-%d %H-%M-%S} problem")

    def mark(self, note, files=()):
        text = note.strip() if note and note.strip() else "(no note)"
        if files:
            text += "\nwith: " + ", ".join(os.path.basename(f) for f in files)
        self.write("PROBLEM", text)

    def close(self):
        self.write("end", CLOSED)


class Busy:
    """Writes how long the app didn't answer, when it was `at_least` seconds or more, from a timer due `every` seconds
    calling `tick`: a tick late by that long found the app busy all the while (the user's try of engine batch 10:
    "some things were slow", and the journal said what was done but not how long it took, POLISH #170). A wait of
    more than `ASLEEP` seconds was the computer asleep. `clock` counts seconds; `now` gives the time of day."""

    ASLEEP = 15 * 60

    def __init__(self, write, every=0.1, at_least=1.0, clock=time.perf_counter, now=datetime.datetime.now):
        self._write, self.every, self.at_least, self._clock, self._now = write, every, at_least, clock, now
        self._last = clock()

    def tick(self):
        at = self._clock()
        busy, self._last = at - self._last - self.every, at
        if self.at_least <= busy <= self.ASLEEP:
            start = self._now() - datetime.timedelta(seconds=busy)
            self._write("busy", f"{busy:.1f} s, from {start:%H:%M:%S}")


def unfinished_before(book):
    """The file name of the session before this one if it didn't end with the app closing, or None."""
    names = sorted(n for n in os.listdir(book.folder) if n.endswith(".txt"))
    mine = os.path.basename(book.path)
    earlier = [n for n in names if n < mine]
    if not earlier:
        return None
    with open(os.path.join(book.folder, earlier[-1]), encoding="utf-8", errors="replace") as f:
        lines = [line for line in f.read().splitlines() if line.strip()]
    return None if lines and lines[-1].endswith(CLOSED) else earlier[-1]


def prune(where, now=datetime.datetime.now, keep_days=KEEP_DAYS):
    """Deletes the journal's files (sessions, pictures, copies) older than `keep_days`; their names."""
    if not os.path.isdir(where):
        return []
    oldest = (now() - datetime.timedelta(days=keep_days)).timestamp()
    gone = []
    for name in os.listdir(where):
        path = os.path.join(where, name)
        if name.endswith(_KINDS) and os.path.isfile(path) and os.path.getmtime(path) < oldest:
            try:
                os.remove(path)
                gone.append(name)
            except OSError:
                pass  # in use: next time
    return gone


class _Step:
    def __init__(self, name):
        self.name = name
        self.made, self.deleted = [], []
        self.changed = {}  # (object name, property) -> None, in order


class Recorder:
    """FreeCAD document observer: the document's side of the journal, through `write(kind, text)`."""

    def __init__(self, write):
        self._write = write
        self._steps = {}  # document name -> its open undo step
        self._failing = {}  # document name -> the objects in error after its last recompute

    def _say(self, kind, text):
        try:
            self._write(kind, text)
        except Exception:  # noqa: BLE001 (the journal is never in the way)
            pass

    # -- undo steps --------------------------------------------------------------------------------------------
    def slotOpenTransaction(self, doc, name):
        self._steps[doc.Name] = _Step(name)

    def slotCreatedObject(self, obj):
        step = self._steps.get(getattr(obj.Document, "Name", None))
        if step is not None and obj.TypeId not in _ORIGIN:
            step.made.append(obj.Name)

    def slotDeletedObject(self, obj):
        step = self._steps.get(getattr(obj.Document, "Name", None))
        if step is not None:
            step.deleted.append(obj.Name)

    def slotChangedObject(self, obj, prop):
        step = self._steps.get(getattr(obj.Document, "Name", None))
        if step is not None and prop not in _SKIP and not prop.startswith("_") and obj.TypeId not in _ORIGIN:
            step.changed[(obj.Name, prop)] = None

    def slotCommitTransaction(self, doc):
        step = self._steps.pop(doc.Name, None)
        if step is not None:
            try:
                self._say("step", self._describe(doc, step))
            except Exception:  # noqa: BLE001
                self._say("step", step.name)

    def slotAbortTransaction(self, doc):
        step = self._steps.pop(doc.Name, None)
        if step is not None:
            self._say("cancel", step.name)

    def _describe(self, doc, step):
        parts = [f"{name} made" for name in step.made] + [f"{name} deleted" for name in step.deleted]
        for name, prop in step.changed:
            obj = doc.getObject(name)
            if obj is None or (name in step.made and prop == "Label") or not _worth_it(obj, prop):
                continue
            parts.append(f"{name}.{prop} = {value_text(getattr(obj, prop))}")
        if len(parts) > MOST_CHANGES:
            parts = parts[:MOST_CHANGES] + [f"and {len(parts) - MOST_CHANGES} more"]
        return f"{step.name}: " + "; ".join(parts) if parts else step.name

    # -- undo, redo, files ---------------------------------------------------------------------------------------
    def slotUndoDocument(self, doc):
        self._say("undo", doc.RedoNames[0] if doc.RedoNames else doc.Label)

    def slotRedoDocument(self, doc):
        self._say("redo", doc.UndoNames[0] if doc.UndoNames else doc.Label)

    def slotCreatedDocument(self, doc):
        self._say("document", f"{doc.Name} begun")

    def slotChangedDocument(self, doc, prop):
        if prop == "FileName" and doc.FileName:  # a file opened (set once it is made), or saved as another
            self._say("file", f"{doc.Name}: {doc.FileName}")

    def slotFinishSaveDocument(self, doc, path):
        self._say("save", path)

    def slotDeletedDocument(self, doc):
        self._steps.pop(doc.Name, None)
        self._failing.pop(doc.Name, None)
        self._say("close", doc.FileName or doc.Label)

    # -- features that fail ------------------------------------------------------------------------------------
    def slotRecomputedDocument(self, doc):
        failing = {}
        for obj in doc.Objects:
            try:
                if not obj.isValid():
                    failing[obj.Name] = obj.getStatusString()
            except Exception:  # noqa: BLE001
                continue
        before = self._failing.get(doc.Name, {})
        for name, status in failing.items():
            if before.get(name) != status:
                label = doc.getObject(name).Label
                self._say("error", f"{name}" + (f" ({label})" if label != name else "") + f": {status}")
        for name in set(before) - set(failing):
            self._say("fixed", name)
        self._failing[doc.Name] = failing


def _worth_it(obj, prop) -> bool:
    try:
        kind = obj.getTypeIdOfProperty(prop)
        status = set(obj.getPropertyStatus(prop))
    except Exception:  # noqa: BLE001
        return False
    if status & _SKIP_STATUS:
        return False
    if kind == "App::PropertyPlacement":
        return obj.TypeId in _PARTS
    return kind.startswith(_TYPES)
