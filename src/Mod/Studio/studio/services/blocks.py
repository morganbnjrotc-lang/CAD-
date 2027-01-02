# SPDX-License-Identifier: LGPL-2.1-or-later
"""Building block points (PLAN 5.8, docs/adr/0026).

A part's points say how it connects. Each has a kind (`KINDS`), a size (a hole's or pin's diameter, a thread's
nominal size, a slot's or tongue's width), where it is and which way it opens (out of a hole's or slot's mouth;
from a pin's root toward its tip), how deep or long, and the spot a joint takes (a round point's circle there).

**Found** on their own from the part's shape (`found`):
- a round face going all the way round, curving inward, is a hole, with a point at each mouth (a through hole has
  two); threaded when a Part Design hole there is threaded, or a Mirror's or pattern's copy of one (its thread's
  size);
- one curving outward is a pin, its point at its root (where it stands on the part), pointing to its tip; a loose
  pin, free at both ends, has a point at each end; a screw when a Thread is on it;
- two half-round faces of one size facing each other are a slot (inward) or a tongue (outward), the point at the
  middle of its mouth, its long way along them.

**Placed** by hand (`place`) on a feature's face, edge or corner, or a sketch's point: any kind (a groove, gear
teeth, a cam's face too). Kept on the part (hidden properties) as the element itself, so it follows the part as
it changes: a face, edge or corner by FreeCAD's element names, a sketch's point by its geometry.
"""

import math
from dataclasses import dataclass

import FreeCAD

from studio.services import assembly

V = FreeCAD.Vector
KINDS = ("hole", "threaded hole", "pin", "screw", "slot", "tongue", "groove", "gear teeth", "cam face")
ROUND = ("hole", "threaded hole", "pin", "screw")
TOLERANCE = 1e-6
PROBE = 0.01  # mm past a round face's end: inside the part there, or not

SPOTS = "StudioBlockSpots"
KIND_LIST = "StudioBlockKinds"
SIZE_LIST = "StudioBlockSizes"
WHERE_LIST = "StudioBlockWhere"  # a sketch's point: "geo G P"; else ""


@dataclass(eq=False)
class Point:
    kind: str
    size: float  # mm
    origin: FreeCAD.Vector  # in the design
    direction: FreeCAD.Vector  # out of a hole's mouth, from a pin's root to its tip
    depth: float = 0.0  # a hole's or slot's depth, a pin's length
    spot: tuple = None  # (the part, [its element]): where a joint takes it
    along: FreeCAD.Vector = None  # a slot's or tongue's long way
    length: float = 0.0  # a slot's or tongue's overall length
    thread: str = ""  # a thread's size name ("M6x1.0", "1/4-20")
    sink: float = 0.0  # a hole's countersink or chamfer: how far its face is out from the point (a flat head sits there)
    countersunk: bool = False  # a pin's or screw's root in a cone widening away from it: it nests in a countersink
    pressed: bool = False  # a bearing's outside: pressed into its seat, held there
    placed: int = -1  # its place among the part's placed points; -1 when found

    def __eq__(self, other):
        return (isinstance(other, Point) and self.kind == other.kind and abs(self.size - other.size) < TOLERANCE
                and (self.origin - other.origin).Length < TOLERANCE
                and (self.direction - other.direction).Length < TOLERANCE and self.placed == other.placed)

    def __repr__(self):
        return f"Point({self.kind} {self.size:g} mm at {tuple(round(c, 4) for c in self.origin)})"


def points(part):
    """Every building block point of `part`: found, then placed."""
    return found(part) + placed(part)


# -- found -----------------------------------------------------------------------------------------------------


