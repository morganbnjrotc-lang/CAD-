# SPDX-License-Identifier: LGPL-2.1-or-later
"""Threads (PLAN 3.9): modeled on export, and a fit for 3D-printed parts.

Threads stay cosmetic in the model, FreeCAD's default (a threaded hole is drilled at its tap-drill size,
no thread cut), which keeps the model light and quick; an export gets them modeled, for a printer or a
machinist. Inside `modeled(doc)` every cosmetic threaded hole is modeled; afterwards the document is as
it was, with no undo step left: the change is made in a transaction that is then rolled back.

A threaded hole's **fit** (`fit`, `set_fit`) is how much bigger (or, negative, smaller) its diameter is
made than standard, in mm: FreeCAD's custom thread clearance. FreeCAD applies it only to modeled threads;
Studio's FreeCAD applies it to cosmetic ones too, to their drilled hole (CORE_PATCHES.md), so the fit
picked on a cosmetic thread is the one an export models.

A Thread on a shaft (studio.services.shaft_threads, PLAN 3.20) counts too: its `Fit` makes the shaft that much
smaller across (looser, as a hole's makes it bigger), and an export models it while it is cosmetic.
"""

from contextlib import contextmanager

from studio.services.settings import Setting

MODEL_ON_EXPORT = Setting("Threads/ModelOnExport", True)


def is_shaft_thread(obj) -> bool:
    """Whether `obj` is a Thread on a round face (studio.services.shaft_threads)."""
    from studio.services import shaft_threads

    return isinstance(getattr(obj, "Proxy", None), shaft_threads.ThreadFeature)


def threaded(objects):
    """The threaded holes, and the Threads on shafts, among `objects`."""
    return [o for o in objects
            if (getattr(o, "TypeId", "") == "PartDesign::Hole" and o.Threaded) or is_shaft_thread(o)]


def fit(hole) -> float:
    """The thread's fit in mm on its diameter; 0 when it has none (standard)."""
    if is_shaft_thread(hole):
        return hole.Fit.Value
    if not hole.Threaded or not hole.UseCustomThreadClearance:
        return 0.0
    return hole.CustomThreadClearance.Value


def set_fit(holes, mm: float):
    """Gives each threaded hole among `holes` the fit `mm` and recomputes (the caller makes the undo step)."""
    changed = threaded(holes)
    for hole in changed:
        if is_shaft_thread(hole):
            hole.Fit = mm
            continue
        hole.UseCustomThreadClearance = True
        hole.CustomThreadClearance = mm
    documents = {hole.Document.Name: hole.Document for hole in changed}
    for document in documents.values():
        document.recompute()
    return changed


def cosmetic_holes(doc):
    """The holes with a thread that isn't modeled, and the cosmetic Threads on shafts."""
    return [o for o in doc.Objects
            if (o.TypeId == "PartDesign::Hole" and o.Threaded and not o.ModelThread)
            or (is_shaft_thread(o) and not o.Modeled)]


def _model(thread, on):
    if is_shaft_thread(thread):
        thread.Modeled = on
    else:
        thread.ModelThread = on


def not_modeled(holes):
    """Those of `holes`, inside `modeled`, whose thread didn't reach their body's shape, so an export has them
    plain: the thread's feature failed, or a feature of its body did (a chamfer on a threaded hole's edge
    loses its edge), or it wasn't recomputed at all (FreeCAD skips what depends on a failed feature: the
    sunflower's stem is drawn on the flower's hole)."""
    return [hole for hole in holes if _broken(hole) or _body_broken(hole)]


def _broken(obj):
    return not obj.isValid() or "Touched" in obj.State


def _body_broken(hole):
    body = hole.getParentGeoFeatureGroup()
    features = [body, *body.Group] if body is not None else []
    return any(_broken(o) for o in features if o.isDerivedFrom("App::GeoFeature"))


def _cut_last(doc, holes):
    """The bodies whose modeled thread broke a feature after it (a chamfer on a threaded hole's edge loses its edge:
    the engine's spark plug hole, POLISH #180) get the thread cut from the finished body instead, as a machinist
    chamfers and then taps: the material the thread takes from its own feature, taken from the body's shape. Returns
    [(body, its shape before)] to put back."""
    bodies = {}
    for hole in holes:
        if not _broken(hole) and _body_broken(hole):
            body = hole.getParentGeoFeatureGroup()
            bodies.setdefault(body.Name, (body, []))[1].append((hole, hole.Shape.copy()))
    for body, threads_of_body in bodies.values():
        for hole, _ in threads_of_body:
            _model(hole, False)
    if not bodies:
        return []
    doc.recompute()
    put_back = []
    for body, threads_of_body in bodies.values():
        if any(_body_broken(hole) for hole, _ in threads_of_body):
            continue  # broken without them too: left as it is, and said
        before = body.Shape.copy()
        shape = before
        for hole, with_thread in threads_of_body:
            groove = hole.Shape.cut(with_thread)  # in the body; its shape is placed in the body's parent
            groove.Placement = body.Placement.multiply(groove.Placement)
            shape = shape.cut(groove)
        body.Shape = shape
        body.purgeTouched()  # only what an export reads: nothing to recompute
        put_back.append((body, before))
    return put_back


def made_of(objects):
    """`objects` and everything they're made from: a part's bodies, a body's features, a link's target."""
    found = {}
    for obj in objects:
        for o in [obj, *obj.OutListRecursive]:
            found[(o.Document.Name, o.Name)] = o
    return list(found.values())


@contextmanager
def modeled(doc, among=None):
    """Models every cosmetic thread of `doc` while inside, or only those of the objects `among` and what they're
    made from (what an export writes); yields those holes."""
    holes = cosmetic_holes(doc)
    if among is not None:
        wanted = {(o.Document.Name, o.Name) for o in made_of(among)}
        holes = [hole for hole in holes if (hole.Document.Name, hole.Name) in wanted]
    if not holes:
        yield []
        return
    own_step = not doc.HasPendingTransaction  # a panel's step open: change and change back by hand
    # FreeCAD turns a hole's thread texture off when it models the thread: put it back as it was too
    textures = {hole.Name: hole.CosmeticThread for hole in holes if hasattr(hole, "CosmeticThread")}
    if own_step:
        doc.openTransaction("Model threads for export")
    put_back = []
    try:
        for hole in holes:
            _model(hole, True)
        doc.recompute()
        put_back = _cut_last(doc, holes)
        yield holes
    finally:
        for body, shape in put_back:
            body.Shape = shape
            body.purgeTouched()
        if own_step:
            doc.abortTransaction()
        else:
            for hole in holes:
                _model(hole, False)
                if hole.Name in textures:
                    hole.CosmeticThread = textures[hole.Name]
        doc.recompute()
