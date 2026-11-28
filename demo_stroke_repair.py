"""Drive the STROKE-REPAIR.md shadow-line scenario through the real business functions."""
import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3

from assembly.layout import write_layout
from assembly.placement import Face, Placement
from assembly.storage import get_layout
from patterns.imports import import_pattern
from proofs.issues import issue_proof
from proofs.workbench import initialize_workbench
from stroke_rework.choices import choices_for_proof
from stroke_rework.orders import (
    StrokeRepairConflict, create_stroke_repair, get_stroke_repair,
    get_stroke_ticket_by_id, issue_stroke_ticket,
)
from stroke_rework.placement import evaluate_placement

DATA = json.loads(Path('samples/stroke-repair.json').read_text(encoding='utf-8'))
WORK = DATA['work']


def check(label, actual, expected):
    if actual != expected:
        raise AssertionError(f'{label}: expected {expected!r}, got {actual!r}')
    print('ok -', label)


class Harness:
    def __init__(self):
        self.directory = TemporaryDirectory()
        self.db = Path(self.directory.name) / 'shadow.sqlite3'
        initialize_workbench(self.db)
        self.ids = {}

    def run(self, fn):
        with closing(sqlite3.connect(self.db)) as connection:
            connection.row_factory = sqlite3.Row
            with connection:
                return fn(connection)

    def import_fixture(self, name, *, source=None):
        item = DATA[name]
        def op(connection):
            kwargs = {}
            if source is not None:
                kwargs = {'source_revision_id': self.ids[source],
                          'stroke_sources': item.get('stroke_sources')}
            return import_pattern(
                connection, item['pattern'], item['strokes'],
                item.get('masks', []), item.get('points', []), **kwargs,
            ).id
        self.ids[name] = self.run(op)
        return self.ids[name]

    def save_layout(self, face, front, a_name, b_name):
        def op(connection):
            current = get_layout(connection, WORK)
            version = current.version if current else 0
            ordered = [
                (front, self.ids[a_name] if front == 'A' else self.ids[b_name]),
                ('B' if front == 'A' else 'A', self.ids[b_name] if front == 'A' else self.ids[a_name]),
            ]
            return write_layout(
                connection, WORK, version, Face(face),
                tuple(Placement(slot, revision, 0, 0) for slot, revision in ordered),
            )
        return self.run(op)

    def issue(self, face):
        def op(connection):
            layout = get_layout(connection, WORK)
            return issue_proof(connection, WORK, layout.version, Face(face)).id
        return self.run(op)

    def choices(self, proof_id, face):
        return self.run(lambda connection: choices_for_proof(connection, proof_id, face))

    def submit(self, proof_id, face, segment, option, opinion='师傅选定后片这一笔'):
        def op(connection):
            return create_stroke_repair(connection, proof_id, face, segment, option, opinion)
        return self.run(op)

    def placement(self, note):
        return self.run(lambda connection: evaluate_placement(connection, WORK, note))

    def issue_ticket(self, repair_id):
        return self.run(lambda connection: issue_stroke_ticket(connection, repair_id))

    def ticket(self, ticket_id):
        return self.run(lambda connection: get_stroke_ticket_by_id(connection, ticket_id))

    def repair(self, repair_id):
        return self.run(lambda connection: get_stroke_repair(connection, repair_id))


def expect_conflict(label, callable_):
    try:
        callable_()
    except StrokeRepairConflict as error:
        print('ok -', label, f'({error})')
        return error
    raise AssertionError(f'{label}: expected 409 conflict')


