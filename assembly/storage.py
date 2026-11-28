from dataclasses import asdict, dataclass
import json

from assembly.placement import Face, Placement


@dataclass(frozen=True)
class LayoutSnapshot:
    work: str
    version: int
    face: Face
    placements: tuple[Placement, Placement]

    def at(self, slot):
        return next((placement for placement in self.placements if placement.slot == slot), None)


def create_layout_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS layouts (
            work TEXT PRIMARY KEY,
            version INTEGER NOT NULL CHECK (version > 0),
            face TEXT NOT NULL CHECK (face IN ('front', 'back')),
            placements TEXT NOT NULL
        )
    ''')


def layout_data(layout):
    return {
        'work': layout.work,
        'version': layout.version,
        'face': layout.face.value,
        'placements': [asdict(placement) for placement in layout.placements],
    }


def layout_from_data(data):
    placements = tuple(Placement(**fields) for fields in data['placements'])
    return LayoutSnapshot(data['work'], data['version'], Face(data['face']), placements)


def _from_row(row):
    data = dict(row)
    data['placements'] = json.loads(data['placements'])
    return layout_from_data(data)


def get_layout(db, work):
    row = db.execute('SELECT * FROM layouts WHERE work = ?', (work,)).fetchone()
    return None if row is None else _from_row(row)


def list_layouts(db):
    return [_from_row(row) for row in db.execute('SELECT * FROM layouts ORDER BY work')]


def insert_layout(db, layout):
    fields = layout_data(layout)
    db.execute(
        'INSERT INTO layouts (work, version, face, placements) VALUES (?, ?, ?, ?)',
        (layout.work, layout.version, fields['face'], json.dumps(fields['placements'])),
    )


def replace_layout_if_version(db, layout, seen_version):
    fields = layout_data(layout)
    cursor = db.execute(
        'UPDATE layouts SET version = ?, face = ?, placements = ? WHERE work = ? AND version = ?',
        (layout.version, fields['face'], json.dumps(fields['placements']), layout.work, seen_version),
    )
    return cursor.rowcount == 1
