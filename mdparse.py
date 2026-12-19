# -*- coding: utf-8 -*-
"""
mdparse.py —— 零依赖 Markdown 解析器（CommonMark 子集 + GFM 表格/任务列表/删除线）
把 Markdown 文本解析成块级元素列表，供 mdviewer.py 用原生 tkinter 控件渲染。

块类型:
  ('h', level, inlines)
  ('p', inlines)
  ('hr',)
  ('ul'/'ol', start, items)   items: [(inlines, checked_or_None, [子块...]), ...]
  ('quote', [blocks])
  ('code', lang, text)
  ('table', header_inlines, aligns, rows)   rows: [[inlines, ...], ...]
  ('html', text)              未渲染的原始 HTML 块
  ('empty',)

行内类型:
  ('text', s)  ('strong', inlines)  ('em', inlines)  ('del', inlines)  ('code', s)
  ('link', text_inlines, url, title)  ('image', alt, src, title)
  ('br',)  ('soft', s)（软换行合并后的空格）
"""
import re

# ---------- 行内解析 ----------

_INLINE_RE = re.compile(
    r'''(?P<code>`+)(?P<codetext>.*?)(?<!`)(?P=code)(?!`)   # `code`
      | !\[(?P<ialt>[^\]]*)\]\((?P<iurl>[^\s)]+)(?:\s+"(?P<ititle>[^"]*)")?\s*\)  # ![img](url "t")
      | \[(?P<ltext>[^\]]+)\]\((?P<lurl>[^\s)]+)(?:\s+"(?P<ltitle>[^"]*)")?\s*\)  # [text](url "t")
      | <(?P<autourl>(?:https?|ftp)://[^>\s]+)>                              # <http://..>
      | \*\*(?P<strong>.+?)\*\*                                              # **x**
      | __(?P<strong2>.+?)__                                                 # __x__
      | \*(?P<em>[^*\n]+?)\*                                                 # *x*
      | (?<![A-Za-z0-9])_(?P<em2>[^_\n]+?)_(?![A-Za-z0-9])                   # _x_ （避开 snake_case）
      | ~~(?P<del>.+?)~~                                                     # ~~x~~
      | \\(?P<esc>[\\`*_{}\[\]()#+\-.!|>~])                                  # \x 转义
      | (?P<br>[ ]{2,})\n|\n                                                 # 换行
    ''',
    re.VERBOSE | re.DOTALL,
)


def _entity(s):
    s = s.replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&nbsp;', ' ')
    return s.replace('&amp;', '&')


def parse_inlines(text):
    """解析行内元素，返回 inline 列表。text 不含换行符。"""
    out = []
    pos = 0
    stack = []  # 用于粗体/斜体嵌套解析：递归调用
    n = len(text)
    while pos < n:
        m = _INLINE_RE.search(text, pos)
        if not m:
            out.append(('text', _entity(text[pos:])))
            break
        if m.start() > pos:
            out.append(('text', _entity(text[pos:m.start()])))
        kind = m.lastgroup
        if m.group('code') is not None or m.group('ialt') is not None or m.group('ltext') is not None:
            kind = 'code' if m.group('code') is not None else ('image' if m.group('ialt') is not None else 'link')
        if kind == 'code':
            code = m.group('codetext').strip()
            out.append(('code', code))
        elif kind == 'image':
            out.append(('image', m.group('ialt'), m.group('iurl'), m.group('ititle')))
        elif kind == 'link':
            out.append(('link', parse_inlines(m.group('ltext')), m.group('lurl'), m.group('ltitle')))
        elif kind == 'autourl':
            u = m.group('autourl')
            out.append(('link', [('text', u)], u, None))
        elif kind in ('strong', 'strong2'):
            out.append(('strong', parse_inlines(m.group(kind))))
        elif kind in ('em', 'em2'):
            out.append(('em', parse_inlines(m.group(kind))))
        elif kind == 'del':
            out.append(('del', parse_inlines(m.group('del'))))
        elif kind == 'esc':
            out.append(('text', m.group('esc')))
        elif kind == 'br':
            out.append(('br',))
        else:
            out.append(('soft', ''))
        pos = m.end()
    # 合并相邻文本
    merged = []
    for it in out:
        if merged and it[0] in ('text', 'soft') and merged[-1][0] == it[0]:
            merged[-1] = (it[0], merged[-1][1] + it[1])
        else:
            merged.append(it)
    return [x for x in merged if x[0] != 'soft' or x[1]]


# ---------- 块级解析 ----------

