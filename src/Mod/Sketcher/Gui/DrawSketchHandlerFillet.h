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

#include <Gui/Notifications.h>
#include <Gui/Selection/SelectionFilter.h>
#include <Gui/Command.h>
#include <Gui/CommandT.h>

#include <Mod/Sketcher/App/SketchObject.h>

#include "DrawSketchHandler.h"
#include "Utils.h"
#include "ViewProviderSketch.h"

using namespace Sketcher;

namespace SketcherGui
{

class FilletSelection: public Gui::SelectionFilterGate
{
    App::DocumentObject* object;

public:
    explicit FilletSelection(App::DocumentObject* obj)
        : Gui::SelectionFilterGate(nullPointer())
        , object(obj)
    {}

    bool allow(App::Document* /*pDoc*/, App::DocumentObject* pObj, const char* sSubName) override
    {
        if (pObj != this->object) {
            return false;
        }
        if (Base::Tools::isNullOrEmpty(sSubName)) {
            return false;
        }
        std::string element(sSubName);
        if (element.substr(0, 4) == "Edge") {
            int GeoId = std::atoi(element.substr(4, 4000).c_str()) - 1;
            Sketcher::SketchObject* Sketch = static_cast<Sketcher::SketchObject*>(object);
            const Part::Geometry* geom = Sketch->getGeometry(GeoId);
            if (geom->isDerivedFrom<Part::GeomBoundedCurve>()) {
                return true;
            }
        }
        if (element.substr(0, 6) == "Vertex") {
            int VtId = std::atoi(element.substr(6, 4000).c_str()) - 1;
            Sketcher::SketchObject* Sketch = static_cast<Sketcher::SketchObject*>(object);
            std::vector<int> GeoIdList;
            std::vector<Sketcher::PointPos> PosIdList;
            Sketch->getDirectlyCoincidentPoints(VtId, GeoIdList, PosIdList);
            GeoIdList = Sketch->chooseFilletsEdges(GeoIdList);
            if (GeoIdList.size() == 2 && GeoIdList[0] >= 0 && GeoIdList[1] >= 0) {
                const Part::Geometry* geom1 = Sketch->getGeometry(GeoIdList[0]);
                const Part::Geometry* geom2 = Sketch->getGeometry(GeoIdList[1]);
                if (geom1->is<Part::GeomLineSegment>() && geom2->is<Part::GeomLineSegment>()) {
                    return true;
                }
                // Allow preselection of curve-curve vertices so the tool can
                // explain on click why a point fillet isn't possible here.
                return true;
                // TODO: This could return true for any curve as long as
                // int SketchObject::fillet(int GeoId, PointPos PosId, double radius, bool trim,
                // bool createCorner, bool chamfer) evaluates two correct points that can be bound
                // by an arc created using GeomArcOfCircle* createFilletGeometry(const Geometry*
                // geo1, const Geometry* geo2, const Base::Vector3d& refPnt1, const Base::Vector3d&
                // refPnt2, double radius, int& pos1, int& pos2, bool& reverse, Base::Vector3d&
                // cornerPoint) See int SketchObject::fillet(int GeoId, PointPos PosId, double
                // radius, bool trim, bool createCorner, bool chamfer)
            }
        }
        return false;
    }
};


class DrawSketchHandlerFillet;

namespace ConstructionMethods
{

enum class FilletConstructionMethod
{
    Fillet,
    Chamfer,
    End  // Must be the last one
};

}  // namespace ConstructionMethods

using DSHFilletController = DrawSketchDefaultWidgetController<
    DrawSketchHandlerFillet,
    StateMachines::TwoSeekEnd,
    /*PAutoConstraintSize =*/0,
    /*OnViewParametersT =*/OnViewParameters<1, 1>,  // NOLINT: the radius (size), typed (A&B CAD)
    /*WidgetParametersT =*/WidgetParameters<0, 0>,  // NOLINT
    /*WidgetCheckboxesT =*/WidgetCheckboxes<1, 1>,  // NOLINT
    /*WidgetComboboxesT =*/WidgetComboboxes<1, 1>,  // NOLINT
    /*WidgetLineEditsT =*/WidgetLineEdits<0, 0>,
    ConstructionMethods::FilletConstructionMethod,
    /*bool PFirstComboboxIsConstructionMethod =*/true>;

using DSHFilletControllerBase = DSHFilletController::ControllerBase;

using DrawSketchHandlerFilletBase = DrawSketchControllableHandler<DSHFilletController>;

class DrawSketchHandlerFillet: public DrawSketchHandlerFilletBase
{
    Q_DECLARE_TR_FUNCTIONS(SketcherGui::DrawSketchHandlerFillet)

