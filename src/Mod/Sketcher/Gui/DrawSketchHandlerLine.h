// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2022 Abdullah Tahiri <abdullah.tahiri.yo@gmail.com>     *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/


#pragma once

#include <Gui/BitmapFactory.h>
#include <Gui/Notifications.h>
#include <Gui/Command.h>
#include <Gui/CommandT.h>
#include <Gui/InputHint.h>

#include <Mod/Sketcher/App/SketchObject.h>

#include "DrawSketchDefaultWidgetController.h"
#include "DrawSketchControllableHandler.h"

#include "Utils.h"

#include <vector>
#include <algorithm>

namespace SketcherGui
{

class DrawSketchHandlerLine;

namespace ConstructionMethods
{

enum class LineConstructionMethod
{
    OnePointLengthAngle,
    OnePointWidthHeight,
    TwoPoints,
    CenterPoint,  // the middle, then one end (SolidWorks' Midpoint Line)
    End           // Must be the last one
};

}  // namespace ConstructionMethods

using DSHLineController = DrawSketchDefaultWidgetController<
    DrawSketchHandlerLine,
    /*SelectModeT*/ StateMachines::TwoSeekEnd,
    /*PAutoConstraintSize =*/2,
    /*OnViewParametersT =*/OnViewParameters<4, 4, 4, 4>,  // NOLINT
    /*WidgetParametersT =*/WidgetParameters<0, 0, 0, 0>,  // NOLINT
    /*WidgetCheckboxesT =*/WidgetCheckboxes<0, 0, 0, 0>,  // NOLINT
    /*WidgetComboboxesT =*/WidgetComboboxes<1, 1, 1, 1>,  // NOLINT
    /*WidgetLineEditsT =*/WidgetLineEdits<0, 0, 0, 0>,
    ConstructionMethods::LineConstructionMethod,
    /*bool PFirstComboboxIsConstructionMethod =*/true>;

using DSHLineControllerBase = DSHLineController::ControllerBase;

using DrawSketchHandlerLineBase = DrawSketchControllableHandler<DSHLineController>;


class DrawSketchHandlerLine: public DrawSketchHandlerLineBase
{
    Q_DECLARE_TR_FUNCTIONS(SketcherGui::DrawSketchHandlerLine)

    friend DSHLineController;
    friend DSHLineControllerBase;

public:
    explicit DrawSketchHandlerLine(
        ConstructionMethod constrMethod = ConstructionMethod::OnePointLengthAngle
    )
        : DrawSketchHandlerLineBase(constrMethod)
        , length(0.0)
        , lengthSign(0)
        , widthSign(0)
        , capturedDirection(0.0, 0.0) {};
    ~DrawSketchHandlerLine() override = default;

    void activated() override
    {
        DrawSketchHandlerLineBase::activated();
        // A&B CAD (CORE_PATCHES.md): each line starts where the last one ended, as AutoCAD's, Fusion's and
        // Inventor's do, until one ends on a point already there (the shape closes) or Escape. Off by default.
        chainLines = App::GetApplication()
                         .GetParameterGroupByPath("User parameter:BaseApp/Preferences/Mod/Sketcher/Tools")
                         ->GetBool("LineChain", false);
    }

private:
    /// Goes on from the last line's end, right after the tool was reset for the next line: true if it did.
    bool startFromLastEnd()
    {
        if (!chainNext) {
            return false;
        }
        chainNext = false;
        startPoint = chainFrom;
        centerPoint = startPoint;
        sugConstraints[0].clear();
        sugConstraints[0].push_back(AutoConstraint {Sketcher::Coincident, chainGeoId, Sketcher::PointPos::end});
        chainedTo = chainGeoId;
        moveToNextMode();  // to the end of this line, the box for its length focused
        return true;
    }

    void updateDataAndDrawToPosition(Base::Vector2d onSketchPos) override
    {
        switch (state()) {
            case SelectMode::SeekFirst: {
                if (startFromLastEnd()) {
                    return;
                }
                chainedTo = Sketcher::GeoEnum::GeoUndef;
                seekAndRenderAutoConstraint(sugConstraints[0], onSketchPos, Base::Vector2d(0.f, 0.f));

                Base::Vector2d snapPoint;
                startPoint = getLineExtensionAutoConstraintSnapPoint(snapPoint) ? snapPoint
                                                                                : onSketchPos;
                centerPoint = startPoint;  // CenterPoint: the first click is the middle

                toolWidgetManager.drawPositionAtCursor(startPoint);
            } break;
            case SelectMode::SeekSecond: {
                const Base::Vector2d anchor = isCenterPoint() ? centerPoint : startPoint;
                seekAndRenderAutoConstraint(sugConstraints[1], onSketchPos, onSketchPos - anchor);

                Base::Vector2d snapPoint;
                endPoint = getLineExtensionAutoConstraintSnapPoint(snapPoint) ? snapPoint
                                                                              : onSketchPos;
                if (isCenterPoint()) {
                    startPoint = centerPoint + (centerPoint - endPoint);  // the other end mirrors it
                }

                toolWidgetManager.drawDirectionAtCursor(endPoint, anchor);

                try {
                    CreateAndDrawShapeGeometry();
                }
                catch (const Base::ValueError&) {
                }  // equal points while hovering raise an objection that can be safely ignored
            } break;
            default:
                break;
        }
    }

