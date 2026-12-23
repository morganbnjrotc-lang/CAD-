// SPDX-License-Identifier: LGPL-2.1-or-later
// Whether two parts run into each other, by their meshes: the contact check of a drag (PLAN 5.10,
// studio.services.interactions.stop_at_contact). Cutting one solid with another took 0.4 s a pair, and every step of
// a drag cut each moving part with each part round it: the engine's flywheel, dragged round, took 14 s a step.

#pragma once

#include <string>

class TopoDS_Shape;

namespace Base
{
class Placement;
}

namespace StudioGui
{

/// Whether `a` (its shape in its own frame, at `placementA`) runs into `b` (likewise). Each shape is meshed once and
/// kept by its key (the caller's: a new key for a changed shape). `a`'s mesh is shrunk inward by 0.05 mm, more than a
/// facet's chord cuts into a round face, so faces that only touch, or a shaft turning in a bore it just fits, don't
/// count; then its triangles are tried against `b`'s, near ones only (a box tree).
bool contactHit(
    const std::string& keyA,
    const TopoDS_Shape& shapeA,
    const Base::Placement& placementA,
    const std::string& keyB,
    const TopoDS_Shape& shapeB,
    const Base::Placement& placementB
);

/// The meshes kept, forgotten.
void contactForget();

}  // namespace StudioGui
