from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from assembly.placement import Face
from proofs.occlusion import VisibleSegment, visible_fragments
from proofs.projection import project_layers


@dataclass(frozen=True)
class FaceComposite:
    segments: tuple[VisibleSegment, ...]
    visible_counts: dict[str, int]


def _supporting_line(start, end):
    x0, y0 = start
    x1, y1 = end
    if x1 == x0:
        return None, x0
    slope = (y1 - y0) / (x1 - x0)
    return slope, y0 - slope * x0


def _collinear_union(fragments):
    by_line = defaultdict(list)
    for segment in fragments:
        start, end = sorted((segment.start, segment.end))
        by_line[_supporting_line(start, end)].append((start, end))
    result = []
    for spans in by_line.values():
        ordered = sorted(spans)
        start, end = ordered[0]
        for next_start, next_end in ordered[1:]:
            if next_start <= end:
                end = max(end, next_end)
            else:
                result.append(VisibleSegment(start, end))
                start, end = next_start, next_end
        result.append(VisibleSegment(start, end))
    return tuple(sorted(result, key=lambda segment: (segment.start, segment.end)))


def compose_face(layout, revisions, face):
    top, bottom = project_layers(layout, revisions, face)
    fragments = []
    counts = {top.slot: 0, bottom.slot: 0}
    for layer, masks in ((top, ()), (bottom, top.masks)):
        for stroke in layer.strokes:
            clear = visible_fragments(stroke, masks)
            if clear:
                counts[layer.slot] += 1
                fragments.extend(clear)
    return FaceComposite(_collinear_union(fragments), dict(sorted(counts.items())))


def compose_both_faces(layout, revisions):
    return {face: compose_face(layout, revisions, face) for face in Face}


def face_data(composite):
    return {
        'segments': [
            [[str(value) for value in segment.start], [str(value) for value in segment.end]]
            for segment in composite.segments
        ],
        'visible_counts': dict(composite.visible_counts),
    }


def face_from_data(data):
    segments = tuple(
        VisibleSegment(tuple(map(Fraction, start)), tuple(map(Fraction, end)))
        for start, end in data['segments']
    )
    return FaceComposite(segments, data['visible_counts'])


def faces_data(faces):
    return {face.value: face_data(composite) for face, composite in faces.items()}