    void executeCommands() override
    {
        try {
            createShape(false);

            openCommand(QT_TRANSLATE_NOOP("Command", "Add sketch line"));

            commandAddShapeGeometryAndConstraints();

            commitCommand();

            // The next line goes on from this one's end, unless it ended on the end of a line or an arc (its own
            // chain's start, a shape already there, an edge projected): the shape closes there. A center or the
            // origin closes nothing.
            chainNext = chainLines && !isCenterPoint()
                && std::none_of(sugConstraints[1].begin(), sugConstraints[1].end(), [](const AutoConstraint& ac) {
                       return ac.Type == Sketcher::Coincident
                           && (ac.PosId == Sketcher::PointPos::start || ac.PosId == Sketcher::PointPos::end)
                           && (ac.GeoId >= 0 || ac.GeoId <= Sketcher::GeoEnum::RefExt);
                   });
            chainFrom = endPoint;
            chainGeoId = getHighestCurveIndex();
        }
        catch (const Base::Exception&) {
            chainNext = false;
            Gui::NotifyError(
                sketchgui,
                QT_TRANSLATE_NOOP("Notifications", "Error"),
                QT_TRANSLATE_NOOP("Notifications", "Failed to add line")
            );

            abortCommand();
            THROWM(
                Base::RuntimeError,
                QT_TRANSLATE_NOOP(
                    "Notifications",
                    "Tool execution aborted"
                ) "\n"
            )  // This prevents constraints from being
               // applied on non existing geometry
        }
    }

    void generateAutoConstraints() override
    {
        int LineGeoId = isCenterPoint() ? lineGeoId : getHighestCurveIndex();

        // Generate temporary autoconstraints (but do not actually add them to the sketch)
        if (avoidRedundants) {
            removeRedundantHorizontalVertical(getSketchObject(), sugConstraints[0], sugConstraints[1]);
        }

        auto& ac1 = sugConstraints[0];
        auto& ac2 = sugConstraints[1];

        // Started from the last line's end: joined to it only if that line is still there, ending here
        // (Ctrl+Z may have taken it while this one was drawn).
        if (chainedTo != Sketcher::GeoEnum::GeoUndef) {
            auto* obj = getSketchObject();
            bool stands = chainedTo < LineGeoId
                && (toVector2d(obj->getPoint(chainedTo, Sketcher::PointPos::end)) - startPoint).Length()
                    < Precision::Confusion();
            if (!stands) {
                std::erase_if(ac1, [this](const AutoConstraint& ac) {
                    return ac.Type == Sketcher::Coincident && ac.GeoId == chainedTo;
                });
            }
            chainedTo = Sketcher::GeoEnum::GeoUndef;
        }

        if (isCenterPoint()) {  // the first click's constraints go to the middle point
            generateAutoConstraintsOnElement(ac1, LineGeoId + 1, Sketcher::PointPos::start);
        }
        else {
            generateAutoConstraintsOnElement(ac1, LineGeoId, Sketcher::PointPos::start);
        }
        generateAutoConstraintsOnElement(ac2, LineGeoId, Sketcher::PointPos::end);

        // Ensure temporary autoconstraints do not generate a redundancy and that the geometry
        // parameters are accurate This is particularly important for adding widget mandated
        // constraints.
        removeRedundantAutoConstraints();
    }

    void createAutoConstraints() override
    {
        // execute python command to create autoconstraints
        createGeneratedAutoConstraints(true);

        sugConstraints[0].clear();
        sugConstraints[1].clear();
    }

    std::string getToolName() const override
    {
        return "DSH_Line";
    }

    QString getCrosshairCursorSVGName() const override
    {
        if (constructionMethod() == ConstructionMethod::OnePointLengthAngle) {
            return QStringLiteral("Sketcher_Pointer_Create_Line_Polar");
        }
        else {
            return QStringLiteral("Sketcher_Pointer_Create_Line.svg");
        }
    }

    std::unique_ptr<QWidget> createWidget() const override
    {
        return std::make_unique<SketcherToolDefaultWidget>();
    }