    friend DSHFilletController;
    friend DSHFilletControllerBase;

public:
    explicit DrawSketchHandlerFillet(ConstructionMethod constrMethod = ConstructionMethod::Fillet)
        : DrawSketchHandlerFilletBase(constrMethod)
        , preserveCorner(true)
        , vtId(-1)
        , geoId1(GeoEnum::GeoUndef)
        , geoId2(GeoEnum::GeoUndef)
    {}
    ~DrawSketchHandlerFillet() override
    {
        Gui::Selection().rmvSelectionGate();
    }

private:
    bool isPointFilletPossible(int vertexId) const
    {
        SketchObject* obj = sketchgui->getSketchObject();
        std::vector<int> geoIds;
        std::vector<Sketcher::PointPos> posIds;
        obj->getDirectlyCoincidentPoints(vertexId, geoIds, posIds);
        geoIds = obj->chooseFilletsEdges(geoIds);

        if (geoIds.size() != 2 || geoIds[0] < 0 || geoIds[1] < 0) {
            return false;
        }
        return obj->getGeometry(geoIds[0])->is<Part::GeomLineSegment>()
            && obj->getGeometry(geoIds[1])->is<Part::GeomLineSegment>();
    }

    /// FreeCAD's guess at a corner's radius: a fifth of the shorter side (and the corner's angle); -1 if none.
    double guessRadius(int vertexId) const
    {
        SketchObject* obj = sketchgui->getSketchObject();
        int GeoId;
        PointPos PosId = PointPos::none;
        obj->getGeoVertexIndex(vertexId, GeoId, PosId);
        if (PosId != PointPos::start && PosId != PointPos::end) {
            return -1;
        }
        std::vector<int> GeoIdList;
        std::vector<Sketcher::PointPos> PosIdList;
        obj->getDirectlyCoincidentPoints(GeoId, PosId, GeoIdList, PosIdList);
        GeoIdList = obj->chooseFilletsEdges(GeoIdList);
        if (GeoIdList.size() != 2 || GeoIdList[0] < 0 || GeoIdList[1] < 0) {
            return -1;
        }
        const Part::Geometry* geo1 = obj->getGeometry(GeoIdList[0]);
        const Part::Geometry* geo2 = obj->getGeometry(GeoIdList[1]);
        if (!isLineSegment(*geo1) || !isLineSegment(*geo2)) {
            return -1;
        }
        auto* line1 = static_cast<const Part::GeomLineSegment*>(geo1);
        auto* line2 = static_cast<const Part::GeomLineSegment*>(geo2);
        Base::Vector3d dir1 = line1->getEndPoint() - line1->getStartPoint();
        Base::Vector3d dir2 = line2->getEndPoint() - line2->getStartPoint();
        if (PosIdList[0] == PointPos::end) {
            dir1 *= -1;
        }
        if (PosIdList[1] == PointPos::end) {
            dir2 *= -1;
        }
        double l1 = dir1.Length();
        double l2 = dir2.Length();
        double angle = dir1.GetAngle(dir2);
        return (l1 < l2 ? l1 : l2) * 0.2 * sin(angle / 2);
    }

    // A&B CAD (CORE_PATCHES.md), Inventor's 2D Fillet: the radius can be typed while the tool is on, and the
    // tool dimensions the round it makes; the rounds after it in the same go are made that size and Equal to it.
    // FreeCAD guessed each one's size (tiny on short sides) and left it to be clicked for a Dimension.
    bool firstRoundStands(SketchObject* obj) const
    {
        if (firstRound < 0 || firstRound > obj->getHighestCurveIndex()) {
            return false;
        }
        return std::abs(sizeOf(obj->getGeometry(firstRound)) - setRadius) < Precision::Confusion();
    }

