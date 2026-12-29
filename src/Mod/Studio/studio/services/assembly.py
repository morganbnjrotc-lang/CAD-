# SPDX-License-Identifier: LGPL-2.1-or-later
"""One design, many parts, like Fusion's (PLAN 5.1, docs/adr/0019).

A part is a Part Design body (or an `App::Part`, or a link to one, as other files bring). New Part in an empty
design makes the first body; once the design has a part, the next one makes it an assembly, quietly:
FreeCAD's assembly (`Assembly::AssemblyObject`, labelled "Assembly", with its Joints group) is added, the
design's parts go into it, where they were, the first is grounded (the solver needs one part held still for
the others to move against), and the new part joins them, named "Part 2", "Part 3"… by its place. Bodies go
in directly, not wrapped and linked as FreeCAD's own New Part does. Ground fixes or frees a part: FreeCAD's
grounded joint in the assembly's Joints group. No GUI here (the view provider of a grounded joint is added
when the GUI is up).

Insert Part (PLAN 5.2, docs/adr/0020) brings parts from another file: a design's linked (an `App::Link`
following the file: its assembly whole, or each of its parts; the design must have been saved, as FreeCAD
keeps the link relative to it) or copied (each of its parts together, the design's own); a STEP or IGES file
copied as one part named after it (a container holding its solids; an IGES file's straight inside, bare
surfaces sewn into solids). They join the design as New Part's do, beside its parts.
"""

import os

import FreeCAD

ASSEMBLY = "Assembly::AssemblyObject"
JOINTS = "Assembly::JointGroup"
BODY = "PartDesign::Body"
# Studio's tools that model in a part, besides Part Design's (whose New Body makes a part instead).
MODELING = frozenset({"Sketcher_NewSketch", "Studio_Thread", "Studio_Emboss", "Studio_Pipe", "Studio_HoleChamfer",
                      "Studio_Spline3D", "Studio_Flange", "Studio_Fold", "Studio_Metal"})


def wants_active_part(command):
    """Whether `command` models in the active part: started on another part's geometry, that part becomes the
    active one first, as in Fusion (PLAN 5.1)."""
    return (command.startswith("PartDesign_") and command != "PartDesign_Body") or command in MODELING


def _is_part(obj):
    if obj.TypeId in (BODY, "App::Part"):
        return True
    if obj.TypeId == "App::Link":
        linked = obj.getLinkedObject()
        return linked is not None and linked is not obj and linked.TypeId in (BODY, "App::Part", ASSEMBLY)
    return False


def placement_of(part):
    """Where `part` is in the design (its global placement); a linked part's too: an App::Link has no
    getGlobalPlacement (the engine's spark plug couldn't snap, POLISH #104)."""
    if hasattr(part, "getGlobalPlacement"):
        return part.getGlobalPlacement()
    parent = part.getParentGeoFeatureGroup()
    return (placement_of(parent) if parent is not None else FreeCAD.Placement()).multiply(part.Placement)


def assembly_of(doc):
    """The design's assembly, or None while it is one part (or none)."""
    for obj in doc.Objects:
        if obj.TypeId == ASSEMBLY and obj.getParentGeoFeatureGroup() is None:
            return obj
    return None


def joint_group(made):
    """An assembly's Joints group."""
    for obj in made.Group:
        if obj.TypeId == JOINTS:
            return obj
    return None


def new_joint(made, name, kind):
    """A new FreeCAD joint of `kind` (its joint type) in `made`'s joints, named `name`, returned. FreeCAD's joint,
    as it is made, puts the parts back where they were before the last joint's solve (its joint panel's preview
    undone): a part turned on its joint since went back, and the gear Mesh Gears had just turned (engine batch 9).
    That undo is let go first."""
    import JointObject  # FreeCAD's Assembly

    made.clearUndo()
    joint = joint_group(made).newObject("App::FeaturePython", name)
    JointObject.Joint(joint, JointObject.JointTypes.index(kind))
    return joint