    bool isWidgetVisible() const override
    {
        ParameterGrp::handle hGrp = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/Mod/Sketcher/Tools"
        );
        auto index = hGrp->GetInt("OnViewParameterVisibility", 1);
        return index != 0;
    };

    QPixmap getToolIcon() const override
    {
        return Gui::BitmapFactory().pixmap("Sketcher_CreateLine");
    }

    QString getToolWidgetText() const override
    {
        return QString(tr("Line Parameters"));
    }

    bool canGoToNextMode() override
    {
        if (state() == SelectMode::SeekSecond && length < Precision::Confusion()) {
            // Prevent validation of null line.
            return false;
        }
        return true;
    }

    void angleSnappingControl() override
    {
        if (state() == SelectMode::SeekSecond) {
            setAngleSnapping(true, isCenterPoint() ? centerPoint : startPoint);
        }

        else {
            setAngleSnapping(false);
        }
    }

    void onReset() override
    {
        lengthSign = 0;
        widthSign = 0;
        capturedDirection = Base::Vector2d(0.0, 0.0);
        toolWidgetManager.resetControls();
    }

    bool getStartPointOfCurrentSegment(Base::Vector2d& point) const override
    {
        if (state() == SelectMode::SeekSecond) {
            point = isCenterPoint() ? centerPoint : startPoint;
            return true;
        }
        return false;
    }

    bool isCenterPoint() const
    {
        return constructionMethod() == ConstructionMethod::CenterPoint;
    }

private:
    bool chainLines = false;  // LineChain (A&B CAD)
    bool chainNext = false;   // the line just made: the next starts at its end
    Base::Vector2d chainFrom;
    int chainGeoId = Sketcher::GeoEnum::GeoUndef;
    int chainedTo = Sketcher::GeoEnum::GeoUndef;  // the line this one goes on from
    Base::Vector2d startPoint, endPoint;
    Base::Vector2d centerPoint;  // CenterPoint: the middle, kept by a construction point there
    int lineGeoId = Sketcher::GeoEnum::GeoUndef;  // the line's id once added (CenterPoint)
    double length;

    // These store the direction sign when OVP is first set to prevent sign flipping
    int lengthSign, widthSign;
    // Direction tracking to check once OVP is locked
    Base::Vector2d capturedDirection;

    void createShape(bool onlyeditoutline) override
    {
        Q_UNUSED(onlyeditoutline);
        ShapeGeometry.clear();
        ShapeConstraints.clear();
        lineGeoId = getHighestCurveIndex() + 1;

        Base::Vector2d vecL = endPoint - startPoint;
        length = vecL.Length();
        if (length > Precision::Confusion()) {

            addLineToShapeGeometry(toVector3d(startPoint), toVector3d(endPoint), isConstructionMode());

            if (isCenterPoint()) {
                // A construction point in the middle, the ends symmetric about it, as FreeCAD's
                // center rectangle keeps its center.
                addPointToShapeGeometry(toVector3d(centerPoint), true);
                addToShapeConstraints(
                    Sketcher::Symmetric,
                    lineGeoId,
                    Sketcher::PointPos::start,
                    lineGeoId,
                    Sketcher::PointPos::end,
                    lineGeoId + 1,
                    Sketcher::PointPos::start
                );
            }
        }
    }

    std::list<Gui::InputHint> getToolHints() const override
    {
        using State = std::pair<ConstructionMethod, SelectMode>;
        using enum Gui::InputHint::UserInput;

        const Gui::InputHint switchModeHint {tr("%1 switch mode"), {KeyM}};

        auto hints = Gui::lookupHints<State>(
            {constructionMethod(), state()},
            {
                // OnePointLengthAngle method
                {.state = {ConstructionMethod::OnePointLengthAngle, SelectMode::SeekFirst},
                 .hints =
                     {
                         {tr("%1 pick first point"), {MouseLeft}},
                         switchModeHint,
                     }},
                {.state = {ConstructionMethod::OnePointLengthAngle, SelectMode::SeekSecond},
                 .hints =
                     {
                         {tr("%1 pick second point"), {MouseLeft}},
                         switchModeHint,
                     }},

                // OnePointWidthHeight method
                {.state = {ConstructionMethod::OnePointWidthHeight, SelectMode::SeekFirst},
                 .hints =
                     {
                         {tr("%1 pick first point"), {MouseLeft}},
                         switchModeHint,
                     }},
                {.state = {ConstructionMethod::OnePointWidthHeight, SelectMode::SeekSecond},
                 .hints =
                     {
                         {tr("%1 pick second point"), {MouseLeft}},
                         switchModeHint,
                     }},

                // TwoPoints method
                {.state = {ConstructionMethod::TwoPoints, SelectMode::SeekFirst},
                 .hints =
                     {
                         {tr("%1 pick first point"), {MouseLeft}},
                         switchModeHint,
                     }},
                {.state = {ConstructionMethod::TwoPoints, SelectMode::SeekSecond},
                 .hints =
                     {
                         {tr("%1 pick second point"), {MouseLeft}},
                         switchModeHint,
                     }},

                // CenterPoint method
                {.state = {ConstructionMethod::CenterPoint, SelectMode::SeekFirst},
                 .hints =
                     {
                         {tr("%1 pick the middle of the line"), {MouseLeft}},
                         switchModeHint,
                     }},
                {.state = {ConstructionMethod::CenterPoint, SelectMode::SeekSecond},
                 .hints =
                     {
                         {tr("%1 pick one end"), {MouseLeft}},
                         switchModeHint,
                     }},
            });
        if (chainedTo != Sketcher::GeoEnum::GeoUndef && state() == SelectMode::SeekSecond) {
            hints.push_back({tr("%1 stop drawing on"), {KeyEscape}});
        }
        return hints;
    }
};

