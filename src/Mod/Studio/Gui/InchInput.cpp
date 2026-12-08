// SPDX-License-Identifier: LGPL-2.1-or-later
//
// The three ways inches are written, in every size box (engine batch 1). The user, 2026-12-07: "imperial works in
// 3 inch types, regular decimal, thou, and fractional. The default should be decimal but when you START with a .
// it should switch to thou. If you are typing in fractions you should be able to change the fractions by 64ths by
// scrolling the mouse wheel." The user picked how thou shows: "125 thou".
//
// What a box holds sets its style: a fraction ("1 1/4", "3/8") fraction style, a number starting with a point
// (".125") or a size in thou ("125 thou") thou style, any other number decimal. A box shows its value in its
// style (to the 64th; in thou; decimal is FreeCAD's own "2.50 in") and the mouse wheel steps a 64th or a thou
// (FreeCAD's own step in decimal). A box keeps its style while it lives (a property on it). Only boxes for
// lengths, while lengths show in inches: millimeters stay FreeCAD's. FreeCAD's QuantitySpinBox asks through its
// QuantitySpinBoxStyle hook (docs/CORE_PATCHES.md).

#include "InchInput.h"

#include <cmath>
#include <cstdlib>
#include <numeric>

#include <QRegularExpression>
#include <QVariant>

#include <Base/Quantity.h>
#include <Base/Unit.h>
#include <Base/UnitsApi.h>
#include <Gui/QuantitySpinBox.h>

namespace StudioGui
{
namespace
{
constexpr double mmPerInch = 25.4;
constexpr long long perInch64 = 64;
constexpr long long thouPerInch = 1000;
constexpr const char* styleProperty = "studioInchStyle";

// [sign] [whole number and a space] numerator / denominator [the rest: a unit]
const QRegularExpression& fractionPattern()
{
    static const QRegularExpression pattern(
        QStringLiteral(R"(^\s*([-+]?)\s*(?:(\d+)\s+)?(\d+)\s*/\s*(\d+)\s*(.*)$)")
    );
    return pattern;
}

QString trimmedNumber(double value, int decimals)
{
    QString text = QString::number(value, 'f', decimals);
    if (text.contains(QLatin1Char('.'))) {
        while (text.endsWith(QLatin1Char('0'))) {
            text.chop(1);
        }
        if (text.endsWith(QLatin1Char('.'))) {
            text.chop(1);
        }
    }
    return text == QLatin1String("-0") ? QStringLiteral("0") : text;
}

class InchBoxStyle: public Gui::QuantitySpinBoxStyle
{
public:
    std::optional<QString> readable(const Gui::QuantitySpinBox& box, const QString& text) override
    {
        if (!applies(box)) {
            return std::nullopt;
        }
        if (auto style = inchStyleOf(text)) {
            // Qt properties are how a box keeps its style: setting one changes nothing FreeCAD reads.
            const_cast<Gui::QuantitySpinBox&>(box).setProperty(styleProperty, static_cast<int>(*style));
        }
        return inchReadable(text);
    }

    std::optional<QString> shown(const Gui::QuantitySpinBox& box, const Base::Quantity& value) override
    {
        if (!applies(box)) {
            return std::nullopt;
        }
        return inchText(value.getValue(), styleOf(box));
    }

    std::optional<Base::Quantity> stepped(
        const Gui::QuantitySpinBox& box,
        const Base::Quantity& value,
        int steps
    ) override
    {
        if (!applies(box)) {
            return std::nullopt;
        }
        if (auto millimeters = inchStepped(value.getValue(), styleOf(box), steps)) {
            return Base::Quantity(*millimeters, Base::Unit::Length);
        }
        return std::nullopt;
    }

private:
    static bool applies(const Gui::QuantitySpinBox& box)
    {
        return box.unit() == Base::Unit::Length && Base::UnitsApi::getBasicLengthUnit() == "in";
    }

    static InchStyle styleOf(const Gui::QuantitySpinBox& box)
    {
        const QVariant style = box.property(styleProperty);
        return style.isValid() ? static_cast<InchStyle>(style.toInt()) : InchStyle::Decimal;
    }
};
}  // namespace

std::optional<InchStyle> inchStyleOf(const QString& text)
{
    QString number = text.trimmed();
    if (number.startsWith(QLatin1Char('-')) || number.startsWith(QLatin1Char('+'))) {
        number = number.mid(1).trimmed();
    }
    if (number.isEmpty()) {
        return std::nullopt;
    }
    if (fractionPattern().match(text).hasMatch()) {
        return InchStyle::Fraction;
    }
    if (number.startsWith(QLatin1Char('.'))) {
        return InchStyle::Thou;
    }
    if (!number.at(0).isDigit()) {
        return std::nullopt;  // a formula, a name
    }
    if (number.endsWith(QLatin1String("thou")) || number.endsWith(QLatin1String("mil"))) {
        return InchStyle::Thou;
    }
    return InchStyle::Decimal;
}

std::optional<QString> inchReadable(const QString& text)
{
    const QRegularExpressionMatch match = fractionPattern().match(text);
    if (!match.hasMatch()) {
        return std::nullopt;
    }
    const double denominator = match.captured(4).toDouble();
    if (denominator == 0) {
        return std::nullopt;  // FreeCAD says what's wrong with it
    }
    const double value = match.captured(2).toDouble() + match.captured(3).toDouble() / denominator;
    const QString rest = match.captured(5);
    return match.captured(1) + QString::number(value, 'g', 15)
        + (rest.isEmpty() ? QString() : QStringLiteral(" ") + rest);
}

std::optional<QString> inchText(double millimeters, InchStyle style)
{
    const double inches = millimeters / mmPerInch;
    if (style == InchStyle::Thou) {
        return trimmedNumber(inches * thouPerInch, 2) + QStringLiteral(" thou");
    }
    if (style != InchStyle::Fraction) {
        return std::nullopt;
    }
    const double scaled = inches * perInch64;
    long long n = std::llround(scaled);
    if (std::abs(scaled - static_cast<double>(n)) > 1e-6) {
        return std::nullopt;  // not a 64th: FreeCAD's decimal says what it is
    }
    const QString sign = n < 0 ? QStringLiteral("-") : QString();
    n = std::llabs(n);
    const long long whole = n / perInch64;
    const long long rest = n % perInch64;
    if (rest == 0) {
        return QStringLiteral("%1%2 in").arg(sign).arg(whole);
    }
    const long long common = std::gcd(rest, perInch64);
    const QString fraction = QStringLiteral("%1/%2").arg(rest / common).arg(perInch64 / common);
    return whole ? QStringLiteral("%1%2 %3 in").arg(sign).arg(whole).arg(fraction)
                 : QStringLiteral("%1%2 in").arg(sign, fraction);
}

std::optional<double> inchStepped(double millimeters, InchStyle style, int steps)
{
    const double inches = millimeters / mmPerInch;
    if (style == InchStyle::Fraction) {
        return static_cast<double>(std::llround(inches * perInch64) + steps) * mmPerInch / perInch64;
    }
    if (style == InchStyle::Thou) {
        return static_cast<double>(std::llround(inches * thouPerInch) + steps) * mmPerInch / thouPerInch;
    }
    return std::nullopt;
}

void installInchInput()
{
    static InchBoxStyle style;
    Gui::QuantitySpinBox::setInputStyle(&style);
}

}  // namespace StudioGui