def parts(doc):
    """The design's parts, in the order they were made: its assembly's, or its top-level ones."""
    made = assembly_of(doc)
    if made is not None:
        return [obj for obj in made.Group if _is_part(obj)]
    return [obj for obj in doc.Objects if _is_part(obj) and obj.getParentGeoFeatureGroup() is None]


def part_of(obj):
    """The part `obj` belongs to (a feature's body; a part itself), or None."""
    found = None
    current = obj
    while current is not None and current.TypeId != ASSEMBLY:
        if _is_part(current):
            found = current
        current = current.getParentGeoFeatureGroup()
    return found


def picked_part(top, sub=""):
    """The design's part a pick is on: `top` and `sub` as FreeCAD's selection gives them, unresolved. A click on a
    part inserted linked lands on a feature in the part's own file, whose part there is in no assembly: the part
    picked is the link (the spark plug, engine batch 7, POLISH #108). None for the assembly itself, its joints, or
    anything in no part."""
    path = top.getSubObjectList(sub) if sub else [top]
    for above, obj in zip(path, path[1:]):
        if above.TypeId == ASSEMBLY:
            return obj if _is_part(obj) else None
    return part_of(path[-1])


def _move_in(made, obj):
    group = obj.getParentGroup()
    if group is not None and group != made:
        group.removeObject(obj)  # a folder of the tree: the part goes into the assembly instead
    if obj.getParentGeoFeatureGroup() != made:
        made.addObject(obj)


def mark(made):
    """`made` marked as FreeCAD's New Assembly marks an assembly (its Type), returned: FreeCAD's joint code treats
    it as an assembly only then. Unmarked, a joint moved the part picked second, even a grounded one (the user's
    try, 2026-12-01: designs made before the mark get it when a joint is made)."""
    if made is not None and made.Type != "Assembly":
        made.Type = "Assembly"
    return made


def _join(doc, existing, new):
    """`new` parts join the design's `existing` ones: in its assembly, made (the first part grounded) once there
    are two parts; the assembly, or None."""
    made = assembly_of(doc)
    if made is None:
        if len(existing) + len(new) < 2:
            return None
        made = mark(doc.addObject(ASSEMBLY, "Assembly"))
        made.Label = "Assembly"
        made.newObject(JOINTS, "Joints")
        everyone = existing + new
        for part in everyone:
            _move_in(made, part)
        set_grounded(everyone[0], True)
        return made
    for part in new:
        _move_in(made, part)
    return made


def new_part(doc):
    """A new part (a body) in the design; the second makes the design an assembly. Returns it."""
    existing = parts(doc)
    body = doc.addObject(BODY, "Body")
    if _join(doc, existing, [body]) is not None:
        body.Label = f"Part {len(existing) + 1}"
    return body


# -- inserting from another file (PLAN 5.2) ------------------------------------------------------------------

STEP = (".step", ".stp")
IGES = (".iges", ".igs")