def found(part):
    """The holes, pins, threads and slots `part`'s shape has (module docstring)."""
    import Part

    # by its faces and their numbers, never their names: a part linked from another file (the spark plug) had each
    # face's name mapped again from that file's, FreeCAD's "hasher mismatch" printed hundreds of times (POLISH #119)
    shape = Part.getShape(part, noElementMap=True)
    if shape.isNull() or not shape.Solids:
        return []
    rounds, halves = round_faces(shape)
    threads = threads_on(part)
    result = []
    for surface, faces, low, high in rounds:
        result += _round_points(part, shape, surface, faces, low, high, threads)
    result += _slots(part, shape, halves)
    if _is_bearing(part):  # its outside pressed into a seat, a shaft turning in its bore (POLISH #99)
        for point in result:
            point.pressed = point.kind == "pin"
    return result


def _is_bearing(part):
    from studio.services import library

    return getattr(part, library.ITEM, "") == "Ball bearing"


def round_faces(shape):
    """Round faces grouped by their cylinder, a stretch along its axis going all the way round each (one going round
    in pieces counts once): [(a cylinder, its faces, its span along the axis)]; and the half-round ones [(face,
    cylinder)]. Stretches of one cylinder apart along it are each their own: the crankcase's two bearing seats, one
    in each boss, were taken for one face going round twice (engine batch 7, POLISH #96)."""
    groups = []
    halves = []
    for face in shape.Faces:
        surface = face.Surface
        if surface.TypeId != "Part::GeomCylinder":
            continue
        for group in groups:
            other = group[0]
            if (abs(other.Radius - surface.Radius) < TOLERANCE and other.Axis.cross(surface.Axis).Length < TOLERANCE
                    and _off_axis(other, surface.Center) < TOLERANCE):
                group[1].append(face)
                break
        else:
            groups.append([surface, [face]])
        u0, u1, v0, v1 = face.ParameterRange
        if abs((u1 - u0) - math.pi) < 1e-6:
            halves.append((face, surface))
    rounds = []
    for surface, faces in groups:
        rounds += _stretches(surface, faces)
    return rounds, halves


def _stretches(surface, faces):
    """`faces` of one cylinder (`surface`) as the stretches along its axis they go all the way round: [(surface, the
    faces, low, high)], low and high along `surface`'s axis from its center."""
    axis = V(surface.Axis).normalize()
    spans = []
    for face in faces:
        u0, u1, v0, v1 = face.ParameterRange
        own = face.Surface
        ends = [(own.Center + V(own.Axis).normalize() * _param(own, v) - surface.Center).dot(axis) for v in (v0, v1)]
        spans.append((min(ends), max(ends), u1 - u0, face))
    cuts = sorted({round(end, 9) for low, high, _turn, _face in spans for end in (low, high)})
    result = []
    for low, high in zip(cuts, cuts[1:]):
        covering = [s for s in spans if s[0] <= low + TOLERANCE and s[1] >= high - TOLERANCE]
        if abs(sum(s[2] for s in covering) - 2 * math.pi) > 1e-6:
            continue  # not all the way round here: none of it, or a slot's half
        if result and abs(result[-1][3] - low) < TOLERANCE:  # going on from the stretch before
            result[-1][1].extend(s[3] for s in covering if s[3] not in result[-1][1])
            result[-1][3] = high
        else:
            result.append([surface, [s[3] for s in covering], low, high])
    return [tuple(r) for r in result]


def _param(surface, v):
    return v  # a cylinder's v runs along its axis from its center, in mm


def _off_axis(surface, point):
    axis = V(surface.Axis).normalize()
    offset = point - surface.Center
    return (offset - axis * offset.dot(axis)).Length


def curves_inward(face, surface):
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2, (v0 + v1) / 2
    on = face.valueAt(u, v)
    normal = face.normalAt(u, v)  # out of the solid
    axis = V(surface.Axis).normalize()
    offset = on - surface.Center
    radial = offset - axis * offset.dot(axis)
    return normal.dot(radial) < 0


def curve_of(edge):
    """`edge`'s curve, or None for an edge without one Python can take: the point at a dome's top or a cone's
    tip is an edge with no curve (the user's engine head, 2026-12-12: Library failed, "undefined curve type")."""
    try:
        return edge.Curve
    except TypeError:
        return None


def circle_of(edge):
    """`edge`'s circle, or None."""
    curve = curve_of(edge)
    return curve if curve is not None and curve.TypeId == "Part::GeomCircle" else None


