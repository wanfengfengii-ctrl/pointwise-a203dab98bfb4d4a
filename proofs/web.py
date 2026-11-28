from dataclasses import dataclass
from html import escape
import re
from urllib.parse import urlencode


class InputError(ValueError):
    pass


@dataclass(frozen=True)
class Response:
    title: str
    payload: dict
    fragment: str
    status: int


def esc(value):
    return escape(str(value), quote=True)


def url_for(path, **parameters):
    return path + ('?' + urlencode(parameters) if parameters else '')


def link(url, label):
    return f'<a href="{esc(url)}">{esc(label)}</a>'


def hidden(name, value):
    return f'<input type="hidden" name="{esc(name)}" value="{esc(value)}">'


def select(name, choices, current):
    options = []
    for value, label in choices:
        selected = ' selected' if value == current else ''
        options.append(f'<option value="{esc(value)}"{selected}>{esc(label)}</option>')
    return f'<select name="{esc(name)}">' + ''.join(options) + '</select>'


def text(fields, name, label):
    value = fields.get(name)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f'请输入{label}')
    return value.strip()


def integer(fields, name, label, minimum=None, maximum=None):
    value = fields.get(name)
    if isinstance(value, str) and re.fullmatch(r'[+-]?[0-9]+', value.strip()):
        try:
            value = int(value)
        except ValueError as error:
            raise InputError(f'{label}超出整数范围') from error
    if type(value) is not int:
        raise InputError(f'{label}须为整数')
    if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise InputError(f'{label}超出范围')
    return value


def record_number(fields, name, label):
    return integer(fields, name, label, minimum=1, maximum=2**63 - 1)


def reply(title, payload, fragment, status=200):
    return Response(title, payload, fragment, status)


def problem(status, message, *, title='无法办理', payload=None, fragment=''):
    data = {'error': message, **(payload or {})}
    return reply(title, data, f'<p role="alert">{esc(message)}</p>{fragment}', status)


def document(response):
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(response.title)} · 青槐皮影校样台</title>
<style>
:root {{ color-scheme: light; color: #2d241e; background: #f9f2e5; font: 16px/1.6 system-ui, sans-serif; }}
body {{ margin: 0 auto; padding: 1rem; max-width: 70rem; }}
nav {{ display: flex; gap: 1rem; flex-wrap: wrap; border-bottom: 1px solid #b5a28f; padding-bottom: .8rem; }}
a {{ color: #66421d; }}
main {{ margin: 1rem 0; }}
form {{ margin: .9rem 0; }}
label {{ display: block; margin: .55rem 0; }}
input, select, textarea, button {{ font: inherit; padding: .25rem .4rem; border: 1px solid #8e7a66; border-radius: .2rem; }}
input, select {{ margin-left: .5rem; max-width: 85%; }}
textarea {{ width: min(34rem, 93%); display: block; }}
button {{ background: #533a25; color: white; cursor: pointer; margin: .25rem 0; }}
a:focus-visible, input:focus-visible, textarea:focus-visible, select:focus-visible, button:focus-visible {{ outline: 3px solid #80571b; outline-offset: .2rem; }}
fieldset {{ border: 1px solid #b5a28f; margin: .65rem 0; }}
.faces {{ display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%, 24rem), 1fr)); gap: 1rem; }}
svg {{ display: block; width: 100%; background: #fffaf0; border: 1px solid #b5a28f; }}
pre {{ white-space: pre-wrap; overflow-wrap: anywhere; }}
th, td {{ padding: .25rem 1rem .25rem 0; text-align: left; }}
[role="alert"] {{ color: #84280f; font-weight: bold; }}
</style></head><body>
<nav aria-label="工作台"><a href="/">青槐皮影校样台</a><a href="/patterns/new">片样录入</a>
<a href="/patterns">片样修订</a><a href="/layout">工作装配</a></nav>
<main><h1>{esc(response.title)}</h1>{response.fragment}</main></body></html>'''
