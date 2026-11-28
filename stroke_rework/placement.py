from enum import StrEnum
from fractions import Fraction

from assembly.storage import get_layout
from patterns.storage import get_revision
from proofs.occlusion import point_at, visible_intervals
from proofs.projection import project_layers


class PlacementStatus(StrEnum):
    VISIBLE = 'visible'
    PARTIAL = 'partial'
    HIDDEN = 'hidden'
    MISSING = 'missing'

    @property
    def label(self):
        return {
            PlacementStatus.VISIBLE: '全见',
            PlacementStatus.PARTIAL: '部分遮挡',
            PlacementStatus.HIDDEN: '全遮挡',
            PlacementStatus.MISSING: '缺失',
        }[self]


def _origin_in_revision(revision, origin_id):
    return next((ref for ref in revision.origins if ref.origin_id == origin_id), None)


def evaluate_placement(db, work, note):
    """Compute where the note's original stroke interval lands in the current assembly."""
    layout = get_layout(db, work)
    if layout is None:
        raise LookupError('找不到工作装配')
    face = layout.face
    placement = layout.at(note['slot'])
    revision = get_revision(db, placement.revision_id)
    ref = _origin_in_revision(revision, note['stroke']) if revision is not None else None
    selected = tuple(map(Fraction, note['interval']))

    base = {'layout_version': layout.version, 'face': face.value, 'segments': []}
    if ref is None or selected[0] < ref.interval[0] or selected[1] > ref.interval[1]:
        return {**base, 'status': PlacementStatus.MISSING.value}

    current_index = revision.origins.index(ref)
    span = ref.interval[1] - ref.interval[0]
    t_low = (selected[0] - ref.interval[0]) / span
    t_high = (selected[1] - ref.interval[0]) / span

    revisions = {item.revision_id: get_revision(db, item.revision_id) for item in layout.placements}
    layers = project_layers(layout, revisions, face)
    target_layer = next(layer for layer in layers if layer.slot == note['slot'])
    upper_masks = ()
    if layers[0].slot != note['slot']:
        upper_masks = layers[0].masks
    stroke = target_layer.strokes[current_index]

    visible_parts = []
    for v_low, v_high in visible_intervals(stroke, upper_masks):
        overlap_low = max(t_low, v_low)
        overlap_high = min(t_high, v_high)
        if overlap_low < overlap_high:
            visible_parts.append((overlap_low, overlap_high))

    if not visible_parts:
        return {**base, 'status': PlacementStatus.HIDDEN.value}

    segments = []
    for low, high in visible_parts:
        pair = sorted((point_at(stroke, low), point_at(stroke, high)))
        segments.append([[str(value) for value in point] for point in pair])
    segments.sort(key=lambda pair: tuple(map(Fraction, pair[0])))
    total_visible = sum((high - low for low, high in visible_parts), Fraction(0))
    status = PlacementStatus.VISIBLE if total_visible >= t_high - t_low else PlacementStatus.PARTIAL
    return {**base, 'status': status.value, 'segments': segments}
