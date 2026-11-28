import json

from assembly.storage import get_layout
from proofs.storage import get_proof
from stroke_rework.choices import build_stroke_choices
from stroke_rework.placement import PlacementStatus, evaluate_placement


class StrokeRepairConflict(Exception):
    def __init__(self, message, current=None):
        super().__init__(message)
        self.current = current


class InvalidStrokeRepair(ValueError):
    pass


def create_stroke_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS stroke_repairs (
            id INTEGER PRIMARY KEY,
            work TEXT NOT NULL REFERENCES layouts(work),
            proof_id INTEGER NOT NULL REFERENCES proofs(id),
            face TEXT NOT NULL CHECK (face IN ('front', 'back')),
            segment TEXT NOT NULL,
            option TEXT NOT NULL,
            slot TEXT NOT NULL CHECK (slot IN ('A', 'B')),
            revision_id INTEGER NOT NULL REFERENCES pattern_revisions(id),
            stroke INTEGER NOT NULL,
            interval TEXT NOT NULL,
            opinion TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS stroke_repairs_by_work ON stroke_repairs (work, id)')
    db.execute('''
        CREATE TABLE IF NOT EXISTS stroke_tickets (
            id INTEGER PRIMARY KEY,
            work TEXT NOT NULL REFERENCES layouts(work),
            repair_id INTEGER NOT NULL UNIQUE REFERENCES stroke_repairs(id),
            snapshot TEXT NOT NULL
        )
    ''')


def _note_from_row(row):
    fields = dict(row)
    fields['interval'] = json.loads(fields['interval'])
    return fields


def get_stroke_repair(db, repair_id):
    row = db.execute('SELECT * FROM stroke_repairs WHERE id = ?', (repair_id,)).fetchone()
    return None if row is None else _note_from_row(row)


def list_work_stroke_repairs(db, work):
    rows = db.execute('SELECT * FROM stroke_repairs WHERE work = ? ORDER BY id', (work,))
    return [_note_from_row(row) for row in rows]


def list_work_stroke_repair_ids(db, work):
    return [row[0] for row in db.execute(
        'SELECT id FROM stroke_repairs WHERE work = ? ORDER BY id', (work,))]


def list_work_stroke_ticket_ids(db, work):
    return [row[0] for row in db.execute(
        'SELECT id FROM stroke_tickets WHERE work = ? ORDER BY id', (work,))]


def _find_option(db, proof, face_value, segment, option):
    choices = build_stroke_choices(db, proof, face_value)
    for section in choices['segments']:
        if section['segment'] != segment:
            continue
        for candidate in section['options']:
            if candidate['option'] == option:
                return candidate
    return None


def create_stroke_repair(db, proof_id, face_value, segment, option, opinion):
    proof = get_proof(db, proof_id)
    if proof is None:
        raise LookupError('找不到出样')
    if not isinstance(opinion, str) or not opinion.strip():
        raise InvalidStrokeRepair('返修意见不能为空')
    if not isinstance(segment, str) or not segment.strip() or not isinstance(option, str) or not option.strip():
        raise InvalidStrokeRepair('请选择显示段和原笔选项')
    layout = get_layout(db, proof.layout.work)
    selected = _find_option(db, proof, face_value, segment.strip(), option.strip())
    if selected is None:
        raise StrokeRepairConflict(
            '所选段或原笔选项与该出样不符，未登记意见',
            current=layout,
        )
    note_fields = {
        'proof_id': proof.id, 'face': face_value, 'segment': segment.strip(),
        'option': option.strip(), 'slot': selected['slot'],
        'revision_id': selected['revision_id'], 'stroke': selected['stroke'],
        'interval': selected['interval'], 'opinion': opinion.strip(),
    }
    placement = evaluate_placement(db, proof.layout.work, note_fields)
    if placement['status'] == PlacementStatus.MISSING.value:
        raise StrokeRepairConflict('当前原区间已缺失，未登记意见', current=layout)
    cursor = db.execute(
        '''INSERT INTO stroke_repairs
           (work, proof_id, face, segment, option, slot, revision_id, stroke, interval, opinion)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            proof.layout.work, proof.id, face_value, note_fields['segment'], note_fields['option'],
            note_fields['slot'], note_fields['revision_id'], note_fields['stroke'],
            json.dumps(note_fields['interval']), note_fields['opinion'],
        ),
    )
    note = get_stroke_repair(db, cursor.lastrowid)
    return note, placement


def issue_stroke_ticket(db, repair_id):
    note = get_stroke_repair(db, repair_id)
    if note is None:
        raise LookupError('找不到逐笔返修')
    existing = get_stroke_ticket_by_repair(db, repair_id)
    if existing is not None:
        return existing
    placement = evaluate_placement(db, note['work'], note)
    if placement['status'] != PlacementStatus.VISIBLE.value:
        raise StrokeRepairConflict('当前面该笔区间未整段可见，不能签出', current=get_layout(db, note['work']))
    fixed_note = {key: note[key] for key in (
        'id', 'work', 'proof_id', 'face', 'segment', 'option', 'slot',
        'revision_id', 'stroke', 'interval', 'opinion',
    )}
    ticket = {'id': None, 'note': fixed_note, 'placement': placement}
    cursor = db.execute(
        'INSERT INTO stroke_tickets (work, repair_id, snapshot) VALUES (?, ?, ?)',
        (note['work'], repair_id, json.dumps(ticket, ensure_ascii=False, sort_keys=True)),
    )
    ticket['id'] = cursor.lastrowid
    db.execute('UPDATE stroke_tickets SET snapshot = ? WHERE id = ?',
               (json.dumps(ticket, ensure_ascii=False, sort_keys=True), ticket['id']))
    return ticket


def get_stroke_ticket_by_repair(db, repair_id):
    row = db.execute('SELECT snapshot FROM stroke_tickets WHERE repair_id = ?', (repair_id,)).fetchone()
    if row is None:
        return None
    return json.loads(row['snapshot'])


def get_stroke_ticket_by_id(db, ticket_id):
    row = db.execute('SELECT snapshot FROM stroke_tickets WHERE id = ?', (ticket_id,)).fetchone()
    if row is None:
        return None
    return json.loads(row['snapshot'])
