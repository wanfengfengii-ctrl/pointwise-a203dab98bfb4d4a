import json

from proofs.workbench import SampleConflict, initialize_workbench, load_sample
from tests.browser import WorkbenchCase, layout_fields, scenario


class ProofTests(WorkbenchCase):
    def test_aligned_layout(self):
        revisions, draft = self.pair()
        proposal = self.align()
        self.assertEqual('B', proposal['moving_slot'])
        self.assertEqual([6, 3], proposal['world'])
        self.assertEqual([5, -1], proposal['offset'])
        self.assertEqual(draft, self.work()['layout'])
        fields = layout_fields(proposal['layout'])
        updated = self.checked('/layout', fields)['layout']
        self.assertEqual(2, updated['version'])
        self.assertEqual({'slot': 'B', 'revision_id': revisions['B']['id'], 'dx': 5, 'dy': -1},
                         updated['placements'][1])
        proof = self.issue()
        expected_revisions = [revisions[slot]['id'] for slot in ('A', 'B')]
        actual_revisions = [item['revision_id'] for item in proof['layout']['placements']]
        self.assertEqual(expected_revisions, actual_revisions)
        self.assertEqual(updated, proof['layout'])
        self.assertEqual(proof, self.checked(f'/proofs/{proof["id"]}')['proof'])
        scenario(
            'v1', {'fixed_local': [2, 1], 'fixed_offset': [4, 2], 'moving_local': [1, 4]},
            {'world': [6, 3], 'offset': [5, -1]}, {'world': proposal['world'], 'offset': proposal['offset']},
            expected_revisions, actual_revisions,
            ['assembly/registration.py', 'assembly/layout.py', 'proofs/issues.py'],
            '(2+4,1+2)=(6,3)，再减 (1,4)。出样使用请求选定的修订号。',
        )

    def test_missing_revision_and_registration_leave_layout(self):
        _, layout = self.pair()
        fields = layout_fields(layout)
        bad = {**fields, 'b_revision_id': 999}
        self.checked('/layout', bad, status=404)
        self.checked('/layout', {**bad, 'work': 'unbuilt', 'version': 0}, status=404)
        self.assertIsNone(self.work('unbuilt')['layout'])
        form = self.read_form('/layout?work=willow', 'layout')
        message = self.submit_form(form, {'point': '不存在', 'fixed_slot': 'A'},
                                   endpoint='/layout/alignment', status=422, html=True)
        self.assertIn('须都有配准点', message)
        self.assertEqual(layout, self.work()['layout'])

    def test_seed_reopen_preserves_edits(self):
        self.assertTrue(load_sample(self.db))
        before = self.work()
        self.assertEqual(2, len(self.checked('/patterns')['revisions']))
        self.assertEqual([5, -1], [before['layout']['placements'][1][key] for key in ('dx', 'dy')])
        self.flip()
        issued = self.issue()
        edited = self.work()
        self.restart()
        self.assertFalse(load_sample(self.db))
        self.assertEqual(edited, self.work())
        self.assertEqual(issued, self.checked(f'/proofs/{issued["id"]}')['proof'])
        self.assertEqual(2, len(self.checked('/patterns')['revisions']))

    def test_seed_conflict_is_atomic(self):
        existing = self.put_pattern('B', [[0, 0, 9, 0]])
        with self.assertRaises(SampleConflict):
            load_sample(self.db)
        initialize_workbench(self.db)
        with self.assertRaises(SampleConflict):
            load_sample(self.db)
        self.assertEqual([existing], self.checked('/patterns')['revisions'])
        self.assertIsNone(self.work()['layout'])

    def test_reject_zero_length(self):
        first = self.put_pattern('A', [[8, 0, 0, 0]])
        strokes = [[0, 0, 3, 0], [1, 1, 1, 1]]
        form = self.read_form('/patterns/new', 'pattern-import')
        values = {'pattern': 'A', 'strokes': json.dumps(strokes), 'masks': '[]', 'points': '[]'}
        page = self.submit_form(form, values, status=422, html=True)
        self.assertIn('笔画起点和终点必须不同', page)
        self.assertIn(json.dumps(strokes), page)
        self.checked('/patterns', {'pattern': 'fresh', 'strokes': [[1, 1, 1, 1]]}, status=422)
        self.assertEqual([], self.checked('/patterns?pattern=fresh')['revisions'])
        self.assertEqual([first], self.checked('/patterns?pattern=A')['revisions'])
        self.assertEqual([[8, 0, 0, 0]], self.checked(f'/revisions/{first["id"]}')['revision']['strokes'])
        later = self.put_pattern('A', [[0, 0, 4, 0]])
        self.assertEqual(2, later['number'])

    def test_invalid_geometry_fields(self):
        common = {'pattern': 'bad', 'strokes': [[0, 0, 2, 0]], 'masks': [], 'points': []}
        for change in (
            {'strokes': []}, {'strokes': [[True, 0, 2, 0]]}, {'strokes': [[0, 0, 1.5, 0]]},
            {'masks': [[0, 0, 0, 2]]}, {'masks': None}, {'points': [[' ', 2, 1]]},
            {'points': [['定位', 2, 1], [' 定位 ', 3, 2]]}, {'points': [['定位', 2, '1']]},
        ):
            with self.subTest(change=change):
                self.checked('/patterns', {**common, **change}, status=422)
        self.assertEqual([], self.checked('/patterns')['revisions'])

    def test_reverse_face(self):
        _, layout = self.aligned_pair()
        start = self.issue()
        front = {
            'visible_counts': {'A': 1, 'B': 1},
            'segments': [[['6', '-1'], ['14', '-1']], [['6', '3'], ['14', '3']]],
        }
        reverse = {
            'visible_counts': {'A': 1, 'B': 2},
            'segments': [
                [['-14', '-1'], ['-6', '-1']], [['-14', '3'], ['-12', '3']],
                [['-14', '5'], ['-6', '5']], [['-10', '3'], ['-8', '3']], [['-7', '3'], ['-6', '3']],
            ],
        }
        expected = {'front': front, 'back': reverse}
        self.assertEqual(expected, start['faces'])
        self.assertEqual('front', start['reviewed_face'])
        self.assertEqual(layout['version'] + 1, self.flip()['version'])
        preview = self.checked('/preview?work=willow')
        self.assertEqual('back', preview['layout']['face'])
        self.assertEqual(expected, preview['faces'])
        finished = self.issue()
        self.assertEqual('back', finished['reviewed_face'])
        self.assertEqual(expected, finished['faces'])
        self.assertEqual(start, self.checked(f'/proofs/{start["id"]}')['proof'])
        reverse_y3 = [line for line in finished['faces']['back']['segments'] if line[0][1] == '3']
        expected_y3 = [reverse['segments'][index] for index in (1, 3, 4)]
        self.assertEqual(expected_y3, reverse_y3)
        scenario(
            'v3', {'placements': layout['placements'], 'back_masks_x': [[-12, -10], [-8, -7]]},
            expected, preview['faces'], {'face': 'back', 'y3': expected_y3},
            {'face': finished['reviewed_face'], 'y3': reverse_y3},
            ['proofs/projection.py', 'proofs/occlusion.py', 'proofs/composite.py', 'proofs/issues.py'],
            '反面镜像后 B 在上，A 的 y=3 原线从 [-14,-6] 扣去两个互不相接的遮挡区间。',
        )

    def test_exact_edge_and_boundary_contact(self):
        a = self.put_pattern('A', [[-1, 9, 5, 9]], [
            [1, 1, 4, 2], [1, 10, 3, 12], [2, 20, 3, 22], [0, 30, 4, 31],
        ])
        b = self.put_pattern('B', [[0, 0, 5, 3], [0, 10, 4, 10], [0, 20, 2, 22], [0, 30, 4, 30]])
        self.put_pair('edge', a['id'], b['id'])
        expected = [
            [['-1', '9'], ['5', '9']], [['0', '0'], ['5/3', '1']], [['0', '10'], ['1', '10']],
            [['0', '20'], ['2', '22']], [['3', '10'], ['4', '10']], [['10/3', '2'], ['5', '3']],
        ]
        preview = self.checked('/preview?work=edge')['faces']['front']
        self.assertEqual(expected, preview['segments'])
        self.assertEqual({'A': 1, 'B': 3}, preview['visible_counts'])
        proof = self.issue('edge')
        saved = self.checked(f'/proofs/{proof["id"]}')['proof']['faces']['front']
        self.assertEqual(preview, saved)
        scenario('v3.exact_edge', {'strokes': b['strokes'], 'masks': a['masks']}, expected, preview['segments'],
                 expected, saved['segments'], ['proofs/occlusion.py', 'proofs/storage.py'],
                 '斜线满足 x=5y/3；y=10 有正长边界重合，y=22 仅单点相接，y=30 整笔遮住。')

    def test_composite_merges_only_collinear_spans_after_counting(self):
        a = self.put_pattern('A', [[0, 0, 2, 0], [6, 0, 2, 0], [0, 0, 0, 2]])
        b = self.put_pattern('B', [[6, 0, 8, 0], [8, 0, 6, 0], [2, -1, 2, 1]])
        self.put_pair('union', a['id'], b['id'])
        result = self.issue('union')['faces']['front']
        self.assertEqual({'A': 3, 'B': 3}, result['visible_counts'])
        self.assertEqual([
            [['0', '0'], ['0', '2']], [['0', '0'], ['8', '0']], [['2', '-1'], ['2', '1']],
        ], result['segments'])

    def test_stale_issue(self):
        _, layout = self.aligned_pair()
        form = self.read_form('/preview?work=willow', 'issue-proof', self.teacher)
        self.assertEqual(str(layout['version']), form.fields['version'])
        self.assertEqual('front', form.fields['face'])
        current = self.flip(browser=self.assistant)
        payload = self.submit_form(form, status=409, browser=self.teacher)
        self.assertEqual(current, payload['current'])
        page = self.submit_form(form, status=409, browser=self.teacher, html=True)
        self.assertIn(f'当前版次 {current["version"]}', page)
        self.assertIn('当前面 反面', page)
        self.assertEqual([], self.work()['proof_ids'])
        fresh = self.issue(browser=self.assistant)
        self.assertEqual(current, fresh['layout'])
        self.assertEqual([fresh['id']], self.work()['proof_ids'])

    def test_stale_layout_write(self):
        self.aligned_pair()
        stale = self.read_form('/layout?work=willow', 'layout', self.teacher)
        current = self.flip(browser=self.assistant)
        rejected = self.submit_form(stale, {'a_dx': '99'}, status=409, browser=self.teacher)
        self.assertEqual(current, rejected['current'])
        self.assertEqual(current, self.work()['layout'])
