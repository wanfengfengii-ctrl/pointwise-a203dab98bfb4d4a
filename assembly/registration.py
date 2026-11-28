from assembly.placement import translate_point
from patterns.geometry import Point


class MissingRegistrationPoint(ValueError):
    pass


def calculate_alignment(fixed, fixed_revision, moving_revision, name):
    fixed_point = fixed_revision.point_named(name)
    moving_point = moving_revision.point_named(name)
    if fixed_point is None or moving_point is None:
        raise MissingRegistrationPoint(f'所选两份修订须都有配准点 {name}')
    world = translate_point(fixed_point, fixed)
    offset = Point(world.x - moving_point.x, world.y - moving_point.y)
    return world, offset
