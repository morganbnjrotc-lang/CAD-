# SPDX-License-Identifier: LGPL-2.1-or-later
"""Badges on parts' icons in the model tree, from several sources (PLAN 5.3, 5.4).

An icon holds one badge (StudioGui.set_badge: FreeCAD's ViewProvider::setBadge, docs/CORE_PATCHES.md), at its top
right. Each source puts or takes off its own kind of badge; the icon shows the most urgent one put: a linked part
out of date (Update brings the change) before a grounded one (held still).
"""

ORDER = ("out-of-date", "grounded")  # most urgent first

_put = {}  # (document name, object name) -> {kind: (pixmap, tooltip)}


def _studio_set_badge(part, pixmap, tooltip):
    import StudioGui  # Studio's C++ helpers

    return StudioGui.set_badge(part[0], part[1], pixmap, tooltip)


_apply = _studio_set_badge  # what puts a badge on an icon; tests replace it


def put(part, kind, pixmap, tooltip=""):
    """`kind`'s badge on `part` ((document name, object name)), an empty pixmap taking it off; the icon shows the
    most urgent badge still put. Whether the icon was found."""
    kinds = _put.setdefault(part, {})
    if pixmap:
        kinds[kind] = (pixmap, tooltip)
    else:
        kinds.pop(kind, None)
    shown = next((kinds[k] for k in ORDER if k in kinds), ("", ""))
    if not kinds:
        del _put[part]
    return _apply(part, *shown)


def forget(document):
    """A closed design's badges forgotten (its icons went with it)."""
    for part in [p for p in _put if p[0] == document]:
        del _put[part]
