from proofs.storage import get_proof
from rework.orders import RepairStatus, get_repair, record_review


class ReviewConflict(Exception):
    def __init__(self, message, order):
        super().__init__(message)
        self.order = order


def review_repair(db, repair_id, proof_id):
    order = get_repair(db, repair_id)
    if order is None:
        raise LookupError('找不到返修')
    if order.status != RepairStatus.PENDING_REVIEW:
        raise ReviewConflict('只有待复核的返修可以提交复样', order)
    proof = get_proof(db, proof_id)
    if proof is None:
        raise LookupError('找不到复样')
    if proof.layout.work != order.work or proof.id <= order.original_proof_id:
        raise ReviewConflict('复样须是同一工作的较晚出样', order)
    placement = proof.layout.at(order.slot)
    if placement is None or placement.revision_id != order.repaired_revision_id:
        raise ReviewConflict('复样的原目标片位须使用已报完工的修订', order)
    if not record_review(db, repair_id, proof_id):
        raise ReviewConflict('该返修的状态已变化', get_repair(db, repair_id))
    return get_repair(db, repair_id)
