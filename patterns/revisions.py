from dataclasses import dataclass, field

from patterns.geometry import Mask, RegistrationPoint, Stroke


@dataclass(frozen=True)
class PatternRevision:
    id: int
    pattern: str
    number: int
    strokes: tuple[Stroke, ...]
    masks: tuple[Mask, ...]
    points: tuple[RegistrationPoint, ...]
    origins: tuple = field(default_factory=tuple)

    def point_named(self, name):
        return next((mark.point for mark in self.points if mark.name == name), None)


def is_later_revision_of(candidate, original):
    return candidate.pattern == original.pattern and candidate.number > original.number


def revision_data(revision):
    return {
        'id': revision.id,
        'pattern': revision.pattern,
        'number': revision.number,
        'strokes': [
            [stroke.start.x, stroke.start.y, stroke.end.x, stroke.end.y]
            for stroke in revision.strokes
        ],
        'masks': [[mask.left, mask.bottom, mask.right, mask.top] for mask in revision.masks],
        'points': [[mark.name, mark.point.x, mark.point.y] for mark in revision.points],
        'stroke_origins': [ref.data() for ref in revision.origins],
    }