template<>
auto DSHLineControllerBase::getState(int labelindex) const
{
    switch (labelindex) {
        case OnViewParameter::First:
        case OnViewParameter::Second:
            return SelectMode::SeekFirst;
            break;
        case OnViewParameter::Third:
        case OnViewParameter::Fourth:
            return SelectMode::SeekSecond;
            break;
        default:
            THROWM(Base::ValueError, "Label index without an associated machine state")
    }
}

template<>
void DSHLineController::configureToolWidget()
{
    if (!init) {  // Code to be executed only upon initialisation
        QStringList names = {
            QApplication::translate("Sketcher_CreateLine", "Point, length, angle"),
            QApplication::translate("Sketcher_CreateLine", "Point, width, height"),
            QApplication::translate("Sketcher_CreateLine", "2 points"),
            QApplication::translate("Sketcher_CreateLine", "Center point, length, angle")
        };
        toolWidget->setComboboxElements(WCombobox::FirstCombo, names);

        if (handler->isConstructionMode()) {
            toolWidget->setComboboxItemIcon(
                WCombobox::FirstCombo,
                0,
                Gui::BitmapFactory().iconFromTheme("Sketcher_CreateLineAngleLength_Constr")
            );
            toolWidget->setComboboxItemIcon(
                WCombobox::FirstCombo,
                3,
                Gui::BitmapFactory().iconFromTheme("Sketcher_CreateLineAngleLength_Constr")
            );
            toolWidget->setComboboxItemIcon(
                WCombobox::FirstCombo,
                1,
                Gui::BitmapFactory().iconFromTheme("Sketcher_CreateLineLengthWidth_Constr")
            );
            toolWidget->setComboboxItemIcon(
                WCombobox::FirstCombo,
                2,
                Gui::BitmapFactory().iconFromTheme("Sketcher_CreateLine_Constr")
            );
        }
        else {
            toolWidget->setComboboxItemIcon(
                WCombobox::FirstCombo,
                0,
                Gui::BitmapFactory().iconFromTheme("Sketcher_CreateLineAngleLength")
            );
            toolWidget->setComboboxItemIcon(
                WCombobox::FirstCombo,
                3,
                Gui::BitmapFactory().iconFromTheme("Sketcher_CreateLineAngleLength")
            );
            toolWidget->setComboboxItemIcon(
                WCombobox::FirstCombo,
                1,
                Gui::BitmapFactory().iconFromTheme("Sketcher_CreateLineLengthWidth")
            );
            toolWidget->setComboboxItemIcon(
                WCombobox::FirstCombo,
                2,
                Gui::BitmapFactory().iconFromTheme("Sketcher_CreateLine")
            );
        }
    }

    onViewParameters[OnViewParameter::First]->setLabelType(Gui::SoDatumLabel::DISTANCEX);
    onViewParameters[OnViewParameter::Second]->setLabelType(Gui::SoDatumLabel::DISTANCEY);

    if (handler->constructionMethod() == ConstructionMethod::OnePointLengthAngle
        || handler->constructionMethod() == ConstructionMethod::CenterPoint) {
        onViewParameters[OnViewParameter::Third]->setLabelType(
            Gui::SoDatumLabel::DISTANCE,
            Gui::EditableDatumLabel::Function::Dimensioning
        );
        onViewParameters[OnViewParameter::Fourth]->setLabelType(
            Gui::SoDatumLabel::ANGLE,
            Gui::EditableDatumLabel::Function::Dimensioning
        );
    }
    else if (handler->constructionMethod() == ConstructionMethod::TwoPoints) {
        onViewParameters[OnViewParameter::Third]->setLabelType(
            Gui::SoDatumLabel::DISTANCEX,
            Gui::EditableDatumLabel::Function::Positioning
        );
        onViewParameters[OnViewParameter::Fourth]->setLabelType(
            Gui::SoDatumLabel::DISTANCEY,
            Gui::EditableDatumLabel::Function::Positioning
        );
    }
    else {
        onViewParameters[OnViewParameter::Third]->setLabelType(
            Gui::SoDatumLabel::DISTANCEX,
            Gui::EditableDatumLabel::Function::Dimensioning
        );
        onViewParameters[OnViewParameter::Fourth]->setLabelType(
            Gui::SoDatumLabel::DISTANCEY,
            Gui::EditableDatumLabel::Function::Dimensioning
        );
    }
}


