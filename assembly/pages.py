from dataclasses import replace

from assembly.layout import StaleLayout, prepare_layout, write_layout
from assembly.placement import Face, Placement
from assembly.registration import MissingRegistrationPoint, calculate_alignment
from assembly.storage import layout_data
from patterns.storage import list_pattern_revisions
from proofs.web import (
    InputError, esc, hidden, integer, link, problem, record_number, reply, select, text, url_for,
)


def _draft_fields(fields):
    work = text(fields, 'work', '工作号')
    version = integer(fields, 'version', '装配版次', minimum=0)
    try:
        face = Face(fields.get('face'))
    except ValueError as error:
        raise InputError('请选择正面或反面') from error
    front = fields.get('front')
    if front not in ('A', 'B'):
        raise InputError('请选择正面上层片位 A 或 B')
    placements = {}
    for slot in ('A', 'B'):
        prefix = slot.lower()
        placements[slot] = Placement(
            slot, record_number(fields, f'{prefix}_revision_id', f'片位 {slot} 修订号'),
            integer(fields, f'{prefix}_dx', f'片位 {slot} 横移'),
            integer(fields, f'{prefix}_dy', f'片位 {slot} 纵移'),
        )
    back = 'B' if front == 'A' else 'A'
    return work, version, face, (placements[front], placements[back])


def render_layout_form(db, layout=None, work='', *, fixed_slot='A', point=''):
    version = layout.version if layout else 0
    work = layout.work if layout else work
    face = layout.face if layout else Face.FRONT
    front = layout.placements[0].slot if layout else 'A'
    choices = [('', '选择修订')]
    choices.extend(
        (item.id, f'{item.pattern} 第 {item.number} 版 · 修订号 {item.id}')
        for item in list_pattern_revisions(db)
    )
    fields = []
    for slot in ('A', 'B'):
        previous = layout.at(slot) if layout else None
        revision = previous.revision_id if previous else ''
        dx, dy = (previous.dx, previous.dy) if previous else (0, 0)
        prefix = slot.lower()
        fields.append(
            f'<fieldset><legend>片位 {slot}</legend>'
            f'<label>片样修订{select(prefix + "_revision_id", choices, revision)}</label>'
            f'<label>横移（毫米）<input type="number" name="{prefix}_dx" value="{dx}" required></label>'
            f'<label>纵移（毫米）<input type="number" name="{prefix}_dy" value="{dy}" required></label>'
            '</fieldset>'
        )
    field_html = ''.join(fields)
    slot_options = [('A', 'A'), ('B', 'B')]
    readonly = ' readonly' if version else ''
    return (
        '<form id="layout" method="post" action="/layout">'
        + hidden('version', version)
        + f'<label>工作号<input name="work" value="{esc(work)}" required{readonly}></label>'
        + f'<p>装配版次 {version} · 当前面 {face.label}</p>{field_html}'
        + f'<label>正面上层片位{select("front", slot_options, front)}</label>'
        + f'<label>当前面{select("face", [(item.value, item.label) for item in Face], face.value)}</label>'
        + '<button>保存装配</button>'
        + f'<label>配准基准片位{select("fixed_slot", slot_options, fixed_slot)}</label>'
        + f'<label>具名配准点<input name="point" value="{esc(point)}"></label>'
        + '<button formaction="/layout/alignment">预览配准</button></form>'
    )


def _stale(db, error, work):
    current = error.current
    return problem(
        409, str(error), title='装配冲突',
        payload={'current': layout_data(current) if current else None},
        fragment=render_layout_form(db, current, work),
    )


def render_alignment_preview(db, fields):
    work, version, face, placements = _draft_fields(fields)
    fixed_slot = fields.get('fixed_slot')
    if fixed_slot not in ('A', 'B'):
        raise InputError('请选择配准基准片位')
    point = text(fields, 'point', '配准点名称')
    try:
        _, draft, revisions = prepare_layout(db, work, version, face, placements)
    except StaleLayout as error:
        return _stale(db, error, work)
    fixed = draft.at(fixed_slot)
    moving = next(item for item in placements if item.slot != fixed_slot)
    try:
        world, offset = calculate_alignment(
            fixed, revisions[fixed.revision_id], revisions[moving.revision_id], point,
        )
    except MissingRegistrationPoint as error:
        return problem(422, str(error), title='配准预览', fragment=render_layout_form(
            db, draft, fixed_slot=fixed_slot, point=point,
        ))
    updated = replace(moving, dx=offset.x, dy=offset.y)
    proposed = replace(draft, placements=tuple(updated if item == moving else item for item in placements))
    payload = {
        'layout': layout_data(proposed), 'moving_slot': moving.slot,
        'world': [world.x, world.y], 'offset': [offset.x, offset.y],
    }
    message = (
        f'<p>两点将落在 ({world.x}, {world.y})。片位 {moving.slot} 的拟用平移为 '
        f'({offset.x}, {offset.y}) 毫米。请核对后保存。</p>'
    )
    return reply('配准预览', payload, message + render_layout_form(
        db, proposed, fixed_slot=fixed_slot, point=point,
    ))


def handle_layout_write(db, fields):
    work, version, face, placements = _draft_fields(fields)
    try:
        layout = write_layout(db, work, version, face, placements)
    except StaleLayout as error:
        return _stale(db, error, work)
    return reply(
        '装配已保存', {'layout': layout_data(layout)},
        '<p>' + link(url_for('/preview', work=work), '查看双面校样') + '</p>'
        + render_layout_form(db, layout), status=201 if version == 0 else 200,
    )
