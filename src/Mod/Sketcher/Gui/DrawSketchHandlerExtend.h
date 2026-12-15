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

#include <cmath>
#include <limits>
#include <optional>

#include <Geom2dAPI_InterCurveCurve.hxx>
#include <Geom2d_Circle.hxx>
#include <Geom2d_Line.hxx>
#include <GeomAPI.hxx>
#include <Precision.hxx>
#include <gp_Ax2d.hxx>
#include <gp_Pln.hxx>

#include <Gui/Notifications.h>
#include <Gui/Selection/SelectionFilter.h>
#include <Gui/Command.h>
#include <Gui/CommandT.h>

#include <Mod/Sketcher/App/SketchObject.h>

#include "DrawSketchHandler.h"
#include "Utils.h"
#include "ViewProviderSketch.h"
#include "SnapManager.h"


namespace SketcherGui
{

class ExtendSelection: public Gui::SelectionFilterGate
{
    App::DocumentObject* object;

public:
    explicit ExtendSelection(App::DocumentObject* obj)
        : Gui::SelectionFilterGate(nullPointer())
        , object(obj)
        , disabled(false)
    {}

    bool allow(App::Document* /*pDoc*/, App::DocumentObject* pObj, const char* sSubName) override
    {
        if (pObj != this->object) {
            return false;
        }
        if (Base::Tools::isNullOrEmpty(sSubName)) {
            return false;
        }
        if (disabled) {
            return true;
        }
        std::string element(sSubName);
        if (element.substr(0, 4) == "Edge") {
            int GeoId = std::atoi(element.substr(4, 4000).c_str()) - 1;
            Sketcher::SketchObject* Sketch = static_cast<Sketcher::SketchObject*>(object);
            const Part::Geometry* geom = Sketch->getGeometry(GeoId);
            if (geom->is<Part::GeomLineSegment>() || geom->is<Part::GeomArcOfCircle>()) {
                return true;
            }
        }
        // A line's or an arc's end too: near it, its point lights up and not the edge (POLISH #82)
        if (element.substr(0, 6) == "Vertex") {
            int vertex = std::atoi(element.substr(6, 4000).c_str()) - 1;
            return endOf(static_cast<Sketcher::SketchObject*>(object), vertex) > -1;
        }
        return false;
    }

    /// The line or arc whose start or end `vertex` is, or -1
    static int endOf(const Sketcher::SketchObject* sketch, int vertex)
    {
        if (vertex < 0) {
            return -1;
        }
        int geoId = Sketcher::GeoEnum::GeoUndef;
        Sketcher::PointPos pos = Sketcher::PointPos::none;
        sketch->getGeoVertexIndex(vertex, geoId, pos);
        if (geoId < 0 || (pos != Sketcher::PointPos::start && pos != Sketcher::PointPos::end)) {
            return -1;
        }
        const Part::Geometry* geom = sketch->getGeometry(geoId);
        bool lineOrArc = geom && (geom->is<Part::GeomLineSegment>() || geom->is<Part::GeomArcOfCircle>());
        return lineOrArc ? geoId : -1;
    }

    void setDisabled(bool isDisabled)
    {
        disabled = isDisabled;
    }

protected:
    bool disabled;
};


class DrawSketchHandlerExtend: public DrawSketchHandler
{
    Q_DECLARE_TR_FUNCTIONS(SketcherGui::DrawSketchHandlerExtend)

public:
    DrawSketchHandlerExtend()
        : Mode(STATUS_SEEK_First)
        , EditCurve(2)
        , BaseGeoId(-1)
        , ExtendFromStart(false)
        , SavedExtendFromStart(false)
        , Increment(0)
    {}

    ~DrawSketchHandlerExtend() override
    {
        Gui::Selection().rmvSelectionGate();
    }
    enum SelectMode
    {
        STATUS_SEEK_First,
        STATUS_SEEK_Second,
    };

