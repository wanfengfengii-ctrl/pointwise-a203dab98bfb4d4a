import json

from patterns.imports import InvalidPatternInput, import_pattern
from patterns.revisions import revision_data
from patterns.storage import get_revision, list_pattern_revisions
from proofs.web import InputError, esc, link, problem, reply, url_for


def render_pattern_form(values=None, message=''):
    values = values or {}
    alert = f'<p role="alert">{esc(message)}</p>' if message else ''
    fields = []
    for name, label in [('strokes', '有向笔画'), ('masks', '遮片'), ('points', '具名配准点')]:
        value = values.get(name, '[]')
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False)
        fields.append(f'<label>{label}<textarea name="{name}" rows="3">{esc(value)}</textarea></label>')
    pattern = esc(values.get('pattern', ''))
    fields = ''.join(fields)
    return (
        alert + '<p>请输入毫米整数。笔画填四个坐标，遮片依次填左、下、右、上，'
        '配准点填写名称和两个坐标。各项都用 JSON 数组。</p>'
        '<form id="pattern-import" method="post" action="/patterns">'
        f'<label>片样原号<input name="pattern" required value="{pattern}"></label>'
        f'{fields}<button>追加修订</button></form>'
        + link('/patterns', '查询片样修订')
    )


def _array(fields, name, default):
    value = fields.get(name, default)
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as error:
            raise InputError(f'{name} 须为 JSON 数组') from error
    if not isinstance(value, list):
        raise InputError(f'{name} 须为数组')
    return value


def handle_pattern_import(db, fields):
    try:
        revision = import_pattern(
            db, fields.get('pattern'), _array(fields, 'strokes', None),
            _array(fields, 'masks', []), _array(fields, 'points', []),
        )
    except (InputError, InvalidPatternInput) as error:
        return problem(422, str(error), title='片样录入', fragment=render_pattern_form(fields))
    return reply(
        '片样已收录', {'revision': revision_data(revision)},
        _revision_details(revision) + link('/layout', '前往工作装配'), status=201,
    )


def _revision_details(revision):
    values = revision_data(revision)
    geometry = {key: values[key] for key in ('strokes', 'masks', 'points')}
    return (
        f'<p>片样 {esc(revision.pattern)} · 第 {revision.number} 版 · 修订号 {revision.id}</p>'
        f'<pre>{esc(json.dumps(geometry, ensure_ascii=False, indent=2))}</pre>'
        + link(url_for('/patterns', pattern=revision.pattern), '查同片修订') + ' '
    )


def render_revision_list(db, pattern=None):
    revisions = list_pattern_revisions(db, pattern)
    entries = ''.join(
        '<li>' + link(f'/revisions/{item.id}', f'{item.pattern} 第 {item.number} 版 · 修订号 {item.id}') + '</li>'
        for item in revisions
    )
    fragment = '<ul>' + entries + '</ul>' if entries else '<p>暂无片样修订。</p>'
    return reply('片样修订', {'revisions': [revision_data(item) for item in revisions]}, fragment)


def render_revision(db, revision_id):
    revision = get_revision(db, revision_id)
    if revision is None:
        raise LookupError('找不到片样修订')
    return reply('片样修订详情', {'revision': revision_data(revision)}, _revision_details(revision))
