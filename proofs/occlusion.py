from dataclasses import dataclass
from fractions import Fraction

from patterns.geometry import Mask, Stroke


ExactPoint = tuple[Fraction, Fraction]


@dataclass(frozen=True)
class VisibleSegment:
    start: ExactPoint
    end: ExactPoint


def _clip_to_mask(stroke: Stroke, mask: Mask):
    low, high = Fraction(0), Fraction(1)
    axes = (
        (stroke.start.x, stroke.end.x, mask.left, mask.right),
        (stroke.start.y, stroke.end.y, mask.bottom, mask.top),
    )
    for start, end, lower, upper in axes:
        delta = end - start
        if delta == 0:
            if not lower <= start <= upper:
                return None
            continue
        enter, leave = sorted((Fraction(lower - start, delta), Fraction(upper - start, delta)))
        low, high = max(low, enter), min(high, leave)
        if low >= high:
            return None
    return low, high


def point_at(stroke, position):
    return (
        stroke.start.x + position * (stroke.end.x - stroke.start.x),
        stroke.start.y + position * (stroke.end.y - stroke.start.y),
    )


def visible_intervals(stroke, masks):
    blocked = [interval for mask in masks if (interval := _clip_to_mask(stroke, mask)) is not None]
    cursor = Fraction(0)
    visible = []
    for low, high in sorted(blocked):
        if cursor < low:
            visible.append((cursor, low))
        cursor = max(cursor, high)
    if cursor < 1:
        visible.append((cursor, Fraction(1)))
    return tuple(visible)


def visible_fragments(stroke, masks):
    return tuple(
        VisibleSegment(point_at(stroke, low), point_at(stroke, high))
        for low, high in visible_intervals(stroke, masks)
    )
