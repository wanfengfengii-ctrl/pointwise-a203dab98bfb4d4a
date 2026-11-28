from assembly.storage import layout_data
from proofs.storage import get_proof
from proofs.web import InputError, esc, hidden, link, problem, record_number, reply, text, url_for
from stroke_rework.choices import InvalidChoiceFace, choices_for_proof
from stroke_rework.orders import (
    InvalidStrokeRepair, StrokeRepairConflict, create_stroke_repair, evaluate_placement,
    get_stroke_repair, get_stroke_ticket_by_id, issue_stroke_ticket,
)
from stroke_rework.placement import PlacementStatus


def render_stroke_choices(db, proof_id, face_value):
    try:
        choices = choices_for_proof(db, proof_id, face_value)
    except InvalidChoiceFace as error:
        raise InputError(str(error)) from error
    proof = get_proof(db, proof_id)
    sections = []
    for section in choices['segments']:
        rows = []
        for candidate in section['options']:
            rows.append(
                '<tr>' + ''.join(f'<td>{esc(value)}</td>' for value in (
                    candidate['option'], candidate['slot'], candidate['position'],
                    candidate['revision_id'], candidate['stroke'],
                    f'{candidate["interval"][0]} → {candidate["interval"][1]}',
                    f'{candidate["directed_line"][0]} → {candidate["directed_line"][1]}',
                )) + '</tr>'
            )
        table = (
            '<table><thead><tr><th>选项</th><th>片位</th><th>当时笔次</th><th>修订号</th>'
            '<th>稳定原笔</th><th>原区间（有向）</th><th>有向线端点</th></tr></thead><tbody>'
            + ''.join(rows) + '</tbody></table>'
        )
        forms = []
        for candidate in section['options']:
            forms.append(
                f'<form id="stroke-repair-{esc(section["segment"])}-{esc(candidate["option"])}" '
                'method="post" action="/stroke-repairs">'
                + hidden('proof_id', proof_id) + hidden('face', face_value)
                + hidden('segment', section['segment']) + hidden('option', candidate['option'])
                + '<label>返修意见<input name="opinion" required></label>'
                + f'<button>登记意见（段 {esc(section["segment"])} · 选项 {esc(candidate["option"])}）</button></form>'
            )
        sections.append(
            f'<section><h2>显示段 {esc(section["segment"])}</h2>'
            f'<p>线段 {esc(section["line"][0])} 至 {esc(section["line"][1])}</p>{table}'
            + ''.join(forms) + '</section>'
        )
    fragment = (
        f'<p>出样号 {proof_id} · 面别 {esc(face_value)}</p>'
        + (''.join(sections) or '<p>该面没有正长度的可见原笔可选。</p>')
        + '<p>' + link(f'/proofs/{proof_id}', '回到出样') + '</p>'
    )
    return reply(f'出样 {proof_id} 逐笔选线', choices, fragment)


def _placement_fragment(placement):
    status = PlacementStatus(placement['status'])
    rows = ''.join(
        f'<tr><td>{esc(start)}</td><td>{esc(end)}</td></tr>'
        for start, end in placement['segments']
    ) or '<tr><td colspan="2">无可见落点</td></tr>'
    return (
        f'<p>当前装配版次 {placement["layout_version"]} · 当前面 {esc(placement["face"])} · '
        f'状态 <strong>{status.label}（{esc(status.value)}）</strong></p>'
        '<table><thead><tr><th>落点起</th><th>落点止</th></tr></thead><tbody>' + rows + '</tbody></table>'
    )


