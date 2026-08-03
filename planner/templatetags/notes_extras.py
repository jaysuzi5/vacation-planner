import re
from urllib.parse import unquote, urlsplit

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

SEPARATOR_RE = re.compile(r'^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$')
BOLD_RE = re.compile(r'\*\*(.+?)\*\*')
ITALIC_RE = re.compile(r'(?<!\*)\*(?!\s)([^*]+?)(?<!\s)\*(?!\*)')
CODE_RE = re.compile(r'`([^`]+?)`')
LINK_RE = re.compile(
    r'\[(?P<label>[^\]]+)\]\((?P<md_url>https?://[^\s)]+)\)'
    r'|(?P<url>https?://[^\s<>"]+)'
)
TRAILING_PUNCT = '.,;:!?)]}'
LABEL_MAX = 40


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


def short_link_label(url):
    """Shorten a URL to something like 'google.maps' or 'example.com'."""
    parts = urlsplit(url)
    host = parts.netloc.lower().split('@')[-1].split(':')[0]
    if host.startswith('www.'):
        host = host[4:]
    segments = [seg for seg in parts.path.split('/') if seg]
    pieces = host.split('.')
    base = pieces[-2] if len(pieces) > 1 else host
    label = f'{base}.{unquote(segments[0])}' if segments else host
    if len(label) > LABEL_MAX:
        label = label[:LABEL_MAX - 1] + '…'
    return label


def _anchor(url, label=None):
    href = escape(url)
    text = escape(label) if label else escape(short_link_label(url))
    return (
        f'<a href="{href}" target="_blank" rel="noopener noreferrer" '
        f'class="notes-link">{text}</a>'
    )


def _inline(text):
    anchors = []
    out = []
    pos = 0
    for match in LINK_RE.finditer(text):
        out.append(escape(text[pos:match.start()]))
        if match.group('md_url'):
            html = _anchor(match.group('md_url'), match.group('label'))
            pos = match.end()
        else:
            url = match.group('url')
            stripped = url.rstrip(TRAILING_PUNCT)
            pos = match.end() - (len(url) - len(stripped))
            html = _anchor(stripped)
        out.append(f'\x00{len(anchors)}\x00')
        anchors.append(html)
    out.append(escape(text[pos:]))

    result = ''.join(out)
    result = CODE_RE.sub(r'<code>\1</code>', result)
    result = BOLD_RE.sub(r'<strong>\1</strong>', result)
    result = ITALIC_RE.sub(r'<em>\1</em>', result)
    for index, html in enumerate(anchors):
        result = result.replace(f'\x00{index}\x00', html)
    return result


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
