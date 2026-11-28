from dataclasses import replace

from assembly.placement import Face
from assembly.storage import LayoutSnapshot, get_layout, insert_layout, replace_layout_if_version
from patterns.storage import get_revision


class StaleLayout(Exception):
    def __init__(self, current):
        super().__init__('工作装配版次已变化，请核对当前装配')
        self.current = current


class MissingLayoutReference(LookupError):
    pass


def check_layout_version(db, work, seen_version):
    current = get_layout(db, work)
    current_version = current.version if current is not None else 0
    if current_version != seen_version:
        raise StaleLayout(current)
    return current


def layout_revisions(db, placements):
    revisions = {}
    for placement in placements:
        revision = get_revision(db, placement.revision_id)
        if revision is None:
            raise MissingLayoutReference(f'找不到片位 {placement.slot} 的修订 {placement.revision_id}')
        revisions[placement.revision_id] = revision
    return revisions


def prepare_layout(db, work, version, face, placements):
    if not isinstance(work, str) or not work.strip():
        raise ValueError('请输入工作号')
    if type(version) is not int or version < 0:
        raise ValueError('装配版次须为非负整数')
    placements = tuple(placements)
    if len(placements) != 2 or {item.slot for item in placements} != {'A', 'B'}:
        raise ValueError('装配须恰有 A、B 两个稳定片位')
    if any(type(item.dx) is not int or type(item.dy) is not int for item in placements):
        raise ValueError('平移须为整数毫米')
    current = check_layout_version(db, work, version)
    revisions = layout_revisions(db, placements)
    return current, LayoutSnapshot(work, version, Face(face), placements), revisions


def write_layout(db, work, seen_version, face, placements):
    current, draft, _ = prepare_layout(db, work, seen_version, face, placements)
    updated = replace(draft, version=seen_version + 1)
    if current is None:
        insert_layout(db, updated)
    elif not replace_layout_if_version(db, updated, seen_version):
        raise StaleLayout(get_layout(db, work))
    return updated
