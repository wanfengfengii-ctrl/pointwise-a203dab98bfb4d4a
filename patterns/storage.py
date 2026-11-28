import json

from patterns.geometry import parse_pattern_geometry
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


def append_revision(db, pattern, geometry):
    strokes, masks, points = geometry
    number = db.execute(
        'SELECT COALESCE(MAX(number), 0) + 1 FROM pattern_revisions WHERE pattern = ?',
        (pattern,),
    ).fetchone()[0]
    fields = revision_data(PatternRevision(0, pattern, number, strokes, masks, points))
    payload = {key: fields[key] for key in ('strokes', 'masks', 'points')}
    cursor = db.execute(
        'INSERT INTO pattern_revisions (pattern, number, geometry) VALUES (?, ?, ?)',
        (pattern, number, json.dumps(payload, ensure_ascii=False)),
    )
    return PatternRevision(cursor.lastrowid, pattern, number, strokes, masks, points)


def _revision(row):
    if row is None:
        return None
    geometry = parse_pattern_geometry(**json.loads(row['geometry']))
    return PatternRevision(row['id'], row['pattern'], row['number'], *geometry)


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