    /// A round's size: a fillet's radius, or a chamfer's setback (the length of a line from the corner it keeps).
    static double sizeOf(const Part::Geometry* geo)
    {
        if (geo && geo->is<Part::GeomArcOfCircle>()) {
            return static_cast<const Part::GeomArcOfCircle*>(geo)->getRadius();
        }
        if (geo && geo->is<Part::GeomLineSegment>()) {
            auto* line = static_cast<const Part::GeomLineSegment*>(geo);
            return (line->getEndPoint() - line->getStartPoint()).Length();
        }
        return -1.0;
    }

    /// The size to make: the typed one, else that of this go's first round, else FreeCAD's guess.
    double sizeFor(double guess) const
    {
        if (typedRadius > Precision::Confusion()) {
            return typedRadius;
        }
        if (setRadius > Precision::Confusion() && firstRoundStands(sketchgui->getSketchObject())) {
            return setRadius;
        }
        return guess;
    }

    /// The round just made (a geometry after `before`): Equal to this go's first if the same size, else dimensioned.
    /// A chamfer is held by its setback, along a side from the corner it keeps (its arc, construction, is the size
    /// typed only at a square corner); with the corner not kept, by its arc.
    void dimensionRound(SketchObject* obj, int before)
    {
        int arc = GeoEnum::GeoUndef;
        for (int i = before + 1; i <= obj->getHighestCurveIndex(); ++i) {
            if (obj->getGeometry(i)->is<Part::GeomArcOfCircle>()) {
                arc = i;
                break;
            }
        }
        if (arc == GeoEnum::GeoUndef) {
            return;
        }
        int round = arc;
        if (constructionMethod() == ConstructionMethod::Chamfer) {
            // the corner kept: construction lines from it to the arc's ends (old ids or new, as FreeCAD split the sides)
            auto* curve = static_cast<const Part::GeomArcOfCircle*>(obj->getGeometry(arc));
            const Base::Vector3d ends[] = {curve->getStartPoint(true), curve->getEndPoint(true)};
            for (int i = 0; i <= obj->getHighestCurveIndex() && round == arc; ++i) {
                const Part::Geometry* geo = obj->getGeometry(i);
                if (!geo->is<Part::GeomLineSegment>() || !GeometryFacade::getConstruction(geo)) {
                    continue;
                }
                auto* line = static_cast<const Part::GeomLineSegment*>(geo);
                for (const auto& end : ends) {
                    if ((line->getStartPoint() - end).Length() < Precision::Confusion()
                        || (line->getEndPoint() - end).Length() < Precision::Confusion()) {
                        round = i;
                    }
                }
            }
        }
        const Part::Geometry* made = obj->getGeometry(round);
        const double size = sizeOf(made);
        if (firstRoundStands(obj) && std::abs(size - setRadius) < Precision::Confusion()
            && obj->getGeometry(firstRound)->getTypeId() == made->getTypeId()) {
            Gui::cmdAppObjectArgs(obj, "addConstraint(Sketcher.Constraint('Equal',%d,%d))", firstRound, round);
        }
        else {
            Gui::cmdAppObjectArgs(obj, "addConstraint(Sketcher.Constraint('%s',%d,%f))",
                                  made->is<Part::GeomLineSegment>() ? "Distance" : "Radius", round, size);
            firstRound = round;
            setRadius = size;
        }
    }

    void updateDataAndDrawToPosition(Base::Vector2d onSketchPos) override
    {
        switch (state()) {
            case SelectMode::SeekFirst: {
                vtId = getPreselectPoint();
                geoId1 = getPreselectCurve();
                firstPos = onSketchPos;
                if (vtId != -1) {
                    double guess = guessRadius(vtId);
                    if (guess > 0) {
                        shownRadius = sizeFor(guess);
                    }
                }
                else if (setRadius > 0 || typedRadius > 0) {
                    shownRadius = sizeFor(shownRadius);
                }
            } break;
            case SelectMode::SeekSecond: {
                geoId2 = getPreselectCurve();
                secondPos = onSketchPos;
            } break;
            default:
                break;
        }
    }

