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

#include <QApplication>
#include <Base/Tools.h>

#include <Gui/Notifications.h>
#include <Gui/Selection/SelectionFilter.h>
#include <Gui/Command.h>
#include <Gui/CommandT.h>

#include <Mod/Sketcher/App/SketchObject.h>

#include "DrawSketchControllableHandler.h"
#include "DrawSketchDefaultWidgetController.h"
#include "Utils.h"
#include "ViewProviderSketch.h"


namespace SketcherGui
{

class TrimmingSelection: public Gui::SelectionFilterGate
{
    App::DocumentObject* object;

public:
    explicit TrimmingSelection(App::DocumentObject* obj)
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
            if (geom->isDerivedFrom<Part::GeomTrimmedCurve>() || geom->is<Part::GeomCircle>()
                || geom->is<Part::GeomEllipse>() || geom->is<Part::GeomBSplineCurve>()) {
                // We do not trim internal geometry of complex geometries
                if (Sketcher::GeometryFacade::isInternalType(geom, Sketcher::InternalType::None)) {
                    return true;
                }
            }
        }
        return false;
    }
};

class DrawSketchHandlerTrimming;

using DSHTrimmingController = DrawSketchDefaultWidgetController<
    DrawSketchHandlerTrimming,
    StateMachines::OneSeekEnd,
    /*PAutoConstraintSize=*/0,
    /*OnViewParametersT=*/OnViewParameters<0, 0>,
    /*WidgetParametersT=*/WidgetParameters<0, 0>,
    /*WidgetCheckboxesT=*/WidgetCheckboxes<1, 1>,
    /*WidgetComboboxesT=*/WidgetComboboxes<0, 0>,
    /*WidgetLineEditsT=*/WidgetLineEdits<0, 0>>;

using DSHTrimmingControllerBase = DSHTrimmingController::ControllerBase;
using DrawSketchHandlerTrimmingBase = DrawSketchControllableHandler<DSHTrimmingController>;

class DrawSketchHandlerTrimming: public DrawSketchHandlerTrimmingBase
{
    Q_DECLARE_TR_FUNCTIONS(SketcherGui::DrawSketchHandlerTrimming)

    friend DSHTrimmingController;
    friend DSHTrimmingControllerBase;

public:
    DrawSketchHandlerTrimming()
        : DrawSketchHandlerTrimmingBase()
    {}
    ~DrawSketchHandlerTrimming() override
    {
        Gui::Selection().rmvSelectionGate();
    }

    // Studio (docs/CORE_PATCHES.md): Trim takes away the piece of curve under the pointer, so the pointer
    // isn't snapped. A snap onto a crossing or a quadrant near the pointer put the pick right on a cut, and
    // FreeCAD then took the piece on the other side of it (engine batch 6, the rod's ends, POLISH #92).
    void mouseMove(SnapManager::SnapHandle snapHandle) override
    {
        pointer = snapHandle.compute(SnapType::None);
        pointerKnown = true;
        if (!mousePressed) {
            trimmedThisPress = false;
        }
        DrawSketchControllableHandler::mouseMove(SnapManager::SnapHandle(nullptr, pointer));
    }

    bool pressButton(Base::Vector2d onSketchPos) override
    {
        mousePressed = true;
        trimmedThisPress = false;
        // the press comes snapped: where the pointer last moved to instead (a click doesn't move it)
        return DrawSketchControllableHandler::pressButton(pointerKnown ? pointer : onSketchPos);
    }

    bool releaseButton(Base::Vector2d onSketchPos) override
    {
        mousePressed = false;
        return DrawSketchControllableHandler::releaseButton(onSketchPos);
    }

