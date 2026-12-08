// SPDX-License-Identifier: LGPL-2.1-or-later
//
// The three ways inches are written, in every size box (engine batch 1, the user, 2026-12-07): decimal (2.5),
// thou (.125, shown "125 thou") and fractions (1 1/4); see InchInput.cpp.

#pragma once

#include <optional>

#include <QString>

namespace StudioGui
{

enum class InchStyle
{
    Decimal,
    Thou,
    Fraction
};

/// The style a box's text is written in, or nothing when it doesn't tell (empty, "-", a formula).
std::optional<InchStyle> inchStyleOf(const QString& text);
/// The text FreeCAD can read for a box's text: a fraction ("1 1/4 in") as a decimal ("1.25 in"); nothing when there's
/// no fraction in it.
std::optional<QString> inchReadable(const QString& text);
/// A size in millimeters as shown in a style: "1 1/4 in" (to the 64th), "125 thou"; nothing for decimal (FreeCAD's
/// own), or for a fraction that isn't a 64th.
std::optional<QString> inchText(double millimeters, InchStyle style);
/// A size in millimeters `steps` steps away in a style (a 64th, a thou); nothing for decimal (FreeCAD's own step).
std::optional<double> inchStepped(double millimeters, InchStyle style, int steps);

/// Gives every size box the inch styles while lengths show in inches (Gui::QuantitySpinBox::setInputStyle).
void installInchInput();

}  // namespace StudioGui