def render_stroke_repair(note, placement, status=200):
    payload = {'note': note, 'placement': placement}
    fragment = (
        f'<p>逐笔返修号 {note["id"]} · 工作 {esc(note["work"])}</p>'
        f'<dl><dt>首次所见</dt><dd>出样 {note["proof_id"]} · {esc(note["face"])} · '
        f'段 {esc(note["segment"])} · 选项 {esc(note["option"])}</dd>'
        f'<dt>原笔</dt><dd>片位 {esc(note["slot"])} · 修订 {note["revision_id"]} · '
        f'稳定原笔 {note["stroke"]} · 原区间 {esc(note["interval"])}</dd>'
        f'<dt>意见</dt><dd>{esc(note["opinion"])}</dd></dl>'
        + _placement_fragment(placement)
        + f'<form id="stroke-issue" method="post" action="/stroke-repairs/{note["id"]}/issue">'
        + '<button>签出领单</button></form>'
        + '<p>' + link(url_for('/layout', work=note['work']), '回到工作装配') + '</p>'
    )
    return reply(f'逐笔返修 {note["id"]}', payload, fragment, status=status)


def handle_stroke_repair_submit(db, fields):
    proof_id = record_number(fields, 'proof_id', '出样号')
    face_value = fields.get('face')
    if face_value not in ('front', 'back'):
        raise InputError('请选择正面或反面')
    segment = fields.get('segment')
    option = fields.get('option')
    opinion = fields.get('opinion')
    try:
        note, placement = create_stroke_repair(db, proof_id, face_value, segment, option, opinion)
    except InvalidStrokeRepair as error:
        return problem(422, str(error), title='逐笔返修',
                       fragment=link(f'/proofs/{proof_id}/stroke-choices?face={face_value}', '回到选线页'))
    except StrokeRepairConflict as error:
        payload = {'current': layout_data(error.current)} if error.current is not None else {}
        return problem(409, str(error), title='逐笔返修冲突', payload=payload,
                       fragment=link(url_for('/preview', work=_work_of(db, proof_id)), '回显当前校样'))
    return render_stroke_repair(note, placement, status=201)


def _work_of(db, proof_id):
    proof = get_proof(db, proof_id)
    return proof.layout.work if proof is not None else ''


def read_stroke_repair(db, repair_id):
    note = get_stroke_repair(db, repair_id)
    if note is None:
        raise LookupError('找不到逐笔返修')
    placement = evaluate_placement(db, note['work'], note)
    return render_stroke_repair(note, placement)


def handle_stroke_repair_issue(db, repair_id):
    try:
        ticket = issue_stroke_ticket(db, repair_id)
    except StrokeRepairConflict as error:
        note = get_stroke_repair(db, repair_id)
        placement = evaluate_placement(db, note['work'], note)
        payload = {'placement': placement}
        if error.current is not None:
            payload['current'] = layout_data(error.current)
        return problem(409, str(error), title='签出冲突', payload=payload,
                       fragment=_placement_fragment(placement))
    return reply(
        f'逐笔原单 {ticket["id"]}', {'ticket': ticket},
        _ticket_fragment(ticket) + link(f'/stroke-tickets/{ticket["id"]}', '查看原单'), status=201,
    )


def _ticket_fragment(ticket):
    note, placement = ticket['note'], ticket['placement']
    return (
        f'<p>单号 {ticket["id"]} · 工作 {esc(note["work"])}</p>'
        f'<dl><dt>固定首次所见</dt><dd>出样 {note["proof_id"]} · {esc(note["face"])} · '
        f'段 {esc(note["segment"])} · 选项 {esc(note["option"])} · 原笔 {note["stroke"]} · '
        f'原区间 {esc(note["interval"])}</dd><dt>意见</dt><dd>{esc(note["opinion"])}</dd>'
        f'<dt>实签</dt><dd>面 {esc(placement["face"])} · 版次 {placement["layout_version"]} · '
        f'状态 {esc(placement["status"])}</dd></dl>' + _placement_fragment(placement)
    )


def read_stroke_ticket(db, ticket_id):
    ticket = get_stroke_ticket_by_id(db, ticket_id)
    if ticket is None:
        raise LookupError('找不到逐笔原单')
    return reply(f'逐笔原单 {ticket_id}', {'ticket': ticket}, _ticket_fragment(ticket))
