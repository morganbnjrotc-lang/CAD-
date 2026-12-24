# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library (PLAN 5.11, docs/adr/0029): off-the-shelf parts made by Studio from the standards' tables (nothing
downloaded), and the user's own parts.

Studio's own: socket head cap screws (ISO 4762, ASME B18.3), countersunk (flat head) socket screws (ISO 10642, ASME
B18.3: a 90° or 82° head, their length overall), hex nuts (ISO 4032, ASME B18.2.2), flat washers (ISO 7089, SAE),
dowel pins (ISO 2338), ball bearings (the 600, 6000 and 6200 series) and spur gears (module and teeth, FreeCAD's
involute gear). Each is made as a part of the design (a Part Design body) whose shape carries its
building block points (studio.services.blocks): a screw's thread, a nut's threaded hole, a washer's hole, a pin, a
bearing's bore and outside, a gear's bore. A part made from the library keeps what it is (its item, size and
length), so it can be made again at another size (`resize`), and its holes follow (studio.services.holes_for).

The user's own: a part saved to the library (`save`) is kept as a design file of its own in the user's library
folder, with its building block points; it comes in as a copy (studio.services.assembly.insert).

Placing (`insert`): at a building block point it fits (snapped, joint made), on a face, or at each point of a
sketch (one per point), the part pointing into the face; with nothing to go on, beside the design.
"""

import os
from dataclasses import dataclass

import FreeCAD

from studio.services import assembly

V = FreeCAD.Vector
IN = 25.4
ITEM = "StudioLibraryItem"  # on a part made from the library: what it is
SIZE = "StudioLibrarySize"
LENGTH = "StudioLibraryLength"
FREE = "StudioSpringFree"  # a spring's own length, longer than LENGTH (as built) when squeezed into its room


@dataclass(frozen=True)
class Screw:  # socket head cap screw
    name: str
    d: float  # mm
    head: float  # head diameter
    height: float  # head height
    key: float  # hex socket across flats


@dataclass(frozen=True)
class FlatScrew:  # countersunk (flat head) socket screw
    name: str
    d: float  # mm
    head: float  # head diameter (theoretical sharp)
    key: float  # hex socket across flats
    angle: float  # the head's cone, degrees

    @property
    def height(self):
        """The head's height: its cone from its diameter down to the screw's."""
        import math

        return (self.head - self.d) / 2 / math.tan(math.radians(self.angle / 2))


@dataclass(frozen=True)
class Nut:
    name: str
    d: float
    flats: float
    height: float


@dataclass(frozen=True)
class Washer:
    name: str
    inner: float
    outer: float
    thick: float


@dataclass(frozen=True)
class Bearing:
    name: str
    bore: float
    outer: float
    width: float


SCREWS = [Screw(*row) for row in (
    ("M3", 3, 5.5, 3, 2.5), ("M4", 4, 7, 4, 3), ("M5", 5, 8.5, 5, 4), ("M6", 6, 10, 6, 5), ("M8", 8, 13, 8, 6),
    ("M10", 10, 16, 10, 8), ("M12", 12, 18, 12, 10),
    ("#6", 0.138 * IN, 0.226 * IN, 0.138 * IN, 7 / 64 * IN), ("#8", 0.164 * IN, 0.270 * IN, 0.164 * IN, 9 / 64 * IN),
    ("#10", 0.190 * IN, 0.312 * IN, 0.190 * IN, 5 / 32 * IN), ("1/4", 0.25 * IN, 0.375 * IN, 0.25 * IN, 3 / 16 * IN),
    ("5/16", 0.3125 * IN, 0.469 * IN, 0.3125 * IN, 1 / 4 * IN), ("3/8", 0.375 * IN, 0.562 * IN, 0.375 * IN, 5 / 16 * IN),
    ("1/2", 0.5 * IN, 0.75 * IN, 0.5 * IN, 3 / 8 * IN))]
FLAT_SCREWS = [FlatScrew(*row) for row in (
    ("M3", 3, 6.72, 2, 90), ("M4", 4, 8.96, 2.5, 90), ("M5", 5, 11.2, 3, 90), ("M6", 6, 13.44, 4, 90),
    ("M8", 8, 17.92, 5, 90), ("M10", 10, 22.4, 6, 90), ("M12", 12, 26.88, 8, 90),
    ("#6", 0.138 * IN, 0.307 * IN, 5 / 64 * IN, 82), ("#8", 0.164 * IN, 0.359 * IN, 3 / 32 * IN, 82),
    ("#10", 0.190 * IN, 0.411 * IN, 1 / 8 * IN, 82), ("1/4", 0.25 * IN, 0.531 * IN, 5 / 32 * IN, 82),
    ("5/16", 0.3125 * IN, 0.656 * IN, 3 / 16 * IN, 82), ("3/8", 0.375 * IN, 0.781 * IN, 7 / 32 * IN, 82),
    ("1/2", 0.5 * IN, 0.937 * IN, 5 / 16 * IN, 82))]
NUTS = [Nut(*row) for row in (
    ("M3", 3, 5.5, 2.4), ("M4", 4, 7, 3.2), ("M5", 5, 8, 4.7), ("M6", 6, 10, 5.2), ("M8", 8, 13, 6.8),
    ("M10", 10, 16, 8.4), ("M12", 12, 18, 10.8),
    ("#6", 0.138 * IN, 0.3125 * IN, 0.109 * IN), ("#8", 0.164 * IN, 0.344 * IN, 0.125 * IN),
    ("#10", 0.190 * IN, 0.375 * IN, 0.125 * IN), ("1/4", 0.25 * IN, 0.4375 * IN, 0.219 * IN),
    ("5/16", 0.3125 * IN, 0.5 * IN, 0.266 * IN), ("3/8", 0.375 * IN, 0.5625 * IN, 0.328 * IN),
    ("1/2", 0.5 * IN, 0.75 * IN, 0.4375 * IN))]
WASHERS = [Washer(*row) for row in (
    ("M3", 3.2, 7, 0.5), ("M4", 4.3, 9, 0.8), ("M5", 5.3, 10, 1), ("M6", 6.4, 12, 1.6), ("M8", 8.4, 16, 1.6),
    ("M10", 10.5, 20, 2), ("M12", 13, 24, 2.5),
    ("#6", 0.156 * IN, 0.375 * IN, 0.049 * IN), ("#8", 0.188 * IN, 0.438 * IN, 0.049 * IN),
    ("#10", 0.219 * IN, 0.5 * IN, 0.049 * IN), ("1/4", 0.281 * IN, 0.625 * IN, 0.065 * IN),
    ("5/16", 0.344 * IN, 0.688 * IN, 0.065 * IN), ("3/8", 0.406 * IN, 0.812 * IN, 0.065 * IN),
    ("1/2", 0.531 * IN, 1.062 * IN, 0.095 * IN))]
PINS = ["2", "3", "4", "5", "6", "8", "10"]  # dowel pin diameters, mm (ISO 2338)
PINS_INCH = ["1/16", "3/32", "1/8", "5/32", "3/16", "1/4", "5/16", "3/8", "1/2"]  # in (ASME B18.8.2)
BEARINGS = [Bearing(*row) for row in (
    ("625", 5, 16, 5), ("626", 6, 19, 6), ("608", 8, 22, 7), ("6000", 10, 26, 8), ("6001", 12, 28, 8),
    ("6002", 15, 32, 9), ("6003", 17, 35, 10), ("6004", 20, 42, 12), ("6200", 10, 30, 9), ("6201", 12, 32, 10),
    ("6202", 15, 35, 11))]

ITEMS = {
    "Socket head screw": [s.name for s in SCREWS],
    "Countersunk screw": [s.name for s in FLAT_SCREWS],
    "Hex nut": [n.name for n in NUTS],
    "Washer": [w.name for w in WASHERS],
    "Dowel pin": [f"{p} mm" for p in PINS] + [f"{p} in" for p in PINS_INCH],
    "Ball bearing": [b.name for b in BEARINGS],
    "Spur gear": ["module 1", "module 1.5", "module 2", "module 0.5", "48 DP", "32 DP", "24 DP", "20 DP"],
    # by its outside diameter; its length is its free length (POLISH #157)
    "Compression spring": ["3/16 in", "1/4 in", "5/16 in", "3/8 in", "1/2 in", "4 mm", "6 mm", "8 mm", "10 mm",
                           "12 mm"],
}
HAS_LENGTH = {"Socket head screw": 20.0, "Countersunk screw": 20.0, "Dowel pin": 20.0,
              "Compression spring": 20.0}  # to start with, mm
LENGTH_INCH = 0.75 * IN  # an inch size's length to start with
GEAR = {"teeth": 20, "width": 8.0, "bore": 5.0}
SPRING = {"wire": 0.1, "pitch": 4.0}  # a spring's wire, of its outside diameter; its coils' pitch, of its wire
SITS = {"Compression spring"}  # put on a part, held to it where it was put (no building block point to snap to)


def items():
    """{item: its sizes} of Studio's own parts."""
    return {k: list(v) for k, v in ITEMS.items()}


