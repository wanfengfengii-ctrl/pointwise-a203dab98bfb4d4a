import argparse
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

from archive.pages import handle_archive_release, render_archived_release, render_release_request
from archive.releases import create_release_schema, list_release_ids
from assembly.layout import write_layout
from assembly.pages import handle_layout_write, render_alignment_preview, render_layout_form
from assembly.placement import Face, Placement
from assembly.registration import calculate_alignment
from assembly.storage import create_layout_schema, get_layout, layout_data, list_layouts
from patterns.imports import import_pattern
from patterns.origins import create_origin_schema, ensure_all_origins
from patterns.pages import handle_pattern_import, render_pattern_form, render_revision, render_revision_list
from patterns.storage import create_pattern_schema, list_pattern_revisions
from proofs.pages import handle_proof_issue, read_issued_proof, render_proof_preview
from proofs.storage import create_proof_schema, list_proof_ids
from proofs.web import InputError, document, link, problem, record_number, reply, text, url_for
from rework.orders import create_repair_schema, list_layout_repairs, repair_data
from rework.pages import (
    handle_rework_completion, handle_rework_review, handle_rework_submit, read_repair_detail,
)
from stroke_rework.orders import (
    create_stroke_schema, list_work_stroke_repair_ids, list_work_stroke_ticket_ids,
)
from stroke_rework.pages import (
    handle_stroke_repair_issue, handle_stroke_repair_submit, read_stroke_repair,
    read_stroke_ticket, render_stroke_choices,
)


SAMPLE_FILE = Path(__file__).resolve().parents[1] / 'samples' / 'willow.json'
SAMPLE_KEY = 'willow-pair-v1'


class SampleConflict(Exception):
    pass


