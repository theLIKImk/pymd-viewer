# -*- coding: utf-8 -*-
"""mdparse 单元测试：python test_mdparse.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mdparse import parse, parse_inlines

fails = 0


def check(name, got, want):
    global fails
    if got != want:
        fails += 1
        print('FAIL %s\n  got : %r\n  want: %r' % (name, got, want))
    else:
        print('ok   %s' % name)


b = parse('# 标题\n\n段落 **粗** 和 [链](http://a.b/c "t")\n\n---\n')
check('h1', b[0], ('h', 1, [('text', '标题')]))
check('p', b[1][0], 'p')
check('inline strong', b[1][1][1], ('strong', [('text', '粗')]))
check('inline link', b[1][1][3][:2], ('link', [('text', '链')]))
check('hr', b[2], ('hr',))

b = parse('```\ncode line\n```')
check('code', b, [('code', '', 'code line')])
b = parse('```python\nx = 1  # c\n```')
check('code lang', b[0][:2], ('code', 'python'))

b = parse('| a | b |\n|---|:-:|\n| 1 | 2 |\n| 3 |')
check('table', b[0][0], 'table')
check('table header', b[0][1], [[('text', 'a')], [('text', 'b')]])
check('table align', b[0][2], [None, 'center'])
check('table rows', len(b[0][3]), 2)
check('table row short', b[0][3][1], [[('text', '3')]])

b = parse('* x\n* y\n  * z\n* w')
check('ul', b[0][0], 'ul')
check('ul items', len(b[0][2]), 3)
check('ul nested', b[0][2][1][2][0][0], 'ul')
check('ul nested item', b[0][2][1][2][0][2][0][0][0], ('text', 'z'))

b = parse('3. a\n4. b')
check('ol start', (b[0][0], b[0][1]), ('ol', 3))

b = parse('- [ ] todo\n- [x] done')
check('task', (b[0][2][0][1], b[0][2][1][1]), (False, True))

b = parse('> 引用一\n> 引用二\n>\n> > 嵌套')
check('quote', b[0][0], 'quote')
check('quote nested', b[0][1][1][0], 'quote')

b = parse('![alt](img/x.png "t")')
check('image', b[0][1][0], ('image', 'alt', 'img/x.png', 't'))
b = parse('<https://x.y/z>')
check('autolink', b[0][1][0][2], 'https://x.y/z')
b = parse(r'\*不是斜体\*')
check('escape', len(b[0][1]), 1)

b = parse('标题一\n=======\n标题二\n-------')
check('setext', [x[1] for x in b], [1, 2])

b = parse('    indented code\n    line2\n\npara')
check('indent code', b[0], ('code', '', 'indented code\nline2'))

b = parse('<div align="center">x</div>\n\npara')
check('html', b[0][0], 'html')

b = parse('a  \nb')
check('br', b[0][1], [('text', 'a'), ('br',), ('text', 'b')])

check('inl code', parse_inlines('a `b|c` d'), [('text', 'a '), ('code', 'b|c'), ('text', ' d')])
check('inl em', parse_inlines('x *y* z'), [('text', 'x '), ('em', [('text', 'y')]), ('text', ' z')])
check('inl del', parse_inlines('x ~~y~~ z')[1][0], 'del')

# 真实文件
for f in (r'D:\Netdisk\程序\deepseektui\Notepad4-ML-docs\技术文档-0.1.md', r'Notepad4-ML-docs\技术文档-0.1.md',
          os.path.join(os.path.dirname(__file__), '示例.md')):
    if os.path.isfile(f):
        with open(f, encoding='utf-8') as fh:
            bl = parse(fh.read())
        kinds = {}
        for x in bl:
            kinds[x[0]] = kinds.get(x[0], 0) + 1
        print('file %-60s %d blocks %s' % (os.path.basename(f), len(bl), kinds))
        break

print('FAILS:', fails)
if __name__ == '__main__':
    sys.exit(1 if fails else 0)
elif fails:
    raise AssertionError('%d parser checks failed' % fails)