    void executeCommands() override
    {
        SketchObject* obj = sketchgui->getSketchObject();

        bool construction = false;
        bool isChamfer = constructionMethod() == ConstructionMethod::Chamfer;

        if (vtId != -1) {
            int GeoId;
            PointPos PosId = PointPos::none;
            obj->getGeoVertexIndex(vtId, GeoId, PosId);
            if (PosId == PointPos::start || PosId == PointPos::end) {

                // guess fillet radius
                double radius = guessRadius(vtId);
                std::vector<int> GeoIdList;
                std::vector<Sketcher::PointPos> PosIdList;
                obj->getDirectlyCoincidentPoints(GeoId, PosId, GeoIdList, PosIdList);
                GeoIdList = obj->chooseFilletsEdges(GeoIdList);
                if (GeoIdList.size() == 2 && GeoIdList[0] >= 0 && GeoIdList[1] >= 0) {
                    construction = GeometryFacade::getConstruction(obj->getGeometry(GeoIdList[0]))
                        && GeometryFacade::getConstruction(obj->getGeometry(GeoIdList[1]));
                }
                if (radius < 0) {
                    return;
                }
                radius = sizeFor(radius);

                int before = getHighestCurveIndex();
                int filletGeoId = before + (isChamfer ? 2 : 1);
                // create fillet at point
                try {
                    openCommand(QT_TRANSLATE_NOOP("Command", "Create fillet"));
                    Gui::cmdAppObjectArgs(
                        obj,
                        "fillet(%d,%d,%f,%s,%s,%s)",
                        GeoId,
                        static_cast<int>(PosId),
                        radius,
                        "True",
                        preserveCorner ? "True" : "False",
                        isChamfer ? "True" : "False"
                    );

                    if (construction) {
                        Gui::cmdAppObjectArgs(obj, "toggleConstruction(%d) ", filletGeoId);
                    }

                    dimensionRound(obj, before);

                    commitCommand();
                }
                catch (const Base::Exception& e) {
                    Gui::NotifyUserError(
                        obj,
                        QT_TRANSLATE_NOOP("Notifications", "Failed to create fillet"),
                        e.what()
                    );
                    abortCommand();
                }

                tryAutoRecomputeIfNotSolve(obj);
            }  // end if curve endpoint
        }  // end if vertex
        else {
            Base::Vector3d refPnt1(firstPos.x, firstPos.y, 0.f);
            Base::Vector3d refPnt2(secondPos.x, secondPos.y, 0.f);

            const Part::Geometry* geo1 = obj->getGeometry(geoId1);
            const Part::Geometry* geo2 = obj->getGeometry(geoId2);

            construction = GeometryFacade::getConstruction(geo1)
                && GeometryFacade::getConstruction(geo2);

            double radius = 0;

            if (isLineSegment(*geo1) && isLineSegment(*geo2)) {
                // guess fillet radius
                auto* line1 = static_cast<const Part::GeomLineSegment*>(geo1);
                auto* line2 = static_cast<const Part::GeomLineSegment*>(geo2);

                radius = Part::suggestFilletRadius(line1, line2, refPnt1, refPnt2);

                if (radius < 0) {
                    return;
                }
            }
            radius = sizeFor(radius);

            int before = getHighestCurveIndex();
            int filletGeoId = before + (isChamfer ? 2 : 1);

            // create fillet between lines
            try {
                openCommand(QT_TRANSLATE_NOOP("Command", "Create fillet"));
                Gui::cmdAppObjectArgs(
                    obj,
                    "fillet(%d,%d,App.Vector(%f,%f,0),App.Vector(%f,%f,0),%f,%s,%s,%s)",
                    geoId1,
                    geoId2,
                    firstPos.x,
                    firstPos.y,
                    secondPos.x,
                    secondPos.y,
                    radius,
                    "True",
                    preserveCorner ? "True" : "False",
                    isChamfer ? "True" : "False"
                );
                dimensionRound(obj, before);
                commitCommand();
            }
            catch (const Base::CADKernelError& e) {
                if (e.getTranslatable()) {
                    Gui::TranslatedUserError(
                        sketchgui,
                        tr("CAD Kernel Error"),
                        tr(e.getMessage().c_str())
                    );
                }
                Gui::Selection().clearSelection();
                abortCommand();
            }
            catch (const Base::ValueError& e) {
                Gui::TranslatedUserError(sketchgui, tr("Value Error"), tr(e.getMessage().c_str()));
                Gui::Selection().clearSelection();
                abortCommand();
            }

            tryAutoRecompute(obj);

            if (construction) {
                Gui::cmdAppObjectArgs(obj, "toggleConstruction(%d) ", filletGeoId);
            }


            Gui::Selection().clearSelection();
        }
    }

