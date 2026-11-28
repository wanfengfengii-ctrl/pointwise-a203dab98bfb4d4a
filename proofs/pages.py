from fractions import Fraction

from assembly.placement import Face
from assembly.storage import layout_data
from proofs.composite import faces_data
from proofs.issues import StaleProofRequest, issue_proof, preview_proof
from proofs.storage import get_proof, proof_data
from proofs.web import InputError, esc, hidden, integer, link, problem, reply, select, text, url_for


def _drawing(segments, label):
    coordinates = [tuple(map(Fraction, point)) for segment in segments for point in segment]
    if not coordinates:
        return '<p>此面无可见线段。</p>'
    xs, ys = zip(*coordinates)
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    scale = min(Fraction(672) / max(x1 - x0, 1), Fraction(292) / max(y1 - y0, 1))
    margin_x = (720 - (x1 - x0) * scale) / 2
    margin_y = (340 - (y1 - y0) * scale) / 2

    def pixel(point):
        x, y = point
        return float(margin_x + (x - x0) * scale), float(margin_y + (y1 - y) * scale)

    lines = []
    for start, end in zip(coordinates[::2], coordinates[1::2]):
        sx, sy = pixel(start)
        ex, ey = pixel(end)
        lines.append(f'<line x1="{sx:.4f}" y1="{sy:.4f}" x2="{ex:.4f}" y2="{ey:.4f}"/>')
    return (
        f'<svg viewBox="0 0 720 340" role="img" aria-label="{esc(label)}">'
        '<g stroke="currentColor" stroke-width="2" stroke-linecap="round">'
        + ''.join(lines) + '</g></svg>'
    )


def render_face_pair(faces):
    figures = []
    for face in Face:
        data = faces[face.value]
        counts = '，'.join(f'片位 {esc(slot)} {count} 笔' for slot, count in data['visible_counts'].items())
        rows = ''.join(
            f'<tr><td>{esc(", ".join(start))}</td><td>{esc(", ".join(end))}</td></tr>'
            for start, end in data['segments']
        )
        table = (
            '<details><summary>精确坐标（毫米）</summary><table><thead><tr>'
            '<th>端点一</th><th>端点二</th></tr></thead><tbody>' + rows + '</tbody></table></details>'
        ) if rows else ''
        figures.append(
            f'<section><h2>{face.label}</h2><p>{counts}</p>'
            + _drawing(data['segments'], face.label + '合成线') + table + '</section>'
        )
    return '<div class="faces">' + ''.join(figures) + '</div>'


def _source(layout):
    rows = ''.join(
        f'<li>片位 {esc(item["slot"])} · 修订 {item["revision_id"]} · 平移 '
        f'({item["dx"]}, {item["dy"]}) 毫米</li>' for item in layout['placements']
    )
    return f'<p>工作 {esc(layout["work"])} · 装配版次 {layout["version"]}</p><ol>{rows}</ol>'


def _flip_form(layout):
    fields = [hidden('work', layout.work), hidden('version', layout.version),
              hidden('face', layout.face.opposite().value), hidden('front', layout.placements[0].slot)]
    for placement in layout.placements:
        prefix = placement.slot.lower()
        fields.extend([
            hidden(f'{prefix}_revision_id', placement.revision_id),
            hidden(f'{prefix}_dx', placement.dx), hidden(f'{prefix}_dy', placement.dy),
        ])
    return (
        '<form id="flip-layout" method="post" action="/layout">' + ''.join(fields)
        + f'<button>翻至{layout.face.opposite().label}</button></form>'
    )


def render_proof_preview(db, work):
    layout, faces = preview_proof(db, work)
    data = {'layout': layout_data(layout), 'faces': faces_data(faces)}
    fragment = (
        _source(data['layout']) + f'<p>当前面 {layout.face.label}</p>' + _flip_form(layout)
        + '<form id="issue-proof" method="post" action="/proofs">'
        + hidden('work', work) + hidden('version', layout.version) + hidden('face', layout.face.value)
        + '<button>从当前面冻结出样</button></form>' + render_face_pair(data['faces'])
        + '<p>' + link(url_for('/layout', work=work), '回到工作装配') + '</p>'
    )
    return reply('双面校样', data, fragment)


def render_issued_proof(proof, status=200):
    data = proof_data(proof)
    options = [(item.slot, f'片位 {item.slot} · 修订 {item.revision_id}') for item in proof.layout.placements]
    fragment = (
        f'<p>出样号 {proof.id} · 所审面 {proof.reviewed_face.label}</p>'
        + _source(data['layout']) + render_face_pair(data['faces'])
        + '<h2>整片返修</h2><form id="repair-submit" method="post" action="/repairs">'
        + hidden('proof_id', proof.id)
        + f'<label>目标片位{select("slot", options, options[0][0])}</label>'
        + '<label>返修意见<textarea name="opinion" required></textarea></label>'
        + '<button>登记整片返修</button></form>'
        + '<h2>逐笔返修</h2><p>'
        + link(url_for(f'/proofs/{proof.id}/stroke-choices', face='front'), '正面逐笔选线') + ' '
        + link(url_for(f'/proofs/{proof.id}/stroke-choices', face='back'), '反面逐笔选线') + '</p><p>'
        + link(url_for('/archive/new', proof_id=proof.id), '申请留样') + ' '
        + link(url_for('/layout', work=proof.layout.work), '回到工作装配') + '</p>'
    )
    return reply(f'出样 {proof.id}', {'proof': data}, fragment, status=status)


def handle_proof_issue(db, fields):
    work = text(fields, 'work', '工作号')
    version = integer(fields, 'version', '装配版次', minimum=0)
    try:
        face = Face(fields.get('face'))
    except ValueError as error:
        raise InputError('请选择审阅面') from error
    try:
        proof = issue_proof(db, work, version, face)
    except StaleProofRequest as error:
        current = error.current
        return problem(
            409, str(error), title='出样冲突', payload={'current': layout_data(current)},
            fragment=f'<p>当前版次 {current.version} · 当前面 {current.face.label}</p>'
            + link(url_for('/preview', work=work), '复看当前校样'),
        )
    return render_issued_proof(proof, status=201)


def read_issued_proof(db, proof_id):
    proof = get_proof(db, proof_id)
    if proof is None:
        raise LookupError('找不到出样')
    return render_issued_proof(proof)