def _inside(shape, point):
    return any(solid.isInside(point, TOLERANCE, False) for solid in shape.Solids)


def _beyond(shape, at, radius):
    """The faces beyond a round face's end at `at`: those on its round edge there but itself."""
    import Part

    for candidate in shape.Edges:
        curve = circle_of(candidate)
        if curve is not None and abs(curve.Radius - radius) < TOLERANCE and (curve.Center - at).Length < TOLERANCE:
            for face in shape.ancestorsOfType(candidate, Part.Face):
                surface = face.Surface
                if not (surface.TypeId == "Part::GeomCylinder" and abs(surface.Radius - radius) < TOLERANCE):
                    yield face
            return


def _cone(face, at, out):
    """(how far from the axis a cone beyond a round end gets, how far out along it): read from its corners, as a
    whole cone's middle is on its axis."""
    widest = reach = 0.0
    for vertex in face.Vertexes:
        offset = vertex.Point - at
        along = offset.dot(out)
        widest = max(widest, (offset - out * along).Length)
        reach = max(reach, along)
    return widest, reach


def _widening(shape, at, out, radius):
    """How far out a cone widening beyond a round face's end at `at` reaches (a countersink, a chamfered mouth, a
    countersunk head); 0 if there is none."""
    for face in _beyond(shape, at, radius):
        if face.Surface.TypeId == "Part::GeomCone":
            widest, reach = _cone(face, at, out)
            return reach if widest > radius + TOLERANCE else 0.0
    return 0.0


def _open(shape, at, out, radius, inward=False):
    """Whether a round face's end opens out of the part, read from the face beyond its round edge there: a flat
    face facing out is an opening (a top, a counterbore's floor); one facing back is a bottom; a hole's cone
    widening out is a countersink (open), narrowing is a drill point (closed); a pin's narrowing is a chamfered tip
    (open: the crankshaft's flywheel seat, POLISH #97), widening it stands on. Otherwise, whether it is clear just
    past the end."""
    for face in _beyond(shape, at, radius):
        surface = face.Surface
        if surface.TypeId == "Part::GeomPlane":
            u0, u1, v0, v1 = face.ParameterRange
            facing = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).dot(out)
            if facing > 0.99:
                return True
            if facing < -0.99:
                return False
        elif surface.TypeId == "Part::GeomCone":
            widest, _reach = _cone(face, at, out)
            widens = widest > radius + TOLERANCE
            return widens if inward else not widens
    return not _inside(shape, at + out * PROBE)


def _round_points(part, shape, surface, faces, low, high, threads):
    axis = V(surface.Axis).normalize()
    ends = [(surface.Center + axis * low, axis * -1), (surface.Center + axis * high, axis)]
    inward = curves_inward(faces[0], surface)
    size = 2 * surface.Radius
    depth = high - low
    open_ends = [(at, out) for at, out in ends if _open(shape, at, out, surface.Radius, inward)]
    result = []
    if inward:  # a hole: a point at each mouth, facing out of it
        for at, out in open_ends:
            result.append(Point("hole", size, at, out, depth, _spot(part, shape, at, surface.Radius, faces),
                                sink=_widening(shape, at, out, surface.Radius)))
    elif len(open_ends) == 1:  # a pin standing on the part: its root is the other end
        (tip, out), = open_ends
        root = next(at for at, _ in ends if (at - tip).Length > TOLERANCE)
        result.append(Point("pin", size, root, out, depth, _spot(part, shape, root, surface.Radius, faces),
                            countersunk=_widening(shape, root, out * -1, surface.Radius) > 0))
    elif len(open_ends) == 2:  # a loose pin: either end first
        for at, out in ends:
            result.append(Point("pin", size, at, out * -1, depth, _spot(part, shape, at, surface.Radius, faces)))
    for point in result:
        for thread in threads:
            if thread["kind"] != ("threaded hole" if inward else "screw"):
                continue
            if (thread["axis"].cross(axis).Length < 1e-6 and _off_axis(surface, thread["at"]) < 1e-4
                    and abs(size - thread["size"]) < 0.25 * thread["size"]):
                point.kind = thread["kind"]
                point.size = thread["size"]
                point.thread = thread["name"]
    return result