def length_to_start(item, size):
    """The length (mm) a screw or pin of `size` starts at, in its size's units; None for what has no length."""
    if item not in HAS_LENGTH:
        return None
    return LENGTH_INCH if units_of(size) == "inches" else HAS_LENGTH[item]


def module_of(size):
    """A gear's module (mm, its pitch diameter over its teeth) from its size: "module 1"; or "32 DP", an inch gear's
    diametral pitch (teeth an inch of pitch diameter, POLISH #156)."""
    if size.endswith("DP"):
        return IN / float(size.split()[0])
    return float(size.split()[1])


def pin_diameter(size):
    """A dowel pin's diameter (mm) from its size: "6 mm", "1/4 in"."""
    from fractions import Fraction

    number, unit = size.split()
    return float(Fraction(number)) * (IN if unit == "in" else 1.0)


def _row(table, name):
    for row in table:
        if row.name == name:
            return row
    raise ValueError(f"There's no {name} in the table: the sizes are {', '.join(r.name for r in table)}")


# -- making --------------------------------------------------------------------------------------------------------


def make(doc, item, size, length=None, teeth=None):
    """A new part of the design: `item` ("Socket head screw", "Hex nut", …) of `size` ("M6", "1/4", "6 mm",
    "608", "module 1"), `length` (mm) for a screw or a pin, `teeth` for a gear. Returns the part, at the origin,
    pointing up (a screw's head at the bottom, its thread up)."""
    if item not in ITEMS:
        raise ValueError(f"The library's parts are {', '.join(ITEMS)}, not {item}")
    if size not in ITEMS[item]:
        raise ValueError(f"A {item.lower()} comes in {', '.join(ITEMS[item])}, not {size}")
    body = assembly.new_part(doc)
    _remember(body, item, size, length if item in HAS_LENGTH else 0.0, teeth)
    _build(body)
    _name(body)
    return body