template<>
void DSHLineControllerBase::doEnforceControlParameters(Base::Vector2d& onSketchPos)
{
    switch (handler->state()) {
        case SelectMode::SeekFirst: {
            auto& firstParam = onViewParameters[OnViewParameter::First];
            auto& secondParam = onViewParameters[OnViewParameter::Second];

            if (firstParam->isSet) {
                onSketchPos.x = firstParam->getValue();
            }

            if (secondParam->isSet) {
                onSketchPos.y = secondParam->getValue();
            }
        } break;
        case SelectMode::SeekSecond: {
            auto& thirdParam = onViewParameters[OnViewParameter::Third];
            auto& fourthParam = onViewParameters[OnViewParameter::Fourth];

            if (handler->constructionMethod() == ConstructionMethod::OnePointWidthHeight) {
                if (thirdParam->isSet) {
                    double length = thirdParam->getValue();
                    if (fabs(length) < Precision::Confusion()) {
                        // Both cannot be 0
                        if (fourthParam->isSet) {
                            double width = fourthParam->getValue();
                            if (fabs(width) < Precision::Confusion()
                                && fourthParam->hasFinishedEditing) {
                                unsetOnViewParameter(thirdParam.get());
                                handler->lengthSign = 0;
                                return;
                            }
                        }
                    }
                    // get sign on the first time we set the OVP label, so it won't get flipped
                    // with mouse next time
                    if (handler->lengthSign == 0) {
                        handler->lengthSign = (onSketchPos.x - handler->startPoint.x) >= 0 ? 1 : -1;
                    }
                    onSketchPos.x = handler->startPoint.x + handler->lengthSign * length;
                }

                if (fourthParam->isSet) {
                    double width = fourthParam->getValue();
                    if (fabs(width) < Precision::Confusion()) {
                        // Both cannot be 0
                        if (thirdParam->isSet) {
                            double length = thirdParam->getValue();
                            if (fabs(length) < Precision::Confusion()
                                && thirdParam->hasFinishedEditing) {
                                unsetOnViewParameter(fourthParam.get());
                                handler->widthSign = 0;
                                return;
                            }
                        }
                    }
                    if (handler->widthSign == 0) {
                        handler->widthSign = (onSketchPos.y - handler->startPoint.y) >= 0 ? 1 : -1;
                    }
                    onSketchPos.y = handler->startPoint.y + handler->widthSign * width;
                }
            }
            else if (handler->constructionMethod() == ConstructionMethod::OnePointLengthAngle
                     || handler->isCenterPoint()) {
                // CenterPoint measures from the middle: a typed length is the whole line.
                const Base::Vector2d anchor = handler->isCenterPoint() ? handler->centerPoint
                                                                       : handler->startPoint;
                const double reach = handler->isCenterPoint() ? 0.5 : 1.0;

                Base::Vector2d dir = onSketchPos - anchor;
                if (dir.Length() < Precision::Confusion()) {
                    dir.x = 1.0;  // if direction null, default to (1,0)
                }
                double length = dir.Length();

                if (fourthParam->isSet) {
                    const double angle = Base::toRadians(fourthParam->getValue());
                    const Base::Vector2d ovpDir(cos(angle), sin(angle));
                    handler->capturedDirection = ovpDir;
                }
                else {
                    handler->capturedDirection = dir.Normalize();
                }

                if (thirdParam->isSet) {
                    length = thirdParam->getValue();
                    if (length < Precision::Confusion() && thirdParam->hasFinishedEditing) {
                        unsetOnViewParameter(thirdParam.get());
                        handler->capturedDirection = Base::Vector2d(0.0, 0.0);
                        return;
                    }

                    onSketchPos = anchor + reach * length * handler->capturedDirection;
                }
                else if (fourthParam->isSet) {
                    // only angle is set, project current position onto that angle
                    onSketchPos.ProjectToLine(onSketchPos - anchor, handler->capturedDirection);
                    onSketchPos += anchor;
                }
            }
            else {
                if (thirdParam->isSet) {
                    onSketchPos.x = thirdParam->getValue();
                }
                if (fourthParam->isSet) {
                    onSketchPos.y = fourthParam->getValue();
                }
            }

            const Base::Vector2d anchor = handler->isCenterPoint() ? handler->centerPoint
                                                                   : handler->startPoint;
            if (thirdParam->hasFinishedEditing && fourthParam->hasFinishedEditing
                && (onSketchPos - anchor).Length() < Precision::Confusion()) {
                unsetOnViewParameter(thirdParam.get());
                unsetOnViewParameter(fourthParam.get());
                handler->lengthSign = 0;
                handler->widthSign = 0;
            }
        } break;
        default:
            break;
    }
}

