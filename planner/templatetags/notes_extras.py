import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

SEPARATOR_RE = re.compile(r'^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$')
BOLD_RE = re.compile(r'\*\*(.+?)\*\*')
ITALIC_RE = re.compile(r'(?<!\*)\*(?!\s)([^*]+?)(?<!\s)\*(?!\*)')
CODE_RE = re.compile(r'`([^`]+?)`')


def _is_row(line):
    return line.strip().startswith('|')


def _split_row(line):
    line = line.strip()
    if line.startswith('|'):
        line = line[1:]
    if line.endswith('|'):
        line = line[:-1]
    return [cell.strip() for cell in line.split('|')]


def _alignments(separator_line):
    aligns = []
    for cell in _split_row(separator_line):
        left = cell.startswith(':')
        right = cell.endswith(':')
        if left and right:
            aligns.append('center')
        elif right:
            aligns.append('right')
        elif left:
            aligns.append('left')
        else:
            aligns.append('')
    if aligns:
        aligns[0] = ''
    return aligns


def _inline(text):
    out = escape(text)
    out = CODE_RE.sub(r'<code>\1</code>', out)
    out = BOLD_RE.sub(r'<strong>\1</strong>', out)
    out = ITALIC_RE.sub(r'<em>\1</em>', out)
    return out


def _cell_html(tag, value, align):
    style = f' style="text-align:{align};"' if align else ''
    return f'<{tag}{style}>{_inline(value)}</{tag}>'


def _table_html(header, aligns, rows):
    parts = ['<div class="table-responsive notes-table-wrap">',
             '<table class="table table-sm notes-table">']
    if header is not None:
        cells = ''.join(
            _cell_html('th', value, aligns[i] if i < len(aligns) else '')
            for i, value in enumerate(header)
        )
        parts.append(f'<thead><tr>{cells}</tr></thead>')
    parts.append('<tbody>')
    for row in rows:
        cells = ''.join(
            _cell_html('td', value, aligns[i] if i < len(aligns) else '')
            for i, value in enumerate(row)
        )
        parts.append(f'<tr>{cells}</tr>')
    parts.append('</tbody></table></div>')
    return ''.join(parts)


def _text_html(lines):
    text = '\n'.join(lines).strip('\n')
    if not text.strip():
        return ''
    html = []
    for block in re.split(r'\n{2,}', text):
        if not block.strip():
            continue
        body = '<br>'.join(_inline(line) for line in block.split('\n'))
        html.append(f'<p>{body}</p>')
    return ''.join(html)


def render_notes(value):
    """Render note text, converting Markdown pipe tables into HTML tables."""
    if not value:
        return ''
    lines = str(value).replace('\r\n', '\n').replace('\r', '\n').split('\n')
    out = []
    buffer = []
    i = 0
    while i < len(lines):
        line = lines[i]
        starts_table = (
            _is_row(line)
            and i + 1 < len(lines)
            and _is_row(lines[i + 1])
            and SEPARATOR_RE.match(lines[i + 1])
        )
        if starts_table:
            out.append(_text_html(buffer))
            buffer = []
            header = _split_row(line)
            aligns = _alignments(lines[i + 1])
            i += 2
            rows = []
            while i < len(lines) and _is_row(lines[i]):
                rows.append(_split_row(lines[i]))
                i += 1
            out.append(_table_html(header, aligns, rows))
            continue
        buffer.append(line)
        i += 1
    out.append(_text_html(buffer))
    return ''.join(part for part in out if part)


@register.filter(name='notes_html', is_safe=True)
def notes_html(value):
    return mark_safe(render_notes(value))
