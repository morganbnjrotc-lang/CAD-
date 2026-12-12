# SPDX-License-Identifier: LGPL-2.1-or-later
"""The feature that made a face or an edge (the user, engine batch 3, 2026-12-11: "selecting the brim as a feature
should be easier"). A face clicked in the view belongs to the part's last feature as FreeCAD picks it (its shape holds
the whole part), so a Rectangular Pattern started from a click on the fin copied the last feature, not the fin. The
face's history (FreeCAD's element map, its topological naming) leads back to the feature that made it; a patterned
copy's leads to the feature patterned."""


def feature_of(feature, element: str):
    """The Part Design feature of `feature`'s part that made `element` ("Face12", "Edge3") of `feature`'s shape; `feature`
    itself if its history says nothing more."""
    body = feature.getParentGeoFeatureGroup()
    members = set(getattr(body, "Group", ()) or ())
    try:
        history = feature.getElementHistory(element, recursive=True)
    except Exception:
        return feature
    if isinstance(history, tuple):
        history = [history]
    made = feature
    for owner, *_ in history or ():
        if owner in members and owner.isDerivedFrom("PartDesign::Feature"):
            made = owner  # the history goes back in time: the last one is the oldest, the feature that made it
    return made