template<>
void DSHLineController::adaptParameters(Base::Vector2d onSketchPos)
{
    switch (handler->state()) {
        case SelectMode::SeekFirst: {
            auto& firstParam = onViewParameters[OnViewParameter::First];
            auto& secondParam = onViewParameters[OnViewParameter::Second];

            if (!firstParam->isSet) {
                setOnViewParameterValue(OnViewParameter::First, onSketchPos.x);
            }

            if (!secondParam->isSet) {
                setOnViewParameterValue(OnViewParameter::Second, onSketchPos.y);
            }

            bool sameSign = onSketchPos.x * onSketchPos.y > 0.;
            firstParam->setLabelAutoDistanceReverse(!sameSign);
            secondParam->setLabelAutoDistanceReverse(sameSign);
            firstParam->setPoints(Base::Vector3d(), toVector3d(onSketchPos));
            secondParam->setPoints(Base::Vector3d(), toVector3d(onSketchPos));
        } break;
        case SelectMode::SeekSecond: {
            auto& thirdParam = onViewParameters[OnViewParameter::Third];
            auto& fourthParam = onViewParameters[OnViewParameter::Fourth];

            if (handler->constructionMethod() == ConstructionMethod::OnePointWidthHeight) {
                Base::Vector3d start = toVector3d(handler->startPoint);
                Base::Vector3d end = toVector3d(handler->endPoint);
                Base::Vector3d vec = end - start;

                if (!thirdParam->isSet) {
                    setOnViewParameterValue(OnViewParameter::Third, fabs(vec.x));
                }

                if (!fourthParam->isSet) {
                    setOnViewParameterValue(OnViewParameter::Fourth, fabs(vec.y));
                }

                bool sameSign = vec.x * vec.y > 0.;

                thirdParam->setLabelAutoDistanceReverse(!sameSign);
                fourthParam->setLabelAutoDistanceReverse(sameSign);

                thirdParam->setPoints(start, end);
                fourthParam->setPoints(start, end);
            }
            else if (handler->constructionMethod() == ConstructionMethod::OnePointLengthAngle
                     || handler->isCenterPoint()) {
                Base::Vector3d start = toVector3d(handler->startPoint);
                Base::Vector3d end = toVector3d(handler->endPoint);
                Base::Vector3d vec = end - start;  // CenterPoint: the whole line too

                if (!thirdParam->isSet) {
                    setOnViewParameterValue(OnViewParameter::Third, vec.Length());
                }

                double range = (handler->endPoint - handler->startPoint).Angle();
                if (!fourthParam->isSet) {
                    setOnViewParameterValue(
                        OnViewParameter::Fourth,
                        Base::toDegrees(range),
                        Base::Unit::Angle
                    );
                }
                else if (fourthParam->hasFinishedEditing && vec.Length() > Precision::Confusion()) {
                    double ovpRange = Base::toRadians(fourthParam->getValue());
                    if (fabs(range - ovpRange) > Precision::Confusion()) {
                        setOnViewParameterValue(
                            OnViewParameter::Fourth,
                            Base::toDegrees(range),
                            Base::Unit::Angle
                        );
                    }
                }

                thirdParam->setPoints(start, end);
                // the angle is shown where the line was started: its middle for CenterPoint
                fourthParam->setPoints(
                    handler->isCenterPoint() ? toVector3d(handler->centerPoint) : start,
                    Base::Vector3d()
                );
                fourthParam->setLabelRange(range);
            }
            else {
                if (!thirdParam->isSet) {
                    setOnViewParameterValue(OnViewParameter::Third, onSketchPos.x);
                }

                if (!fourthParam->isSet) {
                    setOnViewParameterValue(OnViewParameter::Fourth, onSketchPos.y);
                }

                bool sameSign = onSketchPos.x * onSketchPos.y > 0.;
                thirdParam->setLabelAutoDistanceReverse(!sameSign);
                fourthParam->setLabelAutoDistanceReverse(sameSign);
                thirdParam->setPoints(Base::Vector3d(), toVector3d(onSketchPos));
                fourthParam->setPoints(Base::Vector3d(), toVector3d(onSketchPos));
            }
        } break;
        default:
            break;
    }
}

