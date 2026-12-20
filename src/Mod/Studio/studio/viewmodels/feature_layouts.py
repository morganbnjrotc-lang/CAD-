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
    bar: tuple = ()  # (field, tooltip): more boxes on the toolbar in the view, after the size (a pattern's count)
    flip: str = ""  # a FreeCAD control the toolbar's Flip stands for (a check box, or a button pressed each time)
    actions: tuple = ()  # (widget, FreeCAD's action text, button text): buttons for actions hidden in a right-click menu

    def as_dict(self) -> dict:
        """For StudioGui.restyle_panel."""
        return {"marker": self.marker, "size": self.size, "top": [list(r) for r in self.top], "labels": dict(self.labels),
                "lists": {k: dict(v) for k, v in self.lists.items()}, "replaced": list(self.replaced),
                "more": [list(r) for r in self.more], "more_text": self.more_text, "directions": self.directions,
                "outputs": self.outputs, "two_ways": list(self.two_ways), "bar": [list(b) for b in self.bar],
                "flip": self.flip, "actions": [list(a) for a in self.actions]}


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

#   A field inside one of the panel's parts is named "part/field": a pattern's two directions are FreeCAD's same widget
#   twice (parametersWidgetPlaceholder and ...2).
_ONE, _TWO = "parametersWidgetPlaceholder", "parametersWidgetPlaceholder2"
_SPACE_BY = {"Extent": "Total length", "Spacing": "Spacing"}

# Inventor's Rectangular Pattern: Count and Spacing (or the total length) each way, a flip; Pattern the features or the
# whole part under More. The toolbar: the spacing, the count, Flip, OK, Cancel.
RECTANGULAR_PATTERN = Layout(
    feature_types=("PartDesign::LinearPattern",),
    marker="featureUI",  # the pattern's own fields are inside it: the panel's form holds it and the features
    size=f"{_ONE}/spinSpacing",
    top=(),
    labels={f"{_ONE}/groupBox": "Direction 1", **{f"{where}/{name}": text for where in (_ONE, _TWO)
                                                for name, text in (("labelOccurrences", "Count"), ("labelMode", "Space by"),
                                                                   ("labelLength", "Total length"))},
            "radioTransformToolShapes": "Pattern the features", "radioTransformBody": "Pattern the whole part"},
    lists={f"{_ONE}/comboMode": _SPACE_BY, f"{_TWO}/comboMode": _SPACE_BY},
    more=(("radioTransformToolShapes",), ("radioTransformBody",), ("checkBoxUpdateView",)),
    more_text="More: the features or the whole part",
    two_ways=("", "Spacing"),
    bar=((f"{_ONE}/spinExtent", "Total length"), (f"{_ONE}/spinOccurrences", "Count")),
    flip=f"{_ONE}/PushButtonReverse",
)

# Inventor's Circular Pattern, as the Rectangular one: the axis, Count and the total angle (or the angle between), a
# flip; the features or the whole part under More. The toolbar: the angle, the count, Flip, OK, Cancel (engine batch
# 8, the flywheel's spoke windows). FreeCAD's pattern widget names its rows for a circle itself ("Total Angle").
_TURN_BY = {"Total Angle": "Total angle", "Angular Spacing": "Angle between"}
CIRCULAR_PATTERN = Layout(
    feature_types=("PartDesign::PolarPattern",),
    marker="featureUI",
    size=f"{_ONE}/spinExtent",
    top=(),
    labels={f"{_ONE}/labelOccurrences": "Count", f"{_ONE}/labelMode": "Space by", f"{_ONE}/labelLength": "Total angle",
            f"{_ONE}/labelOffset": "Angle between",
            "radioTransformToolShapes": "Pattern the features", "radioTransformBody": "Pattern the whole part"},
    lists={f"{_ONE}/comboMode": _TURN_BY},
    more=(("radioTransformToolShapes",), ("radioTransformBody",), ("checkBoxUpdateView",)),
    more_text="More: the features or the whole part",
    two_ways=("", "Total angle"),
    bar=((f"{_ONE}/spinOccurrences", "Count"),),
    flip=f"{_ONE}/PushButtonReverse",
)

# Inventor's Face Draft: the pull direction, the faces, the angle; Flip turns the pull direction around.
DRAFT = Layout(
    feature_types=("PartDesign::Draft",),
    marker="draftAngle",
    size="draftAngle",
    top=(("buttonLine", "lineLine"), ("buttonPlane", "linePlane"), ("buttonRefSel", "listWidgetReferences"),
         ("label", "draftAngle")),
    labels={"buttonLine": "Pull direction", "buttonPlane": "Neutral plane", "buttonRefSel": "Faces", "label": "Angle",
            "checkReverse": "Flip the pull direction"},
    two_ways=("", "Angle"),
    flip="checkReverse",
)

# Multi-Transform: FreeCAD adds each transformation from a right-click menu on its list ("Right-click to add a
# transformation"), hard to find: buttons for them under the list.
_ADD = "listTransformFeatures"
MULTI_TRANSFORM = Layout(
    feature_types=("PartDesign::MultiTransform",),
    marker=_ADD,
    size="",
    top=(),
    labels={"label": "Transformations, each one done to what the one before made"},
    actions=((_ADD, "Add Mirror Transformation", "Mirror"), (_ADD, "Add Linear Pattern", "Rectangular Pattern"),
             (_ADD, "Add Polar Pattern", "Circular Pattern"), (_ADD, "Add Scale Transformation", "Scale")),
)

# Inventor's Offset from Plane: what it is on, and the offset; FreeCAD's attachment editor (four references, a list of
# modes, six offsets) under More. Found by engine batch 4's steps: nothing a newcomer reads (polish #42's panel).
PLANE = Layout(
    feature_types=("PartDesign::Plane",),
    marker="listOfModes",  # the attachment editor's own: the panel's form holds it, the references and the offsets
    size="attachmentOffsetZ",
    top=(("buttonRef1", "lineRef1"), ("labelOffsetZ", "attachmentOffsetZ")),
    labels={"buttonRef1": "On", "labelOffsetZ": "Offset", "checkBoxFlip": "Flip the other way",
            "groupBox_AttachmentOffset": "Moved and turned"},
    more=(("buttonRef2", "lineRef2"), ("buttonRef3", "lineRef3"), ("buttonRef4", "lineRef4"), ("label",),
          ("listOfModes",), ("groupBox_AttachmentOffset",)),
    more_text="More: what it is attached to, and how",
    two_ways=("", "Offset"),
    flip="checkBoxFlip",
)

LAYOUTS = (EXTRUDE, REVOLVE, RECTANGULAR_PATTERN, CIRCULAR_PATTERN, DRAFT, MULTI_TRANSFORM, PLANE)


def for_type(feature_type: str):
    """The layout of the panel of a feature of this type, or None (FreeCAD's own panel)."""
    return next((layout for layout in LAYOUTS if feature_type in layout.feature_types), None)