_H_RE = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
_HR_RE = re.compile(r'^ {0,3}((\* *){3,}|(- *){3,}|(_ *){3,})$')
_UL_RE = re.compile(r'^(\s*)([-*+])\s+(.*)$')
_OL_RE = re.compile(r'^(\s*)(\d{1,9})[.)]\s+(.*)$')
_QUOTE_RE = re.compile(r'^ {0,3}>\s?(.*)$')
_FENCE_RE = re.compile(r'^ {0,3}(```+|~~~+)\s*(.*)$')
_TASK_RE = re.compile(r'^\[( |x|X)\]\s+(.*)$')
_DIV_RE = re.compile(r'^ {0,3}(?:\[(?: |x|X)\][^\n]*\|)*\s*[:\- ]{3,}\s*(?:\|\s*[:\- ]+)*\|?\s*$')
_HTML_RE = re.compile(r'^ {0,3}<(/?[a-zA-Z][a-zA-Z0-9-]*)(\s[^>]*)?/?>|^ {0,3}<!--')
_INDENT_RE = re.compile(r'^(?: {4}|\t)')


def _is_table_sep(line):
    s = line.strip()
    if not s or '|' not in s:
        return False
    if not re.match(r'^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?$', s):
        return False
    return True


def _split_row(line):
    s = line.strip()
    if s.startswith('|'):
        s = s[1:]
    if s.endswith('|') and not s.endswith('\\|'):
        s = s[:-1]
    cells, cur, i = [], '', 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s) and s[i + 1] == '|':
            cur += '|'
            i += 2
            continue
        if c == '`':  # 跳过行内代码里的 |
            j = s.find('`', i + 1)
            if j > i:
                cur += s[i:j + 1]
                i = j + 1
                continue
        if c == '|':
            cells.append(cur.strip())
            cur = ''
        else:
            cur += c
        i += 1
    cells.append(cur.strip())
    return cells


def _table_aligns(sep):
    out = []
    for c in _split_row(sep):
        c = c.strip()
        if c.startswith(':') and c.endswith(':'):
            out.append('center')
        elif c.endswith(':'):
            out.append('right')
        elif c.startswith(':'):
            out.append('left')
        else:
            out.append(None)
    return out