    void mouseMove(SnapManager::SnapHandle snapHandle) override
    {
        Base::Vector2d onSketchPos = snapHandle.compute();

        using std::numbers::pi;

        if (Mode == STATUS_SEEK_First) {
            // The edge under the pointer shows how far one click takes it, as Inventor's (POLISH #82)
            EditCurve.clear();
            int curveId = curveUnderPointer();
            if (curveId > -1) {
                if (auto reach = reachFrom(curveId, onSketchPos)) {
                    EditCurve = reach->piece;
                }
            }
            drawEdit(EditCurve);
        }
        else if (Mode == STATUS_SEEK_Second) {
            const Part::Geometry* geom = sketchgui->getSketchObject()->getGeometry(BaseGeoId);
            if (geom->is<Part::GeomLineSegment>()) {
                const Part::GeomLineSegment* lineSeg = static_cast<const Part::GeomLineSegment*>(geom);
                // project point to the existing curve
                Base::Vector3d start3d = lineSeg->getStartPoint();
                Base::Vector3d end3d = lineSeg->getEndPoint();

                Base::Vector2d startPoint = Base::Vector2d(start3d.x, start3d.y);
                Base::Vector2d endPoint = Base::Vector2d(end3d.x, end3d.y);
                Base::Vector2d recenteredLine = endPoint - startPoint;
                Base::Vector2d recenteredPoint = onSketchPos - startPoint;
                Base::Vector2d projection;
                projection.ProjectToLine(recenteredPoint, recenteredLine);
                if (recenteredPoint.Length() < recenteredPoint.Distance(recenteredLine)) {
                    EditCurve[0] = startPoint + projection;
                    EditCurve[1] = endPoint;
                }
                else {
                    EditCurve[0] = startPoint;
                    EditCurve[1] = startPoint + projection;
                }
                /**
                 * If in-curve, the intuitive behavior is for the line to shrink an amount from
                 * the original click-point.
                 *
                 * If out-of-curve, the intuitive behavior is for the closest line endpoint to
                 * expand.
                 */
                bool inCurve
                    = (projection.Length() < recenteredLine.Length()
                       && projection.GetAngle(recenteredLine) < 0.1);  // Two possible values here,
                                                                       // pi and 0, but 0.1 is to
                                                                       // avoid floating point
                                                                       // problems.
                if (inCurve) {
                    Increment = SavedExtendFromStart ? -1 * projection.Length()
                                                     : projection.Length() - recenteredLine.Length();
                    ExtendFromStart = SavedExtendFromStart;
                }
                else {
                    ExtendFromStart = onSketchPos.Distance(startPoint)
                        < onSketchPos.Distance(endPoint);
                    Increment = ExtendFromStart ? projection.Length()
                                                : projection.Length() - recenteredLine.Length();
                }
                drawEdit(EditCurve);
            }
            else if (geom->is<Part::GeomArcOfCircle>()) {
                const Part::GeomArcOfCircle* arc = static_cast<const Part::GeomArcOfCircle*>(geom);
                Base::Vector3d center = arc->getCenter();
                double radius = arc->getRadius();

                double start, end;
                arc->getRange(start, end, true);
                double arcAngle = end - start;

                Base::Vector2d angle
                    = Base::Vector2d(onSketchPos.x - center.x, onSketchPos.y - center.y);
                Base::Vector2d startAngle = Base::Vector2d(cos(start), sin(start));
                Base::Vector2d endAngle = Base::Vector2d(cos(end), sin(end));

                Base::Vector2d arcHalf
                    = Base::Vector2d(cos(start + arcAngle / 2.0), sin(start + arcAngle / 2.0));
                double angleToEndAngle = angle.GetAngle(endAngle);
                double angleToStartAngle = angle.GetAngle(startAngle);


                double modStartAngle = start;
                double modArcAngle = end - start;
                bool outOfArc = arcHalf.GetAngle(angle) * 2.0 > arcAngle;
                if (ExtendFromStart) {
                    bool isCCWFromStart = crossProduct(angle, startAngle) < 0;
                    if (outOfArc) {
                        if (isCCWFromStart) {
                            modStartAngle -= 2 * pi - angleToStartAngle;
                            modArcAngle += 2 * pi - angleToStartAngle;
                        }
                        else {
                            modStartAngle -= angleToStartAngle;
                            modArcAngle += angleToStartAngle;
                        }
                    }
                    else {
                        if (isCCWFromStart) {
                            modStartAngle += angleToStartAngle;
                            modArcAngle -= angleToStartAngle;
                        }
                        else {
                            modStartAngle += 2 * pi - angleToStartAngle;
                            modArcAngle -= 2 * pi - angleToStartAngle;
                        }
                    }
                }
                else {
                    bool isCWFromEnd = crossProduct(angle, endAngle) >= 0;
                    if (outOfArc) {
                        if (isCWFromEnd) {
                            modArcAngle += 2 * pi - angleToEndAngle;
                        }
                        else {
                            modArcAngle += angleToEndAngle;
                        }
                    }
                    else {
                        if (isCWFromEnd) {
                            modArcAngle -= angleToEndAngle;
                        }
                        else {
                            modArcAngle -= 2 * pi - angleToEndAngle;
                        }
                    }
                }
                Increment = modArcAngle - (end - start);
                for (int i = 0; i < 31; i++) {
                    double angle = modStartAngle + i * modArcAngle / 30.0;
                    EditCurve[i] = Base::Vector2d(
                        center.x + radius * cos(angle),
                        center.y + radius * sin(angle)
                    );
                }
                drawEdit(EditCurve);
            }
            int curveId = getPreselectCurve();
            if (BaseGeoId != curveId) {
                seekAndRenderAutoConstraint(SugConstr, onSketchPos, Base::Vector2d(0.f, 0.f));
            }
        }
    }

