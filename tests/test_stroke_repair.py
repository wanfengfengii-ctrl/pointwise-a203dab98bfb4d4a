import sqlite3

from patterns.storage import get_revision
from tests.stroke_support import ShadowLineCase


class StrokeRepairTests(ShadowLineCase):
    def test_choices_list_visible_originals_with_exact_intervals(self):
        proof, first, b_option = self.front_scenario()
        self.assertEqual('1', first['segment'])
        self.assertEqual([['0', '0'], ['2', '0']], first['line'])
        self.assertEqual(['3/4', '1'], b_option['interval'])
        self.assertEqual([['2', '0'], ['0', '0']], b_option['directed_line'])
        self.assertEqual(2, len(first['options']))
        page = self.checked(f"/proofs/{proof['id']}/stroke-choices?face=front", html=True)
        self.assertIn('稳定原笔', page)
        self.assertIn('3/4', page)
        self.checked(f"/proofs/{proof['id']}/stroke-choices?face=side", status=422)
        self.checked('/proofs/999/stroke-choices?face=front', status=404)

    def test_select_b_and_wrong_submissions_conflict(self):
        proof, first, b_option = self.checked_form_roundtrip()
        payload = {
            'proof_id': proof['id'], 'face': 'front',
            'segment': first['segment'], 'option': b_option['option'], 'opinion': '选后片这一笔',
        }
        saved = self.checked('/stroke-repairs', payload, status=201)
        note, placement = saved['note'], saved['placement']
        self.assertEqual('visible', placement['status'])
        self.assertEqual([[['0', '0'], ['2', '0']]], placement['segments'])
        self.assertEqual(b_option['stroke'], note['stroke'])
        self.assertEqual(['3/4', '1'], note['interval'])
        self.assertEqual('front', note['face'])
        baseline = len(self.work(self.data['work'])['stroke_repair_ids'])
        self.checked('/stroke-repairs', {**payload, 'segment': '2'}, status=409)
        self.checked('/stroke-repairs', {**payload, 'face': 'back'}, status=409)
        self.checked('/stroke-repairs', {**payload, 'opinion': '  '}, status=422)
        self.checked('/stroke-repairs', {**payload, 'proof_id': 999}, status=404)
        # No new opinion landed after the conflicts.
        listing = self.work(self.data['work'])
        self.assertEqual(baseline, len(listing['stroke_repair_ids']))

    def checked_form_roundtrip(self):
        proof, first, b_option = self.front_scenario()
        form = self.read_form(
            f"/proofs/{proof['id']}/stroke-choices?face=front",
            f"stroke-repair-{first['segment']}-{b_option['option']}",
        )
        page = self.submit_form(form, {'opinion': '网页表单选 B'}, status=201, html=True)
        self.assertIn('全见', page)
        return proof, first, b_option

    def test_back_face_choices_mirror_but_keep_direction(self):
        self.put_fixture('a_original')
        self.put_fixture('b_original')
        self.layout('back', 'B', 'a_original', 'b_original')
        proof = self.issue('back')
        choices = self.choices(proof['id'], 'back')
        shared = next(
            section for section in choices['segments']
            if section['line'] == [['-2', '0'], ['0', '0']]
        )
        b_option = next(option for option in shared['options'] if option['slot'] == 'B')
        self.assertEqual(['3/4', '1'], b_option['interval'])
        # Directed line still walks from the low end of the interval toward the high end.
        self.assertEqual([['-2', '0'], ['0', '0']], b_option['directed_line'])
        # B's lone span on the mirrored line is the -8..-2 segment.
        lone = next(
            section for section in choices['segments']
            if section['line'] == [['-8', '0'], ['-2', '0']]
        )
        self.assertEqual(['B'], [option['slot'] for option in lone['options']])

    def test_back_face_occlusion_states_and_checkout(self):
        proof, first, b_option = self.front_scenario()
        payload = {
            'proof_id': proof['id'], 'face': 'front',
            'segment': first['segment'], 'option': b_option['option'], 'opinion': '选后片这一笔',
        }
        note = self.checked('/stroke-repairs', payload, status=201)['note']

        self.put_fixture('a_partial')
        self.layout('back', 'B', 'a_partial', 'b_original')
        partial = self.checked(f"/stroke-repairs/{note['id']}")['placement']
        self.assertEqual('partial', partial['status'])
        self.assertEqual([[['-1', '0'], ['0', '0']]], partial['segments'])
        self.checked(f"/stroke-repairs/{note['id']}/issue", {}, status=409)

        self.put_fixture('a_hidden')
        self.layout('back', 'B', 'a_hidden', 'b_original')
        self.assertEqual('hidden', self.checked(f"/stroke-repairs/{note['id']}")['placement']['status'])

        self.put_fixture('a_clear')
        self.layout('back', 'B', 'a_clear', 'b_original')
        visible = self.checked(f"/stroke-repairs/{note['id']}")['placement']
        self.assertEqual('visible', visible['status'])
        ticket = self.checked(f"/stroke-repairs/{note['id']}/issue", {}, status=201)['ticket']
        self.assertEqual(note['id'], ticket['note']['id'])
        self.assertEqual('back', ticket['placement']['face'])
        self.assertEqual([[['-2', '0'], ['0', '0']]], ticket['placement']['segments'])
        self.assertEqual('选后片这一笔', ticket['note']['opinion'])
        fetched = self.checked(f"/stroke-tickets/{ticket['id']}")['ticket']
        self.assertEqual(ticket, fetched)
        self.checked('/stroke-tickets/999', status=404)

    def test_continuation_chain_and_missing_originals(self):
        proof, first, b_option = self.front_scenario()
        payload = {
            'proof_id': proof['id'], 'face': 'front',
            'segment': first['segment'], 'option': b_option['option'], 'opinion': '选后片这一笔',
        }
        note = self.checked('/stroke-repairs', payload, status=201)['note']

        self.put_fixture('b_half', source='b_original')
        self.put_fixture('b_quarter', source='b_half')
        self.put_fixture('a_clear')
        self.layout('back', 'B', 'a_clear', 'b_quarter')
        self.assertEqual(
            [[['-2', '0'], ['0', '0']]],
            self.checked(f"/stroke-repairs/{note['id']}")['placement']['segments'],
        )
        # The old form can still be registered for the first time here.
        self.checked('/stroke-repairs', {**payload, 'opinion': '第二次登记'}, status=201)

        self.put_fixture('b_shorter', source='b_quarter')
        self.layout('back', 'B', 'a_clear', 'b_shorter')
        self.assertEqual('missing', self.checked(f"/stroke-repairs/{note['id']}")['placement']['status'])
        self.checked('/stroke-repairs', payload, status=409)

        self.put_fixture('b_replacement')
        self.layout('back', 'B', 'a_clear', 'b_replacement')
        self.assertEqual('missing', self.checked(f"/stroke-repairs/{note['id']}")['placement']['status'])
        self.checked('/stroke-repairs', payload, status=409)
        self.checked(f"/stroke-repairs/{note['id']}/issue", {}, status=409)

    def test_two_quarters_from_same_original_share_interval(self):
        self.put_fixture('b_original')
        chained = self.put_fixture('b_half', source='b_original')
        quarter = self.put_fixture('b_quarter', source='b_half')
        self.data['b_quarter_direct'] = self.data['b_quarter']
        direct = self.put_fixture('b_quarter_direct', source='b_original')
        with self._connect() as connection:
            chained_interval = get_revision(connection, quarter['id']).origins[0].interval
            direct_interval = get_revision(connection, direct['id']).origins[0].interval
        self.assertEqual(chained_interval, direct_interval)
        self.assertEqual(('3/4', '1'), tuple(str(value) for value in chained_interval))
        self.assertNotEqual(chained['id'], direct['id'])

    def _connect(self):
        import sqlite3
        connection = sqlite3.connect(self.db)
        connection.row_factory = sqlite3.Row
        return connection

    def test_invalid_continuation_returns_422_and_adds_no_revision(self):
        original = self.put_fixture('b_original')
        before = len(self.checked('/patterns')['revisions'])
        bad = {
            'pattern': self.data['b_original']['pattern'],
            'strokes': [[0, 0, 1, 0]], 'masks': [], 'points': [],
            'source_revision_id': original['id'], 'stroke_sources': [1],
        }
        self.checked('/patterns', bad, status=422)
        self.assertEqual(before, len(self.checked('/patterns')['revisions']))
        self.checked('/patterns', {**bad, 'source_revision_id': 999}, status=404)
        # Reused source stroke.
        reused = {
            **bad, 'strokes': [[8, 0, 7, 0], [7, 0, 6, 0]], 'stroke_sources': [1, 1],
        }
        self.checked('/patterns', reused, status=422)

    def test_ticket_survives_reopen_and_translation(self):
        proof, first, b_option = self.front_scenario()
        payload = {
            'proof_id': proof['id'], 'face': 'front',
            'segment': first['segment'], 'option': b_option['option'], 'opinion': '签出意见',
        }
        note = self.checked('/stroke-repairs', payload, status=201)['note']
        self.put_fixture('a_clear')
        self.put_fixture('b_half', source='b_original')
        self.put_fixture('b_quarter', source='b_half')
        self.layout('back', 'B', 'a_clear', 'b_quarter')
        ticket = self.checked(f"/stroke-repairs/{note['id']}/issue", {}, status=201)['ticket']

        current = self.work(self.data['work'])['layout']
        moved = {
            'work': self.data['work'], 'version': current['version'], 'face': 'back', 'front': 'B',
            'a_revision_id': self.revision_id['a_clear'], 'a_dx': 0, 'a_dy': 0,
            'b_revision_id': self.revision_id['b_quarter'], 'b_dx': 3, 'b_dy': 0,
        }
        self.checked('/layout', moved)
        self.restart()
        frozen = self.checked(f"/stroke-tickets/{ticket['id']}")['ticket']
        self.assertEqual(ticket, frozen)
        live = self.checked(f"/stroke-repairs/{note['id']}")['placement']
        self.assertEqual([[['-5', '0'], ['-3', '0']]], live['segments'])

    def test_signed_ticket_is_fixed_when_layout_changes_again(self):
        proof, first, b_option = self.front_scenario()
        payload = {
            'proof_id': proof['id'], 'face': 'front',
            'segment': first['segment'], 'option': b_option['option'], 'opinion': '固定意见',
        }
        note = self.checked('/stroke-repairs', payload, status=201)['note']
        self.put_fixture('a_clear')
        self.layout('back', 'B', 'a_clear', 'b_original')
        ticket = self.checked(f"/stroke-repairs/{note['id']}/issue", {}, status=201)['ticket']
        # Change layout afterwards; the frozen ticket must not move.
        self.put_fixture('a_hidden')
        self.layout('back', 'B', 'a_hidden', 'b_original')
        frozen = self.checked(f"/stroke-tickets/{ticket['id']}")['ticket']
        self.assertEqual(ticket, frozen)
        self.assertEqual('visible', frozen['placement']['status'])
