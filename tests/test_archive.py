from tests.browser import WorkbenchCase, layout_fields, scenario


class ArchiveTests(WorkbenchCase):
    def test_pending_review_blocks_release(self):
        self.aligned_pair()
        original = self.issue()
        repairing = self.repair(original)
        repaired = self.put_pattern('A', [[2, 1, 12, 1]])
        waiting_review = self.complete(repairing, repaired)
        self.assertEqual('pending_review', waiting_review['status'])
        first = self.checked('/archive', {'proof_id': original['id']}, status=409)
        self.assertEqual([waiting_review['id']], first['pending'])
        self.assertEqual([], self.work()['release_ids'])
        waiting_completion = self.repair(original, slot='B')
        self.assertEqual('pending_completion', waiting_completion['status'])
        expected = [waiting_review['id'], waiting_completion['id']]
        request = self.checked(f'/archive/new?proof_id={original["id"]}')
        self.assertEqual(expected, request['pending'])
        both = self.checked('/archive', {'proof_id': original['id']}, status=409)
        self.assertEqual(expected, both['pending'])
        page = self.checked('/archive', {'proof_id': original['id']}, status=409, html=True, form=True)
        for number in expected:
            self.assertIn(f'/repairs/{number}', page)
        self.assertEqual([], self.work()['release_ids'])
        self.assertEqual([waiting_review, waiting_completion], self.work()['repairs'])

    def test_old_release_survives_reopen(self):
        revisions, layout = self.aligned_pair()
        original = self.issue()
        order = self.repair(original)
        repaired = self.put_pattern('A', [[2, 1, 11, 1]], [[2, 2, 10, 4]], [['定位', 2, 1]])
        completed = self.complete(order, repaired)
        self.put_pair('foreign', repaired['id'], revisions['B']['id'], a=(4, 2), b=(5, -1))
        foreign_proof = self.issue('foreign')
        self.assertGreater(foreign_proof['id'], original['id'])
        review_form = self.read_form(f'/repairs/{order["id"]}', 'repair-review')
        denied = self.submit_form(review_form, {'proof_id': foreign_proof['id']}, status=409)['repair']
        self.assertEqual(completed, denied)
        self.assertIsNone(denied['review_proof_id'])
        blocked = self.checked('/archive', {'proof_id': original['id']}, status=409)
        self.assertEqual([order['id']], blocked['pending'])
        self.assertEqual([], self.work()['release_ids'])
        self.assertEqual(denied, self.work()['repairs'][0])
        foreign_release = self.release(foreign_proof)
        self.assertEqual([], foreign_release['repairs'])

        corrected = self.checked('/layout', {**layout_fields(layout), 'a_revision_id': repaired['id']})['layout']
        reproof = self.issue()
        reviewed = self.review(completed, reproof)
        self.assertEqual('reviewed', reviewed['status'])
        self.assertEqual(original['id'], reviewed['original_proof_id'])
        selected = self.issue()
        self.assertNotEqual(selected['id'], reproof['id'])
        first = self.release(selected)
        self.assertEqual(selected, first['proof'])
        self.assertEqual([reviewed], first['repairs'])
        self.assertEqual(reproof['id'], first['repairs'][0]['review_proof_id'])
        self.assertEqual(first, self.checked(f'/archive/{first["id"]}')['release'])

        newer = self.put_pattern('A', [[2, 1, 14, 1]], [[2, 2, 10, 4]], [['定位', 2, 1]])
        changed = {**layout_fields(corrected), 'a_revision_id': newer['id'], 'a_dx': 10, 'face': 'back'}
        self.checked('/layout', changed)
        changed_proof = self.issue()
        second = self.release(changed_proof)
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(changed_proof, second['proof'])
        self.assertNotEqual(first['proof']['faces'], second['proof']['faces'])
        self.assertEqual([], second['repairs'])
        self.assertEqual([first['id'], second['id']], self.work()['release_ids'])
        self.restart()
        recovered_first = self.checked(f'/archive/{first["id"]}')['release']
        recovered_second = self.checked(f'/archive/{second["id"]}')['release']
        self.assertEqual(first, recovered_first)
        self.assertEqual(second, recovered_second)
        self.assertEqual(foreign_release, self.checked(f'/archive/{foreign_release["id"]}')['release'])
        html = self.checked(f'/archive/{first["id"]}', html=True)
        self.assertIn('定样号 ' + str(first['id']), html)
        self.assertIn('复样 ' + str(reproof['id']), html)
        self.checked('/archive/99999', status=404)
        expected = {'selected': selected['id'], 'review': reproof['id'], 'repaired_revision': repaired['id']}
        actual = {'selected': recovered_first['proof']['id'],
                  'review': recovered_first['repairs'][0]['review_proof_id'],
                  'repaired_revision': recovered_first['repairs'][0]['repaired_revision_id']}
        self.assertEqual(expected, actual)
        scenario(
            'v8', {'foreign_work': foreign_proof['layout']['work'], 'checked': repaired['id'], 'changed': newer['id']},
            expected, actual, [first, second], [recovered_first, recovered_second],
            ['rework/review.py', 'archive/eligibility.py', 'archive/releases.py', 'archive/lookup.py'],
            '同工作且精确修后版本才收录复核证据，所收出样与复样另记。逐号比较重开前后的完整内容。',
        )