@contextmanager
def _transaction(path, *, write):
    with closing(sqlite3.connect(path, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        with db:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db


def initialize_workbench(path):
    with _transaction(path, write=True) as db:
        create_pattern_schema(db)
        create_origin_schema(db)
        create_layout_schema(db)
        create_proof_schema(db)
        create_repair_schema(db)
        create_release_schema(db)
        create_stroke_schema(db)
        db.execute('CREATE TABLE IF NOT EXISTS sample_loads (sample_key TEXT PRIMARY KEY)')
        ensure_all_origins(db)


def load_sample(path):
    with _transaction(path, write=True) as db:
        if db.execute('SELECT 1 FROM sample_loads WHERE sample_key = ?', (SAMPLE_KEY,)).fetchone():
            return False
        data = json.loads(SAMPLE_FILE.read_text(encoding='utf-8'))
        if get_layout(db, data['work']) is not None or any(
            list_pattern_revisions(db, source['pattern']) for source in data['patterns']
        ):
            raise SampleConflict('样例工作号或片样原号已使用，样例未装载')
        revisions = {
            source['slot']: import_pattern(
                db, source['pattern'], source['strokes'], source['masks'], source['points'],
            ) for source in data['patterns']
        }
        fixed_slot = data['front']
        moving_slot = next(slot for slot in revisions if slot != fixed_slot)
        fixed = Placement(fixed_slot, revisions[fixed_slot].id, *data['offset'])
        _, offset = calculate_alignment(fixed, revisions[fixed_slot], revisions[moving_slot], data['point'])
        moving = Placement(moving_slot, revisions[moving_slot].id, offset.x, offset.y)
        write_layout(db, data['work'], 0, Face.FRONT, (fixed, moving))
        db.execute('INSERT INTO sample_loads (sample_key) VALUES (?)', (SAMPLE_KEY,))
    return True


def _index(db):
    layouts = list_layouts(db)
    items = ''.join(
        '<li>' + link(url_for('/layout', work=layout.work),
                     f'{layout.work} · 第 {layout.version} 版 · {layout.face.label}') + '</li>'
        for layout in layouts
    )
    works = '<ul>' + items + '</ul>' if items else '<p>暂无工作装配。</p>'
    return reply('工作装配', {'layouts': [layout_data(layout) for layout in layouts]},
                 works + '<p>' + link('/layout', '建立工作装配') + '</p>')


def _layout_page(db, work):
    layout = get_layout(db, work) if work else None
    data = {
        'layout': layout_data(layout) if layout else None, 'proof_ids': [],
        'repairs': [], 'release_ids': [], 'stroke_repair_ids': [], 'stroke_ticket_ids': [],
    }
    fragment = render_layout_form(db, layout, work)
    if layout is not None:
        data['proof_ids'] = list_proof_ids(db, work)
        data['repairs'] = [repair_data(order) for order in list_layout_repairs(db, work)]
        data['release_ids'] = list_release_ids(db, work)
        data['stroke_repair_ids'] = list_work_stroke_repair_ids(db, work)
        data['stroke_ticket_ids'] = list_work_stroke_ticket_ids(db, work)
        fragment += '<p>' + link(url_for('/preview', work=work), '比较双面校样') + '</p>'
        groups = (
            ('出样', [(f'/proofs/{number}', f'出样 {number}') for number in data['proof_ids']]),
            ('返修', [(f'/repairs/{item["id"]}', f'返修 {item["id"]}') for item in data['repairs']]),
            ('定样', [(f'/archive/{number}', f'定样 {number}') for number in data['release_ids']]),
            ('逐笔返修', [(f'/stroke-repairs/{number}', f'逐笔返修 {number}')
                          for number in data['stroke_repair_ids']]),
            ('逐笔原单', [(f'/stroke-tickets/{number}', f'原单 {number}')
                          for number in data['stroke_ticket_ids']]),
        )
        for title, items in groups:
            if items:
                fragment += f'<h2>{title}</h2><ul>' + ''.join(
                    f'<li>{link(path, label)}</li>' for path, label in items
                ) + '</ul>'
    return reply('工作装配', data, fragment)


def _number(value):
    return record_number({'id': value}, 'id', '业务编号')


def _get(db, path, query):
    if path == '/':
        return _index(db)
    if path == '/patterns/new':
        return reply('片样录入', {}, render_pattern_form())
    if path == '/patterns':
        return render_revision_list(db, query.get('pattern'))
    if path == '/layout':
        return _layout_page(db, query.get('work', ''))
    if path == '/preview':
        return render_proof_preview(db, text(query, 'work', '工作号'))
    if path == '/archive/new':
        return render_release_request(db, record_number(query, 'proof_id', '出样号'))
    match = re.fullmatch(r'/proofs/([0-9]+)/stroke-choices', path)
    if match is not None:
        return render_stroke_choices(db, _number(match.group(1)), text(query, 'face', '面别'))
    match = re.fullmatch(
        r'/(revisions|proofs|repairs|archive|stroke-repairs|stroke-tickets)/([0-9]+)', path
    )
    if match is None:
        raise LookupError('找不到页面')
    section, number = match.groups()
    routes = {
        'revisions': render_revision, 'proofs': read_issued_proof,
        'repairs': read_repair_detail, 'archive': render_archived_release,
        'stroke-repairs': read_stroke_repair, 'stroke-tickets': read_stroke_ticket,
    }
    return routes[section](db, _number(number))


def _post(db, path, fields):
    routes = {
        '/patterns': handle_pattern_import, '/layout': handle_layout_write,
        '/layout/alignment': render_alignment_preview, '/proofs': handle_proof_issue,
        '/repairs': handle_rework_submit, '/archive': handle_archive_release,
        '/stroke-repairs': handle_stroke_repair_submit,
    }
    if path in routes:
        return routes[path](db, fields)
    match = re.fullmatch(r'/repairs/([0-9]+)/(complete|review)', path)
    if match is not None:
        number, action = match.groups()
        handler = handle_rework_completion if action == 'complete' else handle_rework_review
        return handler(db, _number(number), fields)
    match = re.fullmatch(r'/stroke-repairs/([0-9]+)/issue', path)
    if match is not None:
        return handle_stroke_repair_issue(db, _number(match.group(1)))
    raise LookupError('找不到办理入口')


def _form(raw):
    fields = parse_qs(raw, keep_blank_values=True, encoding='utf-8', errors='strict')
    if any(len(values) != 1 for values in fields.values()):
        raise InputError('同一个字段只能提交一次')
    return {name: values[0] for name, values in fields.items()}


def build_handler(db_path, *, quiet=False):
    class WorkbenchHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            if not quiet:
                super().log_message(format, *args)

        def _body(self):
            length = integer_content_length(self.headers.get('Content-Length'))
            if length == 0:
                return {}
            raw = self.rfile.read(length).decode('utf-8')
            content_type = self.headers.get_content_type()
            if content_type == 'application/x-www-form-urlencoded':
                return _form(raw)
            if content_type != 'application/json':
                raise InputError('请提交网页表单或 JSON 对象')
            try:
                fields = json.loads(raw)
            except (json.JSONDecodeError, RecursionError) as error:
                raise InputError('请求正文须为 JSON 对象') from error
            if not isinstance(fields, dict):
                raise InputError('请求正文须为 JSON 对象')
            return fields

        def _send(self, response):
            accept = self.headers.get('Accept', '')
            if 'application/json' in accept:
                body = json.dumps(response.payload, ensure_ascii=False, sort_keys=True).encode('utf-8')
                media = 'application/json'
            else:
                body = document(response).encode('utf-8')
                media = 'text/html'
            self.send_response(response.status)
            self.send_header('Content-Type', f'{media}; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _request(self, post):
            try:
                location = urlsplit(self.path)
                fields = self._body() if post else _form(location.query)
                with _transaction(db_path, write=post and location.path != '/layout/alignment') as db:
                    response = (_post if post else _get)(db, location.path, fields)
            except LookupError as error:
                response = problem(404, str(error))
            except (InputError, UnicodeError) as error:
                response = problem(422, str(error))
            self._send(response)

        def do_GET(self):
            self._request(False)

        def do_POST(self):
            self._request(True)

    return WorkbenchHandler


def integer_content_length(value):
    try:
        length = int(value) if value is not None else 0
    except ValueError as error:
        raise InputError('非法请求长度') from error
    if length < 0:
        raise InputError('非法请求长度')
    return length


def main(argv=None):
    parser = argparse.ArgumentParser(description='青槐皮影校样台')
    parser.add_argument('--db', default='workbench.sqlite3', help='SQLite 数据库路径')
    parser.add_argument('--port', default=8000, type=int)
    parser.add_argument('--sample', action='store_true', help='显式装载双片样例')
    arguments = parser.parse_args(argv)
    initialize_workbench(arguments.db)
    if arguments.sample:
        try:
            load_sample(arguments.db)
        except SampleConflict as error:
            parser.exit(2, f'{error}\n')
    with ThreadingHTTPServer(('127.0.0.1', arguments.port), build_handler(arguments.db)) as server:
        print(f'青槐皮影校样台 http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
