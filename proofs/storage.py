from dataclasses import dataclass
import json

from assembly.placement import Face
from assembly.storage import LayoutSnapshot, layout_data, layout_from_data
from proofs.composite import FaceComposite, face_from_data, faces_data


@dataclass(frozen=True)
class ProofSnapshot:
    id: int
    layout: LayoutSnapshot
    reviewed_face: Face
    faces: dict[Face, FaceComposite]


def create_proof_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS proofs (
            id INTEGER PRIMARY KEY,
            work TEXT NOT NULL REFERENCES layouts(work),
            snapshot TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS proofs_by_work ON proofs (work, id)')


def _snapshot_data(layout, face, faces):
    return {'layout': layout_data(layout), 'reviewed_face': face.value, 'faces': faces_data(faces)}


def proof_data(proof):
    return {'id': proof.id, **_snapshot_data(proof.layout, proof.reviewed_face, proof.faces)}


def insert_proof(db, layout, face, faces):
    payload = json.dumps(_snapshot_data(layout, face, faces), ensure_ascii=False, sort_keys=True)
    cursor = db.execute('INSERT INTO proofs (work, snapshot) VALUES (?, ?)', (layout.work, payload))
    return ProofSnapshot(cursor.lastrowid, layout, face, faces)


def get_proof(db, proof_id):
    row = db.execute('SELECT snapshot FROM proofs WHERE id = ?', (proof_id,)).fetchone()
    if row is None:
        return None
    data = json.loads(row['snapshot'])
    return ProofSnapshot(
        proof_id, layout_from_data(data['layout']), Face(data['reviewed_face']),
        {face: face_from_data(data['faces'][face.value]) for face in Face},
    )


def list_proof_ids(db, work):
    return [row[0] for row in db.execute('SELECT id FROM proofs WHERE work = ? ORDER BY id', (work,))]
