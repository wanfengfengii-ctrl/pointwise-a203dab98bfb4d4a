from patterns.geometry import parse_pattern_geometry
from patterns.storage import append_revision


class InvalidPatternInput(ValueError):
    pass


def import_pattern(db, pattern, strokes, masks=None, points=None):
    if not isinstance(pattern, str) or not pattern.strip():
        raise InvalidPatternInput('请输入片样原号')
    try:
        geometry = parse_pattern_geometry(
            strokes, [] if masks is None else masks, [] if points is None else points
        )
    except ValueError as error:
        raise InvalidPatternInput(str(error)) from error
    return append_revision(db, pattern.strip(), geometry)
