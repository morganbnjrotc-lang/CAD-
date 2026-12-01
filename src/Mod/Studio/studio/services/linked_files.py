# SPDX-License-Identifier: LGPL-2.1-or-later
"""Linked parts whose file changed on disk (PLAN 5.3, docs/adr/0021).

A linked part (an `App::Link` to a part of another design: Insert Part's Link) follows that design as it is
loaded in the app: changed here, the part follows at once. Saved by another app or window, the file is no
longer what is loaded, and the part is out of date until updated. A design's save date tells them apart:
FreeCAD writes it in the file at every save (`LastModifiedDate`, in whole seconds; FreeCAD's own links stamp
the files they link with it), so the file's date differs from the loaded copy's once someone else saved it.
Only the start of the file is read (the date is among the first properties), and only again once the file
changed.

Updating reloads the design from its file, as FreeCAD's Revert does (`Document.restore`); the designs linking
it follow. A link keeps where it was placed, its joints and its color: they are the linking design's, not the
file's. A copy is never out of date. No GUI here.
"""

import os
import re
import zipfile

import FreeCAD

_DATE = re.compile(rb'name="LastModifiedDate"[^>]*>\s*<String value="([^"]*)"')
_HEAD = 64 * 1024  # of Document.xml: the date is ~1.5 KB in, before the objects
_dates = {}  # path -> ((modified, size), its date): the file is read again only once it changed


def _same_file(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def saved_date(path):
    """The save date written in the design at `path`, or None (no such file, or not a design)."""
    try:
        stat = os.stat(path)
    except OSError:
        return None
    key = (stat.st_mtime_ns, stat.st_size)
    cached = _dates.get(path)
    if cached is not None and cached[0] == key:
        return cached[1]
    try:
        with zipfile.ZipFile(path) as file, file.open("Document.xml") as xml:
            head = xml.read(_HEAD)
    except (OSError, KeyError, zipfile.BadZipFile):  # not a design, or still being written: none for now
        return None
    found = _DATE.search(head)
    date = found.group(1).decode("ascii", "replace") if found else None
    _dates[path] = (key, date)
    return date


def _links(doc):
    """`doc`'s links to parts of other designs that have a file: (the link, that design)."""
    for obj in doc.Objects:
        if not obj.isDerivedFrom("App::Link"):
            continue
        target = obj.getLinkedObject(False)
        if target is None or target == obj:
            continue
        other = target.Document
        if other != doc and other.FileName:
            yield obj, other


def changed(doc):
    """{file: `doc`'s links to parts in it} for each linked file saved elsewhere since it was loaded here."""
    found = {}
    for link, other in _links(doc):
        date = saved_date(other.FileName)
        if date is not None and date != other.LastModifiedDate:
            found.setdefault(other.FileName, []).append(link)
    return found


def loaded(path):
    """The design loaded from the file at `path`, or None."""
    for doc in FreeCAD.listDocuments().values():
        if doc.FileName and _same_file(doc.FileName, path):
            return doc
    return None


def update(path):
    """Reloads the design loaded from the file at `path`; every design linking it follows. Returns their links
    to it."""
    other = loaded(path)
    if other is None:
        return []
    linking = {}
    for doc in FreeCAD.listDocuments().values():
        mine = [link for link, linked in _links(doc) if linked == other]
        if mine:
            linking[doc.Name] = mine
    active = FreeCAD.ActiveDocument
    other.restore()
    if active is not None and active.Name in FreeCAD.listDocuments():
        FreeCAD.setActiveDocument(active.Name)  # in the app, the reloaded design (hidden, often) became it
    for name in linking:
        FreeCAD.getDocument(name).recompute()
    return [link for links in linking.values() for link in links]