def _name(part):
    """Its name: what it is, numbered "(2)", "(3)" when the design has more of them (FreeCAD's own numbering
    turned "x 20" into "x 001")."""
    base = describe(part)
    taken = {p.Label for p in assembly.parts(part.Document) if p != part}
    label, n = base, 1
    while label in taken:
        n += 1
        label = f"{base} ({n})"
    part.Label = label


def describe(part):
    """A part made from the library in words: "Socket head screw M6 x 20"."""
    item, size, length = getattr(part, ITEM), getattr(part, SIZE), getattr(part, LENGTH).Value
    if item in SITS:
        length = free_length(part)
    if item in HAS_LENGTH:
        if units_of(size) == "inches":
            return f"{item} {size} x {round(length / IN, 3):g} in"
        return f"{item} {size} x {round(length, 2):g} mm"
    if item == "Spur gear":
        return f"{item} {size}, {int(getattr(part, 'StudioLibraryTeeth', GEAR['teeth']))} teeth"
    return f"{item} {size}"


def free_length(spring):
    """A library spring's own length (mm), as it is when nothing presses it."""
    free = getattr(spring, FREE, None)
    return free.Value if free is not None and free.Value > 0 else getattr(spring, LENGTH).Value


def is_library_part(part):
    return bool(getattr(part, ITEM, ""))


