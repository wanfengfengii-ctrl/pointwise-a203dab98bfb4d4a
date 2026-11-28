from dataclasses import dataclass
from fractions import Fraction
import json


@dataclass(frozen=True)
class OriginRef:
    origin_id: int
    interval: tuple[Fraction, Fraction]

    def data(self):
        return {'stroke': self.origin_id, 'interval': [str(self.interval[0]), str(self.interval[1])]}


def origin_from_data(data):
    return OriginRef(data['stroke'], tuple(map(Fraction, data['interval'])))


def create_origin_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS stroke_origins (
            id INTEGER PRIMARY KEY,
            pattern TEXT NOT NULL,
            born_revision_id INTEGER NOT NULL REFERENCES pattern_revisions(id),
            born_position INTEGER NOT NULL CHECK (born_position > 0)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS stroke_origins_by_pattern ON stroke_origins (pattern, id)')
    db.execute('''
        CREATE TABLE IF NOT EXISTS stroke_origin_sequence (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            next_id INTEGER NOT NULL
        )
    ''')
    db.execute(
        'INSERT OR IGNORE INTO stroke_origin_sequence (singleton, next_id) VALUES (1, 1)'
    )
    db.execute(
        'UPDATE stroke_origin_sequence SET next_id = '
        'MAX(next_id, (SELECT COALESCE(MAX(id), 0) + 1 FROM stroke_origins)) WHERE singleton = 1'
    )


def next_origin_id(db):
    row = db.execute('SELECT next_id FROM stroke_origin_sequence WHERE singleton = 1').fetchone()
    next_id = row[0]
    db.execute('UPDATE stroke_origin_sequence SET next_id = ? WHERE singleton = 1', (next_id + 1,))
    return next_id


def insert_origin(db, origin_id, pattern, revision_id, position):
    db.execute(
        'INSERT INTO stroke_origins (id, pattern, born_revision_id, born_position) VALUES (?, ?, ?, ?)',
        (origin_id, pattern, revision_id, position),
    )


def get_origin(db, origin_id):
    return db.execute(
        'SELECT id, pattern, born_revision_id, born_position FROM stroke_origins WHERE id = ?',
        (origin_id,),
    ).fetchone()


def ensure_revision_origins(db, revision):
    """Backfill origin rows and geometry provenance for revisions recorded before 逐笔返修."""
    stored = _stored_origins(db, revision)
    if stored is not None:
        return stored
    refs = []
    for position in range(1, len(revision.strokes) + 1):
        origin_id = next_origin_id(db)
        insert_origin(db, origin_id, revision.pattern, revision.id, position)
        refs.append(OriginRef(origin_id, (Fraction(0), Fraction(1))))
    _rewrite_origins(db, revision, refs)
    return refs


def ensure_all_origins(db):
    from patterns.storage import list_pattern_revisions
    for revision in list_pattern_revisions(db):
        ensure_revision_origins(db, revision)


def _stored_origins(db, revision):
    row = db.execute('SELECT geometry FROM pattern_revisions WHERE id = ?', (revision.id,)).fetchone()
    payload = json.loads(row['geometry'])
    if 'stroke_origins' not in payload:
        return None
    refs = [origin_from_data(item) for item in payload['stroke_origins']]
    for ref in refs:
        if get_origin(db, ref.origin_id) is None:
            insert_origin(db, ref.origin_id, revision.pattern, revision.id, 1)
    return refs


def _rewrite_origins(db, revision, refs):
    row = db.execute('SELECT geometry FROM pattern_revisions WHERE id = ?', (revision.id,)).fetchone()
    payload = json.loads(row['geometry'])
    payload['stroke_origins'] = [ref.data() for ref in refs]
    db.execute('UPDATE pattern_revisions SET geometry = ? WHERE id = ?',
               (json.dumps(payload, ensure_ascii=False, sort_keys=True), revision.id))


def resolve_continuations(db, pattern, strokes, source_revision_id, stroke_sources):
    """Validate 续描 input and resolve each new stroke to its stable original stroke."""
    source = _source_revision(db, pattern, source_revision_id)
    if len(stroke_sources) != len(strokes):
        raise ContinuationError('stroke_sources 须与 strokes 逐行对应')
    if any(type(value) is not int for value in stroke_sources if value is not None):
        raise ContinuationError('stroke_sources 须填来源笔次或 null')
    source_refs = ensure_revision_origins(db, source)
    used = set()
    resolved = []
    for index, (stroke, source_position) in enumerate(zip(strokes, stroke_sources), start=1):
        if source_position is None:
            resolved.append(None)
            continue
        if not 1 <= source_position <= len(source.strokes):
            raise ContinuationError('续描来源笔次超出来源修订范围')
        if source_position in used:
            raise ContinuationError('同一来源笔在一次续描中至多承接一笔')
        used.add(source_position)
        source_stroke = source.strokes[source_position - 1]
        low, high = _containment(source_stroke, stroke, index)
        ref = source_refs[source_position - 1]
        span = ref.interval[1] - ref.interval[0]
        resolved.append(OriginRef(
            ref.origin_id,
            (ref.interval[0] + low * span, ref.interval[0] + high * span),
        ))
    return tuple(resolved)


class ContinuationError(ValueError):
    pass


def _source_revision(db, pattern, source_revision_id):
    from patterns.storage import get_revision
    if type(source_revision_id) is not int:
        raise ContinuationError('source_revision_id 须为修订号')
    source = get_revision(db, source_revision_id)
    if source is None:
        raise MissingSourceRevision('找不到来源修订')
    if source.pattern != pattern:
        raise ContinuationError('续描来源修订须属于同一片样')
    return source


class MissingSourceRevision(LookupError):
    pass


def _containment(source_stroke, stroke, position):
    source_start, source_end = source_stroke.start, source_stroke.end
    start, end = stroke.start, stroke.end
    direction = (source_end.x - source_start.x, source_end.y - source_start.y)
    candidate = (end.x - start.x, end.y - start.y)
    if candidate[0] * direction[1] != candidate[1] * direction[0] or (
        candidate[0] * direction[0] + candidate[1] * direction[1]
    ) <= 0:
        raise ContinuationError(f'第 {position} 笔续描须保持来源笔方向')

    def parameter(point):
        if direction[0] != 0:
            if point.y != source_start.y + (point.x - source_start.x) * direction[1] / direction[0]:
                raise ContinuationError(f'第 {position} 笔续描须落在来源笔的支持线上')
            value = Fraction(point.x - source_start.x, direction[0])
        else:
            if point.x != source_start.x:
                raise ContinuationError(f'第 {position} 笔续描须落在来源笔的支持线上')
            value = Fraction(point.y - source_start.y, direction[1])
        if not 0 <= value <= 1:
            raise ContinuationError(f'第 {position} 笔续描越出来源笔')
        return value

    low, high = sorted((parameter(start), parameter(end)))
    if low >= high:
        raise ContinuationError(f'第 {position} 笔续描须为正长度')
    return low, high
