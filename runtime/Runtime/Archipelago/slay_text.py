"""Chinese line breaking without changing original text or markup targets."""
import re
from kivy.core.text import Label as CoreLabel

TAGS = re.compile(r'\[(?:/?(?:b|i|u|s|color|size|font|ref|sub|sup)|anchor)(?:=[^\]]*)?\]')
TOKENS = re.compile(TAGS.pattern + r'|《[^》\n]+》[，。；：！？、]*|[（“]?(?:[A-Za-z0-9_]+|.)[，。；：！？、）”]*')


def wrap(text, width, measure):
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for token in TOKENS.findall(paragraph):
            visible = TAGS.sub('', line + token)
            if TAGS.sub('', line) and not TAGS.fullmatch(token) and measure(visible)[0] > width:
                lines.append(line); line = token
            else:
                line += token
        lines.append(line)
    return '\n'.join(lines)


def bind_wrap(widget):
    """Keep a source copy, so repeated resizing never accumulates line breaks."""
    if getattr(widget, '_slay_cjk_wrap', False): return
    widget._slay_cjk_wrap = True
    source = [widget.text]
    busy = [False]
    metrics = [None, None]

    def update(*_):
        if busy[0]: return
        from slay_zhcn import LANGUAGE
        text = source[0]
        if LANGUAGE != 'zhCN' or not re.search(r'[\u3400-\u9fff]', text): return
        width = widget.text_size[0] or widget.width
        padding = getattr(widget, 'padding', (0, 0))
        width -= 2 * padding[0] + 8
        if width <= 40: return
        key = (widget.font_name, widget.font_size)
        if metrics[0] != key:
            metrics[:] = [key, CoreLabel(font_name=widget.font_name, font_size=widget.font_size)]
        result = wrap(text, width, metrics[1].get_extents)
        if result != widget.text:
            busy[0] = True
            try: widget.text = result
            finally: busy[0] = False

    def changed(_, value):
        if not busy[0]: source[0] = value; update()

    widget.bind(text=changed, text_size=update, font_size=update, font_name=update)
    update()
