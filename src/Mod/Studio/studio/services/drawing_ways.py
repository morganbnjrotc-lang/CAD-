# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which view each size of a drawing goes in, and on which side of it (PLAN 7.6, docs/adr/0045).

Two rules drafting classes teach: a size is given where its line is seen, not where it is dashed; and a size's line
crosses no line out to another size. What is seen only the finished views know, so `choose` is told by the caller. A
width that isn't from the corner (a round boss's, a slot's) goes on the usual side of a view, between the views, or on
the far one, where its lines out cross the least of the part; where there is no such place its circle gets a note.
"""

from dataclasses import dataclass, field, replace

from studio.services import drawing_sizes

SAME = drawing_sizes.SAME
FAR = 0.5  # what the far side costs, next to crossing all of the part
OTHER_VIEW = 0.7  # what it costs to leave the first view that shows it: sizes of one thing stay together


@dataclass
class Chosen:
    """Where a Span is given."""

    span: object
    way: object
    far: bool  # on the side away from the other views


@dataclass
class Plan:
    places: list = field(default_factory=list)
    spans: list = field(default_factory=list)  # [Chosen]
    rounds: list = field(default_factory=list)  # those that get a note
    remarks: list = field(default_factory=list)

    def rows(self):
        """{(view, way), or (view, way, True) on the far side: how many sizes}."""
        found = {}
        for key in [(p.view, p.way) for p in self.places] + [side(one) for one in self.spans]:
            found[key] = found.get(key, 0) + 1
        return found


def side(chosen):
    return (chosen.way.view, chosen.way.way) + ((True,) if chosen.far else ())


def crossing(one, other):
    """Whether two sizes' lines on one side of a view can't both stay off the lines out to the other: each starts inside
    the other. Else the shorter goes nearer the view."""
    (a, b), (c, d) = sorted((one, other))
    return a < c - SAME and c < b - SAME and b < d - SAME


def _others(view, way, views):
    """(view, way) of the others that show the same direction."""
    axis = drawing_sizes.AXES[view]["XY".index(way)]
    return [(other, "XY"[drawing_sizes.AXES[other].index(axis)]) for other in views
            if other != view and axis in drawing_sizes.AXES[other][:2]]


def choose(wanted, views, extent, seen):
    """The Plan for what is `wanted` (a drawing_sizes.Wanted). `extent(view, way)`: how large the part is there;
    `seen(view, way, at, far, near)`: how far in from that side of the view the nearest corner drawn in full at `at` is,
    `near`: only those between two places the other way; None: there is none."""
    plan, taken, given = Plan(remarks=list(wanted.remarks)), {}, []
    for place in wanted.places:
        if not place.hole and not place.bend:
            if seen(place.view, place.way, place.at, False, None) is None:
                other = next((replace(place, view=view, way=way) for view, way in _others(place.view, place.way, views)
                              if seen(view, way, place.at, False, None) is not None), None)
                if other is None and place.floor is not None:
                    plan.remarks.append(place.floor)
                    continue
                place = other or place
            axis = drawing_sizes.AXES[place.view]["XY".index(place.way)]
            if any(axis == known and abs(place.at - at) < SAME for known, at in given):
                continue  # in another view: once is enough
            given.append((axis, place.at))
        if any((place.view, place.way) == (p.view, p.way) and abs(place.at - p.at) < SAME for p in plan.places):
            continue  # in line with one there already
        plan.places.append(place)
        middle = wanted.middle.get(place.view)
        start = middle["XY".index(place.way)] if middle else 0.0
        taken.setdefault((place.view, place.way), []).append(tuple(sorted((start, place.at))))
    said, bare = [], []
    for span in wanted.spans:
        best = None
        order = list(dict.fromkeys(way.view for way in span.ways))
        for way in span.ways:
            if way.view not in views or way.low < SAME and way.high > extent(way.view, way.way) - SAME:
                continue  # that is the part's own size
            for far in (False, True):
                ends = [seen(way.view, way.way, at, far, way.near) for at in (way.low, way.high)]
                chosen = Chosen(span, way, far)
                if None in ends or any(crossing((way.low, way.high), other) for other in taken.get(side(chosen), ())):
                    continue
                across = extent(way.view, "Y" if way.way == "X" else "X")
                cost = 2 * max(ends) / across + FAR * far + OTHER_VIEW * order.index(way.view)
                if best is None or cost < best[0] - 1e-9:
                    best = cost, chosen
        if best is not None:
            plan.spans.append(best[1])
            taken.setdefault(side(best[1]), []).append((best[1].way.low, best[1].way.high))
            (bare if span.slot else said).append(span.round)
    plan.rounds = [replace(r, bare=True) if any(r is other for other in bare) else r for r in wanted.rounds
                   if not any(r is other for other in said)]
    return plan
