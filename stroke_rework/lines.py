from fractions import Fraction


def _xy(point):
    if hasattr(point, 'x'):
        return (point.x, point.y)
    return (point[0], point[1])


def supporting_line(start, end):
    """Identity of the infinite line through two points, using exact fractions."""
    x0, y0 = _xy(start)
    x1, y1 = _xy(end)
    if x1 == x0:
        return ('v', x0)
    slope = Fraction(y1 - y0, x1 - x0)
    return ('s', slope, y0 - slope * x0)


def point_parameter(start, end, point):
    """Parameter t such that point = start + t*(end-start); the points are collinear."""
    x0, y0 = _xy(start)
    x1, y1 = _xy(end)
    x, y = _xy(point)
    if x1 != x0:
        return Fraction(x - x0, x1 - x0)
    return Fraction(y - y0, y1 - y0)


def ordered(points):
    return sorted((_xy(point) for point in points))
