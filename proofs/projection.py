from dataclasses import dataclass

from assembly.placement import Face, placements_for_face, translate_point
from patterns.geometry import Mask, Point, Stroke


@dataclass(frozen=True)
class ProjectedLayer:
    slot: str
    strokes: tuple[Stroke, ...]
    masks: tuple[Mask, ...]


def _project_point(point, placement, face):
    world = translate_point(point, placement)
    return world if face == Face.FRONT else Point(-world.x, world.y)


def _project_mask(mask, placement, face):
    lower = _project_point(Point(mask.left, mask.bottom), placement, face)
    upper = _project_point(Point(mask.right, mask.top), placement, face)
    left, right = sorted((lower.x, upper.x))
    return Mask(left, lower.y, right, upper.y)


def project_layers(layout, revisions, face):
    result = []
    for placement in placements_for_face(layout.placements, face):
        revision = revisions[placement.revision_id]
        strokes = tuple(
            Stroke(_project_point(stroke.start, placement, face), _project_point(stroke.end, placement, face))
            for stroke in revision.strokes
        )
        masks = tuple(_project_mask(mask, placement, face) for mask in revision.masks)
        result.append(ProjectedLayer(placement.slot, strokes, masks))
    return tuple(result)
