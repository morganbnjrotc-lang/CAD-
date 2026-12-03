# 0023 — Drag to move, the solver live

- **Status:** proposed (2026-12-02: PLAN 5.5; FreeCAD's own drag reused outside its assembly mode, the user's
  pick, which needs a small core patch; accepted once the user has tried it)
- **Date:** 2026-12-02

## Context

PLAN 5.5: a part grabbed in the view moves only as its joints allow, as in Fusion, where a component is
dragged straight away, with no mode to enter. Studio has no assembly mode (ADR 0019): FreeCAD's is entered only
while the Joint panel is open (ADR 0022).

FreeCAD's assembly already drags parts with its solver live (`ViewProviderAssembly`): a part on a revolute joint
turns about the joint's axis following the pointer, on a slider slides along it, on a cylindrical does both, on
a ball swivels; a part with no joint follows the pointer across the view, the parts joined to it with it; a
grounded part can't be grabbed; a part held by a rigid joint drags the part that can move; the solver's drag
steps (`AssemblyObject::preDrag`, `doDragStep`, `postDrag`) keep the joints; each drag is one undo step ("Move
part"). It only runs in FreeCAD's assembly mode: FreeCAD's viewer passes the mouse to the view provider in edit,
and the assembly's view provider checks that it is in edit. In that mode a drag also moves every picked part,
wherever it starts (a drag beside the parts, or on a grounded part, moves the picked ones: seen in the tests'
check of decision 2).

The two other ways, from FreeCAD's code: keeping the assembly in FreeCAD's mode all the time (it makes the
assembly the active object, shows FreeCAD's solver messages in the Tasks panel, shows a move gizmo on picking a
part, and leaves the mode on Esc), or Studio writing its own drag with the solver's steps (about 400 lines of
FreeCAD's drag rules copied, drifting from FreeCAD's fixes; the drag steps are C++ only).

## Decision

1. **FreeCAD's drag, without its mode** (the user's pick, 2026-12-02). A small core patch lets the assembly's
   view provider drag when it is passed the mouse outside edit mode (`mouseButtonPressed`, `mouseMove`: no edit
   check; FreeCAD's viewer still passes the mouse only to the view provider in edit, so FreeCAD itself is
   unchanged). Studio passes it the mouse (`StudioGui.drag_parts`, C++: the drag steps aren't reachable from
   Python): every 3D view gets an event callback, as the view provider in edit has (`studio.shell.part_drag`
   watches the views of designs made or opened later).
2. **The part under the pointer moves, and only it** (with what its joints bring along). Outside FreeCAD's mode
   its drag takes the part under the pointer only, not the picked ones (the same core patch): a drag on a
   grounded part or beside the parts moves nothing.
3. **A drag starts once the pointer has moved a few pixels** with the left button down on a part of the design's
   assembly (Qt's start-drag distance): a click still only picks, also with the hand's few pixels of movement
   between press and release. The part grabbed is the one under the pointer at the press. FreeCAD's picking
   takes a click's release before the view's event callbacks hear it, so the left button's release is also
   watched on the view's widget (a Qt event filter), where it comes first: a grab that didn't become a drag ends
   there (2026-12-03: without it, a clicked part followed the pointer as it moved on, no button held).
4. **Nothing is dragged** while a tool or an edit is open (a sketch, a feature's panel, the Joint panel, which
   has FreeCAD's mode and drag itself), with Ctrl or Shift held (picking), or with another button held
   (orbiting is the middle and left buttons together in FreeCAD's CAD navigation).
5. **Tests** go through FreeCAD's 3D view with synthetic mouse events, seen from the top: a revolute part turns a
   quarter turn and keeps its joint, a slider part moves along X only, a free part follows the pointer, the
   grounded base stays, one undo step, a click with a few pixels of movement picks, a drag on the grounded part
   or beside the parts leaves the picked parts, nothing with a tool open (`StudioTests.gui.test_drag`). Each guard
   was checked red without it.

## Consequences

- Dragging is FreeCAD's: its fixes and new joint kinds come with upstream merges. If upstream makes its drag work
  outside edit mode itself, drop the patch and keep Studio's event callback.
- Double-clicking a joint in the view doesn't open it outside FreeCAD's mode (FreeCAD's double-click opens its own
  joint panel, not Studio's); that is left for later.
- FreeCAD's move gizmo (the arrows shown on picking a part with no joint, in its mode) isn't shown: a free part is
  dragged as the others are.