def resize(part, size=None, length=None, teeth=None):
    """`part` (made from the library) made again at another size or length; the holes made for it follow, and its
    snapped joints are made again where they were."""
    item = getattr(part, ITEM)
    size = getattr(part, SIZE) if size is None else size
    if size not in ITEMS[item]:
        raise ValueError(f"A {item.lower()} comes in {', '.join(ITEMS[item])}, not {size}")
    length = getattr(part, LENGTH).Value if length is None else length
    from studio.services import holes_for, snap

    held = snap.take_off(part)  # its joints name faces about to go: taken off, made again after (polish #33)
    _remember(part, item, size, length, teeth)
    if hasattr(part, FREE):
        setattr(part, FREE, length)
    for feature in reversed(list(part.Group)):  # made again from scratch (its origin stays)
        part.Document.removeObject(feature.Name)
    _build(part)
    _name(part)
    holes_for.follow(part)
    snap.put_back(part.Document, held)


def _remember(body, item, size, length, teeth):
    for kind, name, text in (("App::PropertyString", ITEM, "What it is, from the library"),
                             ("App::PropertyString", SIZE, "Its size"),
                             ("App::PropertyLength", LENGTH, "Its length (a screw's under its head, a pin's)"),
                             ("App::PropertyInteger", "StudioLibraryTeeth", "A gear's teeth")):
        if not hasattr(body, name):
            body.addProperty(kind, name, "Studio", f"The library (PLAN 5.11): {text}")
            body.setEditorMode(name, 1)  # read-only: Resize changes them
    setattr(body, ITEM, item)
    setattr(body, SIZE, size)
    setattr(body, LENGTH, float(length or 0.0))
    if teeth is not None:
        body.StudioLibraryTeeth = int(teeth)
    elif item == "Spur gear" and not body.StudioLibraryTeeth:
        body.StudioLibraryTeeth = GEAR["teeth"]


def screw_of(part):
    """A screw's row of its table (`d`, `head`, `height` of its head, `key`): a socket head's or a countersunk one's."""
    table = FLAT_SCREWS if getattr(part, ITEM) == "Countersunk screw" else SCREWS
    return _row(table, getattr(part, SIZE))


def is_countersunk(part):
    return getattr(part, ITEM, "") == "Countersunk screw"


def units_of(size):
    return "millimeters" if size.startswith("M") or size.endswith("mm") else "inches"