def main():
    harness = Harness()
    # Step 1: front proof, A on top. Master picks B on segment 1.
    harness.import_fixture('a_original')
    harness.import_fixture('b_original')
    harness.save_layout(Face.FRONT, 'A', 'a_original', 'b_original')
    proof_id = harness.issue(Face.FRONT)
    choices = harness.choices(proof_id, 'front')
    first = choices['segments'][0]
    check('第1段为 0 到 2', first['line'], [['0', '0'], ['2', '0']])
    b_option = next(option for option in first['options'] if option['slot'] == 'B')
    check('B 原区间为 [3/4,1]', b_option['interval'], ['3/4', '1'])
    check('B 有向线从区间低端走向高端', b_option['directed_line'],
          [['2', '0'], ['0', '0']])
    note, placement = harness.submit(proof_id, 'front', first['segment'], b_option['option'])
    check('首次登记落点全见', placement['status'], 'visible')
    check('首次登记落点为 0 到 2', placement['segments'],
          [[['0', '0'], ['2', '0']]])
    # Wrong segment / wrong face must conflict.
    expect_conflict('错段提交返回 409',
                    lambda: harness.submit(proof_id, 'front', '2', b_option['option']))
    expect_conflict('反面提交正面选项返回 409',
                    lambda: harness.submit(proof_id, 'back', first['segment'], b_option['option']))

    # Step 2: flip to back, B front-top, A partial masks.
    harness.import_fixture('a_partial')
    harness.save_layout(Face.BACK, 'B', 'a_partial', 'b_original')
    placement = harness.placement(note)
    check('a_partial 下部分遮挡', placement['status'], 'partial')
    check('反面落点仅 -1 到 0', placement['segments'], [[['-1', '0'], ['0', '0']]])
    expect_conflict('部分遮挡不能签出', lambda: harness.issue_ticket(note['id']))

    harness.import_fixture('a_hidden')
    harness.save_layout(Face.BACK, 'B', 'a_hidden', 'b_original')
    check('a_hidden 下全遮挡', harness.placement(note)['status'], 'hidden')

    harness.import_fixture('a_clear')
    harness.save_layout(Face.BACK, 'B', 'a_clear', 'b_original')
    clear = harness.placement(note)
    check('a_clear 下全见', clear['status'], 'visible')
    check('a_clear 反面落点 -2 到 0', clear['segments'], [[['-2', '0'], ['0', '0']]])

    # Step 3: continuation chain and missing origins.
    harness.import_fixture('b_half', source='b_original')
    harness.import_fixture('b_quarter', source='b_half')
    harness.save_layout(Face.BACK, 'B', 'a_clear', 'b_quarter')
    quarter_placement = harness.placement(note)
    check('b_quarter 现用区间为 B 整段 2 到 0',
          quarter_placement['segments'], [[['-2', '0'], ['0', '0']]])
    note_again, again_placement = harness.submit(proof_id, 'front', first['segment'], b_option['option'])
    check('旧表单在 b_quarter 下仍可首次登记', again_placement['status'], 'visible')

    harness.import_fixture('b_shorter', source='b_quarter')
    harness.save_layout(Face.BACK, 'B', 'a_clear', 'b_shorter')
    check('b_shorter 原选段缺一截', harness.placement(note)['status'], 'missing')
    expect_conflict('b_shorter 旧表单 409',
                    lambda: harness.submit(proof_id, 'front', first['segment'], b_option['option']))

    harness.import_fixture('b_replacement')
    harness.save_layout(Face.BACK, 'B', 'a_clear', 'b_replacement')
    check('同形独立新笔原笔缺失', harness.placement(note)['status'], 'missing')
    expect_conflict('b_replacement 旧表单 409',
                    lambda: harness.submit(proof_id, 'front', first['segment'], b_option['option']))

    # A second b_quarter directly from the original keeps the same origin interval.
    DATA['b_quarter_direct'] = DATA['b_quarter']
    direct_quarter = harness.import_fixture('b_quarter_direct', source='b_original')
    def interval_of(connection, revision_id):
        from patterns.storage import get_revision
        return get_revision(connection, revision_id).origins[0].interval
    direct_interval = harness.run(lambda connection: interval_of(connection, direct_quarter))
    chained = harness.ids['b_quarter']
    chained_interval = harness.run(lambda connection: interval_of(connection, chained))
    check('两份同源修订按所选区间承接', direct_interval, chained_interval)

    # Step 4: restore legal quarter, sign out, translate, reopen and look up by id.
    harness.save_layout(Face.BACK, 'B', 'a_clear', 'b_quarter')
    ticket = harness.issue_ticket(note['id'])
    check('签单单号', ticket['note']['id'], note['id'])
    check('实签反面落点 -2 到 0', ticket['placement']['segments'],
          [[['-2', '0'], ['0', '0']]])
    check('原单保留首次所见面', ticket['note']['face'], 'front')
    check('原单保留原意见', ticket['note']['opinion'], note['opinion'])

    def translate_b(connection):
        layout = get_layout(connection, WORK)
        moved = tuple(
            Placement(item.slot, item.revision_id, item.dx + 3, item.dy)
            if item.slot == 'B' else item for item in layout.placements
        )
        return write_layout(connection, WORK, layout.version, Face.BACK, moved)
    harness.run(translate_b)
    # Reopen: new harness instance on the same database file.
    reopened = Harness.__new__(Harness)
    reopened.directory = harness.directory
    reopened.db = harness.db
    reopened.ids = harness.ids
    fetched = reopened.ticket(ticket['id'])
    check('重开后凭号查回实签落点', fetched['placement']['segments'],
          [[['-2', '0'], ['0', '0']]])
    check('重开后凭号查回原意见', fetched['note']['opinion'], note['opinion'])
    live = reopened.placement(note)
    check('平移后实时返修页落点更新', live['segments'], [[['-5', '0'], ['-3', '0']]])
    print('\n全部重影样例核验通过')


if __name__ == '__main__':
    main()
