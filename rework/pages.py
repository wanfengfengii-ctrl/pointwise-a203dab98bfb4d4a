from proofs.web import esc, link, problem, record_number, reply, url_for
from rework.completion import CompletionConflict, complete_repair
from rework.orders import InvalidRepairInput, RepairStatus, get_repair, repair_data, submit_repair
from rework.review import ReviewConflict, review_repair


def _repair_fragment(order):
    original_proof = link(f'/proofs/{order.original_proof_id}', f'出样 {order.original_proof_id}')
    original_revision = link(f'/revisions/{order.original_revision_id}', f'修订 {order.original_revision_id}')
    fragment = (
        f'<p>返修号 {order.id} · 工作 {esc(order.work)} · {order.status.label}</p>'
        f'<dl><dt>原出样</dt><dd>{original_proof}</dd><dt>目标片位与原修订</dt>'
        f'<dd>{esc(order.slot)} · {original_revision}</dd><dt>返修意见</dt><dd>{esc(order.opinion)}</dd></dl>'
    )
    if order.repaired_revision_id is not None:
        revision_link = link(f'/revisions/{order.repaired_revision_id}', f'修订 {order.repaired_revision_id}')
        fragment += f'<p>修后版本 {revision_link}</p>'
    if order.review_proof_id is not None:
        review_link = link(f'/proofs/{order.review_proof_id}', f'出样 {order.review_proof_id}')
        fragment += f'<p>复核使用 {review_link}</p>'
    if order.status == RepairStatus.PENDING_COMPLETION:
        fragment += (
            f'<form id="repair-complete" method="post" action="/repairs/{order.id}/complete">'
            '<label>修后修订号<input type="number" min="1" name="revision_id" required></label>'
            '<button>报完工</button></form>'
        )
    if order.status == RepairStatus.PENDING_REVIEW:
        fragment += (
            f'<form id="repair-review" method="post" action="/repairs/{order.id}/review">'
            '<label>复样号<input type="number" min="1" name="proof_id" required></label>'
            '<button>提交复核</button></form>'
        )
    return fragment + '<p>' + link(url_for('/layout', work=order.work), '回到工作装配') + '</p>'


def render_repair_detail(order, status=200):
    return reply(f'返修 {order.id}', {'repair': repair_data(order)}, _repair_fragment(order), status=status)


def read_repair_detail(db, repair_id):
    order = get_repair(db, repair_id)
    if order is None:
        raise LookupError('找不到返修')
    return render_repair_detail(order)


def handle_rework_submit(db, fields):
    proof_id = record_number(fields, 'proof_id', '原出样号')
    try:
        order = submit_repair(db, proof_id, fields.get('slot'), fields.get('opinion'))
    except InvalidRepairInput as error:
        return problem(422, str(error), fragment=link(f'/proofs/{proof_id}', '回到原出样'))
    return render_repair_detail(order, status=201)


def _conflict(error):
    return problem(409, str(error), title='返修冲突', payload={'repair': repair_data(error.order)},
                   fragment=_repair_fragment(error.order))


def handle_rework_completion(db, repair_id, fields):
    revision_id = record_number(fields, 'revision_id', '修后修订号')
    try:
        order = complete_repair(db, repair_id, revision_id)
    except CompletionConflict as error:
        return _conflict(error)
    return render_repair_detail(order)


def handle_rework_review(db, repair_id, fields):
    proof_id = record_number(fields, 'proof_id', '复样号')
    try:
        order = review_repair(db, repair_id, proof_id)
    except ReviewConflict as error:
        return _conflict(error)
    return render_repair_detail(order)