    bool pressButton(Base::Vector2d onSketchPos) override
    {
        Q_UNUSED(onSketchPos);
        return true;
    }

    bool releaseButton(Base::Vector2d onSketchPos) override
    {
        Q_UNUSED(onSketchPos);
        if (Mode == STATUS_SEEK_First) {
            BaseGeoId = curveUnderPointer();
            if (BaseGeoId > -1 && extendToTheNextCurve(onSketchPos)) {
                bool continuousMode = App::GetApplication()
                                          .GetParameterGroupByPath(
                                              "User parameter:BaseApp/Preferences/Mod/Sketcher"
                                          )
                                          ->GetBool("ContinuousCreationMode", true);
                if (!continuousMode) {
                    sketchgui->purgeHandler();  // no code after this line, Handler get deleted in
                                                // ViewProvider
                    return true;
                }
            }
            else if (BaseGeoId > -1) {  // nothing ahead to meet: a second click sets the end
                const Part::Geometry* geom = sketchgui->getSketchObject()->getGeometry(BaseGeoId);
                EditCurve.resize(2);
                if (geom->is<Part::GeomLineSegment>()) {
                    const Part::GeomLineSegment* seg = static_cast<const Part::GeomLineSegment*>(geom);
                    Base::Vector3d start3d = seg->getStartPoint();
                    Base::Vector3d end3d = seg->getEndPoint();
                    Base::Vector2d start = Base::Vector2d(start3d.x, start3d.y);
                    Base::Vector2d end = Base::Vector2d(end3d.x, end3d.y);
                    SavedExtendFromStart = (onSketchPos.Distance(start) < onSketchPos.Distance(end));
                    ExtendFromStart = SavedExtendFromStart;
                    Mode = STATUS_SEEK_Second;
                }
                else if (geom->is<Part::GeomArcOfCircle>()) {
                    const Part::GeomArcOfCircle* arc = static_cast<const Part::GeomArcOfCircle*>(geom);
                    double start, end;
                    arc->getRange(start, end, true);

                    Base::Vector3d center = arc->getCenter();
                    Base::Vector2d angle
                        = Base::Vector2d(onSketchPos.x - center.x, onSketchPos.y - center.y);
                    double angleToStart = angle.GetAngle(Base::Vector2d(cos(start), sin(start)));
                    double angleToEnd = angle.GetAngle(Base::Vector2d(cos(end), sin(end)));
                    ExtendFromStart = (angleToStart < angleToEnd);  // move start point if closer to
                                                                    // angle than end point
                    EditCurve.resize(31);
                    Mode = STATUS_SEEK_Second;
                }
                filterGate->setDisabled(true);
            }
        }
        else if (Mode == STATUS_SEEK_Second) {
            try {
                openCommand(QT_TRANSLATE_NOOP("Command", "Extend edge"));
                Gui::cmdAppObjectArgs(
                    sketchgui->getObject(),
                    "extend(%d, %f, %d)\n",  // GeoId, increment, PointPos
                    BaseGeoId,
                    Increment,
                    ExtendFromStart ? static_cast<int>(Sketcher::PointPos::start)
                                    : static_cast<int>(Sketcher::PointPos::end)
                );
                commitCommand();

                ParameterGrp::handle hGrp = App::GetApplication().GetParameterGroupByPath(
                    "User parameter:BaseApp/Preferences/Mod/Sketcher"
                );
                bool autoRecompute = hGrp->GetBool("AutoRecompute", false);
                if (autoRecompute) {
                    Gui::Command::updateActive();
                }

                // constrain chosen point
                if (!SugConstr.empty()) {
                    createAutoConstraints(
                        SugConstr,
                        BaseGeoId,
                        (ExtendFromStart) ? Sketcher::PointPos::start : Sketcher::PointPos::end
                    );
                    SugConstr.clear();
                }
                bool continuousMode = hGrp->GetBool("ContinuousCreationMode", true);

                if (continuousMode) {
                    // This code enables the continuous creation mode.
                    Mode = STATUS_SEEK_First;
                    filterGate->setDisabled(false);
                    EditCurve.clear();
                    drawEdit(EditCurve);
                    EditCurve.resize(2);
                    applyCursor();
                    /* this is ok not to call to purgeHandler
                     * in continuous creation mode because the
                     * handler is destroyed by the quit() method on pressing the
                     * right button of the mouse */
                }
                else {
                    sketchgui->purgeHandler();  // no code after this line, Handler get deleted in
                                                // ViewProvider
                }
            }
            catch (const Base::Exception&) {
                Gui::NotifyError(
                    sketchgui,
                    QT_TRANSLATE_NOOP("Notifications", "Error"),
                    QT_TRANSLATE_NOOP("Notifications", "Failed to extend edge")
                );
                abortCommand();
            }
        }
        else {  // exit extension tool if user clicked on empty space
            BaseGeoId = -1;
            sketchgui->purgeHandler();  // no code after this line, Handler get deleted in ViewProvider
        }

        updateHint();
        return true;
    }

private:
    void activated() override
    {
        Gui::Selection().clearSelection();
        Gui::Selection().rmvSelectionGate();
        filterGate = new ExtendSelection(sketchgui->getObject());
        Gui::Selection().addSelectionGate(filterGate);
    }

