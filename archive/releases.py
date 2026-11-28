from dataclasses import dataclass
import json

from archive.eligibility import evaluate_release
from proofs.storage import get_proof, proof_data
from rework.orders import repair_data


@dataclass(frozen=True)
class ReleaseSnapshot:
    id: int
    proof: dict
    repairs: tuple[dict, ...]


class PendingRepairs(Exception):
    def __init__(self, proof, pending):
        super().__init__('工作装配仍有未复核返修')
        self.proof = proof
        self.pending = pending


def create_release_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS releases (
            id INTEGER PRIMARY KEY,
            work TEXT NOT NULL REFERENCES layouts(work),
            proof_id INTEGER NOT NULL REFERENCES proofs(id),
            snapshot TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS releases_by_work ON releases (work, id)')


def release_data(release):
    return {'id': release.id, 'proof': release.proof, 'repairs': list(release.repairs)}


def create_release(db, proof_id):
    proof = get_proof(db, proof_id)
    if proof is None:
        raise LookupError('找不到所选出样')
    eligibility = evaluate_release(db, proof)
    if eligibility.pending:
        raise PendingRepairs(proof, eligibility.pending)
    snapshot = {'proof': proof_data(proof), 'repairs': [repair_data(order) for order in eligibility.applicable]}
    cursor = db.execute(
        'INSERT INTO releases (work, proof_id, snapshot) VALUES (?, ?, ?)',
        (proof.layout.work, proof.id, json.dumps(snapshot, ensure_ascii=False, sort_keys=True)),
    )
    return ReleaseSnapshot(cursor.lastrowid, snapshot['proof'], tuple(snapshot['repairs']))


def list_release_ids(db, work):
    return [row[0] for row in db.execute('SELECT id FROM releases WHERE work = ? ORDER BY id', (work,))]
