import json

from patterns.imports import InvalidPatternInput, import_pattern
from patterns.origins import MissingSourceRevision
from patterns.revisions import revision_data
from patterns.storage import get_revision, list_pattern_revisions
from proofs.web import InputError, integer, esc, link, problem, reply, url_for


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
    source = esc(values.get('source_revision_id', ''))
    sources = values.get('stroke_sources', '[]')
    if not isinstance(sources, str):
        sources = json.dumps(sources, ensure_ascii=False)
    fields = ''.join(fields)
    return (
        alert + '<p>请输入毫米整数。笔画填四个坐标，遮片依次填左、下、右、上，'
        '配准点填写名称和两个坐标。各项都用 JSON 数组。</p>'
        '<p>续描时填同片来源修订号，并在 stroke_sources 中按笔次填来源笔号或 null；普通录入留空。</p>'
        '<form id="pattern-import" method="post" action="/patterns">'
        f'<label>片样原号<input name="pattern" required value="{pattern}"></label>'
        f'{fields}'
        f'<label>来源修订号（续描）<input type="number" min="1" name="source_revision_id" value="{source}"></label>'
        f'<label>来源笔次 stroke_sources<textarea name="stroke_sources" rows="2">{esc(sources)}</textarea></label>'
        f'<button>追加修订</button></form>'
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


def _continuation_fields(fields):
    has_source = fields.get('source_revision_id') not in (None, '')
    has_sources = fields.get('stroke_sources') not in (None, '')
    if not has_source and not has_sources:
        return None, None
    if not has_source or not has_sources:
        raise InputError('续描须同时提交 source_revision_id 和 stroke_sources')
    source_revision_id = integer(fields, 'source_revision_id', '来源修订号', minimum=1)
    value = fields.get('stroke_sources')
    if isinstance(value, str):
        try:
            stroke_sources = json.loads(value)
        except json.JSONDecodeError as error:
            raise InputError('stroke_sources 须为 JSON 数组') from error
    else:
        stroke_sources = value
    if not isinstance(stroke_sources, list) or any(
        value is not None and type(value) is not int for value in stroke_sources
    ):
        raise InputError('stroke_sources 须为来源笔次或 null 的数组')
    return source_revision_id, stroke_sources


def handle_pattern_import(db, fields):
    source_revision_id, stroke_sources = _continuation_fields(fields)
    try:
        revision = import_pattern(
            db, fields.get('pattern'), _array(fields, 'strokes', None),
            _array(fields, 'masks', []), _array(fields, 'points', []),
            source_revision_id=source_revision_id, stroke_sources=stroke_sources,
        )
    except MissingSourceRevision as error:
        raise LookupError(str(error)) from error
    except (InputError, InvalidPatternInput) as error:
        return problem(422, str(error), title='片样录入', fragment=render_pattern_form(fields))
    return reply(
        '片样已收录', {'revision': revision_data(revision)},
        _revision_details(revision) + link('/layout', '前往工作装配'), status=201,
    )


def _revision_details(revision):
    values = revision_data(revision)
    geometry = {key: values[key] for key in ('strokes', 'masks', 'points', 'stroke_origins')}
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
