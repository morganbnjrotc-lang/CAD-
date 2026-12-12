# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a feature's panel is laid out Inventor's way (the user, 2026-12-07: "take some inspiration from Inventor's
extrude toolbar"; 2026-12-10: "let's make all of the toolbars more Inventor inspired", every tool like Extrude, batch
3's tools first). ADR 0037, 0039.

FreeCAD's panel keeps doing the work; a layout says how Studio reorganizes it (StudioGui.restyle_panel): which of
FreeCAD's rows go on top under Studio's names, which Studio rows stand for FreeCAD's own controls (Direction: its
sides list and Reversed; Output: Join, Cut, Intersect), which go under More (closed), which are kept hidden, and what
the toolbar in the 3D view holds (the main size, the same choices, OK and Cancel). Names are the object names of
FreeCAD's widgets in its .ui files.

No Qt here: data the shell hands to StudioGui.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Layout:
    feature_types: tuple  # the Part Design types whose panel this is
    marker: str  # a widget only this panel has: how StudioGui finds it
    size: str  # the main size box, on the toolbar in the view too
    top: tuple  # (label, field) rows on top, under Direction
    labels: dict  # FreeCAD's labels renamed: {object name: text}
    lists: dict = field(default_factory=dict)  # FreeCAD's list items renamed: {object name: {its text: Studio's}}
    replaced: tuple = ()  # what Studio's rows stand for: kept, hidden
    more: tuple = ()  # (label, field) rows, or (field,), under More, closed
    more_text: str = "More"
    directions: bool = False  # Direction: one way, flipped, symmetric, two ways (FreeCAD's sides and Reversed)
    outputs: bool = False  # Output: Join, Cut, Intersect (a Join feature, a Cut one and its Common)
    two_ways: tuple = ("", "")  # the size's label with two ways (A), the other way's (B)

    def as_dict(self) -> dict:
        """For StudioGui.restyle_panel."""
        return {"marker": self.marker, "size": self.size, "top": [list(r) for r in self.top], "labels": dict(self.labels),
                "lists": {k: dict(v) for k, v in self.lists.items()}, "replaced": list(self.replaced),
                "more": [list(r) for r in self.more], "more_text": self.more_text, "directions": self.directions,
                "outputs": self.outputs, "two_ways": list(self.two_ways)}


# Inventor's names for FreeCAD's extents
_EXTENTS = {"Dimension": "Distance", "To last": "To the last face", "To first": "To the next face",
            "Up to face": "To a face", "Up to shape": "To a shape"}
_START = (("labelStart", "startMode"), ("labelStartReference", "lineStartReference"), ("", "buttonStartReference"),
          ("labelStartOffset", "startOffsetEdit"))

EXTRUDE = Layout(
    feature_types=("PartDesign::Pad", "PartDesign::Pocket"),
    marker="lengthEdit",
    size="lengthEdit",
    top=(("textLabel1", "changeMode"), ("labelLength", "lengthEdit")),
    labels={"textLabel1": "Extents", "labelLength": "Distance", "typeLabel2": "Extents B", "labelLength2": "Distance B",
            "side2Label": "The other way"},
    lists={"changeMode": _EXTENTS, "changeMode2": _EXTENTS},
    replaced=("sidesLabel", "sidesMode", "checkBoxReversed", "labelOperation", "comboOperation", "side1Label", "line1",
              "line"),
    more=_START + (("labelTaperAngle", "taperEdit"), ("groupBox",), ("checkBoxUpdateView",)),
    more_text="More: start, taper, direction",
    directions=True,
    outputs=True,
    two_ways=("Distance A", "Distance"),
)

REVOLVE = Layout(
    feature_types=("PartDesign::Revolution", "PartDesign::Groove"),
    marker="revolveAngle",
    size="revolveAngle",
    top=(("textLabel1", "axis"), ("textLabelMode", "changeMode"), ("labelAngle", "revolveAngle")),
    labels={"textLabel1": "Axis", "textLabelMode": "Extents", "labelAngle": "Angle", "typeLabel2": "Extents B",
            "labelAngle2": "Angle B", "side2Label": "The other way"},
    lists={"changeMode": {**_EXTENTS, "Angle": "Angle"}, "changeMode2": {**_EXTENTS, "Angle": "Angle"}},
    replaced=("sidesLabel", "sidesMode", "checkBoxReversed", "checkBoxMidplane", "labelOperation", "comboOperation",
              "side1Label", "line1", "line"),
    more=_START + (("checkBoxProjectAxis",), ("checkBoxUpdateView",)),
    more_text="More: start, the axis",
    directions=True,
    outputs=True,
    two_ways=("Angle A", "Angle"),
)

LAYOUTS = (EXTRUDE, REVOLVE)


def for_type(feature_type: str):
    """The layout of the panel of a feature of this type, or None (FreeCAD's own panel)."""
    return next((layout for layout in LAYOUTS if feature_type in layout.feature_types), None)