def parse_blocks(lines):
    """lines: 不带换行符的字符串列表 -> 块列表"""
    blocks = []
    i, n = 0, len(lines)
    para = []

    def flush_para():
        nonlocal para
        if para:
            txt = '\n'.join(para).strip()
            if txt:
                blocks.append(('p', parse_inlines(txt)))
            para = []

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # 空行
        if not stripped:
            flush_para()
            i += 1
            continue

        # 围栏代码块
        m = _FENCE_RE.match(line)
        if m and not para:
            fence = m.group(1)
            lang = m.group(2).strip().split()[0] if m.group(2).strip() else ''
            i += 1
            buf = []
            while i < n and not re.match(r'^ {0,3}' + re.escape(fence[0]) + '{' + str(len(fence)) + r',}\s*$', lines[i]):
                buf.append(lines[i])
                i += 1
            i += 1  # 跳过结束围栏
            blocks.append(('code', lang, '\n'.join(buf)))
            continue

        # 分割线
        if _HR_RE.match(line) and not para:
            flush_para()
            blocks.append(('hr',))
            i += 1
            continue

        # ATX 标题
        m = _H_RE.match(line)
        if m and not para:
            flush_para()
            blocks.append(('h', len(m.group(1)), parse_inlines(m.group(2))))
            i += 1
            continue

        # 围栏 div（::: 或直接缩进 4 空格）
        if _INDENT_RE.match(line) and not para:
            flush_para()
            buf = []
            while i < n and (_INDENT_RE.match(lines[i]) or not lines[i].strip()):
                if lines[i].strip():
                    buf.append(_INDENT_RE.sub('', lines[i], count=1))
                elif buf:
                    buf.append('')
                i += 1
            while buf and not buf[-1].strip():
                buf.pop()
            if buf:
                blocks.append(('code', '', '\n'.join(buf)))
            continue

        # 引用块
        if _QUOTE_RE.match(line) and not para:
            flush_para()
            buf = []
            while i < n and (_QUOTE_RE.match(lines[i]) or (lines[i].strip() and not _QUOTE_RE.match(lines[i]) and buf and lines[i].strip() and i > 0 and _QUOTE_RE.match(lines[i - 1]))):
                mm = _QUOTE_RE.match(lines[i])
                if mm:
                    buf.append(mm.group(1))
                else:
                    buf.append(lines[i])
                i += 1
            blocks.append(('quote', parse_blocks(buf)))
            continue

        # 表格：当前行含 | 且下一行是分隔行
        if '|' in line and i + 1 < n and _is_table_sep(lines[i + 1]):
            flush_para()
            header = [parse_inlines(c) for c in _split_row(line)]
            aligns = _table_aligns(lines[i + 1])
            i += 2
            rows = []
            while i < n and '|' in lines[i] and lines[i].strip():
                rows.append([parse_inlines(c) for c in _split_row(lines[i])])
                i += 1
            blocks.append(('table', header, aligns, rows))
            continue

        # 列表
        m = _UL_RE.match(line) or _OL_RE.match(line)
        if m and not para:
            flush_para()
            ordered = line.lstrip()[0].isdigit()
            start = int(m.group(2)) if ordered else 0
            base_indent = len(m.group(1))
            items = []
            while i < n:
                ln = lines[i]
                if not ln.strip():
                    # 列表项之间的空行：看后面是否还是同层列表项
                    j = i + 1
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n:
                        mj = _UL_RE.match(lines[j]) or _OL_RE.match(lines[j])
                        if not mj or len(mj.group(1)) < base_indent:
                            break
                        # 列表类型变化（无序 ↔ 有序）则结束当前列表
                        if (lines[j].lstrip()[0].isdigit()) != ordered:
                            break
                    i = j
                    continue
                mu = _UL_RE.match(ln) or _OL_RE.match(ln)
                if mu and len(mu.group(1)) >= base_indent and (ln.lstrip()[0].isdigit() == ordered or len(mu.group(1)) > base_indent):
                    indent = len(mu.group(1))
                    content = mu.group(3)
                    checked = None
                    mt = _TASK_RE.match(content)
                    if mt:
                        checked = mt.group(1).lower() == 'x'
                        content = mt.group(2)
                    # 收集子块：后续缩进更深的行
                    i += 1
                    sub = []
                    while i < n:
                        s2 = lines[i]
                        if not s2.strip():
                            # 空行后是否还有子块内容
                            j = i + 1
                            while j < n and not lines[j].strip():
                                j += 1
                            if j < n and (len(lines[j]) - len(lines[j].lstrip())) > indent:
                                sub.append('')
                                i = j
                                continue
                            break
                        cur_ind = len(s2) - len(s2.lstrip())
                        if cur_ind > indent or (s2.lstrip().startswith('>') and cur_ind >= indent):
                            sub.append(s2[indent + 1:] if cur_ind > indent else s2.lstrip())
                        else:
                            break
                        i += 1
                    while sub and not sub[0].strip():
                        sub.pop(0)
                    children = parse_blocks(sub) if any(s.strip() for s in sub) else []
                    items.append((parse_inlines(content), checked, children))
                    if indent < base_indent:
                        break
                else:
                    break
            blocks.append(('ol' if ordered else 'ul', start, items))
            continue

        # 原始 HTML 块
        if _HTML_RE.match(line) and not para:
            flush_para()
            buf = [line]
            i += 1
            low = line.lower()
            if line.strip().startswith('<!--'):
                while i < n and '-->' not in lines[i - 1]:
                    buf.append(lines[i])
                    i += 1
            elif '<details' in low:
                # <details> 容器：可跨空行，收集到配对的 </details> 为止（支持嵌套）
                depth = low.count('<details') - low.count('</details>')
                while i < n and depth > 0:
                    buf.append(lines[i])
                    l2 = lines[i].lower()
                    depth += l2.count('<details') - l2.count('</details>')
                    i += 1
            else:
                # 单行自闭合或到空行为止
                while i < n and lines[i].strip() and not _HTML_RE.match(lines[i]):
                    buf.append(lines[i])
                    i += 1
            blocks.append(('html', '\n'.join(buf)))
            continue

        # Setext 标题（=== / ---）
        if (i + 1 < n and stripped and re.match(r'^ {0,3}(=+|-+)\s*$', lines[i + 1]) and not para
                and not _HTML_RE.match(line) and not _UL_RE.match(line) and not _OL_RE.match(line)):
            level = 1 if '=' in lines[i + 1] else 2
            blocks.append(('h', level, parse_inlines(stripped)))
            i += 2
            continue

        para.append(line)
        i += 1

    flush_para()
    return blocks


def parse(text):
    """解析 Markdown 全文，返回块列表。"""
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    return parse_blocks(text.split('\n'))
