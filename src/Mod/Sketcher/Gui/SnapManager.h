// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2023 Pierre-Louis Boyer <pierrelouis.boyer@gmail.com>   *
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
 *   SnapManager initially funded by the Open Toolchain Foundation         *
 ***************************************************************************/

#pragma once

#include <App/Application.h>

#include <Base/Tools2D.h>
#include <Base/Vector3D.h>

#include <chrono>
#include <optional>
#include <vector>

#include <Mod/Sketcher/App/GeoEnum.h>

namespace Part
{
class Geometry;
class GeomLineSegment;
class GeomArcOfCircle;
}  // namespace Part

namespace SketcherGui
{

class ViewProviderSketch;


class ViewProviderSketchSnapAttorney
{
private:
    static inline int getPreselectPoint(const ViewProviderSketch& vp);
    static inline int getPreselectCross(const ViewProviderSketch& vp);
    static inline int getPreselectCurve(const ViewProviderSketch& vp);

    friend class SnapManager;
};

enum class SnapType
{
    None = 0x0,
    Angle = 0x1,
    Point = 0x2,
    Edge = 0x4,
    Grid = 0x8,

    All = Angle | Point | Edge | Grid,

    // Studio (POLISH #187): in line, level or plumb, with the points the pointer rested on; and the
    // points it rests on remembered for that (the tools that draw, as the pointer moves)
    LineUp = 0x10,
    Remember = 0x20,

    Clicking = All | LineUp,
    Drawing = Clicking | Remember
};

/* This class is used to manage the overriding of mouse pointer coordinates in Sketcher
 *  (in Edit-Mode) depending on the situation. Those situations are in priority order :
 *  1 - Snap at angle: For tools like Slot, Arc, Line, Ellipse, this enables to constrain the angle
 * at steps of 5° (or customized angle). This is useful to make features at a certain angle (45° for
 * example) 2 - Snap to object: This snaps the mouse pointer onto objects. 3 - Snap to grid: This
 * snaps the mouse pointer on the grid.
 */
class SnapManager
{

    /** @brief      Class for monitoring changes in parameters affecting Snapping
     *  @details
     *
     * This nested class is a helper responsible for attaching to the parameters relevant for
     * SnapManager, initialising the SnapManager to the current configuration
     * and handle in real time any change to their values.
     */
    class ParameterObserver: public ParameterGrp::ObserverType
    {
    public:
        explicit ParameterObserver(SnapManager& client);
        ~ParameterObserver() override;

        void subscribeToParameters();

        void unsubscribeToParameters();

        /** Observer for parameter group. */
        void OnChange(Base::Subject<const char*>& rCaller, const char* sReason) override;

    private:
        void initParameters();
        void updateSnapParameter(const std::string& parametername);
        void updateSnapToObjectParameter(const std::string& parametername);
        void updateSnapToGridParameter(const std::string& parametername);
        void updateSnapAngleParameter(const std::string& parametername);

        static ParameterGrp::handle getParameterGrpHandle();

    private:
        std::map<std::string, std::function<void(const std::string&)>> str2updatefunction;
        SnapManager& client;
    };

public:
    explicit SnapManager(ViewProviderSketch& vp);
    ~SnapManager();

    Base::Vector2d snap(Base::Vector2d inputPos, SnapType mask);
    bool snapAtAngle(Base::Vector2d inputPos, Base::Vector2d& snapPos);
    bool snapToObject(Base::Vector2d inputPos, Base::Vector2d& snapPos, SnapType mask);
    bool snapToGrid(Base::Vector2d inputPos, Base::Vector2d& snapPos);

    bool snapToLineMiddle(Base::Vector3d& pointToOverride, const Part::GeomLineSegment* line);
    bool snapToArcMiddle(Base::Vector3d& pointToOverride, const Part::GeomArcOfCircle* arc);

    /** Studio (PLAN 3.15): snaps beyond FreeCAD's, while the pointer is on a curve: where it crosses
     * another line, circle or arc; a circle's or arc's quadrants; the center of a circle or arc whose
     * edge was hovered lately (also with nothing under the pointer, from twice as far). Within
     * snapDistance() of the pointer, the nearest wins. */
    bool snapToSpecialPoint(int geoId, const Part::Geometry* geo, Base::Vector2d inputPos, Base::Vector3d& snapped);
    bool snapToHoveredCenter(Base::Vector2d inputPos, Base::Vector2d& snapPos);
    /// How near the pointer a special point snaps: about 12 pixels, at any zoom.
    double snapDistance() const;
    /// Whether a line (its segment; the axes unbounded), circle or arc passes within `tolerance` of
    /// `point`: for keeping a snapped point on every curve it was snapped onto.
    static bool passesThrough(int geoId, const Part::Geometry* geo, Base::Vector2d point, double tolerance);