def _spot(part, shape, center, radius, faces=()):
    """(part, [element]): the round edge centered at `center`, as a joint takes it; else the round face itself (a
    hole through a round wall, its ends no circles: the piston's wrist pin hole, POLISH #101)."""
    for n, edge in enumerate(shape.Edges, 1):
        curve = circle_of(edge)
        if curve is not None and abs(curve.Radius - radius) < TOLERANCE and (curve.Center - center).Length < TOLERANCE:
            return part, [_sub(part, f"Edge{n}")]
    for face in faces:
        for n, candidate in enumerate(shape.Faces, 1):
            if candidate.isSame(face):
                return part, [_sub(part, f"Face{n}")]
    return None


def _sub(part, element):
    tip = getattr(part, "Tip", None)
    return f"{tip.Name}.{element}" if tip is not None else element


def threads_on(part):
    """The part's threads: Part Design's threaded holes and Studio's Threads on round faces, each as
    {kind, at (a point on its axis), axis, size (major diameter), name}, a hole's with what a drawing says of it
    (`said`) and how deep it goes (`depth`, None: as deep as the hole)."""
    from studio.services import holes, shaft_threads, threads

    found_threads = []
    place = assembly.placement_of(part)
    for obj in getattr(part, "Group", []):
        if obj.TypeId == "PartDesign::Hole" and obj.Threaded and obj.Profile:
            centers, _start, normal = holes._centers_and_plane(obj)  # its sketch's circles and points
            try:
                size = shaft_threads.size(obj.ThreadType, obj.ThreadSize).diameter
            except Exception:  # noqa: BLE001 (a size not in the tables: the hole's own)
                size = obj.Diameter.Value
            note = {"name": obj.ThreadSize, "said": shaft_threads.said(obj.ThreadType, obj.ThreadSize, obj.ThreadClass),
                    "depth": None if obj.ThreadDepthType == "Hole Depth" else obj.ThreadDepth.Value}
            for move in [FreeCAD.Matrix()] + _copies(place, obj):
                for center in centers:
                    at = move.multVec(center)
                    axis = (move.multVec(center + normal) - at).normalize()
                    found_threads.append({"kind": "threaded hole", "at": at, "axis": axis, "size": size, **note})
        elif threads.is_shaft_thread(obj) and obj.Face:
            feature, (face_name,) = obj.Face[0], obj.Face[1][:1]
            try:
                face = feature.Shape.getElement(face_name)
            except Exception:  # noqa: BLE001 (its face gone)
                continue
            at = place.multVec(face.Surface.Center)
            axis = place.Rotation.multVec(face.Surface.Axis)
            found_threads.append({"kind": "screw", "at": at, "axis": axis, "size": obj.ThreadDiameter.Value,
                                  "name": obj.ThreadSize})
    return found_threads


def _copies(place, feature):
    """Where Mirror and the patterns after `feature` in its part (at `place`) copy it to: a matrix each, in the
    design's frame."""
    import _PartDesign  # Part Design's own: its features' copies are in its C++ only (docs/CORE_PATCHES.md)

    frame = place.toMatrix()
    return [frame * copy * frame.inverse() for copy in _PartDesign.copiesOf(feature)]


