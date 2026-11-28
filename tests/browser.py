from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from proofs.workbench import SAMPLE_FILE, build_handler, initialize_workbench


class FormParser(HTMLParser):
    def __init__(self, form_id):
        super().__init__()
        self.form_id = form_id
        self.action = None
        self.fields = {}
        self.buttons = []
        self._inside = False
        self._select = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form' and attrs.get('id') == self.form_id:
            self._inside = True
            self.action = attrs['action']
        elif self._inside and tag == 'input' and 'name' in attrs:
            self.fields[attrs['name']] = attrs.get('value', '')
        elif self._inside and tag == 'select':
            self._select = attrs.get('name')
        elif self._inside and tag == 'option' and self._select:
            value = attrs.get('value', '')
            if 'selected' in attrs or self._select not in self.fields:
                self.fields[self._select] = value
        elif self._inside and tag == 'button' and 'formaction' in attrs:
            self.buttons.append(attrs['formaction'])

    def handle_endtag(self, tag):
        if tag == 'form':
            self._inside = False
        if tag == 'select':
            self._select = None


class Browser:
    def __init__(self, base):
        self.base = base
        self.opener = build_opener()

    def request(self, path, fields=None, *, json_response=True, form=False):
        headers = {'Accept': 'application/json' if json_response else 'text/html'}
        body = None
        if fields is not None:
            if form:
                body = urlencode(fields).encode('utf-8')
                headers['Content-Type'] = 'application/x-www-form-urlencoded'
            else:
                body = json.dumps(fields, ensure_ascii=False).encode('utf-8')
                headers['Content-Type'] = 'application/json'
        request = Request(self.base + path, data=body, headers=headers)
        try:
            response = self.opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            content = response.read().decode('utf-8')
            self.content_type = response.headers.get_content_type()
            return response.code, json.loads(content) if json_response else content


def layout_fields(layout):
    fields = {key: layout[key] for key in ('work', 'version', 'face')}
    fields['front'] = layout['placements'][0]['slot']
    for placement in layout['placements']:
        for name in ('revision_id', 'dx', 'dy'):
            fields[f'{placement["slot"].lower()}_{name}'] = placement[name]
    return fields


def scenario(case_id, inputs, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': code_paths, 'oracle': oracle,
    }, ensure_ascii=False, sort_keys=True), flush=True)


class WorkbenchCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / 'workbench.sqlite3'
        self.server = None
        self.thread = None
        self.addCleanup(self.stop)
        self.start()

    def start(self):
        initialize_workbench(self.db)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), build_handler(self.db, quiet=True))
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        self.thread.start()
        base = f'http://127.0.0.1:{self.server.server_port}'
        self.teacher = Browser(base)
        self.assistant = Browser(base)

    def stop(self):
        if self.server is None:
            return
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive())
        self.server = self.thread = None

    def restart(self):
        self.stop()
        self.start()

    def checked(self, path, fields=None, *, status=200, browser=None, html=False, form=False):
        browser = browser or self.teacher
        code, result = browser.request(path, fields, json_response=not html, form=form)
        self.assertEqual(status, code, result)
        self.assertEqual('text/html' if html else 'application/json', browser.content_type)
        return result

    def read_form(self, path, form_id, browser=None):
        parser = FormParser(form_id)
        parser.feed(self.checked(path, html=True, browser=browser))
        self.assertIsNotNone(parser.action, f'{form_id} in {path}')
        return parser

    def submit_form(self, form, updates=None, *, endpoint=None, status=200, browser=None, html=False):
        if endpoint is not None:
            self.assertIn(endpoint, form.buttons)
        return self.checked(endpoint or form.action, {**form.fields, **(updates or {})}, status=status,
                            browser=browser, html=html, form=True)

    def work_path(self, path, work):
        return path + '?' + urlencode({'work': work})

    def work(self, work='willow'):
        return self.checked(self.work_path('/layout', work))

    def put_pattern(self, pattern, strokes, masks=(), points=(), browser=None):
        fields = {'pattern': pattern, 'strokes': strokes, 'masks': list(masks), 'points': list(points)}
        return self.checked('/patterns', fields, status=201, browser=browser)['revision']

    def pair(self, work='willow'):
        data = json.loads(SAMPLE_FILE.read_text(encoding='utf-8'))
        revisions = {
            piece['slot']: self.put_pattern(piece['pattern'], piece['strokes'], piece['masks'], piece['points'])
            for piece in data['patterns']
        }
        layout = self.put_pair(work, revisions['A']['id'], revisions['B']['id'], a=(4, 2), b=(0, 0))
        return revisions, layout

    def put_pair(self, work, a_revision, b_revision, *, a=(0, 0), b=(0, 0)):
        fields = {
            'work': work, 'version': 0, 'face': 'front', 'front': 'A',
            'a_revision_id': a_revision, 'a_dx': a[0], 'a_dy': a[1],
            'b_revision_id': b_revision, 'b_dx': b[0], 'b_dy': b[1],
        }
        return self.checked('/layout', fields, status=201)['layout']

    def align(self, work='willow'):
        form = self.read_form(self.work_path('/layout', work), 'layout')
        return self.submit_form(form, {'fixed_slot': 'A', 'point': '定位'}, endpoint='/layout/alignment')

    def aligned_pair(self):
        revisions, _ = self.pair()
        proposal = self.align()
        layout = self.checked('/layout', layout_fields(proposal['layout']))['layout']
        return revisions, layout

    def issue(self, work='willow', browser=None):
        form = self.read_form(self.work_path('/preview', work), 'issue-proof', browser)
        return self.submit_form(form, status=201, browser=browser)['proof']

    def flip(self, work='willow', browser=None):
        form = self.read_form(self.work_path('/preview', work), 'flip-layout', browser)
        return self.submit_form(form, browser=browser)['layout']

    def repair(self, proof, slot='A', opinion='修整下缘'):
        form = self.read_form(f'/proofs/{proof["id"]}', 'repair-submit')
        return self.submit_form(form, {'slot': slot, 'opinion': opinion}, status=201)['repair']

    def complete(self, order, revision):
        form = self.read_form(f'/repairs/{order["id"]}', 'repair-complete')
        return self.submit_form(form, {'revision_id': revision['id']})['repair']

    def review(self, order, proof):
        form = self.read_form(f'/repairs/{order["id"]}', 'repair-review')
        return self.submit_form(form, {'proof_id': proof['id']})['repair']

    def release(self, proof):
        form = self.read_form(f'/archive/new?proof_id={proof["id"]}', 'archive-release')
        return self.submit_form(form, status=201)['release']
