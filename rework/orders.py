from dataclasses import asdict, dataclass
from enum import StrEnum

from proofs.storage import get_proof


class RepairStatus(StrEnum):
    PENDING_COMPLETION = 'pending_completion'
    PENDING_REVIEW = 'pending_review'
    REVIEWED = 'reviewed'

    @property
    def label(self):
        return {
            RepairStatus.PENDING_COMPLETION: '待完工',
            RepairStatus.PENDING_REVIEW: '待复核',
            RepairStatus.REVIEWED: '已复核',
        }[self]


@dataclass(frozen=True)
class RepairOrder:
    id: int
    work: str
    original_proof_id: int
    slot: str
    original_revision_id: int
    opinion: str
    status: RepairStatus
    repaired_revision_id: int | None
    review_proof_id: int | None


class InvalidRepairInput(ValueError):
    pass


def create_repair_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS repairs (
            id INTEGER PRIMARY KEY,
            work TEXT NOT NULL REFERENCES layouts(work),
            original_proof_id INTEGER NOT NULL REFERENCES proofs(id),
            slot TEXT NOT NULL CHECK (slot IN ('A', 'B')),
            original_revision_id INTEGER NOT NULL REFERENCES pattern_revisions(id),
            opinion TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('pending_completion', 'pending_review', 'reviewed')),
            repaired_revision_id INTEGER REFERENCES pattern_revisions(id),
            review_proof_id INTEGER REFERENCES proofs(id),
            CHECK ((status = 'pending_completion' AND repaired_revision_id IS NULL AND review_proof_id IS NULL)
                OR (status = 'pending_review' AND repaired_revision_id IS NOT NULL AND review_proof_id IS NULL)
                OR (status = 'reviewed' AND repaired_revision_id IS NOT NULL AND review_proof_id IS NOT NULL))
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS repairs_by_work ON repairs (work, id)')


def _order(row):
    if row is None:
        return None
    fields = dict(row)
    fields['status'] = RepairStatus(fields['status'])
    return RepairOrder(**fields)


def repair_data(order):
    return {**asdict(order), 'status': order.status.value}


def submit_repair(db, proof_id, slot, opinion):
    proof = get_proof(db, proof_id)
    if proof is None:
        raise LookupError('找不到原出样')
    if not isinstance(opinion, str) or not opinion.strip():
        raise InvalidRepairInput('返修意见不能为空')
    placement = proof.layout.at(slot)
    if placement is None:
        raise InvalidRepairInput('请选择原出样中的片位')
    cursor = db.execute(
        '''INSERT INTO repairs (work, original_proof_id, slot, original_revision_id, opinion, status)
           VALUES (?, ?, ?, ?, ?, ?)''',
        (proof.layout.work, proof.id, slot, placement.revision_id, opinion.strip(), RepairStatus.PENDING_COMPLETION),
    )
    return get_repair(db, cursor.lastrowid)


def get_repair(db, repair_id):
    return _order(db.execute('SELECT * FROM repairs WHERE id = ?', (repair_id,)).fetchone())


def list_layout_repairs(db, work):
    return [_order(row) for row in db.execute('SELECT * FROM repairs WHERE work = ? ORDER BY id', (work,))]


def record_completion(db, repair_id, revision_id):
    cursor = db.execute(
        'UPDATE repairs SET status = ?, repaired_revision_id = ? WHERE id = ? AND status = ?',
        (RepairStatus.PENDING_REVIEW, revision_id, repair_id, RepairStatus.PENDING_COMPLETION),
    )
    return cursor.rowcount == 1


def record_review(db, repair_id, proof_id):
    cursor = db.execute(
        'UPDATE repairs SET status = ?, review_proof_id = ? WHERE id = ? AND status = ?',
        (RepairStatus.REVIEWED, proof_id, repair_id, RepairStatus.PENDING_REVIEW),
    )
    return cursor.rowcount == 1