def _build(body):
    item, size, length = getattr(body, ITEM), getattr(body, SIZE), getattr(body, LENGTH).Value
    doc = body.Document
    # each sketch made before its pad: a pad recomputed without one says "No object linked", in red
    if item == "Socket head screw":
        row = _row(SCREWS, size)
        _pad(body, "Head", _sketch(body, -row.height, _circle(row.head / 2)), row.height)  # under z = 0
        doc.recompute()
        socket = _sketch(body, -row.height, _hexagon(row.key))
        pocket = body.newObject("PartDesign::Pocket", "Socket")
        pocket.Profile, pocket.Length, pocket.Reversed = socket, row.height * 0.6, True
        doc.recompute()
        if not pocket.isValid():  # the other way into the head
            pocket.Reversed = False
            doc.recompute()
        shank = _pad(body, "Shank", _sketch(body, 0, _circle(row.d / 2)), length)  # the thread from z = 0 up
        doc.recompute()
        _thread(body, shank, row.d / 2, units_of(size))
    elif item == "Countersunk screw":
        row = _row(FLAT_SCREWS, size)
        head = body.newObject("PartDesign::AdditiveCone", "Head")  # its flat face at the bottom, z = -height
        head.Radius1, head.Radius2, head.Height = row.head / 2, row.d / 2, row.height
        head.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]  # a primitive goes where it is attached
        head.MapMode = "FlatFace"
        head.AttachmentOffset = FreeCAD.Placement(V(0, 0, -row.height), FreeCAD.Rotation())
        doc.recompute()
        socket = _sketch(body, -row.height, _hexagon(row.key))
        pocket = body.newObject("PartDesign::Pocket", "Socket")
        pocket.Profile, pocket.Length, pocket.Reversed = socket, row.height * 0.6, True
        doc.recompute()
        if not pocket.isValid():  # the other way into the head
            pocket.Reversed = False
            doc.recompute()
        # its length overall, as the standard measures it: the thread is what is left under the head
        shank = _pad(body, "Shank", _sketch(body, 0, _circle(row.d / 2)), length - row.height)
        doc.recompute()
        _thread(body, shank, row.d / 2, units_of(size))
    elif item == "Hex nut":
        row = _row(NUTS, size)
        _pad(body, "Nut", _sketch(body, 0, _hexagon(row.flats)), row.height)
        doc.recompute()
        _threaded_hole(body, row.d, row.height, units_of(size))
    elif item == "Washer":
        row = _row(WASHERS, size)
        _pad(body, "Washer", _sketch(body, 0, _circle(row.outer / 2), _circle(row.inner / 2)), row.thick)
    elif item == "Dowel pin":
        _cylinder(body, "Pin", pin_diameter(size) / 2, length)
    elif item == "Ball bearing":
        row = _row(BEARINGS, size)
        _pad(body, "Bearing", _sketch(body, 0, _circle(row.outer / 2), _circle(row.bore / 2)), row.width)
    elif item == "Compression spring":
        _spring(body, pin_diameter(size), length)
    elif item == "Spur gear":
        module = module_of(size)
        teeth = int(body.StudioLibraryTeeth or GEAR["teeth"])
        import InvoluteGearFeature  # Part Design's involute gear (no GUI needed to make it)

        gear = doc.addObject("Part::Part2DObjectPython", "Teeth")
        InvoluteGearFeature._InvoluteGear(gear)
        gear.NumberOfTeeth = teeth
        gear.Modules = module
        body.addObject(gear)
        doc.recompute()
        pad = body.newObject("PartDesign::Pad", "Gear")
        pad.Profile, pad.Length = gear, GEAR["width"] * module
        doc.recompute()
        bore = min(GEAR["bore"] * module, teeth * module / 4)
        if units_of(size) == "inches":  # in 32nds of an inch
            bore = max(1, round(bore / (IN / 32))) * IN / 32
        sketch = _sketch(body, GEAR["width"] * module, _circle(bore / 2))
        bore = body.newObject("PartDesign::Pocket", "Bore")
        bore.Profile = sketch
        bore.Type = "ThroughAll"
    doc.recompute()


