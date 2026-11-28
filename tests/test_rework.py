from tests.browser import WorkbenchCase, layout_fields, scenario


class RepairTests(WorkbenchCase):
    def test_whole_piece_repair(self):
        revisions, original_layout = self.aligned_pair()
        old_issue = self.read_form('/preview?work=willow', 'issue-proof', self.teacher)
        original = self.submit_form(old_issue, status=201, browser=self.teacher)['proof']
        old_repair = self.read_form(f'/proofs/{original["id"]}', 'repair-submit', self.teacher)
        new_revision = self.put_pattern('A', [[2, 1, 11, 1]], [[2, 2, 10, 4]], [['定位', 2, 1]],
                                        browser=self.assistant)
        fields = layout_fields(original_layout)
        fields.update(a_revision_id=new_revision['id'], face='back', front='B')
        current = self.checked('/layout', fields, browser=self.assistant)['layout']
        stale = self.submit_form(old_issue, status=409, browser=self.teacher)
        self.assertEqual(current, stale['current'])
        self.assertEqual([original['id']], self.work()['proof_ids'])
        opinion = '修整 <下缘>'
        order = self.submit_form(old_repair, {'slot': 'A', 'opinion': opinion}, status=201,
                                 browser=self.teacher)['repair']
        self.assertEqual('pending_completion', order['status'])
        self.assertEqual(original['id'], order['original_proof_id'])
        self.assertEqual(revisions['A']['id'], order['original_revision_id'])
        self.assertEqual('A', order['slot'])
        self.assertEqual(opinion, order['opinion'])
        page = self.checked(f'/repairs/{order["id"]}', html=True, browser=self.assistant)
        self.assertIn('修整 &lt;下缘&gt;', page)
        self.assertIn(f'/revisions/{revisions["A"]["id"]}', page)
        completed = self.complete(order, new_revision)
        self.assertEqual('pending_review', completed['status'])
        reproof = self.issue(browser=self.assistant)
        reviewed = self.review(completed, reproof)
        expected = {
            'status': 'reviewed', 'original_proof_id': original['id'],
            'original_revision_id': revisions['A']['id'], 'repaired_revision_id': new_revision['id'],
            'review_proof_id': reproof['id'],
        }
        actual = {key: reviewed[key] for key in expected}
        self.assertEqual(expected, actual)
        self.assertEqual(reviewed, self.checked(f'/repairs/{order["id"]}')['repair'])
        self.assertEqual(original, self.checked(f'/proofs/{original["id"]}')['proof'])
        scenario(
            'v5', {'old': original['layout'], 'current': current, 'slot': 'A'},
            revisions['A']['id'], order['original_revision_id'], expected, actual,
            ['proofs/issues.py', 'proofs/storage.py', 'rework/orders.py', 'rework/completion.py', 'rework/review.py'],
            '整片目标来自原样 A。复核出处必须是后来显示完工修订的同工作出样。',
        )

    def test_invalid_submission(self):
        self.aligned_pair()
        proof = self.issue()
        self.checked('/repairs', {'proof_id': proof['id'], 'slot': 'A', 'opinion': '   '}, status=422)
        self.checked('/repairs', {'proof_id': proof['id'], 'slot': 'C', 'opinion': '换纸'}, status=422)
        self.checked('/repairs', {'proof_id': 900, 'slot': 'A', 'opinion': '换纸'}, status=404)
        self.assertEqual([], self.work()['repairs'])

    def test_completion_provenance(self):
        self.aligned_pair()
        origin = self.issue()
        order = self.repair(origin)
        other = self.put_pattern('other', [[0, 0, 1, 0]])
        route = f'/repairs/{order["id"]}/complete'
        for revision_id in (order['original_revision_id'], other['id'], 900):
            conflict = self.checked(route, {'revision_id': revision_id}, status=409)
            self.assertEqual(order, conflict['repair'])
        self.assertEqual(order, self.checked(f'/repairs/{order["id"]}')['repair'])
        repaired = self.put_pattern('A', [[2, 1, 11, 1]])
        completed = self.complete(order, repaired)
        self.assertEqual(repaired['id'], completed['repaired_revision_id'])
        self.assertEqual(origin['id'], completed['original_proof_id'])
        altered = self.put_pattern('A', [[2, 1, 12, 1]])
        conflict = self.checked(route, {'revision_id': altered['id']}, status=409)
        self.assertEqual(completed, conflict['repair'])
        self.assertEqual(completed, self.checked(f'/repairs/{order["id"]}')['repair'])

    def test_wrong_review_proof(self):
        self.aligned_pair()
        original = self.issue()
        order = self.repair(original)
        repaired = self.put_pattern('A', [[2, 1, 11, 1]])
        wrong_proof = self.issue()
        self.assertGreater(wrong_proof['id'], original['id'])
        self.assertEqual(order['original_revision_id'], wrong_proof['layout']['placements'][0]['revision_id'])
        pending = self.complete(order, repaired)
        review_form = self.read_form(f'/repairs/{order["id"]}', 'repair-review')
        rejected = self.submit_form(review_form, {'proof_id': wrong_proof['id']}, status=409)
        self.assertEqual('pending_review', rejected['repair']['status'])
        self.assertIsNone(rejected['repair']['review_proof_id'])
        self.assertEqual(pending, self.checked(f'/repairs/{order["id"]}')['repair'])
        swapped_work = layout_fields(self.work()['layout'])
        swapped_work.update(a_revision_id=order['original_revision_id'], b_revision_id=repaired['id'], front='B')
        self.checked('/layout', swapped_work)
        wrong_slot = self.issue()
        self.assertEqual(pending, self.submit_form(review_form, {'proof_id': wrong_slot['id']}, status=409)['repair'])

    def test_review_before_completion(self):
        self.aligned_pair()
        original = self.issue()
        order = self.repair(original)
        other_proof = self.issue()
        result = self.checked(f'/repairs/{order["id"]}/review', {'proof_id': other_proof['id']}, status=409)
        self.assertEqual(order, result['repair'])
        self.assertEqual(order, self.work()['repairs'][0])

    def test_review_requires_proof_after_original(self):
        self.aligned_pair()
        initial = self.work()['layout']
        later_revision = self.put_pattern('A', [[2, 1, 11, 1]])
        newer_layout = self.checked('/layout', {**layout_fields(initial), 'a_revision_id': later_revision['id']})['layout']
        early_proof = self.issue()
        self.checked('/layout', {**layout_fields(newer_layout),
                                 'a_revision_id': initial['placements'][0]['revision_id']})
        original = self.issue()
        self.assertLess(early_proof['id'], original['id'])
        order = self.complete(self.repair(original), later_revision)
        result = self.checked(f'/repairs/{order["id"]}/review', {'proof_id': early_proof['id']}, status=409)
        self.assertEqual(order, result['repair'])