    void setAngleSnapping(bool enable, Base::Vector2d referencepoint);

    /** Studio (POLISH #187): Fusion's way to place a point in reference to another. Rest the pointer on
     * a point (a curve's end, a center, a middle, a crossing), move away level or plumb with it, and it
     * snaps in line; with two points rested on, where their lines cross, and where such a line crosses a
     * curve. Remembered until the next click or tool. */
    struct RestedOn
    {
        Base::Vector2d at;
        int geoId = Sketcher::GeoEnum::GeoUndef;  // the point itself, to hold the new one in line with;
        Sketcher::PointPos posId = Sketcher::PointPos::none;  // none for a middle or a crossing
    };
    struct LinedUp
    {
        std::optional<RestedOn> level;  // the snapped point is level with this one
        std::optional<RestedOn> plumb;  // and plumb with this one
        Base::Vector2d at;              // the snapped point

        explicit operator bool() const
        {
            return level || plumb;
        }
    };
    /// What the last snap lined up with.
    const LinedUp& linedUp() const
    {
        return lined;
    }
    /// The tool put its point elsewhere (a size typed): not lined up.
    void dropLinedUp()
    {
        lined = LinedUp();
    }
    /// The tool moved its point along what it is lined up with (POLISH #198).
    void moveLinedUp(const Base::Vector2d& pos)
    {
        lined.at = pos;
    }

    /** Studio (POLISH #198): a line snaps level, plumb or square by moving its end there, but not off what
     * the pointer is on: whether the last snap was onto a point (an end, a middle, a crossing); and where
     * the line `from` `along` crosses the curve or axis it was onto, the crossing nearest `point`: false
     * for no crossing there. True, `point` left as it is, when it was onto no curve. */
    bool onPoint() const
    {
        return snappedPoint;
    }
    /// The curve or axis the last snap was onto, GeoUndef for none
    int onCurve() const
    {
        return snappedCurve;
    }
    bool crossSnappedCurve(const Base::Vector2d& from, const Base::Vector2d& along, Base::Vector2d& point) const;

    /// The points rested on forgotten (a click, another tool); the one under the pointer isn't
    /// remembered again until it has been left.
    void forgetRestedOn();

    struct SnapHandle
    {
        SnapManager* mgr = nullptr;
        Base::Vector2d cursorPos;

        SnapHandle(SnapManager* m, const Base::Vector2d& cursorPos)
            : mgr(m)
            , cursorPos(cursorPos)
        {}

        Base::Vector2d compute(SnapType mask = SnapType::All);
    };

private:
    /// Reference to ViewProviderSketch in order to access the public and the Attorney Interface
    ViewProviderSketch& viewProvider;

    bool angleSnapRequested;
    bool snapRequested;
    bool snapToObjectsRequested;
    bool snapToGridRequested;

    Base::Vector2d referencePoint;
    double lastMouseAngle;

    double snapAngle;

    /// Studio: circles and arcs whose edge the pointer was on lately, most recent first; their
    /// centers snap (snapToHoveredCenter).
    std::vector<int> hoveredCircles;

    /// Studio (POLISH #187): the point under the pointer, if on one; whether what is snapped to is where
    /// a rested on point's line crosses a curve.
    std::optional<RestedOn> under;
    bool onLineOfRested = false;
    /// The point the pointer is on since `restingSince`; not remembered when `restingUsed` (clicked).
    std::optional<RestedOn> resting;
    std::chrono::steady_clock::time_point restingSince;
    bool restingUsed = false;
    std::vector<RestedOn> rested;  // most recent first
    LinedUp lined;

    bool snappedPoint = false;
    int snappedCurve = Sketcher::GeoEnum::GeoUndef;

    void followPointer();
    bool lineUp(Base::Vector2d inputPos, Base::Vector2d& snapPos);
    void setLinedUp(const Base::Vector2d& pos, double tolerance);

    /// Observer to track all the needed parameters.
    std::unique_ptr<SnapManager::ParameterObserver> pObserver;
};


}  // namespace SketcherGui