def _spring(body, outside, length):
    """A compression spring standing on z = 0, `length` tall: a ring of wire at each end (closed ends, its seats),
    open coils between."""
    import Part

    wire = outside * SPRING["wire"]
    # the seats a hair wider than the wire, inward: the coils' sides only touching theirs, the top seat failed to
    # join them at some lengths (POLISH #167)
    seat = (_circle(outside / 2), _circle(outside / 2 - 1.1 * wire))
    _pad(body, "Seat", _sketch(body, 0, *seat), wire)
    profile = body.newObject("Sketcher::SketchObject", "Wire")
    profile.Visibility = False
    profile.AttachmentSupport = [(body.Origin.OriginFeatures[4], "")]  # the XZ plane: up is the sketch's up
    profile.MapMode = "FlatFace"
    # the coils start and end half a wire into each seat, and run inside its sides: ending on a seat's face, only
    # touching it, the top seat failed at most lengths (the engine's springs drawn as nothing, POLISH #167)
    profile.addGeometry(Part.Circle(V(outside / 2 - 0.55 * wire, wire, 0), V(0, 0, 1), wire / 2))
    coils = body.newObject("PartDesign::AdditiveHelix", "Coils")
    coils.Profile = profile
    coils.ReferenceAxis = (body.Origin.OriginFeatures[2], [""])  # the Z axis
    coils.Mode = "pitch-height-angle"
    coils.Pitch = wire * SPRING["pitch"]
    coils.Height = length - 2 * wire
    _pad(body, "Top seat", _sketch(body, length - wire, *seat), wire)


def _sit(part, on):
    """`part` (a spring put on `on`) held to it Rigid where it is, by its bottom seat and the face of `on` it sits on;
    if it sits on none, nothing."""
    from studio.services import joints

    def plane_faces(p):
        return [(n, f) for n, f in enumerate(p.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomPlane"]

    if not part.Shape.Faces:
        return
    bottom = min(plane_faces(part), key=lambda nf: part.Placement.inverse().multVec(nf[1].BoundBox.Center).z)
    under = next((n for n, f in plane_faces(on) if bottom[1].distToShape(f)[0] < 1e-6), None)
    if under is None:
        return
    target = on.getLinkedObject() if on.TypeId == "App::Link" else on
    joints.make(part.Document, "Rigid", (on, [f"{target.Tip.Name}.Face{under}"]),
                (part, [f"{part.Tip.Name}.Face{bottom[0]}"]))


def _pad(body, name, sketch, length):
    pad = body.newObject("PartDesign::Pad", name)
    pad.Profile, pad.Length = sketch, length
    return pad


def _sketch(body, height, *shapes):
    """A sketch on the part's XY plane at `height`, hidden: the app draws a sketch's shapes filled, and a screw's
    showed as two flat discs (the user, 2026-12-05: "the screw is not physically appearing")."""
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Visibility = False
    sketch.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, height), FreeCAD.Rotation())
    for shape in shapes:
        if isinstance(shape, list):
            for piece in shape:
                sketch.addGeometry(piece)
        else:
            sketch.addGeometry(shape)
    body.Document.recompute()
    return sketch


def _circle(radius):
    import Part

    return Part.Circle(V(0, 0, 0), V(0, 0, 1), radius)


def _hexagon(flats):
    import math

    import Part

    r = flats / 2 / math.cos(math.pi / 6)
    corners = [V(r * math.cos(math.pi / 3 * k), r * math.sin(math.pi / 3 * k), 0) for k in range(6)]
    return [Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])]


def _cylinder(body, name, radius, height):
    cylinder = body.newObject("PartDesign::AdditiveCylinder", name)
    cylinder.Radius, cylinder.Height = radius, height
    body.Document.recompute()
    return cylinder


def _thread(body, feature, radius, units):
    from studio.services import shaft_threads

    face = next(f"Face{n}" for n, f in enumerate(feature.Shape.Faces, 1)
                if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - radius) < 1e-6
                and f.CenterOfMass.z > 0)
    shaft_threads.make(body, feature, face, units)
    body.Document.recompute()


def _threaded_hole(body, d, height, units):
    from studio.services import shaft_threads

    standard, name = shaft_threads.nearest(d, units)
    sketch = _sketch(body, height, _circle(d / 2))
    hole = body.newObject("PartDesign::Hole", "Thread")
    hole.Profile = sketch
    hole.Threaded = True
    hole.ThreadType = standard
    hole.ThreadSize = name
    hole.DepthType = "ThroughAll"
    body.Document.recompute()
    return hole


# -- the user's own ------------------------------------------------------------------------------------------------


