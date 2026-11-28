"""Shared HTTP harness for the STROKE-REPAIR shadow-line tests (not a test module)."""
import json
from pathlib import Path

from tests.browser import WorkbenchCase

FIXTURE = Path(__file__).resolve().parents[1] / 'samples' / 'stroke-repair.json'


class ShadowLineCase(WorkbenchCase):
    def setUp(self):
        super().setUp()
        self.data = json.loads(FIXTURE.read_text(encoding='utf-8'))
        self.revision_id = {}

    def put_fixture(self, name, *, source=None):
        item = self.data[name]
        fields = {
            'pattern': item['pattern'], 'strokes': item['strokes'],
            'masks': item.get('masks', []), 'points': item.get('points', []),
        }
        if source is not None:
            fields['source_revision_id'] = self.revision_id[source]
            fields['stroke_sources'] = item['stroke_sources']
        revision = self.checked('/patterns', fields, status=201)['revision']
        self.revision_id[name] = revision['id']
        return revision

    def layout(self, face, front, a_name, b_name, *, dx=None):
        current = self.work(self.data['work'])['layout']
        creating = current is None
        version = 0 if creating else current['version']
        fields = {
            'work': self.data['work'], 'version': version, 'face': face, 'front': front,
        }
        for slot, name in (('A', a_name), ('B', b_name)):
            fields[f'{slot.lower()}_revision_id'] = self.revision_id[name]
            fields[f'{slot.lower()}_dx'] = 0 if dx is None or slot not in dx else dx[slot]
            fields[f'{slot.lower()}_dy'] = 0
        return self.checked('/layout', fields, status=201 if creating else 200)['layout']

    def issue(self, face):
        layout = self.work(self.data['work'])['layout']
        return self.checked('/proofs', {
            'work': self.data['work'], 'version': layout['version'], 'face': face,
        }, status=201)['proof']

    def choices(self, proof_id, face):
        return self.checked(f'/proofs/{proof_id}/stroke-choices?face={face}')

    def front_scenario(self):
        self.put_fixture('a_original')
        self.put_fixture('b_original')
        self.layout('front', 'A', 'a_original', 'b_original')
        proof = self.issue('front')
        choices = self.choices(proof['id'], 'front')
        first = choices['segments'][0]
        b_option = next(option for option in first['options'] if option['slot'] == 'B')
        return proof, first, b_option
