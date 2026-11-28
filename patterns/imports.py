from fractions import Fraction

from patterns.geometry import parse_pattern_geometry
from patterns.origins import ContinuationError, MissingSourceRevision, OriginRef, resolve_continuations
from patterns.storage import append_revision


class InvalidPatternInput(ValueError):
    pass


def import_pattern(db, pattern, strokes, masks=None, points=None,
                   source_revision_id=None, stroke_sources=None):
    if not isinstance(pattern, str) or not pattern.strip():
        raise InvalidPatternInput('请输入片样原号')
    name = pattern.strip()
    try:
        geometry = parse_pattern_geometry(
            strokes, [] if masks is None else masks, [] if points is None else points
        )
    except ValueError as error:
        raise InvalidPatternInput(str(error)) from error
    origins = None
    if source_revision_id is not None or stroke_sources is not None:
        if source_revision_id is None or stroke_sources is None:
            raise InvalidPatternInput('续描须同时提交 source_revision_id 和 stroke_sources')
        try:
            resolved = resolve_continuations(
                db, name, geometry[0], source_revision_id, stroke_sources,
            )
        except MissingSourceRevision as error:
            raise error
        except ContinuationError as error:
            raise InvalidPatternInput(str(error)) from error
        origins = tuple(
            ref if ref is not None else OriginRef(None, (Fraction(0), Fraction(1)))
            for ref in resolved
        )
    return append_revision(db, name, geometry, origins)
