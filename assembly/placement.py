from dataclasses import dataclass
from enum import StrEnum

from patterns.geometry import Point


class Face(StrEnum):
    FRONT = 'front'
    BACK = 'back'

    @property
    def label(self):
        return '正面' if self is Face.FRONT else '反面'

    def opposite(self):
        return Face.BACK if self is Face.FRONT else Face.FRONT


@dataclass(frozen=True)
class Placement:
    slot: str
    revision_id: int
    dx: int
    dy: int


def placements_for_face(placements, face):
    return placements if face == Face.FRONT else tuple(reversed(placements))


def translate_point(point, placement):
    return Point(point.x + placement.dx, point.y + placement.dy)
