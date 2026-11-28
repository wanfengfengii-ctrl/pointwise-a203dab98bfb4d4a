from dataclasses import dataclass
from fractions import Fraction

from assembly.placement import Face
from patterns.storage import get_revision
from proofs.occlusion import point_at, visible_intervals
from proofs.projection import project_layers
from proofs.storage import get_proof
from stroke_rework.lines import point_parameter, supporting_line


@dataclass(frozen=True)
class VisibleFragment:
    slot: str
    revision_id: int
    position: int
    origin_id: int
    start: tuple
    end: tuple
    origin_interval: tuple[Fraction, Fraction]


class InvalidChoiceFace(ValueError):
    pass


def _fragments_for(db, layout, face):
    revisions = {
        placement.revision_id: get_revision(db, placement.revision_id)
        for placement in layout.placements
    }
    layers = project_layers(layout, revisions, face)
    top, bottom = layers
    masks_by_slot = {top.slot: (), bottom.slot: top.masks}
    fragments = []
    for layer in layers:
        revision = revisions[next(
            placement.revision_id for placement in layout.placements if placement.slot == layer.slot
        )]
        for position, (stroke, origin) in enumerate(zip(layer.strokes, revision.origins), start=1):
            for t_low, t_high in visible_intervals(stroke, masks_by_slot[layer.slot]):
                if t_low >= t_high:
                    continue
                fragments.append(VisibleFragment(
                    layer.slot, revision.id, position, origin.origin_id,
                    point_at(stroke, t_low), point_at(stroke, t_high), origin.interval,
                ))
    return layers, tuple(fragments)


def _directed_interval(origin_interval, t_low, t_high):
    span = origin_interval[1] - origin_interval[0]
    return (
        origin_interval[0] + t_low * span,
        origin_interval[0] + t_high * span,
    )


def _line_sort_key(line_key):
    kind = line_key[0]
    if kind == 'v':
        return (1, line_key[1])
    return (0, line_key[1], line_key[2])


def build_stroke_choices(db, proof, face):
    face = Face(face)
    layout = proof.layout
    layers, fragments = _fragments_for(db, layout, face)
    layer_order = {layer.slot: index for index, layer in enumerate(layers)}
    strokes_by_slot = {layer.slot: layer.strokes for layer in layers}

    by_line = {}
    for fragment in fragments:
        by_line.setdefault(supporting_line(fragment.start, fragment.end), []).append(fragment)

    segments = []
    for line_key in sorted(by_line, key=_line_sort_key):
        line_fragments = by_line[line_key]
        boundaries = sorted({
            point
            for fragment in line_fragments
            for point in (min(fragment.start, fragment.end), max(fragment.start, fragment.end))
        })
        spans = []
        for index in range(len(boundaries) - 1):
            low_point, high_point = boundaries[index], boundaries[index + 1]
            origins_here = frozenset(
                fragment.origin_id for fragment in line_fragments
                if min(fragment.start, fragment.end) <= low_point
                and high_point <= max(fragment.start, fragment.end)
            )
            if not origins_here:
                continue
            if spans and spans[-1][2] == origins_here:
                previous = spans[-1]
                spans[-1] = (previous[0], high_point, origins_here)
            else:
                spans.append((low_point, high_point, origins_here))
        for start, end, origins_here in spans:
            covering = sorted(
                (item for item in line_fragments
                 if min(item.start, item.end) <= start and end <= max(item.start, item.end)
                 and item.origin_id in origins_here),
                key=lambda item: (layer_order[item.slot], item.slot, item.position),
            )
            options = []
            for fragment in covering:
                stroke = strokes_by_slot[fragment.slot][fragment.position - 1]
                t_at_start = point_parameter(stroke.start, stroke.end, start)
                t_at_end = point_parameter(stroke.start, stroke.end, end)
                t_low, t_high = sorted((t_at_start, t_at_end))
                interval = _directed_interval(fragment.origin_interval, t_low, t_high)
                options.append({
                    'option': str(len(options) + 1),
                    'stroke': fragment.origin_id,
                    'slot': fragment.slot,
                    'revision_id': fragment.revision_id,
                    'position': fragment.position,
                    'interval': [str(interval[0]), str(interval[1])],
                    'directed_line': [
                        [str(value) for value in point_at(stroke, interval[0])],
                        [str(value) for value in point_at(stroke, interval[1])],
                    ],
                })
            segments.append({
                'segment': str(len(segments) + 1),
                'line': [[str(value) for value in start], [str(value) for value in end]],
                'options': options,
            })
    return {'proof_id': proof.id, 'face': face.value, 'segments': segments}


def choices_for_proof(db, proof_id, face_value):
    proof = get_proof(db, proof_id)
    if proof is None:
        raise LookupError('找不到出样')
    try:
        face = Face(face_value)
    except ValueError as error:
        raise InvalidChoiceFace('请选择正面或反面') from error
    return build_stroke_choices(db, proof, face)
