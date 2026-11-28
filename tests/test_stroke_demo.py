"""Console demo for the STROKE-REPAIR.md shadow-line flow, runnable through unittest."""
import unittest

from tests.stroke_support import ShadowLineCase


class StrokeRepairDemo(ShadowLineCase):
    def test_demo_select_flip_save_checkout_and_lookup(self):
        print('\n[1] 正面出样：师傅在后片重影中选 B 的一笔')
        proof, first, b_option = self.front_scenario()
        print('    显示段', first['segment'], first['line'],
              'B 原区间', b_option['interval'], '有向线', b_option['directed_line'])

        print('[2] 助教翻面换装配，前片添同形线并加遮片，保存 B 的意见')
        payload = {
            'proof_id': proof['id'], 'face': 'front',
            'segment': first['segment'], 'option': b_option['option'],
            'opinion': '师傅选定后片这一笔，返修后露齐',
        }
        note = self.checked('/stroke-repairs', payload, status=201)['note']
        self.put_fixture('a_partial')
        self.layout('back', 'B', 'a_partial', 'b_original')
        partial = self.checked(f"/stroke-repairs/{note['id']}")['placement']
        print('    部分遮挡落点', partial['segments'], partial['status'])
        self.assertEqual('partial', partial['status'])

        print('[3] 遮片全挡时不可签，换无遮片修订后整段露出才签出')
        self.put_fixture('a_hidden')
        self.layout('back', 'B', 'a_hidden', 'b_original')
        self.assertEqual('hidden', self.checked(f"/stroke-repairs/{note['id']}")['placement']['status'])
        self.put_fixture('a_clear')
        self.layout('back', 'B', 'a_clear', 'b_original')
        ticket = self.checked(f"/stroke-repairs/{note['id']}/issue", {}, status=201)['ticket']
        print('    签出原单', ticket['id'], '实签落点', ticket['placement']['segments'])

        print('[4] 重开服务后凭单号领回固定的首次所见与落点')
        self.restart()
        fetched = self.checked(f"/stroke-tickets/{ticket['id']}")['ticket']
        self.assertEqual(ticket, fetched)
        print('    领回意见', fetched['note']['opinion'])
        print('    领回落点', fetched['placement']['segments'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
