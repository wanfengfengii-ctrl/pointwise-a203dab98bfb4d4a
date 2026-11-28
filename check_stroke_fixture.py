"""Check the shadow-line fixture against the existing geometry."""
import json
from pathlib import Path

from assembly.placement import Face, Placement
from assembly.storage import LayoutSnapshot
from patterns.geometry import parse_pattern_geometry
from patterns.revisions import PatternRevision
from proofs.composite import compose_face, face_data
from proofs.occlusion import visible_fragments
from proofs.projection import project_layers


FIXTURE = Path(__file__).resolve().parent / 'samples' / 'stroke-repair.json'


def revision(index, fields):
    geometry = parse_pattern_geometry(fields['strokes'], fields.get('masks', []), [])
    return PatternRevision(index, fields['pattern'], 1, *geometry)


def geometry(data, a_case, face):
    a = revision(1, data[a_case])
    b = revision(2, data['b_original'])
    placements = (Placement('A', a.id, 0, 0), Placement('B', b.id, 0, 0))
    if face == Face.BACK:
        placements = placements[::-1]
    layout = LayoutSnapshot(data['work'], 1, face, placements)
    revisions = {a.id: a, b.id: b}
    top, bottom = project_layers(layout, revisions, face)
    expect('样例实际层次', (top.slot, bottom.slot), ('A', 'B'))
    spans = [
        (str(fragment.start[0]), str(fragment.end[0]))
        for fragment in visible_fragments(bottom.strokes[0], top.masks)
    ]
    return face_data(compose_face(layout, revisions, face)), spans


def expect(label, actual, expected):
    if actual != expected:
        raise AssertionError(f'{label} 应为 {expected!r}，实际为 {actual!r}')


def verify(data):
    front, spans = geometry(data, 'a_original', Face.FRONT)
    expect('正面合成图', front, {
        'segments': [[['0', '0'], ['8', '0']]], 'visible_counts': {'A': 1, 'B': 1},
    })
    expect('正面 B 可见横段', spans, [('8', '0')])
    back = {'segments': [[['-8', '0'], ['0', '0']]], 'visible_counts': {'A': 2, 'B': 1}}
    for name, expected in (
        ('a_partial', [('-8', '-2'), ('-1', '0')]),
        ('a_hidden', [('-8', '-2')]),
        ('a_clear', [('-8', '0')]),
    ):
        image, spans = geometry(data, name, Face.BACK)
        expect(name + ' 反面合成图', image, back)
        expect(name + ' B 可见横段', spans, expected)
        print(name, 'B 可见横段', spans)
    retained = revision(3, data['b_quarter'])
    replaced = revision(4, data['b_replacement'])
    expect('续描笔与同形新笔的旧格式几何', retained.strokes, replaced.strokes)


if __name__ == '__main__':
    verify(json.loads(FIXTURE.read_text(encoding='utf-8')))