    std::string getToolName() const override
    {
        return "DSH_Fillet";
    }

    QString getCrosshairCursorSVGName() const override
    {
        Gui::Selection().rmvSelectionGate();
        Gui::Selection().addSelectionGate(new FilletSelection(sketchgui->getObject()));

        if (constructionMethod() == DrawSketchHandlerFillet::ConstructionMethod::Fillet) {
            if (preserveCorner) {
                return QStringLiteral("Sketcher_Pointer_Create_PointFillet");
            }
            else {
                return QStringLiteral("Sketcher_Pointer_Create_Fillet");
            }
        }
        else {
            if (preserveCorner) {
                return QStringLiteral("Sketcher_Pointer_Create_PointChamfer");
            }
            else {
                return QStringLiteral("Sketcher_Pointer_Create_Chamfer");
            }
        }
    }

    std::unique_ptr<QWidget> createWidget() const override
    {
        return std::make_unique<SketcherToolDefaultWidget>();
    }

    bool isWidgetVisible() const override
    {
        return true;
    };

    QPixmap getToolIcon() const override
    {
        return Gui::BitmapFactory().pixmap("Sketcher_CreateFillet");
    }

    QString getToolWidgetText() const override
    {
        return QString(tr("Fillet/Chamfer Parameters"));
    }

    bool canGoToNextMode() override
    {
        if (state() == SelectMode::SeekFirst) {
            if (vtId != -1) {
                return true;
            }
            if (geoId1 >= 0) {
                const Part::Geometry* geo = sketchgui->getSketchObject()->getGeometry(geoId1);
                if (geo->isDerivedFrom<Part::GeomBoundedCurve>()) {
                    return true;
                }
            }
        }

        if (state() == SelectMode::SeekSecond) {
            if (geoId2 >= 0) {
                const Part::Geometry* geo = sketchgui->getSketchObject()->getGeometry(geoId2);
                if (geo->isDerivedFrom<Part::GeomBoundedCurve>()) {
                    return true;
                }
            }
        }

        return false;
    }

