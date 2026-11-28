import json

from fractions import Fraction

from patterns.geometry import parse_pattern_geometry
from patterns.origins import OriginRef, get_origin, insert_origin, next_origin_id
from patterns.revisions import PatternRevision, revision_data


def create_pattern_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS pattern_revisions (
            id INTEGER PRIMARY KEY,
            pattern TEXT NOT NULL,
            number INTEGER NOT NULL CHECK (number > 0),
            geometry TEXT NOT NULL,
            UNIQUE (pattern, number)
        )
    ''')


def append_revision(db, pattern, geometry, origins=None):
    strokes, masks, points = geometry
    number = db.execute(
        'SELECT COALESCE(MAX(number), 0) + 1 FROM pattern_revisions WHERE pattern = ?',
        (pattern,),
    ).fetchone()[0]
    if origins is None:
        origins = tuple(
            OriginRef(None, (Fraction(0), Fraction(1))) for _stroke in strokes
        )
    pending = tuple(
        ref if ref.origin_id is not None else OriginRef(next_origin_id(db), ref.interval)
        for ref in origins
    )
    placeholder = PatternRevision(0, pattern, number, strokes, masks, points, pending)
    fields = revision_data(placeholder)
    payload = {key: fields[key] for key in ('strokes', 'masks', 'points', 'stroke_origins')}
    cursor = db.execute(
        'INSERT INTO pattern_revisions (pattern, number, geometry) VALUES (?, ?, ?)',
        (pattern, number, json.dumps(payload, ensure_ascii=False)),
    )
    revision = PatternRevision(cursor.lastrowid, pattern, number, strokes, masks, points, pending)
    for position, ref in enumerate(pending, start=1):
        if get_origin(db, ref.origin_id) is None:
            insert_origin(db, ref.origin_id, pattern, revision.id, position)
    return revision


def _revision(row):
    if row is None:
        return None
    payload = json.loads(row['geometry'])
    geometry = parse_pattern_geometry(payload['strokes'], payload['masks'], payload['points'])
    origins = tuple(
        OriginRef(item['stroke'], tuple(map(Fraction, item['interval'])))
        for item in payload.get('stroke_origins', ())
    )
    return PatternRevision(row['id'], row['pattern'], row['number'], *geometry, origins)


def get_revision(db, revision_id):
    row = db.execute('SELECT * FROM pattern_revisions WHERE id = ?', (revision_id,)).fetchone()
    return _revision(row)


def list_pattern_revisions(db, pattern=None):
    if pattern is None:
        rows = db.execute('SELECT * FROM pattern_revisions ORDER BY pattern, number')
    else:
        rows = db.execute(
            'SELECT * FROM pattern_revisions WHERE pattern = ? ORDER BY number', (pattern,)
        )
    return [_revision(row) for row in rows]
