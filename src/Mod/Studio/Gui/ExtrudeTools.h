// SPDX-License-Identifier: LGPL-2.1-or-later
//
// Extrude and Cut Inventor's way: their panel reorganized and a toolbar in the 3D view (engine batch 1); see
// ExtrudeTools.cpp.

#pragma once

#include <map>
#include <string>

#include <QString>

struct _object;
using PyObject = _object;

namespace StudioGui
{

/// Reorganizes the open Extrude or Cut panel as Inventor's and shows its toolbar in the 3D view. `output` is what
/// the feature does now ("join", "cut", "intersect"); with `canSwitch` false (an existing feature edited) the
/// output buttons are off. `icons` maps "one way", "flipped", "symmetric", "two ways", "join", "cut",
/// "intersect", "finish", "cancel" to SVG files. False if no Extrude or Cut panel is open.
bool restyleExtrude(const QString& output, bool canSwitch, const std::map<std::string, QString>& icons);

/// Called with "join", "cut" or "intersect" when the user picks another output (kept for the app's life).
void setExtrudeOutputCallback(PyObject* callback);

}  // namespace StudioGui
