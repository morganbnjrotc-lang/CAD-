# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pipe along a path, like Fusion's Pipe (PLAN 4.6, docs/adr/0018).

Wires, cables and tubing: a section (a circle, its diameter; a square or a triangle, its side) swept along a
path, square to it at its start and kept square along it, centered on it. The path is a 3D Spline, a sketch
(its edges joined) or a feature's edges, in the pipe's body; the pipe follows it, so a node edit updates it.
Hollow makes a tube: the same section, smaller by the wall, swept and cut out. A **Pipe**
(`PartDesign::FeatureAdditivePython`) adds to the part, a **Pipe Cut** (`…SubtractivePython`) cuts a channel;
`set_cut` swaps one for the other in its place. A cable needn't touch the part: the body may hold separate
solids (FreeCAD's `AllowCompound`, on by default).

How: OCC's sweep (`Wire.makePipeShell`, corrected Frenet frame, round corners), whose volume is the section's
area times the path's length (measured: exact along lines and arcs; along 3D splines the surface within
3.4e-6 mm of the radius, while OCC's figure for the volume can be off by 5e-4, its integration).

Mistakes are named: a path whose edges don't join up or outside the body, a size of nothing, a wall as thick
as the pipe, and a pipe thicker than its path's tightest bend (it would cut through itself), with that bend's
radius in the message.
"""

import math

import FreeCAD
import Part

V = FreeCAD.Vector
GROUP = "Pipe"
ADD, CUT = "PartDesign::FeatureAdditivePython", "PartDesign::FeatureSubtractivePython"
NAMES = {ADD: "Pipe", CUT: "PipeCut"}
LABELS = {ADD: "Pipe", CUT: "Pipe Cut"}
SECTIONS = ("Circle", "Square", "Triangle")
SAMPLES = 64  # along each curved edge, for its tightest bend


def _length(mm):
    """A length in the document's units, for a message."""
    return FreeCAD.Units.Quantity(mm, FreeCAD.Units.Length).UserString


def _reach(section, size):
    """How far the section reaches from the path (its corners'): what a bend must be wider than."""
    return {"Circle": size / 2, "Square": size / math.sqrt(2), "Triangle": size / math.sqrt(3)}[section]


def _inradius(section, size):
    """How far the section's sides are from the path: what a wall must be thinner than."""
    return {"Circle": size / 2, "Square": size / 2, "Triangle": size / (2 * math.sqrt(3))}[section]


def _inner_size(section, size, wall):
    """The section's size smaller by the wall all round (a triangle's side shrinks by 2√3 times it)."""
    return size - 2 * wall * (math.sqrt(3) if section == "Triangle" else 1.0)


def check(section, size, hollow=False, wall=0.0):
    """Raises ValueError naming what is wrong with the section."""
    if section not in SECTIONS:
        raise ValueError(f"A pipe's section is a circle, a square or a triangle, not {section!r}")
    if size <= 0:
        raise ValueError("A pipe needs a size: the circle's diameter, or the square's or triangle's side")
    if hollow and wall <= 0:
        raise ValueError("A hollow pipe needs a wall thickness")
    if hollow and wall >= _inradius(section, size) - 1e-9:
        raise ValueError(f"The wall ({_length(wall)}) is as thick as the pipe: nothing is left inside")


def path_wire(path, subs, body):
    """The path's edges (`subs`, or all of them) joined into one wire, in the body's coordinates."""
    if body is None or path.getParentGeoFeatureGroup() != body:
        raise ValueError(f"The path ({path.Label}) must be in the same body as the pipe")
    shape = path.Shape
    edges = [shape.getElement(sub) for sub in subs] if subs else list(shape.Edges)
    if not edges:
        raise ValueError(f"The path ({path.Label}) has no edges to follow")
    chains = Part.sortEdges(edges)
    if len(chains) != 1:
        raise ValueError(f"The path's edges don't join up into one line ({len(chains)} pieces)")
    return Part.Wire(chains[0])


def tightest_bend(wire):
    """The radius of the wire's tightest bend (sampled along curved edges); infinity if it is straight."""
    tightest = math.inf
    for edge in wire.Edges:
        if isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
            continue
        first, last = edge.FirstParameter, edge.LastParameter
        for n in range(SAMPLES + 1):
            curvature = edge.curvatureAt(first + (last - first) * n / SAMPLES)
            if curvature > 1e-12:
                tightest = min(tightest, 1 / curvature)
    return tightest


def _start(wire):
    """(point, direction): where the wire starts and which way it goes there."""
    point = wire.OrderedVertexes[0].Point
    edge = wire.OrderedEdges[0]
    first, last = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
    if first.distanceToPoint(point) <= last.distanceToPoint(point):
        return point, V(edge.tangentAt(edge.FirstParameter)).normalize()
    return point, (-V(edge.tangentAt(edge.LastParameter))).normalize()


def outline(section, size, point, normal):
    """The section's outline, centered on `point`, square to `normal`."""
    if section == "Circle":
        return Part.Wire([Part.Circle(point, normal, size / 2).toShape()])
    turn = FreeCAD.Rotation(V(0, 0, 1), normal)
    across, up = turn.multVec(V(1, 0, 0)), turn.multVec(V(0, 1, 0))
    if section == "Square":
        half = size / 2
        corners = [(-half, -half), (half, -half), (half, half), (-half, half)]
    else:
        reach = size / math.sqrt(3)
        corners = [(reach * math.cos(math.radians(a)), reach * math.sin(math.radians(a))) for a in (90, 210, 330)]
    points = [point + across * a + up * b for a, b in corners]
    return Part.makePolygon(points + points[:1])


def _sweep(wire, section_wire):
    return wire.makePipeShell([section_wire], True, False, 2)  # a solid; corrected Frenet; round corners


def tool(wire, section, size, hollow=False, wall=0.0):
    """The pipe's solid along `wire`."""
    check(section, size, hollow, wall)
    bend = tightest_bend(wire)
    if bend < _reach(section, size):
        raise ValueError(f"The pipe is thicker than its path's tightest bend (radius {_length(bend)}): make it "
                         "thinner, or the bend wider")
    point, normal = _start(wire)
    try:
        solid = _sweep(wire, outline(section, size, point, normal))
        if hollow:
            solid = solid.cut(_sweep(wire, outline(section, _inner_size(section, size, wall), point, normal)))
    except Part.OCCError as e:
        raise RuntimeError(f"The pipe couldn't be made along that path ({e})") from e
    if not solid.isValid() or not solid.Solids or solid.Volume <= 0:
        raise RuntimeError("The pipe couldn't be made along that path")
    return solid


class PipeFeature:
    """The proxy of a Pipe (PartDesign::FeatureAdditivePython) or Pipe Cut (…SubtractivePython)."""

    def __init__(self, obj):
        obj.Proxy = self
        self.add_properties(obj)

    @staticmethod
    def add_properties(obj):
        def add(kind, name, doc, value=None):
            if not hasattr(obj, name):
                obj.addProperty(kind, name, GROUP, doc)
                if kind == "App::PropertyEnumeration":
                    setattr(obj, name, list(SECTIONS))
                if value is not None:
                    setattr(obj, name, value)

        add("App::PropertyLinkSub", "Path", "The path: a 3D Spline, a sketch or a feature's edges, in the same body")
        add("App::PropertyEnumeration", "Section", "Circle, square or triangle, square to the path", "Circle")
        add("App::PropertyLength", "Size", "The circle's diameter, or the square's or triangle's side", 6.0)
        add("App::PropertyBool", "Hollow", "A tube: the section, smaller by the wall, cut out along the path")
        add("App::PropertyLength", "Wall", "The tube's wall thickness", 1.0)

    def execute(self, obj):
        if obj.Path is None:
            raise ValueError("Pick the path the pipe follows")
        link, subs = obj.Path
        wire = path_wire(link, subs, obj.getParentGeoFeatureGroup())
        shape = tool(wire, obj.Section, obj.Size.Value, obj.Hollow, obj.Wall.Value)
        base = obj.BaseFeature.Shape.copy() if obj.BaseFeature is not None else Part.Shape()
        try:
            if obj.TypeId == CUT:
                if base.isNull():
                    raise ValueError("A pipe cut needs a part to cut into")
                result = base.cut(shape)
                if base.Volume - result.Volume < 1e-9:
                    raise ValueError("Nothing was cut: the path is off the part")
            else:
                result = shape if base.isNull() else base.fuse(shape).removeSplitter()
        except Part.OCCError as e:
            raise RuntimeError(f"The pipe couldn't be joined to the part ({e})") from e
        obj.AddSubShape = shape
        obj.Shape = result

    def onDocumentRestored(self, obj):
        self.add_properties(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _settings(pipe):
    return dict(section=pipe.Section, size=pipe.Size.Value, hollow=pipe.Hollow, wall=pipe.Wall.Value)


def make(body, path, subs=(), section="Circle", size=6.0, hollow=False, wall=1.0, cut=False):
    """A Pipe (or with `cut`, a Pipe Cut) in `body` along `path`'s edges `subs` (or all its edges)."""
    path_wire(path, subs, body)
    check(section, size, hollow, wall)
    kind = CUT if cut else ADD
    made = body.newObject(kind, NAMES[kind])
    PipeFeature(made)
    made.Label = LABELS[kind]
    made.Path = (path, list(subs))
    made.Section, made.Size, made.Hollow, made.Wall = section, size, hollow, wall
    return made


def set_cut(pipe, cut):
    """The same pipe adding (`cut` False) or cutting: Part Design's features either add or cut, so it is
    replaced by one of the other kind, in its place in the body; returns it."""
    kind = CUT if cut else ADD
    if pipe.TypeId == kind:
        return pipe
    doc, body = pipe.Document, pipe.getParentGeoFeatureGroup()
    other = doc.addObject(kind, NAMES[kind])
    PipeFeature(other)
    other.Label = LABELS[kind]
    other.Path = pipe.Path
    settings = _settings(pipe)
    other.Section, other.Size, other.Hollow, other.Wall = (settings[k] for k in ("section", "size", "hollow", "wall"))
    was_tip = body.Tip == pipe
    body.insertObject(other, pipe, True)
    body.removeObject(pipe)
    doc.removeObject(pipe.Name)
    if was_tip:
        body.Tip = other
    return other