    QString getCrosshairCursorSVGName() const override
    {
        return QStringLiteral("Sketcher_Pointer_Extension");
    }

    // Where an edge's end, carried on the way the edge goes, first meets another curve of the
    // sketch: Inventor's Extend (the user's notes on engine batch 5: "the extend isn't working like
    // Inventor's. I'm having to drag the line to the circle", POLISH #82). The end is the one nearer
    // the pointer; construction and projected curves count, the sketch's axes don't.
    struct Reach
    {
        int target;                         // the curve met
        bool fromStart;                     // the edge's start goes on, else its end
        double increment;                   // as SketchObject::extend takes it: a length, an arc's angle
        std::vector<Base::Vector2d> piece;  // what is added, to show
    };

    /// The line or arc under the pointer: its edge, or near an end its end's point, which lights up in its place
    /// within some 10 px (POLISH #82)
    int curveUnderPointer() const
    {
        int curveId = getPreselectCurve();
        if (curveId > -1) {
            return curveId;
        }
        return ExtendSelection::endOf(sketchgui->getSketchObject(), getPreselectPoint());
    }

    std::optional<Reach> reachFrom(int geoId, const Base::Vector2d& pointer) const
    {
        using std::numbers::pi;

        auto* sketch = sketchgui->getSketchObject();
        const Part::Geometry* geom = sketch->getGeometry(geoId);
        if (!geom) {
            return std::nullopt;
        }
        Handle(Geom2d_Curve) ahead;
        bool fromStart = false;
        bool isArc = false;
        Base::Vector2d from, direction, center;
        double radius = 0, first = 0, last = 0;
        if (geom->is<Part::GeomLineSegment>()) {
            auto* line = static_cast<const Part::GeomLineSegment*>(geom);
            Base::Vector2d start(line->getStartPoint().x, line->getStartPoint().y);
            Base::Vector2d end(line->getEndPoint().x, line->getEndPoint().y);
            fromStart = pointer.Distance(start) < pointer.Distance(end);
            from = fromStart ? start : end;
            direction = fromStart ? start - end : end - start;
            if (direction.Length() < Precision::Confusion()) {
                return std::nullopt;
            }
            direction.Normalize();
            ahead = new Geom2d_Line(gp_Pnt2d(from.x, from.y), gp_Dir2d(direction.x, direction.y));
        }
        else if (geom->is<Part::GeomArcOfCircle>()) {
            auto* arc = static_cast<const Part::GeomArcOfCircle*>(geom);
            isArc = true;
            center = Base::Vector2d(arc->getCenter().x, arc->getCenter().y);
            radius = arc->getRadius();
            arc->getRange(first, last, true);
            Base::Vector2d toPointer = pointer - center;
            fromStart = toPointer.GetAngle(Base::Vector2d(cos(first), sin(first)))
                < toPointer.GetAngle(Base::Vector2d(cos(last), sin(last)));
            ahead = new Geom2d_Circle(gp_Ax2d(gp_Pnt2d(center.x, center.y), gp_Dir2d(1, 0)), radius);
        }
        else {
            return std::nullopt;
        }

        const double onIt = Precision::Confusion() * 10;  // mm: a crossing is on the way ahead
        const double room = isArc ? 2 * pi - (last - first) : std::numeric_limits<double>::max();
        double nearest = std::numeric_limits<double>::max();
        int target = Sketcher::GeoEnum::GeoUndef;
        auto consider = [&](const gp_Pnt2d& crossing, int geoIdMet) {
            Base::Vector2d point(crossing.X(), crossing.Y());
            double along = 0;  // how far on: a length, or an angle round an arc
            if (isArc) {
                if (std::abs(point.Distance(center) - radius) > onIt) {
                    return;
                }
                double angle = atan2(point.y - center.y, point.x - center.x);
                along = fromStart ? first - angle : angle - last;
                along -= 2 * pi * std::floor(along / (2 * pi));
                if (along * radius <= onIt || along >= room - onIt / radius) {
                    return;  // where the end is now, or round onto the arc itself
                }
            }
            else {
                Base::Vector2d offset = point - from;
                if (std::abs(offset.x * direction.y - offset.y * direction.x) > onIt) {
                    return;
                }
                along = offset * direction;
                if (along <= onIt) {
                    return;  // behind the end, or where it is now
                }
            }
            if (along < nearest) {
                nearest = along;
                target = geoIdMet;
            }
        };

        const gp_Pln plane(gp::Origin(), gp::DZ());
        auto curves = sketch->getCompleteGeometry();
        curves.resize(curves.size() - 2);  // the sketch's axes go: they aren't met
        for (int index = 0; index < static_cast<int>(curves.size()); ++index) {
            int geoIdMet = sketch->getGeoIdFromCompleteGeometryIndex(index);
            Handle(Geom_Curve) curve3d = Handle(Geom_Curve)::DownCast(curves[index]->handle());
            if (geoIdMet == geoId || curve3d.IsNull()) {
                continue;  // the edge itself, or a point
            }
            if (curves[index]->isDerivedFrom<Part::GeomBoundedCurve>()) {
                // an end touching the way ahead: OCCT's intersector misses some (as Trim's, #2463)
                auto* bounded = static_cast<const Part::GeomBoundedCurve*>(curves[index]);
                consider(gp_Pnt2d(bounded->getStartPoint().x, bounded->getStartPoint().y), geoIdMet);
                consider(gp_Pnt2d(bounded->getEndPoint().x, bounded->getEndPoint().y), geoIdMet);
            }
            try {
                Geom2dAPI_InterCurveCurve crossings(ahead, GeomAPI::To2d(curve3d, plane), 1.0e-12);
                for (int i = 1; i <= crossings.NbPoints(); ++i) {
                    consider(crossings.Point(i), geoIdMet);
                }
            }
            catch (const Standard_Failure&) {
                continue;  // a curve OCCT can't cross: not met
            }
        }
        if (target == Sketcher::GeoEnum::GeoUndef) {
            return std::nullopt;
        }

        Reach reach {target, fromStart, nearest, {}};
        if (isArc) {
            double startAngle = fromStart ? first - nearest : last;
            for (int i = 0; i <= 30; ++i) {
                double angle = startAngle + i * nearest / 30.0;
                reach.piece.emplace_back(center.x + radius * cos(angle), center.y + radius * sin(angle));
            }
        }
        else {
            reach.piece = {from, from + direction * nearest};
        }
        return reach;
    }

