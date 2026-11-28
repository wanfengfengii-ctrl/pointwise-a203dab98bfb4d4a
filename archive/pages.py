from archive.eligibility import evaluate_release
from archive.lookup import lookup_release
from archive.releases import PendingRepairs, create_release, release_data
from assembly.placement import Face
from proofs.pages import render_face_pair
from proofs.storage import get_proof, proof_data
from proofs.web import esc, hidden, link, problem, record_number, reply
from rework.orders import repair_data


def _request_fragment(proof, pending):
    fragment = '<p>拟留样 ' + link(f'/proofs/{proof.id}', f'出样 {proof.id}') + '</p>'
    if pending:
        return fragment + '<p>未复核返修</p><ul>' + ''.join(
            f'<li>{link(f"/repairs/{number}", f"返修 {number}")}</li>' for number in pending
        ) + '</ul>'
    return (
        fragment + '<form id="archive-release" method="post" action="/archive">'
        + hidden('proof_id', proof.id) + '<button>冻结定样</button></form>'
    )


def render_release_request(db, proof_id):
    proof = get_proof(db, proof_id)
    if proof is None:
        raise LookupError('找不到所选出样')
    eligibility = evaluate_release(db, proof)
    data = {
        'proof': proof_data(proof), 'pending': list(eligibility.pending),
        'applicable': [repair_data(order) for order in eligibility.applicable],
    }
    return reply('申请留样', data, _request_fragment(proof, eligibility.pending))


def handle_archive_release(db, fields):
    proof_id = record_number(fields, 'proof_id', '所选出样号')
    try:
        release = create_release(db, proof_id)
    except PendingRepairs as error:
        return problem(
            409, str(error), title='留样欠项', payload={'pending': list(error.pending)},
            fragment=_request_fragment(error.proof, error.pending),
        )
    return _render_release(release, status=201)


def _render_release(release, status=200):
    proof = release.proof
    layout = proof['layout']
    review_face = Face(proof['reviewed_face']).label
    out = (
        f'<p>定样号 {release.id} · 工作 {esc(layout["work"])} · 装配版次 {layout["version"]} '
        f'· 所审面 {review_face}</p><p>所收出样 '
        + link(f'/proofs/{proof["id"]}', proof['id']) + '</p><ol>'
    )
    for placement in layout['placements']:
        revision = placement['revision_id']
        out += (f'<li>片位 {esc(placement["slot"])} · ' + link(f'/revisions/{revision}', f'修订 {revision}')
                + f' · 平移 ({placement["dx"]}, {placement["dy"]}) 毫米</li>')
    out += '</ol>' + render_face_pair(proof['faces']) + '<h2>适用返修出处</h2>'
    if release.repairs:
        rows = []
        for repair in release.repairs:
            repair_id, review_id = repair['id'], repair['review_proof_id']
            original_id = repair['original_proof_id']
            rows.append(
                '<li>' + link(f'/repairs/{repair_id}', f'返修 {repair_id}')
                + f' · 片位 {esc(repair["slot"])} · 修订 {repair["original_revision_id"]} '
                f'至 {repair["repaired_revision_id"]} · '
                + link(f'/proofs/{original_id}', f'原样 {original_id}') + ' · '
                + link(f'/proofs/{review_id}', f'复样 {review_id}')
                + f' · {esc(repair["opinion"])}</li>'
            )
        out += '<ul>' + ''.join(rows) + '</ul>'
    else:
        out += '<p>本定样没有适用的返修记录。</p>'
    out += '<p>' + link(f'/archive/{release.id}', '按原定样号领取') + '</p>'
    return reply(f'定样 {release.id}', {'release': release_data(release)}, out, status=status)


def render_archived_release(db, release_id):
    return _render_release(lookup_release(db, release_id))