    void onButtonPressed(Base::Vector2d onSketchPos) override
    {
        this->updateDataAndDrawToPosition(onSketchPos);

        if (state() == SelectMode::SeekFirst && vtId != -1 && !isPointFilletPossible(vtId)) {
            Gui::TranslatedUserWarning(
                sketchgui,
                tr("Fillet/chamfer not possible"),
                tr("Fillet/chamfer on a point only works between two lines. "
                   "To fillet curves, select the two edges instead.")
            );
            vtId = -1;
            updateHint();
            return;
        }

        if (canGoToNextMode()) {
            if (state() == SelectMode::SeekFirst) {
                if (vtId != -1) {
                    setState(SelectMode::End);
                }
                else {
                    // add the edge to the selection
                    std::stringstream ss;
                    ss << "Edge" << geoId1 + 1;
                    Gui::Selection().addSelection(
                        sketchgui->getSketchObject()->getDocument()->getName(),
                        sketchgui->getSketchObject()->getNameInDocument(),
                        ss.str().c_str(),
                        onSketchPos.x,
                        onSketchPos.y,
                        0.f
                    );
                    moveToNextMode();
                }
            }
            else {
                moveToNextMode();
            }
        }
        updateHint();
    }


private:
    bool preserveCorner;
    int vtId, geoId1, geoId2;
    Base::Vector2d firstPos, secondPos;
    double typedRadius = 0.0;  // typed while the tool is on (A&B CAD); 0: none
    double setRadius = 0.0;    // this go's first round's
    int firstRound = GeoEnum::GeoUndef;
    double shownRadius = 0.0;  // in the size box at the pointer

public:
    std::list<Gui::InputHint> getToolHints() const override
    {
        using enum Gui::InputHint::UserInput;

        const Gui::InputHint switchModeHint {.message = tr("%1 switch mode"), .sequences = {KeyM}};
        const Gui::InputHint preserveCornerHint {
            .message = tr("%1 toggle preserve corner"),
            .sequences = {KeyU}
        };

        return Gui::lookupHints<SelectMode>(
            state(),
            {
                {.state = SelectMode::SeekFirst,
                 .hints
                 = {{tr("%1 pick first edge or point"), {MouseLeft}},
                    switchModeHint,
                    preserveCornerHint}},
                {.state = SelectMode::SeekSecond,
                 .hints
                 = {{tr("%1 pick second edge"), {MouseLeft}}, switchModeHint, preserveCornerHint}},
                {.state = SelectMode::End,
                 .hints = {{tr("%1 create fillet"), {MouseLeft}}, switchModeHint, preserveCornerHint}},
            }
        );
    }
};

template<>
void DSHFilletController::configureToolWidget()
{
    if (!init) {  // Code to be executed only upon initialisation
        QStringList names = {QStringLiteral("Fillet"), QStringLiteral("Chamfer")};
        toolWidget->setComboboxElements(WCombobox::FirstCombo, names);

        toolWidget->setComboboxItemIcon(
            WCombobox::FirstCombo,
            0,
            Gui::BitmapFactory().iconFromTheme("Sketcher_CreateFillet")
        );
        toolWidget->setComboboxItemIcon(
            WCombobox::FirstCombo,
            1,
            Gui::BitmapFactory().iconFromTheme("Sketcher_CreateChamfer")
        );

        toolWidget->setCheckboxLabel(
            WCheckbox::FirstBox,
            QApplication::translate("TaskSketcherTool_c1_fillet", "Preserve corner (U)")
        );
        toolWidget->setCheckboxToolTip(
            WCheckbox::FirstBox,
            QApplication::translate(
                "TaskSketcherTool_c1_fillet",
                "Preserves intersection point and most constraints"
            )
        );

        toolWidget->setCheckboxIcon(
            WCheckbox::FirstBox,
            Gui::BitmapFactory().iconFromTheme("Sketcher_CreatePointFillet")
        );
    }
    syncCheckboxToHandler(WCheckbox::FirstBox, handler->preserveCorner);

    // The size, typed (A&B CAD): always shown, it is what the tool asks for.
    onViewParameters[OnViewParameter::First]->setLabelType(
        handler->constructionMethod() == DrawSketchHandlerFillet::ConstructionMethod::Fillet
            ? Gui::SoDatumLabel::RADIUS
            : Gui::SoDatumLabel::DISTANCE,
        Gui::EditableDatumLabel::Function::Forced
    );
}

template<>
auto DSHFilletControllerBase::getState(int labelindex) const
{
    switch (labelindex) {
        case OnViewParameter::First:
            return SelectMode::SeekFirst;
            break;
        default:
            THROWM(Base::ValueError, "Parameter index without an associated machine state")
    }
}

template<>
void DSHFilletControllerBase::adaptDrawingToOnViewParameterChange(int labelindex, double value)
{
    if (labelindex == OnViewParameter::First) {
        if (value > Precision::Confusion()) {
            handler->typedRadius = value;
            handler->shownRadius = value;
        }
        else if (onViewParameters[OnViewParameter::First]->hasFinishedEditing) {
            unsetOnViewParameter(onViewParameters[OnViewParameter::First].get());  // no 0: guess again
            handler->typedRadius = 0.0;
        }
    }
}

template<>
void DSHFilletController::adaptParameters(Base::Vector2d onSketchPos)
{
    if (handler->state() != SelectMode::SeekFirst) {
        return;
    }
    auto& radius = onViewParameters[OnViewParameter::First];
    if (!radius->isSet && handler->shownRadius > Precision::Confusion()) {
        setOnViewParameterValue(OnViewParameter::First, handler->shownRadius);
    }
    // By the pointer: a radius line ending there.
    double size = handler->shownRadius > Precision::Confusion() ? handler->shownRadius : 1.0;
    radius->setPoints(
        Base::Vector3d(onSketchPos.x - size, onSketchPos.y, 0.),
        Base::Vector3d(onSketchPos.x, onSketchPos.y, 0.)
    );
}

template<>
void DSHFilletController::adaptDrawingToCheckboxChange(int checkboxindex, bool value)
{
    Q_UNUSED(checkboxindex);

    switch (checkboxindex) {
        case WCheckbox::FirstBox:
            handler->preserveCorner = value;
            break;
    }

    handler->updateCursor();
}

}  // namespace SketcherGui
