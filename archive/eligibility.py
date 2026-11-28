from dataclasses import dataclass

from rework.orders import RepairOrder, RepairStatus, list_layout_repairs


@dataclass(frozen=True)
class ReleaseEligibility:
    pending: tuple[int, ...]
    applicable: tuple[RepairOrder, ...]


def evaluate_release(db, proof):
    pending = []
    applicable = []
    by_slot = {placement.slot: placement.revision_id for placement in proof.layout.placements}
    for order in list_layout_repairs(db, proof.layout.work):
        if order.status != RepairStatus.REVIEWED:
            pending.append(order.id)
        elif by_slot.get(order.slot) == order.repaired_revision_id:
            applicable.append(order)
    return ReleaseEligibility(tuple(pending), tuple(applicable))