def _same_file(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _open(path):
    """(the design at `path`, whether it was opened here): one already open, or opened hidden."""
    for doc in FreeCAD.listDocuments().values():
        if doc.FileName and _same_file(doc.FileName, path):
            return doc, False
    return FreeCAD.openDocument(path, True), True


def _shape_box(objs):
    box = FreeCAD.BoundBox()
    for obj in objs:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull() and shape.BoundBox.isValid():
            box.add(shape.BoundBox)
    return box


def beside(doc, existing, new):
    """`new` moved past `existing` along X, a gap between, keeping their places to each other."""
    doc.recompute()
    there, coming = _shape_box(existing), _shape_box(new)
    if not there.isValid() or not coming.isValid():
        return
    gap = max(10.0, 0.1 * there.DiagonalLength)
    shift = FreeCAD.Placement(FreeCAD.Vector(there.XMax + gap - coming.XMin, 0, 0), FreeCAD.Rotation())
    for part in new:
        part.Placement = shift.multiply(part.Placement)


def _import(doc, path):
    """What FreeCAD's STEP and IGES reader brought into `doc` from `path`, in the order it made them."""
    import Import  # FreeCAD's STEP and IGES reader

    before = {obj.Name for obj in doc.Objects}
    Import.insert(path, doc.Name)
    return [obj for obj in doc.Objects if obj.Name not in before]


def _remove(doc, names):
    for name in reversed(names):
        if doc.getObject(name) is not None:  # a folder takes its origin with it
            doc.removeObject(name)


def _insert_step(doc, path, name):
    brought = _import(doc, path)
    tops = [obj for obj in brought if obj.getParentGeoFeatureGroup() is None and obj.getParentGroup() is None]
    if not any(getattr(obj, "Shape", None) is not None and obj.Shape.Solids for obj in brought):
        _remove(doc, [obj.Name for obj in brought])
        raise ValueError(f"{name} has no solids to insert")
    if len(tops) == 1 and tops[0].TypeId == "App::Part":
        part = tops[0]
    else:
        part = doc.addObject("App::Part", "Part")
        for obj in tops:
            part.addObject(obj)
    part.Label = name
    return part


def _sewn(shape):
    """`shape`'s faces sewn together: (the solids their closed shells make, the surfaces left open)."""
    import Part

    sewn = shape.copy()
    sewn.sewShape()
    solids, surfaces, pieces = [], [], [sewn]
    while pieces:
        piece = pieces.pop()
        if piece.ShapeType == "Compound":
            pieces.extend(reversed(piece.childShapes()))
        elif piece.ShapeType == "Solid":
            solids.append(piece)
        elif piece.ShapeType == "Shell" and piece.isClosed():
            solid = Part.Solid(piece)
            if solid.Volume < 0:  # its faces turned inward
                solid.complement()
            solids.append(solid)
        elif piece.ShapeType in ("Shell", "Face"):
            surfaces.append(piece)
    return solids, surfaces


def _sew_in(doc, path):
    """A file of bare surfaces (FreeCAD's own IGES, and many apps'; FreeCAD's reader makes nothing of them):
    a feature per solid they close into, and one with the surfaces left open, so nothing is lost."""
    import Part

    solids, surfaces = _sewn(Part.read(path))
    made = []
    for n, solid in enumerate(solids, 1):
        obj = doc.addObject("Part::Feature", "Solid")
        obj.Shape = solid
        obj.Label = f"Solid {n}"
        made.append(obj)
    if surfaces:
        obj = doc.addObject("Part::Feature", "Surfaces")
        obj.Shape = Part.makeCompound(surfaces)
        obj.Label = "Surfaces"
        made.append(obj)
    return made


def _insert_iges(doc, path, name):
    """An IGES file's solids, with the names it gives them, straight inside one part named after the file. IGES
    has no assemblies: FreeCAD's reader puts each named solid (a subfigure) in a folder of its own, an App::Part
    with its origin (the user's 148-part rifle came in as 1498 objects), so the solids leave their folders,
    keeping where they were."""
    brought = _import(doc, path)
    shapes = [obj for obj in brought if obj.TypeId == "Part::Feature" and not obj.Shape.isNull()
              and (obj.Shape.Solids or obj.Shape.Faces)]
    places = {obj.Name: obj.getGlobalPlacement() for obj in shapes}
    for obj in shapes:
        holder = obj.getParentGeoFeatureGroup()
        if holder is not None:
            holder.removeObject(obj)
    _remove(doc, [obj.Name for obj in brought if obj not in shapes])
    if not shapes:
        shapes = _sew_in(doc, path)
    if not shapes:
        raise ValueError(f"{name} has no solids or surfaces to insert")
    part = doc.addObject("App::Part", "Part")
    for obj in shapes:
        part.addObject(obj)
        obj.Placement = places.get(obj.Name, obj.Placement)
    part.Label = name
    return part


def insert(doc, path, link=True):
    """Parts from the file at `path` brought into the design `doc`: a design's linked (`link`) or copied, a
    STEP file's copied; they join the design beside its parts. Returns them."""
    name, suffix = os.path.splitext(os.path.basename(path))
    suffix = suffix.lower()
    existing = parts(doc)
    if suffix in STEP:
        new = [_insert_step(doc, path, name)]
    elif suffix in IGES:
        new = [_insert_iges(doc, path, name)]
    elif suffix == ".fcstd":
        if doc.FileName and _same_file(doc.FileName, path):
            raise ValueError("That is this design: a design can't be inserted into itself")
        if link and not doc.FileName:
            raise ValueError("To link a part from another file, save this design first: the link is kept "
                             "relative to its file")
        active = FreeCAD.ActiveDocument
        source, opened = _open(path)
        try:
            made = assembly_of(source)
            targets = [made] if link and made is not None else parts(source)
            if not targets:
                raise ValueError(f"{name} has no parts to insert")
            new = []
            # copied together, so a part built on another (a sketch on its face) brings that part once
            copies = [] if link else list(doc.copyObject(targets, True))
            for n, target in enumerate(targets):
                if link:
                    part = doc.addObject("App::Link", "Link")
                    part.LinkedObject = target
                else:
                    part = copies[n]
                part.Placement = target.getGlobalPlacement()  # a link's own; where it was in its file
                part.Label = target.Label
                new.append(part)
        finally:
            if opened and (not link or "new" not in locals()):
                FreeCAD.closeDocument(source.Name)
            # opening the file hidden made it the active design, and closing it left none: the next tool (or
            # Ctrl+Z) would work on the wrong one, or on nothing
            if active is not None and active.Name in FreeCAD.listDocuments():
                FreeCAD.setActiveDocument(active.Name)
        if len(new) == 1:
            new[0].Label = name
    else:
        raise ValueError(f"Insert Part takes a design (.FCStd), a STEP file (.step, .stp) or an IGES file (.iges, "
                         f".igs), not {os.path.basename(path)}")
    beside(doc, existing, new)
    _join(doc, existing, new)
    doc.recompute()
    return new


def another(part):
    """Another of `part`, a part of the design's assembly (Clone; engine batch 9's exhaust tappet): a link to it (to
    what it links, if a link), in the assembly beside the design, returned. The same shape, following the part's edits,
    placed on its own: FreeCAD's Clone made a body outside the assembly on top of the part, its shape the part's where
    it is, so it moved whenever the part did and then again on its own joints."""
    doc = part.Document
    made = assembly_of(doc)
    if made is None or part.getParentGeoFeatureGroup() != made:
        raise ValueError("Clone makes another of a part of an assembly: pick the part")
    original = part.getLinkedObject() if part.TypeId == "App::Link" else part
    existing = parts(doc)
    copy = doc.addObject("App::Link", "Link")
    copy.LinkedObject = original
    copy.Placement = FreeCAD.Placement(part.Placement)
    copy.Label = original.Label  # FreeCAD numbers it: Tappet001
    _move_in(made, copy)
    beside(doc, existing, [copy])
    doc.recompute()
    return copy


def _grounds(part):
    made = part.getParentGeoFeatureGroup()
    if made is None or made.TypeId != ASSEMBLY:
        return None
    joints = joint_group(made)
    if joints is None:
        return None
    return joints, [joint for joint in joints.Group if getattr(joint, "ObjectToGround", None) == part]


def grounding(part):
    """The joints holding `part` still (FreeCAD's grounded joints, each drawn as a red lock at the part's middle)."""
    found = _grounds(part)
    return found[1] if found else []


def is_grounded(part):
    """Whether `part` is held still in its assembly."""
    found = _grounds(part)
    return bool(found and found[1])


def set_grounded(part, grounded):
    """Grounds `part` (or frees it); whether that changed anything. Only an assembly's parts are grounded."""
    found = _grounds(part)
    if found is None:
        raise ValueError(f"{part.Label} isn't a part of an assembly: only an assembly's parts are grounded")
    joints, current = found
    if grounded and not current:
        import JointObject  # FreeCAD's Assembly module

        joint = joints.newObject("App::FeaturePython", "GroundedJoint")
        JointObject.GroundedJoint(joint, part)
        if FreeCAD.GuiUp:
            JointObject.ViewProviderGroundedJoint(joint.ViewObject)
        return True
    if not grounded and current:
        for joint in current:
            joint.Proxy.onDelete(joint, None)  # the part's placement is no longer read-only
            part.Document.removeObject(joint.Name)
        return True
    return False