def folder():
    """The user's library folder (made if it isn't there yet)."""
    path = os.path.join(FreeCAD.getUserAppDataDir(), "Studio", "Library")
    os.makedirs(path, exist_ok=True)
    return path


def own_parts():
    """{name: path} of the user's own parts."""
    return {os.path.splitext(name)[0]: os.path.join(folder(), name) for name in sorted(os.listdir(folder()))
            if name.lower().endswith(".fcstd")}


def save(part, name=None):
    """`part` kept in the user's library, as a design file of its own (with its building block points); its path."""
    import re

    name = name or part.Label
    safe = re.sub(r'[<>:"/\\|?*]+', "-", name).strip() or "Part"
    path = os.path.join(folder(), f"{safe}.FCStd")
    import shutil
    import tempfile

    active = FreeCAD.ActiveDocument
    copy = FreeCAD.newDocument("StudioLibraryCopy", hidden=True)
    first = tempfile.mkdtemp()
    try:
        # saved once first: FreeCAD won't copy into an unsaved file from a design that links another file (the
        # engine's piston, its spark plug linked: POLISH #182)
        copy.saveAs(os.path.join(first, "copy.FCStd"))
        copy.copyObject(part, True)
        copy.recompute()
        copy.saveAs(path)
    finally:
        FreeCAD.closeDocument(copy.Name)
        shutil.rmtree(first, ignore_errors=True)
        if active is not None and active.Name in FreeCAD.listDocuments():
            FreeCAD.setActiveDocument(active.Name)  # the design stays the one worked on
    return path


# -- placing -------------------------------------------------------------------------------------------------------


def place_at(part, origin, inward):
    """`part` (made from the library: pointing up, its thread or pin from z = 0) put at `origin` (in the design),
    pointing along `inward` (into a face)."""
    turn = FreeCAD.Rotation(V(0, 0, 1), V(inward).normalize())
    part.Placement = FreeCAD.Placement(origin, turn)
    part.Document.recompute()


def sketch_points(sketch):
    """A sketch's points, each a circle's center or a point of its own, in the design; and its normal."""
    place = sketch.getGlobalPlacement()
    points = []
    for geometry in sketch.Geometry:
        if geometry.TypeId == "Part::GeomCircle":
            points.append(place.multVec(geometry.Center))
        elif geometry.TypeId == "Part::GeomPoint":
            points.append(place.multVec(V(geometry.X, geometry.Y, geometry.Z)))
    return points, place.Rotation.multVec(V(0, 0, 1))


def insert(doc, item, size, length=None, teeth=None, at=None):
    """Parts from the library put in the design: one per place in `at` — [(origin, inward)], or [(origin, inward,
    the part picked on)] — or one beside the design (past it along X) when `at` is empty. Each snaps to a building block point it fits
    there (its joint made): on the part picked on, as far off as its own size (a bearing put where its seat's floor
    was clicked goes into the seat, engine batch 7, POLISH #98); else one right there. Returns the parts."""
    from studio.services import snap

    places = list(at or [])
    existing = assembly.parts(doc)
    made = []
    for spot in places or [None]:
        if item in SITS and spot is not None:
            made.append(_put_spring(doc, size, length, *spot))
            continue
        part = make(doc, item, size, length, teeth)
        if spot is not None:
            origin, inward, on = (tuple(spot) + (None,))[:3]
            place_at(part, origin, inward)
            if on is not None:
                snap.snap(part, near=max(2.0, _reach(part)), by="root", among=[on])
            else:
                snap.snap(part, near=max(2.0, 0.5 * _size_of(part)), by="root")
        made.append(part)
    if not places:  # in sight, not inside the design at the origin (engine batch 7, POLISH #107)
        assembly.beside(doc, existing, made)
    return made


