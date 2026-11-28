from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: int
    y: int


@dataclass(frozen=True)
class Stroke:
    start: Point
    end: Point


@dataclass(frozen=True)
class Mask:
    left: int
    bottom: int
    right: int
    top: int


@dataclass(frozen=True)
class RegistrationPoint:
    name: str
    point: Point


def _rows(value, label):
    if not isinstance(value, list):
        raise ValueError(f'{label}须为数组')
    return value


def _coordinates(row, size, label):
    if not isinstance(row, list) or len(row) != size or any(type(value) is not int for value in row):
        raise ValueError(f'{label}须包含 {size} 个整数坐标')
    return row


def parse_pattern_geometry(strokes, masks, points):
    parsed_strokes = []
    for row in _rows(strokes, '笔画'):
        x0, y0, x1, y1 = _coordinates(row, 4, '笔画')
        start, end = Point(x0, y0), Point(x1, y1)
        if start == end:
            raise ValueError('笔画起点和终点必须不同')
        parsed_strokes.append(Stroke(start, end))
    if not parsed_strokes:
        raise ValueError('至少需要一条笔画')

    parsed_masks = []
    for row in _rows(masks, '遮片'):
        left, bottom, right, top = _coordinates(row, 4, '遮片')
        if left >= right or bottom >= top:
            raise ValueError('矩形遮片两边必须为正长度')
        parsed_masks.append(Mask(left, bottom, right, top))

    parsed_points = {}
    for row in _rows(points, '配准点'):
        if not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], str):
            raise ValueError('配准点须包含名称和两个整数坐标')
        name = row[0].strip()
        if not name or name in parsed_points:
            raise ValueError('配准点名称不能为空或重复')
        x, y = _coordinates(row[1:], 2, '配准点')
        parsed_points[name] = RegistrationPoint(name, Point(x, y))

    return tuple(parsed_strokes), tuple(parsed_masks), tuple(parsed_points.values())