def _slots(part, shape, halves):
    """Slots and tongues: two half-round faces of one size, axes side by side, bulging away from each other."""
    result = []
    used = set()
    for i, (face, surface) in enumerate(halves):
        for j in range(i + 1, len(halves)):
            if i in used or j in used:
                continue
            other_face, other = halves[j]
            if abs(surface.Radius - other.Radius) > TOLERANCE or surface.Axis.cross(other.Axis).Length > 1e-6:
                continue
            axis = V(surface.Axis).normalize()
            between = other.Center - surface.Center
            between = between - axis * between.dot(axis)
            if between.Length < TOLERANCE:
                continue
            middle = surface.Center + between * 0.5
            if not (_bulges_away(face, surface, middle, axis) and _bulges_away(other_face, other, middle, axis)):
                continue
            v_here = face.ParameterRange[2:]
            low, high = min(v_here), max(v_here)
            inward = curves_inward(face, surface)
            used.update((i, j))
            ends = [(middle + axis * low, axis * -1), (middle + axis * high, axis)]
            opens = [(at, out) for at, out in ends if _open(shape, at, out, surface.Radius, inward)]
            width, along, length = 2 * surface.Radius, V(between).normalize(), between.Length + 2 * surface.Radius

            def spot(at, surface=surface, axis=axis, low=low, high=high):
                """A joint's spot: the half-round edge at that end (its frame set exactly by snapping)."""
                end = low if (at - (middle + axis * low)).Length < TOLERANCE else high
                return _spot(part, shape, surface.Center + axis * end, surface.Radius)

            if inward:  # a slot: a point at each mouth, facing out of it
                for at, out in opens:
                    result.append(Point("slot", width, at, out, high - low, spot(at), along, length))
            elif len(opens) == 1:  # a tongue standing on the part: its root the other end
                (tip, out), = opens
                root = next(at for at, _ in ends if (at - tip).Length > TOLERANCE)
                result.append(Point("tongue", width, root, out, high - low, spot(root), along, length))
            elif len(opens) == 2:  # a loose one: either end first
                for at, out in ends:
                    result.append(Point("tongue", width, at, out * -1, high - low, spot(at), along, length))
    return result


def _bulges_away(face, surface, middle, axis):
    centre = face.CenterOfMass
    offset = centre - surface.Center
    offset = offset - axis * offset.dot(axis)
    toward = middle - surface.Center
    toward = toward - axis * toward.dot(axis)
    return offset.dot(toward) < 0


# -- placed -----------------------------------------------------------------------------------------------------


def place(part, kind, feature, element, size=None):
    """A `kind` point placed on `feature`'s `element` ("Face6", "Edge3", "Vertex2"; a sketch's point), in `part`;
    its size the element's (a round edge's or face's diameter) unless given. Returns its place."""
    point = preview(part, kind, feature, element)
    where = _where(feature, element)
    _ensure(part)
    spots = list(getattr(part, SPOTS))
    spots.append((feature, element))
    setattr(part, SPOTS, spots)
    setattr(part, KIND_LIST, list(getattr(part, KIND_LIST)) + [kind])
    chosen = point.size if size is None else float(size)
    setattr(part, SIZE_LIST, list(getattr(part, SIZE_LIST)) + [chosen])
    setattr(part, WHERE_LIST, list(getattr(part, WHERE_LIST)) + [where])
    return len(spots) - 1


def preview(part, kind, feature, element):
    """The point `place` would place (its size the element's), placing nothing."""
    if kind not in KINDS:
        raise ValueError(f"A building block point's kind is one of {', '.join(KINDS)}, not {kind}")
    if assembly.part_of(feature) != part:
        raise ValueError(f"{feature.Label} isn't in {part.Label}: a point goes on one of its own features")
    return _placed_point(part, feature, element, _where(feature, element), kind, 0.0, -1)


def _where(feature, element):
    if feature.TypeId == "Sketcher::SketchObject" and element.startswith("Vertex"):
        geo, pos = feature.getGeoVertexIndex(int(element[len("Vertex"):]) - 1)
        return f"geo {geo} {pos}"
    return ""


def placed(part):
    """The points placed on `part` by hand, where they are now."""
    if not hasattr(part, SPOTS):
        return []
    result = []
    spots = getattr(part, SPOTS)
    kinds, sizes, wheres = getattr(part, KIND_LIST), getattr(part, SIZE_LIST), getattr(part, WHERE_LIST)
    for n, (feature, subs) in enumerate(spots):
        element = subs[0] if isinstance(subs, (list, tuple)) else subs
        try:
            result.append(_placed_point(part, feature, element, wheres[n], kinds[n], sizes[n], n))
        except Exception as e:  # noqa: BLE001 (its element gone: left out, said)
            FreeCAD.Console.PrintWarning(f"Studio: {part.Label}'s building block point {n + 1} has lost its "
                                         f"place: {e}\n")
    return result


