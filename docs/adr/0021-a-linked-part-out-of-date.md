# 0021 — A linked part out of date

- **Status:** accepted (2026-11-30: PLAN 5.3; the badge in the model tree the user's pick, which needs a small
  core patch; the user tried it the same day, a bracket changed from outside the app then updated: "it works")
- **Date:** 2026-11-30

## Context

PLAN 5.3: a linked file changed on disk shows a badge on its part; updating keeps where it was placed, its
joints and its color. Insert Part's Link (ADR 0020) is an `App::Link` to a part of another design. FreeCAD
opens that design with the one linking it and keeps it loaded: changed in the app, the link follows at once;
changed on disk by another app or window, the copy in memory is stale and nothing says so. FreeCAD has no
"out of date" prompt and doesn't watch files. Fusion shows a badge on the component and updates it on request.

Measured 2026-11-30 (headless, the slim Release build): a design linking a box, the box's file then saved
elsewhere (10 mm → 30 mm) while the design stays open. Reloading the linked design in place
(`Document.restore()`, what FreeCAD's Revert runs), or closing and opening it again, brings the change into
the link (30 mm), in 12 ms (`restore`) or 17 ms (close and open) for that file; the link keeps its placement and a fixed joint between it and the
design's body keeps its references and holds it where it was. `restore` keeps the document (its name, its
window), so it is the one used.

How to tell the file changed: FreeCAD writes a save date into the file at every save (`LastModifiedDate`, in
whole seconds; FreeCAD's own links stamp the files they link with it). The loaded copy has the date it was
loaded or last saved with; the file has the last save's. It sits near the start of `Document.xml` (about
1.5 KB in, in FreeCAD's examples), so reading 64 KB of it is enough.

The model tree is FreeCAD's. A link's icon comes from FreeCAD's C++ (`ViewProviderLink`); its badges from the
tree's status (hidden, error, recompute, external) and from view provider extensions, which are saved in the
file. Nothing lets another module mark an object's tree icon for a while.

## Decision

1. **Out of date = the file's save date differs from the loaded copy's**
   (`studio.services.linked_files.changed`), for each `App::Link` of a design to a part of another design
   that has a file. No snapshot of the file to keep and no file watching: the date is FreeCAD's own record
   of which save a copy is. Read again only once the file's modified time or size changed. A file gone or
   unreadable (still being written) is not out of date: there is nothing to update from. A copy is never out
   of date. A change made here follows at once, as before; a save from here sets both dates.
2. **Updating reloads the linked design in place** (`linked_files.update`: `Document.restore()`), then
   recomputes every design linking it. A link's placement, joints and color are the linking design's, so they
   stay. A linked design with changes made here and not saved asks first, since updating replaces them.
   Updating isn't an undo step, as Revert isn't.
3. **When Studio looks:** when the app comes back to the front (`applicationStateChanged`: the file was most
   likely saved by another app or window meanwhile) and when a design opens, closes or comes to the front.
   Not on a timer: nothing changes on disk while the user works here without leaving the app.
4. **The badge** (the user's pick, 2026-11-30, over a bar alone): an amber circle with an update arrow in the
   top right corner of the part's tree icon (where FreeCAD's recompute mark goes: both say "not current"),
   its tooltip naming the file. A small core patch, `ViewProvider::setBadge`: a badge by pixmap name, for the
   session only (not saved), drawn by `mergeColorfulOverlayIcons`, which every tree icon goes through; Studio
   sets it through StudioGui (`set_badge`). Logged in `docs/CORE_PATCHES.md`.
5. **The bar:** at the top of the design's view, centered, naming the design's changed files, with Update
   and × (put away until the file is saved again; the badge stays). It follows the design in front.

## Consequences

- Two saves of a file in the same second, one here and one elsewhere, look the same: the second goes unseen
  until the file is saved again. Not a case a person makes by hand.
- Only links in a design's own objects are looked at: a linked design's own links show their badges in that
  design, which is open too.
- The badge hook is generic: any Studio feature can mark a tree item for the session (a part out of date
  today; a conflict, a missing reference later) without a view provider of its own.
