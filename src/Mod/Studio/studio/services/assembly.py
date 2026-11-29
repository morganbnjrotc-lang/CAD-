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
"""

import FreeCAD

ASSEMBLY = "Assembly::AssemblyObject"
JOINTS = "Assembly::JointGroup"
BODY = "PartDesign::Body"
# Studio's tools that model in a part, besides Part Design's (whose New Body makes a part instead).
MODELING = frozenset({"Sketcher_NewSketch", "Studio_Thread", "Studio_Emboss", "Studio_Pipe", "Studio_HoleChamfer",
                      "Studio_Spline3D"})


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


def new_part(doc):
    """A new part (a body) in the design; the second makes the design an assembly. Returns it."""
    existing = parts(doc)
    made = assembly_of(doc)
    if existing and made is None:
        made = doc.addObject(ASSEMBLY, "Assembly")
        made.Label = "Assembly"
        made.newObject(JOINTS, "Joints")
        for part in existing:
            group = part.getParentGroup()
            if group is not None:
                group.removeObject(part)  # a folder of the tree: the part goes into the assembly instead
            made.addObject(part)
        set_grounded(existing[0], True)
    body = doc.addObject(BODY, "Body")
    if made is not None:
        made.addObject(body)
        body.Label = f"Part {len(existing) + 1}"
    return body


def _grounds(part):
    made = part.getParentGeoFeatureGroup()
    if made is None or made.TypeId != ASSEMBLY:
        return None
    joints = joint_group(made)
    if joints is None:
        return None
    return joints, [joint for joint in joints.Group if getattr(joint, "ObjectToGround", None) == part]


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