def remove(part, index):
    """Takes the `index`th placed point away."""
    for name in (SPOTS, KIND_LIST, SIZE_LIST, WHERE_LIST):
        values = list(getattr(part, name))
        del values[index]
        setattr(part, name, values)


def _ensure(part):
    if hasattr(part, SPOTS):
        return
    for kind, name, text in (("App::PropertyLinkSubListChild", SPOTS, "Where each placed point is"),
                             ("App::PropertyStringList", KIND_LIST, "Each placed point's kind"),
                             ("App::PropertyFloatList", SIZE_LIST, "Each placed point's size, mm"),
                             ("App::PropertyStringList", WHERE_LIST, "A sketch point's geometry, for each")):
        part.addProperty(kind, name, "Studio", f"Building block points (PLAN 5.8): {text}")
        part.setEditorMode(name, 2)


def _placed_point(part, feature, element, where, kind, size, index):
    import Part

    if where:  # a sketch's point, by its geometry
        _, geo, pos = where.split()
        place = feature.getGlobalPlacement()
        origin = place.multVec(feature.getPoint(int(geo), int(pos)))
        return Point(kind, size, origin, place.Rotation.multVec(V(0, 0, 1)), placed=index)
    shape = Part.getShape(part)
    sub = part.getSubObject(f"{feature.Name}.{element}") if feature != part else part.getSubObject(element)
    if sub is None:
        raise ValueError(f"{element} of {feature.Label} is gone")
    if sub.ShapeType == "Vertex":
        up = part.getGlobalPlacement().Rotation.multVec(V(0, 0, 1)) if hasattr(part, "getGlobalPlacement") else V(0, 0, 1)
        return Point(kind, size, sub.Point, up, placed=index)
    if sub.ShapeType == "Edge" and sub.Curve.TypeId == "Part::GeomCircle":
        direction = V(sub.Curve.Axis).normalize()
        flat = [f for f in shape.ancestorsOfType(_same_edge(shape, sub), Part.Face)
                if f.Surface.TypeId == "Part::GeomPlane"] if _same_edge(shape, sub) is not None else []
        if flat:
            u0, u1, v0, v1 = flat[0].ParameterRange
            direction = flat[0].normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        return Point(kind, size or 2 * sub.Curve.Radius, sub.Curve.Center, direction, placed=index,
                     spot=(part, [_sub(part, element) if feature == getattr(part, "Tip", None) else
                                  f"{feature.Name}.{element}"]))
    if sub.ShapeType == "Face":
        u0, u1, v0, v1 = sub.ParameterRange
        if sub.Surface.TypeId == "Part::GeomCylinder":
            axis = V(sub.Surface.Axis).normalize()
            middle = sub.Surface.Center + axis * ((v0 + v1) / 2)
            return Point(kind, size or 2 * sub.Surface.Radius, middle, axis, abs(v1 - v0), placed=index)
        return Point(kind, size, sub.CenterOfMass, sub.normalAt((u0 + u1) / 2, (v0 + v1) / 2), placed=index)
    middle = sub.valueAt((sub.FirstParameter + sub.LastParameter) / 2) if sub.ShapeType == "Edge" else sub.CenterOfMass
    return Point(kind, size, middle, V(0, 0, 1), placed=index)


def _same_edge(shape, edge):
    for candidate in shape.Edges:
        curve = curve_of(candidate)
        if candidate.isSame(edge) or (curve is not None and curve.TypeId == edge.Curve.TypeId
                                      and (candidate.CenterOfMass - edge.CenterOfMass).Length < TOLERANCE
                                      and abs(candidate.Length - edge.Length) < TOLERANCE):
            return candidate
    return None