    void updateDataAndDrawToPosition(Base::Vector2d onSketchPos) override
    {
        trimPos = onSketchPos;
        geoIdToTrim = getPreselectCurve();
        if (geoIdToTrim < 0 && !trimmedThisPress) {
            // a trim clears the preselection so that the press's next update trims nothing more
            geoIdToTrim = curveNear(onSketchPos);
        }

        // Hold-and-drag trim
        if (mousePressed) {
            executeCommands();
            return;
        }

        if (geoIdToTrim < 0) {
            EditMarkers.resize(0);
            drawEditMarkers(EditMarkers, 2);
        }

        auto sk = sketchgui->getObject<Sketcher::SketchObject>();
        int GeoId1, GeoId2;
        Base::Vector3d intersect1, intersect2;
        if (!sk->seekTrimPoints(
                geoIdToTrim,
                Base::Vector3d(onSketchPos.x, onSketchPos.y, 0),
                includeAxes,
                GeoId1,
                intersect1,
                GeoId2,
                intersect2
            )) {
            return;
        }

        EditMarkers.resize(0);

        if (GeoId1 != Sketcher::GeoEnum::GeoUndef) {
            EditMarkers.emplace_back(intersect1.x, intersect1.y);
        }
        else {
            auto start = sk->getPoint(geoIdToTrim, Sketcher::PointPos::start);
            EditMarkers.emplace_back(start.x, start.y);
        }

        if (GeoId2 != Sketcher::GeoEnum::GeoUndef) {
            EditMarkers.emplace_back(intersect2.x, intersect2.y);
        }
        else {
            auto end = sk->getPoint(geoIdToTrim, Sketcher::PointPos::end);
            EditMarkers.emplace_back(end.x, end.y);
        }

        // maker augmented by two sizes (see supported marker sizes)
        drawEditMarkers(EditMarkers, 2);
    }

    bool canGoToNextMode() override
    {
        if (geoIdToTrim < 0) {
            return false;
        }
        const Part::Geometry* geo = sketchgui->getSketchObject()->getGeometry(geoIdToTrim);
        return geo->isDerivedFrom<Part::GeomTrimmedCurve>() || geo->is<Part::GeomCircle>()
            || geo->is<Part::GeomEllipse>() || geo->is<Part::GeomBSplineCurve>();
    }

    void executeCommands() override
    {
        if (geoIdToTrim < 0) {
            return;
        }

        // FIXME: Attempt to avoid double trimming. This messes up the cursor.
        // Possibly `mouseMove` gets triggered after first trim, but before preselection,
        // resulting in another edge being deleted.
        Gui::Selection().rmvPreselect();

        try {
            auto* sketch = sketchgui->getObject<Sketcher::SketchObject>();
            sketch->solve();  // Studio: what was redundant before is left as it was
            const bool redundantBefore = !sketch->getLastRedundant().empty();
            const int trimmed = geoIdToTrim;
            const int secondPiece = sketch->getHighestCurveIndex() + 1;  // if the trim splits the curve
            openCommand(QT_TRANSLATE_NOOP("Command", "Trim edge"));
            Gui::cmdAppObjectArgs(
                sketchgui->getObject(),
                "trim(%d,App.Vector(%f,%f,0),%s)",
                geoIdToTrim,
                trimPos.x,
                trimPos.y,
                includeAxes ? "True" : "False"
            );
            if (!redundantBefore) {
                holdTrimmedEndsWithoutRedundancy(sketch, trimmed, secondPiece);
            }
            commitCommand();
            trimmedThisPress = true;
            tryAutoRecompute(sketchgui->getObject<Sketcher::SketchObject>());
        }
        catch (const Base::Exception&) {
            Gui::NotifyError(
                sketchgui,
                QT_TRANSLATE_NOOP("Notifications", "Error"),
                QT_TRANSLATE_NOOP("Notifications", "Failed to trim edge")
            );
            abortCommand();
        }
    }

private:
    // Studio (docs/CORE_PATCHES.md): FreeCAD's trim holds each new end of the curve to the curve it met,
    // with a Coincident where it met that curve's end. When that end is already placed (a mirrored line's,
    // by Mirror's Symmetric constraints) the Coincident is redundant: "Redundant constraints", and the
    // sketch kept its old shape (engine batch 6, the rod's ends, POLISH #91). Such a Coincident becomes
    // the trimmed end held on that curve (one condition, not two); one still redundant goes. In the trim's
    // own undo step.
    static void holdTrimmedEndsWithoutRedundancy(Sketcher::SketchObject* sketch, int trimmed, int secondPiece)
    {
        auto isPiece = [=](int geoId) {
            return geoId == trimmed || geoId == secondPiece;
        };
        loosenRedundantCoincidents(sketch, 0, isPiece);
        dropRedundantPointsOn(sketch, isPiece);
    }