template<>
void DSHLineController::computeNextDrawSketchHandlerMode()
{
    switch (handler->state()) {
        case SelectMode::SeekFirst: {
            auto& firstParam = onViewParameters[OnViewParameter::First];
            auto& secondParam = onViewParameters[OnViewParameter::Second];

            if (firstParam->hasFinishedEditing && secondParam->hasFinishedEditing) {
                handler->setNextState(SelectMode::SeekSecond);
            }
        } break;
        case SelectMode::SeekSecond: {
            auto& thirdParam = onViewParameters[OnViewParameter::Third];
            auto& fourthParam = onViewParameters[OnViewParameter::Fourth];

            if (thirdParam->hasFinishedEditing && fourthParam->hasFinishedEditing) {
                handler->setNextState(SelectMode::End);
            }
        } break;
        default:
            break;
    }
}

// Function responsible to add widget mandated constraints (it is executed before creating
// autoconstraints)
template<>
void DSHLineController::addConstraints()
{
    App::DocumentObject* obj = handler->sketchgui->getObject();

    int firstCurve = handler->getHighestCurveIndex();

    auto x0 = onViewParameters[OnViewParameter::First]->getValue();
    auto y0 = onViewParameters[OnViewParameter::Second]->getValue();
    auto p3 = onViewParameters[OnViewParameter::Third]->getValue();
    auto p4 = onViewParameters[OnViewParameter::Fourth]->getValue();

    auto x0set = onViewParameters[OnViewParameter::First]->isSet;
    auto y0set = onViewParameters[OnViewParameter::Second]->isSet;
    auto p3set = onViewParameters[OnViewParameter::Third]->isSet;
    auto p4set = onViewParameters[OnViewParameter::Fourth]->isSet;

    using namespace Sketcher;

    auto constraintToOrigin = [&]() {
        ConstraintToAttachment(GeoElementId(firstCurve, PointPos::start), GeoElementId::RtPnt, x0, obj);
    };

    auto constraintx0 = [&]() {
        ConstraintToAttachment(GeoElementId(firstCurve, PointPos::start), GeoElementId::VAxis, x0, obj);
    };

    auto constrainty0 = [&]() {
        ConstraintToAttachment(GeoElementId(firstCurve, PointPos::start), GeoElementId::HAxis, y0, obj);
    };

    auto constraintp3DistanceX = [&]() {
        if (fabs(p3) < Precision::Confusion()) {
            Gui::cmdAppObjectArgs(obj, "addConstraint(Sketcher.Constraint('Vertical',%d)) ", firstCurve);
        }
        else {
            bool reverse = (handler->endPoint.x - handler->startPoint.x) < 0;
            Gui::cmdAppObjectArgs(
                obj,
                "addConstraint(Sketcher.Constraint('DistanceX',%d,%d,%d,%d,%f)) ",
                firstCurve,
                reverse ? 2 : 1,
                firstCurve,
                reverse ? 1 : 2,
                fabs(p3)
            );
        }
    };

    auto constraintp3length = [&]() {
        Gui::cmdAppObjectArgs(
            obj,
            "addConstraint(Sketcher.Constraint('Distance',%d,%f)) ",
            firstCurve,
            fabs(p3)
        );
    };

    auto constraintp3x = [&]() {
        ConstraintToAttachment(GeoElementId(firstCurve, PointPos::end), GeoElementId::VAxis, p3, obj);
    };

    auto constraintp4DistanceY = [&]() {
        if (fabs(p4) < Precision::Confusion()) {
            Gui::cmdAppObjectArgs(obj, "addConstraint(Sketcher.Constraint('Horizontal',%d)) ", firstCurve);
        }
        else {
            bool reverse = (handler->endPoint.y - handler->startPoint.y) < 0;
            Gui::cmdAppObjectArgs(
                obj,
                "addConstraint(Sketcher.Constraint('DistanceY',%d,%d,%d,%d,%f)) ",
                firstCurve,
                reverse ? 2 : 1,
                firstCurve,
                reverse ? 1 : 2,
                fabs(p4)
            );
        }
    };

    auto constraintp4angle = [&]() {
        ConstraintLineByAngle(firstCurve, Base::toRadians(p4), obj);
    };

    auto constraintp4y = [&]() {
        ConstraintToAttachment(GeoElementId(firstCurve, PointPos::end), GeoElementId::HAxis, p4, obj);
    };

    if (handler->isCenterPoint()) {
        // The typed position is the middle point's; the length (the whole line) and angle the line's.
        const int line = handler->lineGeoId;
        const GeoElementId middle(line + 1, PointPos::start);
        auto length = [&]() {
            Gui::cmdAppObjectArgs(obj, "addConstraint(Sketcher.Constraint('Distance',%d,%f)) ", line, fabs(p3));
        };
        auto angle = [&]() {
            ConstraintLineByAngle(line, Base::toRadians(p4), obj);
        };

        if (handler->AutoConstraints.empty()) {
            if (x0set && y0set && x0 == 0. && y0 == 0.) {
                ConstraintToAttachment(middle, GeoElementId::RtPnt, x0, obj);
            }
            else {
                if (x0set) {
                    ConstraintToAttachment(middle, GeoElementId::VAxis, x0, obj);
                }
                if (y0set) {
                    ConstraintToAttachment(middle, GeoElementId::HAxis, y0, obj);
                }
            }
            if (p3set) {
                length();
            }
            if (p4set) {
                angle();
            }
            return;
        }

        auto middleinfo = handler->getPointInfo(middle);
        if (x0set && middleinfo.isXDoF()) {
            ConstraintToAttachment(middle, GeoElementId::VAxis, x0, obj);
            handler->diagnoseWithAutoConstraints();
            middleinfo = handler->getPointInfo(middle);
        }
        if (y0set && middleinfo.isYDoF()) {
            ConstraintToAttachment(middle, GeoElementId::HAxis, y0, obj);
            handler->diagnoseWithAutoConstraints();
        }
        int DoFs = handler->getLineDoFs(line);
        if (p3set && DoFs > 0) {
            length();
            DoFs--;
        }
        if (p4set && DoFs > 0) {
            angle();
        }
        return;
    }

    if (handler->AutoConstraints.empty()) {  // No valid diagnosis. Every constraint can be added.

        if (x0set && y0set && x0 == 0. && y0 == 0.) {
            constraintToOrigin();
        }
        else {
            if (x0set) {
                constraintx0();
            }

            if (y0set) {
                constrainty0();
            }
        }

        if (handler->constructionMethod()
            == DrawSketchHandlerLine::ConstructionMethod::OnePointWidthHeight) {
            if (p3set) {
                constraintp3DistanceX();
            }

            if (p4set) {
                constraintp4DistanceY();
            }
        }
        else if (
            handler->constructionMethod()
            == DrawSketchHandlerLine::ConstructionMethod::OnePointLengthAngle
        ) {
            if (p3set) {
                constraintp3length();
            }

            if (p4set) {
                constraintp4angle();
            }
        }
        else {
            if (p3set) {
                constraintp3x();
            }

            if (p4set) {
                constraintp4y();
            }
        }
    }
    else {  // Valid diagnosis. Must check which constraints may be added.
        auto startpointinfo = handler->getPointInfo(GeoElementId(firstCurve, PointPos::start));

        if (x0set && startpointinfo.isXDoF()) {
            constraintx0();

            handler->diagnoseWithAutoConstraints();  // ensure we have recalculated parameters after
                                                     // each constraint addition

            startpointinfo = handler->getPointInfo(
                GeoElementId(firstCurve, PointPos::start)
            );  // get updated point position
        }

        if (y0set && startpointinfo.isYDoF()) {
            constrainty0();

            handler->diagnoseWithAutoConstraints();  // ensure we have recalculated parameters after
                                                     // each constraint addition

            startpointinfo = handler->getPointInfo(
                GeoElementId(firstCurve, PointPos::start)
            );  // get updated point position
        }

        auto endpointinfo = handler->getPointInfo(GeoElementId(firstCurve, PointPos::end));

        if (handler->constructionMethod()
            == DrawSketchHandlerLine::ConstructionMethod::OnePointWidthHeight) {

            int DoFs = startpointinfo.getDoFs();
            DoFs += endpointinfo.getDoFs();

            if (p3set && DoFs > 0) {
                constraintp3DistanceX();
                DoFs--;
            }

            if (p4set && DoFs > 0) {
                constraintp4DistanceY();
            }
        }
        else if (
            handler->constructionMethod()
            == DrawSketchHandlerLine::ConstructionMethod::OnePointLengthAngle
        ) {

            int DoFs = startpointinfo.getDoFs();
            DoFs += endpointinfo.getDoFs();

            if (p3set && DoFs > 0) {
                constraintp3length();
                DoFs--;
            }

            if (p4set && DoFs > 0) {
                constraintp4angle();
            }
        }
        else {
            if (p3set && endpointinfo.isXDoF()) {
                constraintp3x();

                handler->diagnoseWithAutoConstraints();  // ensure we have recalculated parameters
                                                         // after each constraint addition

                startpointinfo = handler->getPointInfo(
                    GeoElementId(firstCurve, PointPos::start)
                );  // get updated point position
                endpointinfo = handler->getPointInfo(GeoElementId(firstCurve, PointPos::end));
            }

            if (p4set && endpointinfo.isYDoF()) {
                constraintp4y();
            }
        }
    }
}

}  // namespace SketcherGui
