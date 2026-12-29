# 0033 — Joints name a part's faces and edges by the part

- **Status:** accepted (the user's try, 2026-12-06: the 1/4 in screws each in their own hole, "amazing, love it")
- **Date:** 2026-12-05

## Context

Trying the Library on 2026-12-05, the user put 1/4 in screws with clearance holes at a sketch's four corners: "the
inserting of the 1/4 in screws failed". Two screws ended up in one hole and one hole was left empty.

Each screw is seated in its hole by a joint, and the joint names the hole's round edge. Studio named it as the plate
was at that moment, through its last feature: "Hole002.Edge12". FreeCAD's assembly reads a feature's name there as
the part itself (`UtilsAssembly.fixBodyExtraFeatureInSub`; its own joint panel stores "Edge12" on the part, and it
migrates old joints that way). So the joint meant "the plate's edge 12", whatever the plate became. When the next
screw's hole was cut, the plate's edges were numbered again, edge 12 became the new hole's, and the third screw
followed it.

FreeCAD keeps an element's name stable as a part changes (its topological naming): a reference stored as "Edge12"
on the part is renumbered as features are added ("Edge12" became "Edge14" when a fifth hole was cut, and the screw
stayed). A reference through a feature can't be: it points into that feature's own shape, which never changes.

Every joint Studio makes went the same way (snap, the library's seats, gear meshes, cams and followers), so any
part that later gets another feature could send its joints to the wrong face or edge.

## Decision

Every joint Studio makes names its elements as FreeCAD's own joints do: a part design's (body's) by the body
("Edge12"), with FreeCAD's own rule for which names to drop (`fixBodyExtraFeatureInSub`: Part Design features;
a sketch's "Sketch.Vertex1" stays). It is done once, where Studio hands its spots to FreeCAD
(`studio.services.joints._reference`), so the building block points, the snap, the library and the interactions
keep working with whatever names they have.

## Consequences

- No FreeCAD file changed.
- Joints saved before this keep the old names (polish #29): since 2026-12-06 they are named again as a design is
  opened (`joints.migrate`, run by studio.shell.joints once FreeCAD has read it), what they point at kept.
- Tests: `test_library.py` (the user's four screws at a 4 × 2.5 × 1/2 in plate's corners, each in its own hole;
  red before: the third screw in the fourth hole). All of `TestStudioApp` (snap, joints, interactions, motion,
  explode) passes with the new names.
- A part linked from its own file (the engine's spark plug): since 2026-12-28 a new joint names it by the part too.
  Named by its feature, the feature's own turn counted twice and the part went to the wrong place (polish #195). Joints
  already saved by the feature are left so by `migrate`: their offset makes up for that turn.
