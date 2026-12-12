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

#include <utility>
#include <vector>

namespace StudioGui
{

/// How a feature's panel is reorganized (studio.viewmodels.feature_layouts.Layout, field for field). Names are the
/// object names of FreeCAD's widgets.
struct PanelLayout
{
    QString marker;  // a widget only this panel has
    QString size;  // the main size box, mirrored on the toolbar in the view
    std::vector<std::pair<QString, QString>> top;  // (label, field) rows on top, under Direction
    std::vector<std::pair<QString, QString>> labels;  // FreeCAD's labels renamed
    std::vector<std::pair<QString, std::vector<std::pair<QString, QString>>>> lists;  // list items renamed
    std::vector<QString> replaced;  // what Studio's rows stand for: kept, hidden
    std::vector<std::vector<QString>> more;  // (label, field) or (field) rows under More
    QString moreText;
    bool directions = true;
    bool outputs = true;
    QString twoWaysA;  // the size's label with two ways ("Distance A")
    QString oneWay;  // and otherwise ("Distance")
    std::vector<std::pair<QString, QString>> bar;  // (field, tooltip): more boxes on the toolbar (a pattern's count)
    QString flip;  // a control the toolbar's Flip stands for: a check box, or a button pressed each time
    std::vector<std::vector<QString>> actions;  // (widget, its action's text, a button's text): buttons for them
};

/// Reorganizes the open panel `layout` describes as Inventor's and shows its toolbar in the 3D view (Extrude, Cut,
/// Revolve, Revolve Cut). `output` is what the feature does now ("join", "cut", "intersect"); with `canSwitch`
/// false (an existing feature edited) the outputs that would replace it are off. `icons` maps "one way",
/// "flipped", "symmetric", "two ways", "join", "cut", "intersect", "finish", "cancel" to SVG files. False if no
/// such panel is open.
bool restyleExtrude(
    const QString& output,
    bool canSwitch,
    const std::map<std::string, QString>& icons,
    const PanelLayout& layout
);

/// Called with "join", "cut" or "intersect" when the user picks another output (kept for the app's life).
void setExtrudeOutputCallback(PyObject* callback);

}  // namespace StudioGui
