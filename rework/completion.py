from patterns.revisions import is_later_revision_of
from patterns.storage import get_revision
from rework.orders import RepairStatus, get_repair, record_completion


class CompletionConflict(Exception):
    def __init__(self, message, order):
        super().__init__(message)
        self.order = order


def complete_repair(db, repair_id, revision_id):
    order = get_repair(db, repair_id)
    if order is None:
        raise LookupError('找不到返修')
    if order.status != RepairStatus.PENDING_COMPLETION:
        raise CompletionConflict('该返修当前不能报完工', order)
    original = get_revision(db, order.original_revision_id)
    repaired = get_revision(db, revision_id)
    if repaired is None or not is_later_revision_of(repaired, original):
        raise CompletionConflict('修后修订须为同一片样的有效较晚版本', order)
    if not record_completion(db, repair_id, revision_id):
        raise CompletionConflict('该返修的状态已变化', get_repair(db, repair_id))
    return get_repair(db, repair_id)