def _put_spring(doc, size, length, origin, inward, on=None):
    """A spring put on a face at `origin` (`inward`: into it): standing out of it, round the middle of the round face
    it was put on (the tappet's foot, its stem up its middle), squeezed into the room there is (up to the part
    across from it: the guide's arm), held to the part it was put on. Its free length is `length`."""
    up = -V(inward).normalize()
    if on is not None:
        origin = _round_middle(on, origin, up)
    outside = pin_diameter(size)
    wire = outside * SPRING["wire"]
    built = length
    room, _, _ = room_from(doc, origin, up, (outside - wire) / 2, length)
    if 4 * wire < room < length:
        built = room
    part = make(doc, "Compression spring", size, built)
    part.addProperty("App::PropertyLength", FREE, "Studio", "The library: a spring's own length, unsqueezed")
    part.setEditorMode(FREE, 1)
    setattr(part, FREE, length)
    _name(part)
    place_at(part, origin, up)
    if on is not None:
        _sit(part, on)
    return part


def _round_middle(on, at, up):
    """`at` (a point picked on a face of `on`: a hair off it, the view's numbers being short) put on that face; at
    the middle of the round face it is on (inside its outer circle), if it is round."""
    import Part

    point = Part.Vertex(at)
    for face in Part.getShape(on).Faces:
        if face.Surface.TypeId != "Part::GeomPlane" or abs(abs(face.normalAt(0, 0).dot(up)) - 1) > 1e-6:
            continue
        if face.distToShape(point)[0] > 1e-2:
            continue
        normal = face.normalAt(0, 0)
        at = at - normal * (at - face.Vertexes[0].Point).dot(normal)
        best = None
        for edge in face.Edges:
            curve = edge.Curve
            if curve.TypeId == "Part::GeomCircle" and (at - curve.Center).Length < curve.Radius - 1e-6:
                if best is None or curve.Radius < best.Radius:
                    best = curve
        return V(best.Center) if best is not None else at
    return at


def room_from(doc, at, up, radius, reach, skip=()):
    """How far the nearest part is from `at` along `up`, looked for round a circle of `radius` about it (a spring's
    coils), no further than `reach`: (the distance, that part, the point met on it), or (reach, None, None)."""
    import math

    import Part

    turn = FreeCAD.Rotation(V(0, 0, 1), up)
    found = (reach, None, None)
    rays = []
    for degrees in (0, 90, 180, 270):
        a = math.radians(degrees)
        start = at + turn.multVec(V(radius * math.cos(a), radius * math.sin(a), 0)) + up * 1e-3  # off the face
        rays.append(Part.LineSegment(start, start + up * reach).toShape())
    rays = Part.Compound(rays)  # one boolean a part, not one a ray
    names = {p.Name for p in skip}
    for part in assembly.parts(doc):
        if part.Name in names:
            continue
        shape = Part.getShape(part)
        if not shape.Solids or not shape.BoundBox.intersect(rays.BoundBox):
            continue
        for edge in shape.common(rays).Edges:
            for vertex in edge.Vertexes:
                far = (vertex.Point - at).dot(up)  # the rays start alike off `at`
                if far < found[0]:
                    found = (far, part, vertex.Point)
    return found


def loose(parts):
    """Those of `parts` no joint holds: put at a spot where they fit nothing, they stay there loose (engine batch 9:
    a 120-tooth gear's 5 mm bore on the crankshaft's 4 mm stub). In the order given."""
    from studio.services import joints

    if not parts:
        return []
    made = assembly.assembly_of(parts[0].Document)
    group = assembly.joint_group(made) if made is not None else None
    held = set()
    if group is not None:
        for joint in group.Group:
            if hasattr(joint, "JointType"):
                held |= {p.Name for p in joints._joins(joint)}
    return [p for p in parts if p.Name not in held]


def _reach(part):
    box = part.Shape.BoundBox
    return max(box.XLength, box.YLength, box.ZLength)


def _size_of(part):
    box = part.Shape.BoundBox
    return min(box.XLength, box.YLength, box.ZLength)