    // Studio (docs/CORE_PATCHES.md): a point held on the curve before the trim (a Spline's end, clicked on
    // the circle) is held on the piece left; where the trim now ends that piece on the Spline's end, the
    // point is placed twice and the solver names the older one redundant (engine batch 8, the flywheel's
    // spoke windows). The piece keeps its end; the point on it goes, one at a time.
    static void dropRedundantPointsOn(Sketcher::SketchObject* sketch, const std::function<bool(int)>& isPiece)
    {
        for (int guard = 0; guard < sketch->Constraints.getSize(); ++guard) {
            sketch->solve();
            const auto& constraints = sketch->Constraints.getValues();
            int found = -1;
            for (int oneBased : sketch->getLastRedundant()) {
                const int index = oneBased - 1;
                if (index < 0 || index >= static_cast<int>(constraints.size())) {
                    continue;
                }
                const Sketcher::Constraint* c = constraints[index];
                if (c->Type == Sketcher::PointOnObject && isPiece(c->Second)) {
                    found = index;
                    break;
                }
            }
            if (found < 0) {
                return;
            }
            Gui::cmdAppObjectArgs(sketch, "delConstraint(%d)", found);
        }
    }

    // Studio (docs/CORE_PATCHES.md, POLISH #93): a constraint's icon drawn over a curve takes the pointer,
    // and Trim's gate turns icons away, so nothing was picked and the click did nothing (the rod's second
    // trim, on the icon of what the first held). With no curve picked, the sketch's own curve nearest the
    // pointer, within the snaps' reach, is the one to trim; -1 when none is that near.
    int curveNear(Base::Vector2d at) const
    {
        const auto& geometry = sketchgui->getSketchObject()->getInternalGeometry();
        const Base::Vector3d point(at.x, at.y, 0);
        double best = 0.5 * sketchgui->getScaleFactor();  // as SnapManager::snapDistance
        int found = -1;
        for (int geoId = 0; geoId < static_cast<int>(geometry.size()); ++geoId) {
            const auto* curve = dynamic_cast<const Part::GeomCurve*>(geometry[geoId]);
            double u = 0;
            if (!curve || !curve->closestParameter(point, u)) {
                continue;
            }
            const double distance = (curve->value(u) - point).Length();
            if (distance < best) {
                best = distance;
                found = geoId;
            }
        }
        return found;
    }

    std::string getToolName() const override
    {
        return "DSH_Trimming";
    }

    QString getCrosshairCursorSVGName() const override
    {
        Gui::Selection().rmvSelectionGate();
        Gui::Selection().addSelectionGate(new TrimmingSelection(sketchgui->getObject()));
        return QStringLiteral("Sketcher_Pointer_Trimming");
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
        return Gui::BitmapFactory().pixmap("Sketcher_Trimming");
    }

    QString getToolWidgetText() const override
    {
        return QString(tr("Trimming Parameters"));
    }

private:
    std::vector<Base::Vector2d> EditMarkers;
    bool mousePressed = false;
    Base::Vector2d pointer;  // Studio: the pointer as it is, not snapped
    bool pointerKnown = false;
    bool trimmedThisPress = false;  // Studio: no curveNear after a trim, until the next press
    Base::Vector2d trimPos;
    int geoIdToTrim = Sketcher::GeoEnum::GeoUndef;
    bool includeAxes = false;

public:
    std::list<Gui::InputHint> getToolHints() const override
    {
        using enum Gui::InputHint::UserInput;

        return Gui::lookupHints<SelectMode>(
            state(),
            {{.state = SelectMode::SeekFirst,
              .hints
              = {{tr("%1 pick edge to trim", "Sketcher Trimming: hint"), {MouseLeft}},
                 {tr("%1 toggle include axes as trim boundaries"), {KeyU}}}}}
        );
    }
};

template<>
void DSHTrimmingController::configureToolWidget()
{
    if (!init) {  // Code to be executed only upon initialisation
        toolWidget->setCheckboxLabel(
            WCheckbox::FirstBox,
            QApplication::translate("TaskSketcherTool_c1_trimming", "Include axes (U)")
        );
        toolWidget->setCheckboxToolTip(
            WCheckbox::FirstBox,
            QApplication::translate("TaskSketcherTool_c1_trimming", "Include axes as trim boundaries")
        );
    }
    syncCheckboxToHandler(WCheckbox::FirstBox, handler->includeAxes);
}

template<>
void DSHTrimmingController::adaptDrawingToCheckboxChange(int checkboxindex, bool value)
{
    if (checkboxindex == WCheckbox::FirstBox) {
        handler->includeAxes = value;
    }
    handler->updateCursor();
}
}  // namespace SketcherGui