    // One click: the edge runs on to the next curve it meets and is kept on it (POLISH #82). False
    // with nothing ahead to meet.
    bool extendToTheNextCurve(const Base::Vector2d& onSketchPos)
    {
        auto reach = reachFrom(BaseGeoId, onSketchPos);
        if (!reach) {
            return false;
        }
        const int end = static_cast<int>(
            reach->fromStart ? Sketcher::PointPos::start : Sketcher::PointPos::end
        );
        try {
            openCommand(QT_TRANSLATE_NOOP("Command", "Extend edge"));
            Gui::cmdAppObjectArgs(
                sketchgui->getObject(),
                "extend(%d, %.12g, %d)",
                BaseGeoId,
                reach->increment,
                end
            );
            Gui::cmdAppObjectArgs(
                sketchgui->getObject(),
                "addConstraint(Sketcher.Constraint('PointOnObject', %d, %d, %d))",
                BaseGeoId,
                end,
                reach->target
            );
            commitCommand();
            tryAutoRecomputeIfNotSolve(sketchgui->getObject<Sketcher::SketchObject>());
        }
        catch (const Base::Exception&) {
            Gui::NotifyError(
                sketchgui,
                QT_TRANSLATE_NOOP("Notifications", "Error"),
                QT_TRANSLATE_NOOP("Notifications", "Failed to extend edge")
            );
            abortCommand();
        }
        BaseGeoId = -1;
        EditCurve.clear();
        drawEdit(EditCurve);
        return true;
    }

protected:
    SelectMode Mode;
    std::vector<Base::Vector2d> EditCurve;
    int BaseGeoId;
    ExtendSelection* filterGate = nullptr;
    bool ExtendFromStart;  // if true, extend from start, else extend from end (circle only)
    bool SavedExtendFromStart;
    double Increment;
    std::vector<AutoConstraint> SugConstr;

public:
    std::list<Gui::InputHint> getToolHints() const override
    {
        using enum Gui::InputHint::UserInput;

        return Gui::lookupHints<SelectMode>(
            Mode,
            {
                {.state = STATUS_SEEK_First,
                 .hints =
                     {
                         {tr("%1 click an edge near its end: it runs on to the next curve",
                             "Sketcher Extend: hint"),
                          {MouseLeft}},
                     }},
                {.state = STATUS_SEEK_Second,
                 .hints =
                     {
                         {tr("%1 set extension length", "Sketcher Extend: hint"), {MouseLeft}},
                     }},
            });
    }

private:
    int crossProduct(Base::Vector2d& vec1, Base::Vector2d& vec2)
    {
        return vec1.x * vec2.y - vec1.y * vec2.x;
    }
};

}  // namespace SketcherGui
