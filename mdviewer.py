# -*- coding: utf-8 -*-
"""
mdviewer.py —— Windows 风格的只读 Markdown 查看器（Python 3 + tkinter，零第三方依赖）

- 自动把 .md 渲染成可读视图：标题、分割线、表格、图片、超链接、列表、引用、代码块
- 多标签页
- 工具栏：文件打开 / 在编辑器里打开 / 设置 / 关于
- 可选依赖：Pillow（显示 jpg/webp 图片、工具栏图标）
"""
import ctypes
import gc
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
import tkinter as _tkinter_mod
import webbrowser
from html import escape as _html_escape
from tkinter import filedialog, font as tkfont, messagebox, ttk
from urllib.parse import unquote, quote

from mdparse import parse
import i18n
from i18n import T, LANG_NAMES

try:
    import webview2_host as _wv2
except Exception:
    _wv2 = None

try:
    from PIL import Image, ImageTk, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:  # Pillow 未安装时仍可运行
    HAS_PIL = False

APP_NAME = 'pymd viewer'
APP_VERSION = '1.1.0'


def app_base_dir():
    """程序所在目录（冻结为 exe 时为 exe 所在目录）。"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'pymdviewer')
SETTINGS_FILE = os.path.join(APP_DIR, 'settings.json')
THEMES_DIR = os.path.join(APP_DIR, 'themes')
CALLOUT_FILE = os.path.join(THEMES_DIR, 'callouts.json')
HIGHLIGHT_FILE = os.path.join(APP_DIR, 'highlight.json')
DEFAULTS = {
    'editor': 'notepad.exe "{file}"',      # {file} 会替换为文件路径；留空 = 系统默认程序
    'font_size': 13,
    'body_font': 'Microsoft YaHei UI',
    'code_font': 'Consolas, Microsoft YaHei UI',
    'theme': 'system',                     # 兼容旧键
    'theme_mode': 'system',                # system / light / dark
    'theme_name': '',                      # themes/<name>.json，空 = 内置主题
    'custom_colors': {},                   # 旧格式（忽略）
    'theme_profiles': {},                  # {'light': {...}, 'dark': {...}} 亮/暗各一份自定义
    'ctrl_click': True,                    # 是否按住 Ctrl 才能访问超链接
    'image_width': 760,                    # 图片最大显示宽度（逻辑像素）
    'last_dir': '',
    'geometry': '',
    'restore_pos': True,                   # 记忆上次查看位置
    'outline_width': 220,
    'outline_visible': True,               # 左侧标题索引是否显示
    'html_webview': False,                 # 使用 WebView2 渲染 HTML 块（实验性，默认关闭）
    'lang': 'zh',                          # 界面语言 zh / en
    'positions': {},                       # {path: top_fraction}
    'recent': [],                          # 最近打开的文件
    '_ver': 2,
}

# 主题详细配置——查看器颜色（键 → 显示名）
READER_COLORS = [
    ('fg', T('字体颜色')), ('bg', T('背景颜色')), ('heading', T('标题颜色')),
    ('head_hr', T('标题下划线颜色')), ('hr', T('分割线颜色')),
    ('quote_bar', T('引用前高亮色')), ('quote_bg', T('引用背景块颜色')),
    ('checkbox', T('勾选框颜色')), ('link', T('超链接颜色')),
    ('code_bg', T('代码块颜色')), ('tip_bg', T('悬浮提示框颜色')),
    ('table_head', T('表格表头颜色')), ('table_border', T('表格线条颜色')),
]
# 主题详细配置——程序颜色（键 → 显示名）
PROGRAM_COLORS = [
    ('winbg', T('背景颜色')), ('fieldbg', T('文本框颜色')), ('sel', T('选中高亮颜色')),
    ('listbg', T('列表背景色')), ('btnbg', T('按钮颜色')),
]
EDITABLE_COLORS = READER_COLORS + PROGRAM_COLORS

# 引用 callout（> [!WARNING] 等）默认配色
DEFAULT_CALLOUTS = {
    'NOTE':      {'fg': '#0b4a8b', 'bg': '#eef6ff', 'bar': '#2f7cd6'},
    'TIP':       {'fg': '#126b3a', 'bg': '#eefaf1', 'bar': '#2e9d5a'},
    'IMPORTANT': {'fg': '#6a2c91', 'bg': '#f6eeff', 'bar': '#8a4fd0'},
    'WARNING':   {'fg': '#7a4b00', 'bg': '#fff4e5', 'bar': '#e08a00'},
    'CAUTION':   {'fg': '#a02020', 'bg': '#fdeeee', 'bar': '#d64545'},
}

# 代码高亮配置（可由 highlight.json 覆盖）
# HL_CFG = {'languages': {lang: {'keywords': str|None, 'colors': {kw/str/num/com}}}, 'hash_not_comment': str|None}
HL_CFG = {'languages': {}, 'hash_not_comment': None}

DEFAULT_LANGS = ['bash', 'c', 'c++', 'css', 'go', 'html', 'java', 'javascript', 'json', 'python', 'rust', 'sql']
_LANG_ALIAS = {'sh': 'bash', 'shell': 'bash', 'cpp': 'c++', 'cxx': 'c++', 'cc': 'c++', 'cs': 'c#', 'csharp': 'c#',
               'py': 'python', 'js': 'javascript', 'ts': 'javascript', 'htm': 'html', 'html5': 'html', 'rs': 'rust',
               'golang': 'go', 'yml': 'yaml', 'md': 'markdown'}
DEFAULT_LANG_KEYWORDS = {
    'python': 'and as assert async await break class continue def del elif else except finally for from global '
              'if import in is lambda nonlocal not or pass raise return try while with yield True False None self',
    'bash': 'if then else elif fi case esac for while until do done in function time echo exit return local '
            'export readonly declare typeset set unset shift source alias cd pwd test read printf',
    'c': 'auto break case char const continue default do double else enum extern float for goto if inline int '
         'long register restrict return short signed sizeof static struct switch typedef union unsigned void '
         'volatile while',
    'c++': 'alignas auto bool break case char class const constexpr continue default delete do double else enum '
           'explicit extern false float for friend if inline int long namespace new nullptr operator private '
           'protected public return short signed sizeof static struct switch template this throw try typedef '
           'typename union unsigned using virtual void volatile while true',
    'html': 'html head body div span a p img ul ol li table tr td th script style link meta title h1 h2 h3 h4 h5 h6 class id src href',
    'css': 'color background border margin padding display position width height font flex grid',
    'javascript': 'break case catch class const continue debugger default delete do else export extends finally for '
                  'function if import in instanceof let new return super switch this throw try typeof var void '
                  'while with yield true false null undefined async await',
    'java': 'abstract assert boolean break byte case catch char class const continue default do double else enum '
            'extends final finally float for goto if implements import instanceof int interface long native new '
            'package private protected public return short static strictfp super switch synchronized this throw '
            'throws transient try void volatile while true false null',
    'go': 'break default func interface select case defer go map struct chan else goto package switch const '
          'fallthrough if range type continue for import return var true false nil',
    'rust': 'as break const continue crate else enum extern false fn for if impl in let loop match mod move mut pub '
            'ref return self Self static struct super trait true type unsafe use where while async await dyn',
    'json': 'true false null',
    'sql': 'select from where insert into values update set delete create table alter drop index join left right '
           'inner outer on group by order having limit distinct as and or not null is in like between union all',
}


def norm_lang(lang):
    l = (lang or '').strip().lower().lstrip('#')
    return _LANG_ALIAS.get(l, l)


def load_highlight_cfg():
    cfg = {'languages': {}, 'hash_not_comment': None}
    try:
        with open(HIGHLIGHT_FILE, 'r', encoding='utf-8') as f:
            d = json.load(f)
        langs = d.get('languages')
        if isinstance(langs, dict):
            for k, v in langs.items():
                if isinstance(v, dict):
                    cfg['languages'][norm_lang(k)] = {
                        'keywords': v.get('keywords') or None,
                        'colors': {kk: vv for kk, vv in (v.get('colors') or {}).items()
                                   if kk in ('kw', 'str', 'num', 'com') and vv},
                    }
        cfg['hash_not_comment'] = d.get('hash_not_comment') or None
    except Exception:
        pass
    HL_CFG.clear()
    HL_CFG.update(cfg)


def lang_cfg(lang):
    return HL_CFG.get('languages', {}).get(norm_lang(lang)) or {}


def lang_colors(lang):
    return lang_cfg(lang).get('colors') or {}


def lang_keywords(lang):
    cfg = lang_cfg(lang)
    kw = cfg.get('keywords')
    if kw:
        return kw
    return DEFAULT_LANG_KEYWORDS.get(norm_lang(lang)) or ' '.join(sorted(_KW))


def load_callouts():
    if os.path.isfile(CALLOUT_FILE):
        try:
            with open(CALLOUT_FILE, 'r', encoding='utf-8') as f:
                d = json.load(f)
            out = {}
            for k, v in (d or {}).items():
                if isinstance(v, dict):
                    out[str(k).upper()] = {kk: vv for kk, vv in v.items() if kk in ('fg', 'bg', 'bar', 'name') and vv}
            return out
        except Exception:
            pass
    return {k: dict(v) for k, v in DEFAULT_CALLOUTS.items()}


def save_callouts(cfgs):
    try:
        os.makedirs(THEMES_DIR, exist_ok=True)
        with open(CALLOUT_FILE, 'w', encoding='utf-8') as f:
            json.dump(cfgs, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def list_theme_files():
    try:
        names = [x[:-5] for x in os.listdir(THEMES_DIR) if x.lower().endswith('.json') and x != 'callouts.json']
        return sorted(names)
    except Exception:
        return []


def load_theme_file(name):
    if not name:
        return None
    p = os.path.join(THEMES_DIR, name + '.json')
    try:
        with open(p, 'r', encoding='utf-8') as f:
            d = json.load(f)
        return d.get('colors', d) if isinstance(d, dict) else None
    except Exception:
        return None


def base_colors_for(mode, theme_name=''):
    dark = (mode == 'dark') or (mode != 'light' and system_is_dark())
    base = dict(THEMES['dark' if dark else 'light'])
    tc = load_theme_file(theme_name)
    if tc:
        for k, v in tc.items():
            if isinstance(v, str) and v.startswith('#'):
                base[k] = v
    return base

THEMES = {
    'light': dict(winbg='#f3f3f3', toolbg='#f3f3f3', bg='#ffffff', fg='#1b1b1b', muted='#6e6e6e',
                  accent='#0067c0', link='#0067c0', heading='#0067c0', head_hr='#d5d5d5', hr='#c8c8c8',
                  quote_bar='#0067c0', quote_bg='#f6f9fc', checkbox='#0067c0',
                  code_bg='#f3f4f6', code_fg='#24292f',
                  border='#d5d5d5', table_head='#f4f5f7',
                  sel='#cce4f7', hover='#e5e5e5', tab_sel='#ffffff', fieldbg='#ffffff',
                  tip_bg='#ffffe1', tip_fg='#1b1b1b', listbg='#ffffff', btnbg='#f0f0f0', table_border='#d5d5d5',
                  tok_kw='#0000c0', tok_str='#a31515', tok_num='#098658', tok_com='#008000', icon='#1b1b1b'),
    'dark': dict(winbg='#202020', toolbg='#202020', bg='#202020', fg='#eeeeee', muted='#a6a6a6',
                 accent='#4cc2ff', link='#4cc2ff', heading='#4cc2ff', head_hr='#4a4a4a', hr='#5a5a5a',
                 quote_bar='#4cc2ff', quote_bg='#272727', checkbox='#4cc2ff',
                 code_bg='#2b2b2b', code_fg='#e4e4e4',
                 border='#4a4a4a', table_head='#2d2d2d',
                 sel='#264f78', hover='#333333', tab_sel='#2b2b2b', fieldbg='#2b2b2b',
                 tip_bg='#3a3a3a', tip_fg='#eeeeee', listbg='#272727', btnbg='#333333', table_border='#4a4a4a',
                 tok_kw='#6fb8f5', tok_str='#f1a5a5', tok_num='#7fd6a0', tok_com='#7fae7f', icon='#eeeeee'),
}

MD_EXTENSIONS = ('.md', '.markdown', '.mdown', '.mkd', '.text', '.txt')

# ---------- 代码高亮（轻量） ----------
_KW = set('''and as assert async await break case catch class const continue def del elif else enum except
finally for from func function if impl in interface is let loop match mod module mut namespace new not
null of or package pass private pub raise return select self struct switch then this throw trait try type
typedef union unsafe use using val var where while with yield true false none i32 i64 u8 u32 u64 string bool
int float double char long short void static final public protected abstract extends implements import
sh echo exit local export do done fi es ac set unset source case'''.split())
_HL_RE = re.compile(
    r'(?P<com>/\*[\s\S]*?\*/|<!--[\s\S]*?-->|//[^\n]*|--[^\n]*|(?<![\w&])#[^\n]*)'
    r'|(?P<str3>"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\')'
    r'|(?P<str>"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\\n])*`)'
    r'|(?P<num>\b0[xX][0-9a-fA-F]+\b|\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)'
    r'|(?P<word>[A-Za-z_]\w*)'
    r'|(?P<other>\s+|[^\s\w]+|\w+)')
_HASH_NOT_COMMENT = ('c', 'cpp', 'c++', 'h', 'hpp', 'cs', 'c#', 'go', 'java', 'js', 'ts', 'jsx', 'tsx',
                    'rust', 'rs', 'php', 'swift', 'kotlin', 'kt', 'scala', 'dart', 'css', 'scss', 'less', 'json')


def read_text(path):
    with open(path, 'rb') as f:
        raw = f.read()
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return raw.decode('utf-16')
    for enc in ('utf-8-sig', 'gb18030'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace')


def load_document(path):
    # 工作线程只处理文件和解析结果，不访问 Tk 对象。
    mtime = os.path.getmtime(path)
    text = read_text(path)
    return parse(text), text.count('\n') + 1, mtime


def highlight(code, lang=''):
    """返回 [(文本, 类型)]，类型 ∈ kw/str/num/com/''"""
    out, i, n = [], 0, len(code)
    kwset = {w.lower() for w in lang_keywords(lang).split()} or _KW
    hash_langs = HL_CFG.get('hash_not_comment')
    hash_set = {w.lower() for w in hash_langs.split()} if hash_langs else set(_HASH_NOT_COMMENT)
    hash_comment = lang.lower().lstrip('#') not in hash_set
    while i < n:
        m = _HL_RE.match(code, i)
        s, kind = m.group(), m.lastgroup
        if kind == 'com' and not hash_comment and s.startswith('#'):
            kind = ''
        elif kind == 'word':
            kind = 'kw' if s.lower() in kwset else ''
        elif kind in ('str3',):
            kind = 'str'
        elif kind == 'other':
            kind = ''
        out.append((s, kind))
        i = m.end()
    return out


# ---------- 工具函数 ----------

def enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def system_is_dark():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
            return winreg.QueryValueEx(k, 'AppsUseLightTheme')[0] == 0
    except Exception:
        return False


def dark_titlebar(win, dark):
    try:
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), 4)
    except Exception:
        pass


def _lum(hexc):
    try:
        c = hexc.lstrip('#')
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
        return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    except Exception:
        return -1


def _migrate_settings(s):
    """v1 → v2：旧版本的暗色 profile 把没有默认值的程序色（btnbg/listbg 等）存成了白色，清掉它们。"""
    try:
        if s.get('_ver', 1) < 2:
            profs = s.get('theme_profiles') or {}
            dark = profs.get('dark')
            if isinstance(dark, dict):
                for k in ('winbg', 'toolbg', 'fieldbg', 'btnbg', 'listbg', 'tab_sel', 'hover', 'sel', 'border'):
                    v = dark.get(k)
                    if isinstance(v, str) and v.startswith('#') and _lum(v) > 0.8:
                        dark.pop(k, None)
            s['custom_colors'] = {}
            s['_ver'] = 2
        if s.get('_ver', 1) < 3:
            s['html_webview'] = False           # v3：WebView2 渲染默认关闭（不稳定）
            s.setdefault('lang', 'zh')
            s['_ver'] = 3
    except Exception:
        pass
    return s


def load_settings():
    raw = {}
    try:
        with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
            raw = json.load(f) or {}
    except Exception:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    if raw.get('_ver', 1) < 3:
        raw = _migrate_settings(raw)
    s = dict(DEFAULTS)
    s.update(raw)
    for k, v in DEFAULTS.items():
        s.setdefault(k, v)
    return s


def save_settings(s):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(s, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def contrast_color(hexc, h=1):
    """给背景色 hexc 选一个可读的文字色。"""
    try:
        c = hexc.lstrip('#')
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        return '#1b1b1b' if lum > 135 else '#f2f2f2'
    except Exception:
        return '#1b1b1b'


def _is_url(s):
    """真正的 URL（scheme 长度>=2，如 http:/mailto:)；Windows 盘符 C:\\ 不算。"""
    if s.startswith('//'):
        return True
    return bool(re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]+:', s))


_FONT_FAMS = None
_FONT_FAMS_ROOT = None


def pick_font(names, default='Microsoft YaHei UI'):
    """从逗号分隔的字体名中选第一个已安装的；字体族列表按 root 进程级缓存（枚举一次约 0.3ms+，渲染热点）"""
    global _FONT_FAMS, _FONT_FAMS_ROOT
    root = _default_root()
    if _FONT_FAMS is None or root is not _FONT_FAMS_ROOT:
        try:
            _FONT_FAMS = set(tkfont.families())
        except Exception:
            _FONT_FAMS = set()
        _FONT_FAMS_ROOT = root
    fams = _FONT_FAMS
    for n in (x.strip() for x in names.split(',') if x.strip()):
        if n in fams:
            return n
    return default


def _default_root():
    return getattr(_tkinter_mod, '_default_root', None)




def plain(inlines):
    """把行内元素转成纯文本（用于表格单元格 / 锚点 / 标题）"""
    out = []
    for it in inlines:
        k = it[0]
        if k in ('text', 'soft', 'code'):
            out.append(it[1])
        elif k == 'br':
            out.append(' ')
        elif k in ('strong', 'em', 'del'):
            out.append(plain(it[1]))
        elif k == 'link':
            out.append(plain(it[1]))
        elif k == 'image':
            out.append(it[1] or '[图片]')
    return ''.join(out)


def slug(text):
    s = text.strip().lower()
    s = re.sub(r'[^\w\u4e00-\u9fff\- ]', '', s)
    return s.replace(' ', '-')


# ---------- 图标 ----------
# ---------- 打印 HTML 生成 ----------
_PRINT_CSS = """
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: "Microsoft YaHei UI", "Segoe UI", "Microsoft YaHei", sans-serif; font-size: 11pt;
       line-height: 1.65; color: #1b1b1b; background: #fff; }
.page { max-width: 820px; margin: 0 auto; padding: 26px 30px 48px; }
h1, h2, h3, h4, h5, h6 { line-height: 1.3; margin: 1.05em 0 .45em; page-break-after: avoid; }
h1 { font-size: 1.85em; color: #0067c0; border-bottom: 2px solid #b8c2cc; padding-bottom: .15em; margin-top: 0; }
h2 { font-size: 1.5em; color: #0067c0; border-bottom: 1px solid #c9d0d8; padding-bottom: .12em; }
h3 { font-size: 1.28em; } h4 { font-size: 1.12em; }
p { margin: .55em 0; }
a { color: #0067c0; text-decoration: underline; }
code { font-family: Consolas, "Courier New", monospace; font-size: .93em; background: #f1f3f5;
       padding: 1px 4px; border-radius: 3px; }
pre.code { background: #f5f6f8; border: 1px solid #d9dde2; border-radius: 4px; padding: 10px 14px;
           margin: .8em 0; white-space: pre-wrap; word-break: break-word; font-size: .9em; line-height: 1.5; }
pre.code code { background: none; padding: 0; font-size: inherit; }
.code-lang { font-family: Consolas, monospace; font-size: .82em; color: #6e6e6e;
             border-bottom: 1px solid #d9dde2; padding-bottom: 5px; margin-bottom: 6px; }
.ckw { color: #0000c0; } .cstr { color: #a31515; } .cnum { color: #098658; }
.ccom { color: #008000; font-style: italic; }
pre.html { background: #f5f6f8; border: 1px dashed #c0c4c8; padding: 8px 12px; white-space: pre-wrap;
           font-family: Consolas, monospace; font-size: .9em; }
ul, ol { margin: .5em 0; padding-left: 1.8em; }
li { margin: .15em 0; }
li.task { list-style: none; margin-left: -1.35em; }
li.task input { margin-right: .4em; }
blockquote { margin: .8em 0; padding: 4px 14px; border-left: 4px solid #9aa7b4; background: #f6f9fc; }
.callout { margin: .8em 0; padding: 8px 14px; border-left: 5px solid #0067c0; border-radius: 3px;
           page-break-inside: avoid; }
.callout-title { font-weight: bold; margin-bottom: 2px; }
table { border-collapse: collapse; width: 100%; margin: .8em 0; font-size: .95em; }
th, td { border: 1px solid #9aa0a6; padding: 5px 9px; vertical-align: top; word-break: break-word; }
th { background: #f0f2f4; font-weight: bold; }
tr { page-break-inside: avoid; }
img { max-width: 100%; height: auto; }
hr { border: none; border-top: 2px solid #9aa0a6; margin: 1.1em 0; }
.img-missing { color: #6e6e6e; background: #f1f3f5; border: 1px dashed #b0b4b8; padding: 2px 8px;
               display: inline-block; }
@page { margin: 15mm 14mm; }
@media print { .page { max-width: none; padding: 0; } body { font-size: 10.5pt; } }
"""


def _file_uri(path):
    try:
        from pathlib import Path
        return Path(path).resolve().as_uri()
    except Exception:
        return 'file:///' + quote(str(path).replace('\\', '/'))


def _resolve_local(src, base_dir):
    src = (src or '').strip()
    if _is_url(src):
        return None
    p = unquote(src.split('#')[0].split('?')[0])
    if not os.path.isabs(p):
        p = os.path.join(base_dir or '.', p)
    return os.path.normpath(p)


def _html_image(alt, src, base_dir):
    p = _resolve_local(src, base_dir)
    if p and os.path.isfile(p):
        return '<img src="%s" alt="%s">' % (_html_escape(_file_uri(p), True), _html_escape(alt or '', True))
    return T('<span class="img-missing">[图片：%s]</span>') % _html_escape(alt or src or '')


def _html_inline(inl, base_dir):
    out = []
    for it in inl:
        k = it[0]
        if k in ('text', 'soft'):
            out.append(_html_escape(it[1]).replace('\n', '<br>'))
        elif k == 'br':
            out.append('<br>')
        elif k == 'strong':
            out.append('<strong>%s</strong>' % _html_inline(it[1], base_dir))
        elif k == 'em':
            out.append('<em>%s</em>' % _html_inline(it[1], base_dir))
        elif k == 'del':
            out.append('<del>%s</del>' % _html_inline(it[1], base_dir))
        elif k == 'code':
            out.append('<code>%s</code>' % _html_escape(it[1]))
        elif k == 'link':
            url = it[2] or ''
            href = url
            if not url.startswith('#') and not _is_url(url):
                p = _resolve_local(url, base_dir)
                anchor = url.partition('#')[2]
                if p:
                    href = _file_uri(p) + (('#' + anchor) if anchor else '')
            out.append('<a href="%s">%s</a>' % (_html_escape(href, True), _html_inline(it[1], base_dir)))
        elif k == 'image':
            out.append(_html_image(it[1], it[2], base_dir))
    return ''.join(out)


def _html_code(lang, code):
    parts = ['<pre class="code">']
    if lang:
        parts.append('<div class="code-lang">%s</div>' % _html_escape(lang))
    parts.append('<code>')
    for s_, k in highlight(code.rstrip('\n'), lang):
        e = _html_escape(s_)
        parts.append('<span class="c%s">%s</span>' % (k, e) if k else e)
    parts.append('</code></pre>')
    return ''.join(parts)


def expand_html_block(html, base_dir, app=None):
    """把 <details> 块内部的 Markdown 内容（列表/表格/粗体等）转换成 HTML。"""
    # mdparse 已按配对的结束标签收集整个块，递归解析正文可保留嵌套折叠。
    match = re.fullmatch(r'(\s*<details\b[^>]*>)(\s*<summary\b[^>]*>.*?</summary\s*>)?'
                         r'(.*)(</details\s*>\s*)', html, re.S | re.I)
    if not match:
        return html
    opening, summary, body, closing = match.groups()
    if not body.strip():
        return html
    inner = _html_blocks(parse(body.strip('\r\n')), base_dir, app)
    return opening + (summary or '') + '\n' + inner + '\n' + closing


def _html_blocks(blocks, base_dir, app=None):
    out = []
    for b in blocks:
        kind = b[0]
        if kind == 'h':
            lvl = max(1, min(6, b[1]))
            out.append('<h%d>%s</h%d>' % (lvl, _html_inline(b[2], base_dir), lvl))
        elif kind == 'p':
            out.append('<p>%s</p>' % _html_inline(b[1], base_dir))
        elif kind == 'hr':
            out.append('<hr>')
        elif kind in ('ul', 'ol'):
            ordered, start, items = kind == 'ol', b[1], b[2]
            tag = 'ol' if ordered else 'ul'
            attrs = (' start="%d"' % start) if (ordered and start and start != 1) else ''
            parts = ['<%s%s>' % (tag, attrs)]
            for inl, checked, children in items:
                cls, box = '', ''
                if checked is not None:
                    cls = ' class="task"'
                    box = '<input type="checkbox" disabled%s> ' % (' checked' if checked else '')
                body = _html_inline(inl, base_dir)
                if checked:
                    body = '<del>%s</del>' % body
                inner = box + body
                if children:
                    inner += _html_blocks(children, base_dir, app)
                parts.append('<li%s>%s</li>' % (cls, inner))
            parts.append('</%s>' % tag)
            out.append(''.join(parts))
        elif kind == 'quote':
            ctype = DocView._callout_type(b)
            blocks_in = list(b[1])
            if ctype:
                if app is not None:
                    style = app.callout_style(ctype)
                else:
                    d = DEFAULT_CALLOUTS.get(ctype) or {}
                    style = {'fg': d.get('fg', ''), 'bg': d.get('bg', ''), 'bar': d.get('bar', ''),
                             'name': d.get('name', '')}
                fg, bg, bar = style.get('fg') or '', style.get('bg') or '', style.get('bar') or style.get('fg') or ''
                name = (style.get('name') or ctype)
                if blocks_in and blocks_in[0][0] == 'p':
                    stripped = DocView._strip_callout_marker(blocks_in[0][1])
                    if stripped:
                        blocks_in[0] = ('p', stripped)
                    else:
                        blocks_in = blocks_in[1:]
                st = 'border-left-color:%s;background:%s;color:%s' % (bar, bg, fg)
                out.append('<div class="callout" style="%s"><div class="callout-title" style="color:%s">%s</div>%s</div>'
                           % (st, fg, _html_escape(name), _html_blocks(blocks_in, base_dir, app)))
            else:
                out.append('<blockquote>%s</blockquote>' % _html_blocks(blocks_in, base_dir, app))
        elif kind == 'code':
            out.append(_html_code(b[1], b[2]))
        elif kind == 'table':
            header, aligns, rows = b[1], b[2], b[3]
            def al_attr(i):
                a = aligns[i] if i < len(aligns) else None
                return (' style="text-align:%s"' % a) if a else ''
            parts = ['<table><thead><tr>']
            for i, cell in enumerate(header):
                parts.append('<th%s>%s</th>' % (al_attr(i), _html_inline(cell, base_dir)))
            parts.append('</tr></thead><tbody>')
            for row in rows:
                parts.append('<tr>')
                for i, cell in enumerate(row):
                    parts.append('<td%s>%s</td>' % (al_attr(i), _html_inline(cell, base_dir)))
                parts.append('</tr>')
            parts.append('</tbody></table>')
            out.append(''.join(parts))
        elif kind == 'html':
            out.append('<div class="html-block">%s</div>' % expand_html_block(b[1], base_dir, app))
    return '\n'.join(out)



def build_html_block_doc(fragment, th, font_size=13):
    """把 Markdown 中的 HTML 块（如 <details>）包成完整 HTML 文档供 WebView2 渲染。
    派发消息：'h:<高度css>:<devicePixelRatio>' 与 'link:<href>'。"""
    c = {
        'bg': th.get('bg', '#ffffff'), 'fg': th.get('fg', '#1b1b1b'),
        'border': th.get('border', '#d5d5d5'), 'code_bg': th.get('code_bg', '#f3f4f6'),
        'heading': th.get('heading', '#0067c0'), 'link': th.get('link', '#0067c0'),
        'table_head': th.get('table_head', '#f4f5f7'), 'table_border': th.get('table_border', '#9aa0a6'),
        'hr': th.get('hr', '#c8c8c8'), 'quote_bg': th.get('quote_bg', '#f6f9fc'),
        'quote_bar': th.get('quote_bar', '#0067c0'), 'muted': th.get('muted', '#6e6e6e'),
    }
    css = """
html, body { margin: 0; padding: 0; background: %(bg)s; color: %(fg)s; }
body { font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; font-size: %(fs)dpx; line-height: 1.6; padding: 2px 6px 2px 2px; }
a { color: %(link)s; }
details { border: 1px solid %(border)s; border-radius: 6px; padding: 8px 12px; background: %(code_bg)s; margin: 4px 0; }
summary { cursor: pointer; font-weight: bold; color: %(heading)s; outline: none; }
summary:hover { text-decoration: underline; }
table { border-collapse: collapse; margin: 6px 0; }
th, td { border: 1px solid %(table_border)s; padding: 4px 9px; text-align: left; }
th { background: %(table_head)s; }
code { font-family: Consolas, "Courier New", monospace; background: %(code_bg)s; padding: 1px 4px; border-radius: 3px; }
pre { background: %(code_bg)s; padding: 8px 10px; border-radius: 4px; overflow: auto; }
img { max-width: 100%%; }
ul, ol { margin: 4px 0; padding-left: 22px; }
li { margin: 2px 0; }
p { margin: 4px 0; }
hr { border: none; border-top: 2px solid %(hr)s; }
blockquote { margin: 6px 0; padding: 4px 10px; border-left: 4px solid %(quote_bar)s; background: %(quote_bg)s; }
""" % dict(c, fs=int(font_size))
    js = """
(function(){
  var last = -1;
  function post(m){ try { window.chrome.webview.postMessage(m); } catch(e){} }
  function H(){ var b = document.body.getBoundingClientRect(); return Math.ceil(b.height + b.top) + 2; }
  function send(){
    var h = H();
    if (Math.abs(h - last) >= 1) { last = h; post('h:' + h + ':' + (window.devicePixelRatio || 1)); }
  }
  document.addEventListener('click', function(ev){
    var a = ev.target && ev.target.closest ? ev.target.closest('a') : null;
    if (!a) return;
    var href = a.getAttribute('href') || '';
    if (!href) return;
    if (href.charAt(0) === '#') {
      var el = document.getElementById(decodeURIComponent(href.slice(1)));
      if (el) { ev.preventDefault(); el.scrollIntoView({block: 'start'}); }
      return;
    }
    ev.preventDefault();
    post('link:' + href);
  }, true);
  var lastTouchY;
  document.addEventListener('touchstart', function(ev){
    lastTouchY = ev.touches.length === 1 ? ev.touches[0].clientY : null;
  }, {passive:true});
  document.addEventListener('touchmove', function(ev){
    if (lastTouchY == null || ev.touches.length !== 1 || !ev.isTrusted) return;
    var y = ev.touches[0].clientY;
    var dy = lastTouchY - y;
    lastTouchY = y;
    var root = document.scrollingElement;
    if ((dy > 0 && root.scrollTop + root.clientHeight < root.scrollHeight - 1) ||
        (dy < 0 && root.scrollTop > 0)) return;
    ev.preventDefault();
    post('pan:' + Math.round(dy * (window.devicePixelRatio || 1)));
  }, {passive:false});
  document.addEventListener('wheel', function(ev){
    if (ev.ctrlKey && ev.isTrusted && ev.deltaY) {
      ev.preventDefault();
      post(ev.deltaY < 0 ? 'zoom:+' : 'zoom:-');
    }
  }, {passive:false});
  document.addEventListener('toggle', function(){ setTimeout(send, 30); }, true);
  if (window.ResizeObserver && document.body) { try { new ResizeObserver(send).observe(document.body); } catch(e){} }
  window.addEventListener('load', send);
  setTimeout(send, 30);
  setTimeout(send, 150);
  setTimeout(send, 400);
})();
"""
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s'
            '<script>%s</script></body></html>') % (css, fragment, js)


def build_print_html(blocks, base_dir, title, app=None):
    body = _html_blocks(blocks, base_dir, app)
    # 打印副本展开折叠内容，不改变阅读窗口的状态。
    body = re.sub(r'<details\b(?![^>]*\sopen\b)', '<details open', body, flags=re.I)
    return ('<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>%s</title>'
            '<style>%s</style></head><body><div class="page">%s</div></body></html>'
            % (_html_escape(title or ''), _PRINT_CSS, body))


def load_icon(glyph, color, px=16):
    """用 Segoe MDL2 Assets 字体绘制工具栏图标（需要 Pillow）"""
    if not HAS_PIL:
        return None
    try:
        font = ImageFont.truetype(r'C:\Windows\Fonts\segmdl2.ttf', px)
        img = Image.new('RGBA', (px * 2, px * 2), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((px, px), chr(glyph), font=font, fill=color, anchor='mm')
        return ImageTk.PhotoImage(img)
    except Exception:
        return None


def make_app_icon():
    if not HAS_PIL:
        return None
    img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, 60, 60), 12, fill=(0, 103, 192, 255))
    d.rounded_rectangle((18, 16, 46, 48), 3, fill=(255, 255, 255, 255))
    d.rectangle((23, 24, 41, 27), fill=(0, 103, 192, 255))
    d.rectangle((23, 31, 41, 34), fill=(0, 103, 192, 255))
    d.rectangle((23, 38, 34, 41), fill=(0, 103, 192, 255))
    return ImageTk.PhotoImage(img)


# ---------- 文档视图（一个标签页） ----------
class DocView(ttk.Frame):
    HEAD = {1: (1.9, True), 2: (1.55, True), 3: (1.3, True), 4: (1.12, True), 5: (1.0, True), 6: (1.0, True)}

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.workspace = next(ws for ws in app._workspaces if ws.page_area is master)
        self.th = app.colors
        self._owner = self
        self._fonts = {}
        self._font_styles = {}
        self._fits = {}
        self._font_zoom = self.workspace.zoom_delta
        self.text = tk.Text(self, wrap='word', state='normal', cursor='arrow',
                            spacing1=2, spacing3=2, exportselection=True, bd=0, highlightthickness=0)
        self.vsb = ttk.Scrollbar(self, orient='vertical', command=self.text.yview)
        self._deferred = {}
        self._visible_frames = {}
        self.text.configure(yscrollcommand=self._on_yview)
        self.vsb.pack(side='right', fill='y')
        self.text.pack(side='left', fill='both', expand=True)
        self._readonly(self.text)
        self._bind_wheel(self.text)
        self.text.bind('<Configure>', self._resize)
        self.text.bind('<Map>', self._mapped)
        self._rules, self._images, self._anchors, self._links = [], [], {}, []
        self.outline = []
        self._wv_hosts = []
        self._tags = {}
        self._last_w = None
        self._rendering = False
        self.bg_ctx = None
        self._pending_frac = None
        self._load = None
        self._pending_anchor = None
        self._jobs = {}
        self._wheel_acc = 0
        self._tag_commands = []
        self._has_content = False

    def _later(self, name, delay, callback):
        old = self._jobs.pop(name, None)
        if old:
            self.after_cancel(old)

        def run():
            self._jobs.pop(name, None)
            callback()

        self._jobs[name] = self.after(delay, run) if delay else self.after_idle(run)

    def _mapped(self, event):
        self.apply_font_zoom()
        if self._last_w is None:
            self._later('resize', 0, self._layout_rules)
        self._later('viewport', 0, self._populate_visible)

    def _resize(self, event):
        self._later('resize', 140 if self._has_content else 0, self._layout_rules)

    def destroy(self):
        if self._load:
            self._load.cancel()
        for job in self._jobs.values():
            self.after_cancel(job)
        self._jobs.clear()
        for h in getattr(self, '_wv_hosts', []) or []:
            try:
                h.close()
            except Exception:
                pass
        self._wv_hosts = []
        super().destroy()

    # ----- 像素缩放（高 DPI） -----
    @property
    def px(self):
        return float(self.text.tk.call('tk', 'scaling')) / (96.0 / 72.0)

    def _point_size(self, ratio=1, offset=0):
        return max(8, round((self.app.settings['font_size'] + self.workspace.zoom_delta) * ratio) + offset)

    def _font(self, code=False, bold=False, italic=False, ratio=1, offset=0):
        # 同一文档中的标签、链接及嵌入控件共享少量 Tk 命名字体。
        owner = self._owner
        key = (code, bold, italic, ratio, offset)
        if key not in owner._fonts:
            family = pick_font(self.app.settings['code_font' if code else 'body_font'])
            font = tkfont.Font(root=self.text, family=family, size=self._point_size(ratio, offset),
                               weight='bold' if bold else 'normal', slant='italic' if italic else 'roman')
            owner._fonts[key] = font
            owner._font_styles[str(font)] = (bold, code)
        return owner._fonts[key]

    def _style_of(self, tag):
        name = str(self.text.tag_cget(tag, 'font'))
        return self._owner._font_styles.get(name, (False, False))

    def apply_font_zoom(self):
        if self._font_zoom == self.workspace.zoom_delta:
            return
        self._font_zoom = self.workspace.zoom_delta
        if not self._has_content:
            return
        # Tk Text 会自动保留顶端字符，避免 yview_moveto 触发整篇高度测量。
        for (_, _, _, ratio, offset), font in self._fonts.items():
            size = self._point_size(ratio, offset)
            if font.cget('size') != size:
                font.configure(size=size)
        for host in self._wv_hosts:
            if host.ready:
                host.set_font_size(self._point_size())
        self._later('fit', 0, self._fit_visible)

    def _fit_visible(self):
        for fit in tuple(self._fits.values()):
            fit()
        self._populate_visible()

    # ----- 标签（tag）工厂 -----
    def _tag(self, role='body', bold=False, italic=False, strike=False, code=False,
             indent=0, hang=0, block=False, spacing=None, fg=None, bg=None):
        key = (role, bold, italic, strike, code, indent, hang, block, spacing, fg, bg)
        if key in self._tags:
            return self._tags[key]
        th, ratio = self.th, 1
        if len(role) == 2 and role[0] == 'h' and role[1].isdigit():
            ratio, bold = self.HEAD[int(role[1])]
            fg = fg or (th['heading'] if role in ('h1', 'h2') else th['fg'])
        elif role == 'quote':
            bg = bg or th['quote_bg']
        elif role == 'muted':
            fg = fg or th['muted']
        if code:
            bg = bg or th['code_bg']
            fg = fg or th['code_fg']
        # 分隔线的字符数按宽度计算，缩放时保持其尺寸以免折行。
        if role == 'hr':
            fnt = (pick_font(self.app.settings['body_font']), self.app.settings['font_size'],
                   'bold' if bold else 'normal')
        else:
            fnt = self._font(code, bold, italic, ratio)
        px = self.px
        name = 't%d' % len(self._tags)
        opts = {'font': fnt, 'foreground': fg or th['fg']}
        if bg:
            opts['background'] = bg
        if strike:
            opts['overstrike'] = True
        m1 = (indent + (0 if block else 0)) * px
        m2 = (indent + hang) * px
        opts['lmargin1'] = int(m1)
        opts['lmargin2'] = int(m2)
        if block and spacing:
            opts['spacing1'] = int(spacing[0] * px)
            opts['spacing3'] = int(spacing[1] * px)
        if code and block:
            opts['rmargin'] = int(10 * px)
        self.text.tag_configure(name, **opts)
        self._tags[key] = name
        return name

    def _ins(self, s, tags):
        self.text.insert('end', s, tuple(tags))

    # ----- 入口 -----
    def render(self, blocks, base_dir):
        self.blocks = blocks
        self.base_dir = base_dir
        if blocks is None or self.text.winfo_width() <= 1:
            self._last_w = None
            return
        for name in ('render', 'viewport', 'webview', 'wheel', 'fit'):
            if name in self._jobs:
                self.after_cancel(self._jobs.pop(name))
        self._wheel_acc = 0
        self._font_zoom = self.workspace.zoom_delta
        self._fonts.clear()
        self._font_styles.clear()
        self._fits.clear()
        self._deferred.clear()
        self._visible_frames.clear()
        self._last_w = self.text.winfo_width()
        self._rule_cache = {}
        self._lazy = len(blocks) >= 100
        self._has_content = True
        self._rendering = True
        for h in getattr(self, '_wv_hosts', []):
            try:
                h.close()
            except Exception:
                pass
        self._wv_hosts = []
        self._wv_pending = []
        self._wv_pump = False
        t = self.text
        t.configure(state='normal')
        self._destroy_embeds_fast(t)
        tags = [tag for tag in t.tag_names() if tag != 'sel']
        if tags:
            t.tag_delete(*tags)
        for command in self._tag_commands:
            t.deletecommand(command)
        self._tag_commands.clear()
        self._rules, self._images, self._anchors, self._links, self._tags = [], [], {}, [], {}
        self.outline = []
        self.base_dir = base_dir
        self.px_pad = int(26 * self.px)
        t.configure(padx=self.px_pad, pady=int(18 * self.px),
                    background=self.th['bg'], foreground=self.th['fg'],
                    insertbackground=self.th['fg'],
                    selectbackground=self.th['sel'], selectforeground=self.th['fg'],
                    inactiveselectbackground=self.th['sel'])
        if not blocks:
            self._ins(T('（空文档）'), [self._tag('muted')])
        self._render_iter = iter(blocks)
        self._render_next()

    def _render_next(self):
        if not self._rendering:
            return
        deadline = time.perf_counter() + 0.007
        try:
            for block in self._render_iter:
                self._block(block, 0, False)
                if time.perf_counter() >= deadline:
                    self._later('render', 2, self._render_next)
                    return
        finally:
            if 'render' not in self._jobs:
                self._rendering = False
        self._render_iter = None
        if self._pending_anchor:
            anchor, self._pending_anchor = self._pending_anchor, None
            self.jump_anchor(anchor)
        self.text.edit_modified(False)
        self._later('position', 0, self._apply_pending)
        self._later('viewport', 0, self._populate_visible)
        ws = self.workspace
        if ws.active and ws.active.get('view') is self:
            ws.refresh_outline(self)

    def _destroy_embeds_fast(self, t):
        """清理嵌入控件与内容：先把 window 从行中 detach（window='') 再删全文，
        最后分帧销毁摘下的部件树（直接逐个 destroy 是 O(n²)，1200 块实测 9s+ 冻结）。"""
        olds = [t.nametowidget(w) for w in t.window_names()]
        for _k, _v, index in t.dump('1.0', 'end', window=True, text=False, tag=False):
            try:
                t.window_configure(index, window='')
            except Exception:
                pass
        t.delete('1.0', 'end')
        if olds:
            self._doomed = getattr(self, '_doomed', [])
            self._doomed.extend(olds)
            if 'cleanup' not in self._jobs:
                self._pump_doomed()

    def _pump_doomed(self):
        """分帧销毁旧控件，每次最多 2ms / 12 个。"""
        doomed = getattr(self, '_doomed', None)
        if not doomed:
            return
        deadline = time.perf_counter() + 0.002
        n = 0
        while doomed and n < 12 and time.perf_counter() < deadline:
            w = doomed.pop()
            n += 1
            try:
                if w.winfo_exists():
                    w.destroy()
            except Exception:
                pass
        if doomed:
            self._later('cleanup', 8, self._pump_doomed)

    def _layout_rules(self):
        w = self.text.winfo_width()
        if w <= 1 or getattr(self, 'blocks', None) is None:
            return
        if self._last_w is None or abs(w - self._last_w) > 8:
            if self._has_content:
                self.restore(self.top_fraction())
            self.render(self.blocks, self.base_dir)

    # ----- 块级 -----
    def _block(self, b, indent, quote):
        kind = b[0]
        if self._lazy and kind in ('quote', 'code', 'table') and self.text.index('end-1c').endswith('.0'):
            self._defer_embed(b, indent, quote)
            return
        if kind == 'h':
            level, inl = b[1], b[2]
            tg = self._tag('h%d' % level, indent=indent, block=True, spacing=(16 if level <= 2 else 12, 6))
            start_idx = self.text.index('end-1c')
            self._inlines(inl, [tg], indent)
            self._ins('\n', [tg])
            _slug = slug(plain(inl))
            if _slug not in self._anchors:
                atg = 'anc%d' % len(self._anchors)
                self.text.tag_add(atg, start_idx, self.text.index('end-1c'))
                self._anchors[_slug] = atg
            self.outline.append((level, plain(inl), _slug))
            if level <= 2:
                self._rule(indent, kind='head')
        elif kind == 'p':
            tg = self._tag('quote' if quote else 'body', indent=indent, block=True, spacing=(2 if quote else 5, 2 if quote else 5))
            self._inlines(b[1], [tg], indent)
            self._ins('\n', [tg])
        elif kind == 'hr':
            self._rule(indent, kind='hr')
        elif kind in ('ul', 'ol'):
            self._list(b, indent, quote)
        elif kind == 'quote':
            self._quote(b, indent)
        elif kind == 'code':
            self._code(b[1], b[2], indent, quote)
        elif kind == 'table':
            self._table(b, indent, quote)
        elif kind == 'html':
            if (not getattr(self, '_no_webview', False)) and self.app.webview_available():
                self._html_block(b[1], indent)
            else:
                self._code('html', b[1], indent, quote)

    def _rule(self, indent, kind='hr'):
        """分割线：按 Text 实际宽度填满一行。hr 用粗体 ━，标题下划线用细 ─。"""
        bold = kind == 'hr'
        ch = '━' if bold else '─'
        tg = self._tag('hr', indent=indent, block=True, spacing=(6, 6), bold=bold,
                       fg=self.th['hr'] if bold else self.th['head_hr'])
        key = (tg, indent, ch)
        if key not in self._rule_cache:
            self._rule_cache[key] = self._rule_len(tg, indent, ch)
        n = self._rule_cache[key]
        self._ins(ch * n + '\n', [tg])

    def _rule_len(self, tg, indent, ch='─'):
        w = self.text.winfo_width()
        if w <= 1:
            w = 900
        avail = w - 2 * self.px_pad - int(indent * self.px) - 16
        f = tkfont.Font(self.text, font=self.text.tag_cget(tg, 'font'))
        # 测 20 个实际绘制字符取平均，减少单个字符测量的舍入误差
        cw = (f.measure(ch * 20) / 20.0) or 8
        return max(8, int(avail / cw))

    def _avail_px(self, indent):
        px = self.px
        w = self.text.winfo_width()
        if w <= 1:
            w = 900
        return max(220, w - 2 * self.px_pad - int(indent * px) - 14)

    def _defer_embed(self, block, indent, quote):
        # 用空行预留高度。每块始终占一个逻辑行，增删嵌入窗口不会改变行号。
        kind = block[0]
        line = max(10, self.app.settings['font_size'] + self.workspace.zoom_delta) * self.px * 1.6
        if kind == 'table':
            height = (len(block[3]) + 1) * (line + 10 * self.px)
        elif kind == 'code':
            height = (block[2].rstrip('\n').count('\n') + 1 + bool(block[1])) * line + 24 * self.px
        else:
            height = max(2, len(block[1])) * line + 16 * self.px
        row = int(self.text.index('end-1c').split('.')[0])
        spacing = max(0, int((height - line) / self.px))
        tag = self._tag(block=True, spacing=(4, spacing + 6))
        self._deferred[row] = (block, indent, quote, tag, int(height))
        self._ins('\n', [tag])

    def _on_yview(self, first, last):
        self.vsb.set(first, last)
        if self._deferred and 'viewport' not in self._jobs:
            self._later('viewport', 0, self._populate_visible)

    def _populate_visible(self):
        if not self._deferred or not self.text.winfo_ismapped():
            return
        t = self.text
        start = int(t.index('@0,0').split('.')[0])
        end = int(t.index('@0,%d' % t.winfo_height()).split('.')[0])
        deadline = time.perf_counter() + .006
        # 保留附近的块，以免来回小幅滚动时反复创建控件。
        for row, frame in list(self._visible_frames.items()):
            if start - 60 <= row <= end + 60:
                continue
            index = '%d.0' % row
            t.window_configure(index, window='')
            t.delete(index)
            t.tag_add(self._deferred[row][3], index, index + '+1c')
            del self._visible_frames[row]
            frame.destroy()
            if time.perf_counter() >= deadline:
                self._later('viewport', 2, self._populate_visible)
                return

        for row in range(start, end + 1):
            if row not in self._deferred or row in self._visible_frames:
                continue
            block, indent, quote, tag, height = self._deferred[row]
            index = '%d.0' % row
            frame = tk.Frame(t, bg=self.th['bg'], width=self._avail_px(indent), height=height)
            self._visible_frames[row] = frame
            t.tag_remove(tag, index, index + '+1c')
            t.window_create(index, window=frame)
            if block[0] == 'table':
                self._table(block, indent, quote, frame)
            elif block[0] == 'code':
                self._code(block[1], block[2], indent, quote, frame)
            else:
                self._quote(block, indent, frame)
            if time.perf_counter() >= deadline:
                self._later('viewport', 2, self._populate_visible)
                return

    def _new_embed(self, indent, bg, bar_color=None, pad=(12, 8), frame=None):
        """创建固定宽度的嵌入容器：外层 outer（宽=可用宽度）→ holder → [spacer][竖条][content→inner Text]。
        返回 (outer, holder, inner, content)。"""
        px, th = self.px, self.th
        avail = self._avail_px(indent)
        bg_ctx = getattr(self, 'bg_ctx', None) or th['bg']
        outer = frame or tk.Frame(self.text, bg=bg_ctx, bd=0, highlightthickness=0)
        holder = tk.Frame(outer, bg=bg, bd=0, highlightthickness=0)
        holder.pack(fill='both', expand=True)
        tk.Frame(holder, bg=bg_ctx, width=int(indent * px), bd=0, highlightthickness=0).pack(side='left', fill='y')
        if bar_color:
            bar = tk.Frame(holder, bg=bar_color, width=max(3, int(round(3 * px))), bd=0, highlightthickness=0)
            bar.pack_propagate(False)
            bar.pack(side='left', fill='y')
        content = tk.Frame(holder, bg=bg, bd=0, highlightthickness=0)
        content.pack(side='left', fill='both', expand=True)
        inner = tk.Text(content, wrap='word', bg=bg, fg=th['fg'], bd=0, highlightthickness=0,
                        relief='flat', height=1, cursor='arrow',
                        padx=int(pad[0] * px), pady=int(pad[1] * px), spacing1=1, spacing3=1)
        inner.configure(font=self._font())
        inner.pack(fill='both', expand=True)
        outer.pack_propagate(False)
        if frame is None:
            outer.configure(width=avail, height=max(80, int(80 * px)))
            self._embed(outer)
        self._bind_wheel(inner)
        return outer, holder, inner, content

    def _finish_embed(self, outer, holder, inner, content):
        self._readonly(inner)
        # 等待真实宽度，避免用 1px 的初始宽度计算折行。
        def fit(event=None):
            if inner.winfo_width() <= 1:
                return
            pixels = int(inner.tk.call(inner, 'count', '-update', '-ypixels', '1.0', 'end'))
            extra = max(0, holder.winfo_reqheight() - inner.winfo_reqheight())
            height = pixels + 2 * inner.winfo_pixels(inner.cget('pady')) + extra
            if outer.winfo_reqheight() != height:
                outer.configure(height=height)

        def mapped(event):
            self._owner._fits[inner] = fit
            fit()

        def forget(event):
            self._owner._fits.pop(inner, None)

        inner.bind('<Map>', mapped)
        inner.bind('<Unmap>', forget)
        inner.bind('<Destroy>', forget, add='+')
        inner.bind('<Configure>', fit)

    def _sub_view(self, text):
        """创建一个渲染到指定 Text 的子视图（用于引用块内部）。"""
        sub = DocView.__new__(DocView)
        sub.text = text
        sub._owner = self._owner
        sub.app = self.app
        sub.workspace = self.workspace
        sub.th = self.th
        sub._rules, sub._images, sub._anchors, sub._links, sub._tags = [], [], {}, [], {}
        sub.base_dir = self.base_dir
        sub.px_pad = 0
        sub._last_w = None
        sub._rendering = True
        sub.bg_ctx = self.th['quote_bg']
        sub._wv_hosts = []
        sub._no_webview = True
        sub._tag_commands = []
        sub._rule_cache = {}
        sub._lazy = False
        sub.outline = []
        sub._on_wheel = self._on_wheel
        sub._doomed = []
        return sub

    @staticmethod
    def _callout_type(b):
        """检测 > [!WARNING] 之类的引用块类型，返回大写类型名或 None。"""
        try:
            for blk in b[1]:
                if blk[0] == 'p':
                    txt = plain(blk[1]).strip()
                    m = re.match(r'^\[!([^\]\s]+)\]', txt)
                    if m:
                        return m.group(1).upper()
                break
        except Exception:
            pass
        return None

    def _quote(self, b, indent, frame=None):
        """引用块：左侧连续竖条 + 连续底色块，内部用子视图渲染；> [!TYPE] 使用 callout 配色。"""
        th = self.th
        ctype = self._callout_type(b)
        fg = None
        if ctype:
            cc = self.app.callout_style(ctype)
            bg = cc.get('bg') or th['quote_bg']
            bar = cc.get('bar') or th['quote_bar']
            fg = cc.get('fg') or None
        else:
            bg, bar = th['quote_bg'], th['quote_bar']
        outer, holder, inner, content = self._new_embed(indent, bg, bar_color=bar, frame=frame)
        if fg:
            inner.configure(fg=fg)
        sub = self._sub_view(inner)
        sub.bg_ctx = bg
        if fg:
            sub.th = dict(self.th, fg=fg)
        blocks = list(b[1])
        title = None
        if ctype:
            title = (cc.get('name') or ctype).strip() or ctype
            if blocks and blocks[0][0] == 'p':
                stripped = self._strip_callout_marker(blocks[0][1])
                if stripped:
                    blocks[0] = ('p', stripped)
                else:
                    blocks = blocks[1:]
        if title:
            ntag = sub._tag(bold=True, indent=0, block=True, spacing=(0, 3), fg=(fg or None))
            sub._ins(title + '\n', [ntag])
        first = True
        for blk in blocks:
            if not first:
                sub._ins('\n', [sub._tag(indent=0, block=True)])
            first = False
            sub._block(blk, 0, False)
        self._finish_embed(outer, holder, inner, content)
        if frame is None:
            self._ins('\n', [self._tag(indent=0, hang=0, block=True, spacing=(4, 6))])

    @staticmethod
    def _strip_callout_marker(inlines):
        """去掉首段开头的 [!TYPE] 标记（及其后空白）；返回新 inlines，若为空返回 []。"""
        out = []
        removed = False
        for it in inlines:
            if not removed and it[0] == 'text':
                txt = it[1]
                m = re.match(r'^\s*\[![^\]\s]+\]\s*', txt)
                if m:
                    removed = True
                    txt = txt[m.end():]
                if txt:
                    out.append(('text', txt))
            elif not removed and it[0] == 'soft':
                continue
            else:
                if not removed:
                    removed = True
                out.append(it)
        # 去掉开头空白的 text
        while out and out[0][0] == 'text' and not out[0][1].strip():
            out.pop(0)
        if out and out[0][0] == 'text':
            out[0] = ('text', out[0][1].lstrip())
        return out

    def _list_inline(self, b, indent, tg):
        """引用内的列表：不用 hang 缩进（会破坏竖线对齐），直接用 • 前缀。"""
        ordered, start, items = b[0] == 'ol', b[1], b[2]
        for idx, (inl, checked, children) in enumerate(items):
            mark = ('%d. ' % (start + idx)) if ordered else '• '
            self._ins(mark, [tg])
            self._inlines(inl, [tg], indent)
            self._ins('\n', [tg])

    def _list(self, b, indent, quote=False):
        ordered, start, items = b[0] == 'ol', b[1], b[2]
        indent += 16
        hang = 30
        for idx, (inl, checked, children) in enumerate(items):
            tg = self._tag('quote' if quote else 'body', indent=indent, hang=hang, block=True, spacing=(1, 1))
            if checked is None:
                if ordered:
                    mark = '%d. ' % (start + idx)
                else:
                    mark = '• '
                self._ins(mark, [tg])
            else:
                self._ins('☑ ' if checked else '☐ ',
                          [self._tag(indent=indent, hang=hang, block=True, spacing=(1, 1),
                                     fg=self.th['checkbox'] if checked else self.th['muted'])])
                if checked:
                    inl = [('del', inl)]
            self._inlines(inl, [tg], indent, hang)
            self._ins('\n', [tg])
            for ch in children:
                self._block(ch, indent + hang, quote)

    def _code(self, lang, code, indent, quote=False, frame=None):
        """代码块：连续 code_bg 底色块；语言标签行下加分割线；语法高亮。"""
        bg = self.th['code_bg']
        outer, holder, inner, content = self._new_embed(
            indent, bg, bar_color=(self.th['quote_bar'] if quote else None), pad=(12, 8), frame=frame)
        inner.configure(font=self._font(code=True, offset=-1), spacing1=0, spacing3=0)
        for k in ('kw', 'str', 'num', 'com'):
            inner.tag_configure(k, foreground=self.app.tok_color(k, lang),
                                font=self._font(code=True, italic=k == 'com', offset=-1))
        if lang:
            head = tk.Frame(content, bg=bg, bd=0, highlightthickness=0)
            tk.Label(head, text=lang, bg=bg, fg=self.th['muted'], font=self._font(code=True, offset=-2),
                     bd=0, padx=0, pady=0).pack(side='left')
            tk.Frame(head, bg=self.th['border'], height=max(1, int(round(self.px))),
                     bd=0, highlightthickness=0).pack(side='left', fill='x', expand=True, padx=(int(8 * self.px), 0))
            head.pack(side='top', fill='x', before=inner, padx=(int(12 * self.px), int(12 * self.px)),
                      pady=(int(8 * self.px), 0))
            tk.Frame(content, bg=bg, height=int(6 * self.px), bd=0, highlightthickness=0).pack(
                side='top', fill='x', before=inner)
        body = code.rstrip('\n')
        parts = []
        for token, kind in highlight(body, lang):
            parts.extend((token, kind or ()))
            if len(parts) >= 1024:
                inner.insert('end', *parts)
                parts.clear()
        if parts:
            inner.insert('end', *parts)
        self._finish_embed(outer, holder, inner, content)
        if frame is None:
            self._ins('\n', [self._tag(indent=0, hang=0, block=True, spacing=(4, 6))])

    def _html_block(self, html, indent):
        """用嵌入的 WebView2 控件渲染 HTML 块（<details>/<summary>/表格等真实 HTML）。"""
        px, th = self.px, self.th
        avail = self._avail_px(indent)
        bg_ctx = getattr(self, 'bg_ctx', None) or th['bg']
        outer = tk.Frame(self.text, bg=bg_ctx, bd=0, highlightthickness=0)
        holder = tk.Frame(outer, bg=bg_ctx, bd=0, highlightthickness=0)
        holder.pack(fill='both', expand=True)
        tk.Frame(holder, bg=bg_ctx, width=int(indent * px), bd=0, highlightthickness=0).pack(side='left', fill='y')
        box = tk.Frame(holder, bg=th['bg'], bd=0, highlightthickness=0)
        box.pack(side='left', fill='both', expand=True)
        init_h = int(90 * px)
        outer.configure(width=avail, height=init_h)
        outer.pack_propagate(False)
        self.text.window_create('end', window=outer, padx=0, pady=int(3 * px))
        self._ins('\n', [self._tag(indent=0, hang=0, block=True, spacing=(4, 6))])

        frag = expand_html_block(html, self.base_dir, self.app)
        st = {'host': None}
        last = {'w': 0, 'h': 0}

        def apply_bounds():
            h = st.get('host')
            if h is None or not h.ready:
                return
            try:
                w = max(60, box.winfo_width())
                hh = max(20, box.winfo_height())
                if (w, hh) != (last['w'], last['h']):
                    last['w'], last['h'] = w, hh
                    h.set_bounds(0, 0, w, hh)
            except Exception:
                pass

        def on_ready(h):
            try:
                last['w'] = last['h'] = 0
                apply_bounds()
                h.set_visible(True)
                h.load_html(build_html_block_doc(frag, th, self._point_size()))
            except Exception:
                pass

        def on_msg(msg):
            try:
                if msg.startswith('h:'):
                    parts = msg[2:].split(':')
                    css_h = float(parts[0])
                    dpr = float(parts[1]) if len(parts) > 1 and parts[1] else px
                    hp = int(round(css_h * dpr)) + 2
                    hp = max(int(24 * px), min(hp, int(2400 * px)))
                    outer.configure(height=hp)
                    h = st.get('host')
                    if h is not None and h.ready:
                        w = max(60, box.winfo_width())
                        last['w'], last['h'] = w, hp
                        h.set_bounds(0, 0, w, hp)
                elif msg.startswith('pan:'):
                    self._touch_pan(max(-500, min(500, int(msg[4:]))), False)
                elif msg in ('zoom:+', 'zoom:-'):
                    self.app.zoom(1 if msg == 'zoom:+' else -1, self.workspace)
                elif msg.startswith('link:'):
                    self.app.on_link(msg[5:], self)
            except Exception:
                pass

        def on_box_cfg(e=None):
            apply_bounds()

        # 串行延迟创建：多个 HTML 块排队、逐帧创建，避免打开时同步创建全部 WebView2 控制器冻结 UI
        self._wv_pending = getattr(self, '_wv_pending', [])
        self._wv_pending.append((box, st, on_ready, on_msg, apply_bounds))
        if not getattr(self, '_wv_pump', False):
            self._wv_pump = True
            self._later('webview', 30, self._wv_create_next)

    def _wv_create_next(self):
        q = getattr(self, '_wv_pending', None)
        self._wv_pump = bool(q)
        if not q:
            return
        box, st, on_ready, on_msg, apply_bounds = q.pop(0)
        try:
            if not box.winfo_exists():
                return self._wv_continue(q)
            host = _wv2.WebView2Host(box.winfo_id(), self.app._wv_dir,
                                     on_ready=on_ready, on_message=on_msg,
                                     dispatch=lambda fn, args: self.app._native_events.append((fn, args)))
        except Exception:
            return self._wv_continue(q)
        st['host'] = host
        self._wv_hosts.append(host)
        try:
            box.bind('<Configure>', lambda e, fn=apply_bounds: fn())
        except Exception:
            pass
        deadline = time.monotonic() + 12
        def wait_for_host():
            if host not in self._wv_hosts:
                return
            if not host.ready and not host.failed and time.monotonic() < deadline:
                self._later('webview', 40, wait_for_host)
                return
            if not host.ready:
                host.close()
                self._wv_hosts.remove(host)
                self.app._wv_ok = False
                self.restore(self.top_fraction())
                self.render(self.blocks, self.base_dir)
                return
            self._wv_continue(q)
        self._later('webview', 40, wait_for_host)

    def _wv_continue(self, q):
        self._wv_pump = bool(q)
        if q:
            self._later('webview', 30, self._wv_create_next)

    def _table(self, b, indent, quote=False, frame=None):
        header, aligns, rows = b[1], b[2], b[3]
        ncol = max(len(header), *(len(r) for r in rows)) if rows else len(header)
        th, px = self.th, self.px
        holder = frame or tk.Frame(self.text, bg=th['bg'], bd=0, highlightthickness=0)
        if quote:
            bar = tk.Frame(holder, bg=th['quote_bar'], width=max(2, int(3 * px)), bd=0, highlightthickness=0)
            bar.pack_propagate(False)
            bar.pack(side='left', fill='y')
            indent -= 18
        tk.Frame(holder, bg=th['bg'], width=int(indent * px)).pack(side='left')
        tb = th.get('table_border') or th['border']
        f = tk.Frame(holder, bg=tb, bd=0, highlightthickness=1,
                     highlightbackground=tb, highlightcolor=tb)
        f.pack(side='left', fill='x', expand=True, pady=(int(4 * px), int(6 * px)), padx=0)
        for c in range(ncol):
            f.columnconfigure(c, weight=1)
        avail = max(240, (self.text.winfo_width() if self.text.winfo_width() > 1 else 900) - 2 * self.px_pad - indent * px)
        colw = max(80, int(avail / ncol) - 24)

        def cell(r, c, inl, head):
            txt = plain(inl)
            anchor = {'center': 'center', 'right': 'e'}.get(aligns[c] if c < len(aligns) else None, 'w')
            al = {'w': 'left', 'e': 'right', 'center': 'center'}[anchor]
            fnt = self._font(bold=head, offset=-1)
            lb = tk.Label(f, text=txt, bg=th['table_head'] if head else th['bg'], fg=th['fg'],
                          font=fnt, anchor=anchor, justify=al, wraplength=colw,
                          padx=int(9 * px), pady=int(5 * px), bd=0, highlightthickness=0)
            lb.grid(row=r, column=c, sticky='nsew',
                    padx=(0, 0 if c == ncol - 1 else 1), pady=(0, 0 if r == len(rows) else 1))
            self._bind_wheel(lb)

        for c in range(ncol):
            cell(0, c, header[c] if c < len(header) else [], True)
        for r, row in enumerate(rows, 1):
            for c in range(ncol):
                cell(r, c, row[c] if c < len(row) else [], False)
        self._bind_wheel(f)
        if frame is None:
            self._embed(holder)
            self._ins('\n', [self._tag(indent=0, hang=0, block=True, spacing=(4, 6))])

    def _embed(self, holder):
        """把 holder 嵌入 Text，使用其请求尺寸。"""
        self.text.window_create('end', window=holder, padx=0, pady=0, stretch=False)

    @staticmethod
    def _noop(e=None):
        return 'break'

    def _readonly(self, t):
        """保持 state=normal（嵌入窗口才能正确布局），但拦截所有会修改文本的按键；
        保留方向键/选择/Ctrl+C 复制，并提供右键菜单。"""
        t.takefocus = 0
        for seq in ('<Delete>', '<BackSpace>', '<<Paste>>', '<<Cut>>', '<<Clear>>',
                    '<Button-2>', '<Control-Button-1>'):
            t.bind(seq, self._noop)
        t.bind('<Key>', self._key_guard)
        # 快捷键先于 Text 默认按键处理，Ctrl+O 不会插入换行。
        ws = self.workspace
        for seq, command in ws.shortcuts.items():
            t.bind(seq, lambda e, cmd=command: ws.invoke(cmd))
        t.bind('<Control-c>', lambda e, w=t: self._copy_text(w))
        t.bind('<Control-C>', lambda e, w=t: self._copy_text(w))
        t.bind('<Button-3>', lambda e, w=t: self.app.show_viewer_menu(w, e, self))
        t.edit_modified(False)

    def _key_guard(self, e=None):
        ks = getattr(e, 'keysym', '')
        st = int(getattr(e, 'state', 0))
        if st & 0x4:            # Ctrl 组合：只放行复制/全选
            if ks.lower() in ('c', 'a'):
                return None
            return 'break'
        if ks in ('Left', 'Right', 'Up', 'Down', 'Home', 'End', 'Prior', 'Next', 'Tab',
                  'Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R',
                  'Escape', 'Caps_Lock'):
            return None
        return 'break'

    def _copy_text(self, t):
        try:
            sel = t.get('sel.first', 'sel.last')
        except Exception:
            return 'break'
        if sel:
            try:
                self.app.clipboard_clear()
                self.app.clipboard_append(sel)
            except Exception:
                pass
        return 'break'

    def _bind_wheel(self, w):
        self.app.bind_pan(w, self._owner._touch_pan)
        w.bind('<Button-1>', self._on_enter, add='+')
        w.bind('<MouseWheel>', self._on_wheel)
        w.bind('<Control-MouseWheel>', self._wheel_zoom)

    def _wheel_zoom(self, event):
        self.app.zoom(1 if event.delta > 0 else -1, self.workspace)
        return 'break'

    def _link_click_handler(self, url):
        need_ctrl = self.app.need_ctrl_click(url)
        def h(e=None):
            if e is None:
                return 'break'
            if not need_ctrl or (int(getattr(e, 'state', 0)) & 0x0004):
                self.app.on_link(url, self)
            return 'break'
        return h

    def _link_enter_handler(self, url):
        def h(e=None):
            try:
                self.text.configure(cursor='hand2')
            except Exception:
                pass
            self._show_tip(url, e)
        return h

    def _show_tip(self, url, e=None):
        try:
            tip = getattr(self, '_tip', None)
            if tip is None or not tip.winfo_exists():
                tip = tk.Toplevel(self)
                tip.overrideredirect(True)
                tip.attributes('-topmost', True)
                tb, tf = self.app.colors.get('tip_bg', '#ffffe1'), self.app.colors.get('tip_fg', '#1b1b1b')
                tip.configure(bg=tb)
                lbl = tk.Label(tip, text='', bg=tb, fg=tf, bd=1, relief='solid',
                               padx=6, pady=2, font=('Microsoft YaHei UI', 9))
                lbl.pack()
                tip._lbl = lbl
                self._tip = tip
            text = url
            if self.app.need_ctrl_click(url):
                text = url + T('\n按住 Ctrl 访问超链接')
            tb, tf = self.app.colors.get('tip_bg', '#ffffe1'), self.app.colors.get('tip_fg', '#1b1b1b')
            tip.configure(bg=tb)
            tip._lbl.configure(text=text, bg=tb, fg=tf)
            x = (getattr(e, 'x_root', None) or self.winfo_pointerx()) + 14
            y = (getattr(e, 'y_root', None) or self.winfo_pointery()) + 20
            tip.geometry('+%d+%d' % (x, y))
            tip.deiconify()
            tip.lift()
        except Exception:
            pass

    def _link_enter(self, e=None):
        try:
            self.text.configure(cursor='hand2')
        except Exception:
            pass

    def _link_leave(self, e=None):
        try:
            self.text.configure(cursor='arrow')
            tip = getattr(self, '_tip', None)
            if tip is not None and tip.winfo_exists():
                tip.withdraw()
        except Exception:
            pass

    def _on_enter(self, e=None):
        try:
            self.text.focus_set()
        except Exception:
            pass

    def _touch_pan(self, distance, begin):
        if not self.text.winfo_exists() or not self.text.winfo_ismapped():
            return
        self._pending_frac = self._pending_anchor = None
        self._wheel_acc = 0
        if distance:
            self.text.yview_scroll(distance, 'pixels')

    def _on_wheel(self, e=None):
        self._pending_frac = None
        self._pending_anchor = None
        if self._wheel_acc * e.delta > 0:
            self._wheel_acc = 0
        self._wheel_acc -= e.delta * self.px * 0.6
        if 'wheel' not in self._jobs:
            self._later('wheel', 8, self._scroll_frame)
        return 'break'

    def _scroll_frame(self):
        pixels = round(self._wheel_acc)
        if abs(pixels) > 10:
            pixels = round(pixels * .45)
        if pixels:
            self.text.yview_scroll(pixels, 'pixels')
            self._wheel_acc -= pixels
            if abs(self._wheel_acc) >= .5:
                self._later('wheel', 10, self._scroll_frame)

    # ----- 行内 -----
    def _inlines(self, inl, tags, indent=0, hang=0):
        for it in inl:
            k = it[0]
            if k in ('text', 'soft'):
                self._ins(it[1], tags)
            elif k == 'br':
                self._ins('\n', tags)
            elif k in ('strong', 'em', 'del'):
                last = tags[-1]
                bold, code = self._style_of(last)
                bold = bold or k == 'strong'
                ital = k == 'em'
                strike = k == 'del' or str(self.text.tag_cget(last, 'overstrike')) == '1'
                tg = self._tag(bold=bold, italic=ital, strike=strike, code=code, indent=indent, hang=hang,
                               fg=self.text.tag_cget(last, 'foreground') or None,
                               bg=self.text.tag_cget(last, 'background') or None)
                self._inlines(it[1], [tg], indent, hang)
            elif k == 'code':
                self._ins(it[1], [self._tag(code=True, indent=indent, hang=hang)])
            elif k == 'link':
                last = tags[-1]
                base = self._tag(indent=indent, hang=hang, fg=self.th['link'],
                                 bold=self._style_of(last)[0],
                                 bg=self.text.tag_cget(last, 'background') or None)
                tg = 'lk%d' % len(self._links)
                self._links.append(tg)
                # 共享排版标签，链接自身只承担下划线和事件。
                self.text.tag_configure(tg, underline=True)
                url = it[2]
                self._tag_commands.append(self.text.tag_bind(tg, '<Button-1>', self._link_click_handler(url)))
                self._tag_commands.append(self.text.tag_bind(tg, '<Enter>', self._link_enter_handler(url)))
                self._tag_commands.append(self.text.tag_bind(tg, '<Leave>', self._link_leave))
                self._inlines(it[1], [tg, base], indent, hang)
                self.text.tag_raise(tg)
            elif k == 'image':
                self._image(it[1], it[2], indent, hang)
        # 保持缩进：让末尾换行带块 tag
        return tags

    def _image(self, alt, src, indent, hang):
        """显示图片；不存在/无法解码时显示占位图标 + 文件名。"""
        path = self._resolve(src)
        photo = None
        if path and os.path.isfile(path):
            maxw = int(min(self.app.settings['image_width'],
                           max(200, (self.text.winfo_width() or 900) - 2 * self.px_pad - indent * self.px)) * self.px)
            try:
                if HAS_PIL:
                    im = Image.open(path)
                    if im.width > maxw:
                        im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
                    else:
                        sc = self.px
                        if sc != 1:
                            im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
                    photo = ImageTk.PhotoImage(im)
                elif path.lower().endswith(('.png', '.gif')):
                    photo = tk.PhotoImage(file=path)
            except Exception:
                photo = None
        if photo:
            self._images.append(photo)
            tg = self._tag(indent=indent, hang=hang)
            idx = self.text.index('end-1c')
            self.text.image_create('end', image=photo, padx=int(indent * self.px) + int(4 * self.px), pady=int(4 * self.px), name='img%d' % len(self._images))
            if path and os.path.isfile(path):
                itag = 'imglk%d' % len(self._images)
                self.text.tag_add(itag, idx)
                self._tag_commands.append(self.text.tag_bind(itag, '<Button-1>', lambda e, pp=path: self.app.open_path(pp)))
                self._tag_commands.append(self.text.tag_bind(itag, '<Enter>', self._link_enter))
                self._tag_commands.append(self.text.tag_bind(itag, '<Leave>', self._link_leave))
            self._ins('\n', [tg])
            if alt:
                self._ins(alt + '\n', [self._tag('muted', indent=indent, hang=hang)])
        else:
            # 占位图标：一个带边框的灰色方块 + "图片不存在" + 文件名
            holder = tk.Frame(self.text, bg=self.th['bg'], bd=0, highlightthickness=0)
            tk.Frame(holder, bg=self.th['bg'], width=int(indent * self.px)).pack(side='left')
            box = tk.Frame(holder, bg=self.th['code_bg'], bd=0, highlightthickness=1,
                           highlightbackground=self.th['border'], highlightcolor=self.th['border'])
            box.pack(side='left', padx=(0, 0), pady=int(4 * self.px))
            inner = tk.Frame(box, bg=self.th['code_bg'], bd=0, highlightthickness=0)
            inner.pack(padx=int(18 * self.px), pady=int(14 * self.px))
            icon = self._placeholder_icon()
            if icon:
                self._images.append(icon)
                tk.Label(inner, image=icon, bg=self.th['code_bg'], bd=0).pack()
            tk.Label(inner, text=T('图片不存在'), bg=self.th['code_bg'], fg=self.th['muted'],
                     font=(pick_font(self.app.settings['body_font']), max(8, self.app.settings['font_size'] - 1))).pack(pady=(4, 0))
            self._embed(holder)
            self._ins('\n', [self._tag(indent=0, hang=hang, block=True, spacing=(2, 0))])
            shown = alt or (os.path.basename(path) if path else src)
            self._ins(shown + '\n', [self._tag('muted', indent=indent, hang=hang, block=True, spacing=(0, 6))])

    def _placeholder_icon(self, px=None):
        """画一个 48x48 的"图片占位"图标（Pillow）"""
        if not HAS_PIL:
            return None
        px = px or int(48 * self.px)
        try:
            img = Image.new('RGBA', (px, px), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            g = self._hex(self.th['muted'])
            w = max(2, px // 16)
            d.rounded_rectangle((w, w, px - w, px - w), radius=px // 10, outline=g, width=w)
            # 山形 + 太阳
            d.polygon([(w * 2, px - w * 2), (px * 0.42, px * 0.40), (px * 0.58, px * 0.62), (px * 0.68, px * 0.52), (px - w * 2, px - w * 2)], fill=g)
            d.ellipse((px * 0.66, px * 0.20, px * 0.80, px * 0.34), fill=g)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    @staticmethod
    def _hex(c):
        c = c.lstrip('#')
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (255,)

    def _resolve(self, src):
        src = src.strip()
        if _is_url(src):
            return None
        p = unquote(src.split('#')[0].split('?')[0])
        if not os.path.isabs(p):
            p = os.path.join(self.base_dir, p)
        return os.path.normpath(p)

    # ----- 对外 -----
    def jump_anchor(self, name):
        if getattr(self, '_load', None) or getattr(self, '_render_iter', None) is not None:
            self._pending_anchor = name
            return True
        self._pending_frac = None
        self._wheel_acc = 0
        tg = self._anchors.get(unquote(name).lower().strip())
        if tg:
            try:
                self.text.see('%s.first' % tg)
                return True
            except Exception:
                pass
        return False

    def top_fraction(self):
        return self._pending_frac if self._pending_frac is not None else self.text.yview()[0]

    def restore(self, frac):
        try:
            self._pending_frac = float(frac)
        except Exception:
            self._pending_frac = None
        self._later('position', 0, self._apply_pending)

    def _apply_pending(self):
        if self._rendering or not self._has_content:
            return
        f = getattr(self, '_pending_frac', None)
        if f is None:
            return
        self._pending_frac = None
        try:
            if f:
                self.text.tk.call(self.text, 'count', '-update', '-ypixels', '1.0', 'end')
            self.text.yview_moveto(f)
        except Exception:
            pass

# ==================== 应用主类 ====================
ICON_OPEN = 0xE8E5     # 文件夹
ICON_EDIT = 0xE70F     # 编辑
ICON_SETTINGS = 0xE713
ICON_INFO = 0xE946
ICON_ZOOM_IN = 0xE8A3
ICON_ZOOM_OUT = 0xE71F
ICON_HIDE = 0xE70E
ICON_SHOW = 0xE70D
ICON_REFRESH = 0xE72C
ICON_HISTORY = 0xE81C
ICON_OUTLINE = 0xE8FD
ICON_PRINT = 0xE749


class Workspace(tk.Frame):
    """一个窗口内的标签栏 + 内容区 + 状态栏；主窗口与分离窗口共用。"""
    def __init__(self, master, app):
        super().__init__(master, bg=app.colors['winbg'])
        self.app = app
        self.tabs = []       # [{title, path, widget, view}]
        self.items = []
        self.active = None
        self._drag = None
        th = app.colors
        self.tabbar = tk.Frame(self, bg=th['winbg'])
        self.tabbar.pack(fill='x')
        self.tab_strip = tk.Frame(self.tabbar, bg=th['winbg'])
        self.tab_strip.pack(side='left', fill='x', expand=True)
        self.tab_line = tk.Frame(self, bg=th['border'], height=1)
        self.tab_line.pack(fill='x')
        self.body = tk.Frame(self, bg=th['bg'])
        self.body.pack(fill='both', expand=True)
        self.zoom_delta = 0
        self.zoom_target = 0
        self.zoom_job = None
        self.outline_visible = bool(app.settings.get('outline_visible', True))
        fam = pick_font(app.settings['body_font'])
        self.outline_panel = tk.Frame(self.body, bg=th['listbg'], width=220, bd=0, highlightthickness=0)
        self.outline_panel.pack_propagate(False)
        self.outline_head = tk.Frame(self.outline_panel, bg=th['listbg'])
        self.outline_head.pack(fill='x')
        self.outline_title = tk.Label(self.outline_head, text=T('标题索引'), bg=th['listbg'], fg=th['muted'],
                                      font=(fam, 9), anchor='w')
        self.outline_title.pack(side='left', padx=(8, 0), pady=4)
        self.outline_close = tk.Label(self.outline_head, text='✕', bg=th['listbg'], fg=th['muted'],
                                      cursor='hand2', font=(fam, 8))
        self.outline_close.pack(side='right', padx=6)
        self.outline_close.bind('<Button-1>', lambda e: self.app.set_outline_visible(False, self))
        self.outline_head_line = tk.Frame(self.outline_panel, bg=th['border'], height=1)
        self.outline_head_line.pack(fill='x')
        self.outline_lb = tk.Listbox(self.outline_panel, bd=0, highlightthickness=0, activestyle='none',
                                     exportselection=False, bg=th['listbg'], fg=th['fg'],
                                     selectbackground=th['sel'], selectforeground=th['fg'],
                                     font=(fam, 9), cursor='hand2')
        self.outline_scroll = ttk.Scrollbar(self.outline_panel, orient='vertical',
                                            command=self.outline_lb.yview)
        self.outline_scroll.pack(side='right', fill='y')
        self.outline_lb.configure(yscrollcommand=self.outline_scroll.set)
        self.outline_lb.pack(side='left', fill='both', expand=True, padx=2, pady=2)
        self._outline_delta = 0
        self._pan_pixels = 0
        self.app.bind_pan(self.outline_lb, self._pan_outline)
        self.outline_lb.bind('<ButtonRelease-1>', self._outline_on_click)
        self.outline_lb.bind('<MouseWheel>', self._outline_wheel)
        self._outline_items = []
        self.outline_sep = tk.Frame(self.body, bg=th['border'], width=6, cursor='sb_h_double_arrow')
        self.outline_sep.bind('<ButtonPress-1>', self._start_outline_drag)
        self.outline_sep.bind('<B1-Motion>', self._drag_outline)
        self.outline_sep.bind('<Double-Button-1>', self._reset_outline_width)
        self.body.bind('<Configure>', self._fit_outline)
        self._outline_width = app.settings.get('outline_width', 220)
        if not isinstance(self._outline_width, int):
            self._outline_width = 220
        self.page_area = tk.Frame(self.body, bg=th['bg'])
        self.page_area.pack(side='left', fill='both', expand=True)
        self._apply_outline_vis()
        self.statusbar = tk.Frame(self, bg=th['winbg'])
        self.statusbar.pack(fill='x')
        self.status_path = ttk.Label(self.statusbar, text='', style='Status.TLabel', anchor='w')
        self.status_path.pack(side='left')
        self.status_label = ttk.Label(self.statusbar, text='', style='Status.TLabel')
        self.status_label.pack(side='right')

    # ----- 标签管理 -----
    def add_tab(self, widget, title, path=None, view=None):
        entry = {'title': title, 'path': path, 'widget': widget, 'view': view}
        self.tabs.append(entry)
        self._rebuild()
        self.select(entry)
        return entry

    def select(self, entry):
        if entry not in self.tabs:
            return
        try:
            if self.active is not None and self.active is not entry:
                self.app.remember_view(self.active.get('view'))
        except Exception:
            pass
        for e in self.tabs:
            if e is not entry:
                try:
                    e['widget'].pack_forget()
                except Exception:
                    pass
        try:
            entry['widget'].pack(fill='both', expand=True)
        except Exception:
            pass
        self.active = entry
        if entry.get('view') and self.app.ws is self:
            entry['view'].text.focus_set()
        self._style_items()
        self.app.on_workspace_changed(self)

    def close_entry(self, entry):
        if entry is None or entry not in self.tabs:
            return
        try:
            self.app.remember_view(entry.get('view'))
        except Exception:
            pass
        idx = self.tabs.index(entry)
        self.tabs.remove(entry)
        try:
            entry['widget'].destroy()
        except Exception:
            pass
        if self.active is entry:
            self.active = None
        self._rebuild()
        if self.tabs:
            self.select(self.tabs[min(idx, len(self.tabs) - 1)])
        else:
            self.update_status(None)
            self.refresh_outline()

    # ----- 标题索引（大纲）-----
    def set_outline_visible(self, visible):
        self.outline_visible = bool(visible)
        self._apply_outline_vis()

    def _fit_outline(self, event=None):
        limit = max(120, self.body.winfo_width() - 286)
        width = min(limit, max(120, self._outline_width))
        if width != self.outline_panel.winfo_reqwidth():
            self.outline_panel.configure(width=width)

    def _start_outline_drag(self, event):
        self._drag_offset = event.x_root - self.outline_panel.winfo_width()

    def _drag_outline(self, event):
        width = event.x_root - self._drag_offset
        self._outline_width = max(120, min(width, self.body.winfo_width() - 286))
        self.app.settings['outline_width'] = self._outline_width
        self._fit_outline()

    def _reset_outline_width(self, event):
        self._outline_width = self.app.settings['outline_width'] = 220
        self._drag_offset = event.x_root - 220
        self._fit_outline()

    def _apply_outline_vis(self):
        try:
            if self.outline_visible:
                if not self.outline_panel.winfo_ismapped():
                    self.outline_panel.pack(side='left', fill='y', before=self.page_area)
                    self.outline_sep.pack(side='left', fill='y', before=self.page_area)
            else:
                self.outline_panel.pack_forget()
                self.outline_sep.pack_forget()
        except Exception:
            pass

    def refresh_outline(self, view=None):
        try:
            if view is None and self.active is not None:
                view = self.active.get('view')
            items = list(getattr(view, 'outline', []) or []) if view is not None else []
            if items == self._outline_items and view is getattr(self, '_outline_view', None):
                return
            self._outline_view = view
            self._outline_items = items
            self.outline_lb.delete(0, 'end')
            if items:
                self.outline_lb.insert('end', *('  ' * max(0, min(6, lvl - 1)) + text
                                                for lvl, text, _ in items))
        except Exception:
            pass

    def _outline_on_click(self, e=None):
        try:
            sel = self.outline_lb.curselection()
            if not sel:
                return
            idx = sel[0]
            if idx >= len(self._outline_items):
                return
            v = self.active.get('view') if self.active else None
            if v is None:
                return
            v.jump_anchor(self._outline_items[idx][2])
        except Exception:
            pass

    def _pan_outline(self, distance, begin):
        lb = self.outline_lb
        if not lb.winfo_exists() or not lb.winfo_ismapped() or not lb.size():
            return
        if begin:
            self._pan_pixels = 0
        box = lb.bbox(lb.nearest(0))
        if box:
            self._pan_pixels += distance
            height = max(1, box[3] + 1)
            lines = int(self._pan_pixels / height)
            if lines:
                self._pan_pixels -= lines * height
                lb.yview_scroll(lines, 'units')

    def _outline_wheel(self, event):
        self._outline_delta += event.delta
        lines = int(self._outline_delta / 40)
        if lines:
            self._outline_delta -= lines * 40
            self.outline_lb.yview_scroll(-lines, 'units')
        return 'break'

    def cycle(self, d):
        if len(self.tabs) > 1 and self.active in self.tabs:
            i = (self.tabs.index(self.active) + d) % len(self.tabs)
            self.select(self.tabs[i])

    def doc_views(self):
        return [e['view'] for e in self.tabs if e.get('view') is not None]

    def update_status(self, view):
        try:
            if view is None:
                self.status_path.configure(text='')
                self.status_label.configure(text='')
            else:
                self.status_path.configure(text=view.path)
                self.status_label.configure(text=T('%d 行  |  UTF-8') % getattr(view, 'line_count', 0))
        except Exception:
            pass

    def on_language_changed(self):
        try:
            self.outline_title.configure(text=T('标题索引'))
            for e in self.tabs:
                if e.get('view') is None and e.get('path') is None:
                    e['title'] = T('欢迎使用')
            self._rebuild()
            if self.active is not None and self.active.get('view') is not None:
                self.update_status(self.active.get('view'))
            else:
                self.update_status(None)
        except Exception:
            pass

    def refresh_theme(self):
        th = self.app.colors
        self.configure(bg=th['winbg'])
        self.tabbar.configure(bg=th['winbg'])
        self.tab_strip.configure(bg=th['winbg'])
        self.tab_line.configure(bg=th['border'])
        self.body.configure(bg=th['bg'])
        self.page_area.configure(bg=th['bg'])
        fam = pick_font(self.app.settings['body_font'])
        for w in (self.outline_panel, self.outline_head):
            w.configure(bg=th['listbg'])
        self.outline_title.configure(bg=th['listbg'], fg=th['muted'], font=(fam, 9))
        self.outline_close.configure(bg=th['listbg'], fg=th['muted'], font=(fam, 8))
        self.outline_head_line.configure(bg=th['border'])
        self.outline_lb.configure(bg=th['listbg'], fg=th['fg'], selectbackground=th['sel'],
                                  selectforeground=th['fg'], font=(fam, 9))
        self.outline_sep.configure(bg=th['border'])
        self.statusbar.configure(bg=th['winbg'])
        self.status_path.configure(style='Status.TLabel')
        self.status_label.configure(style='Status.TLabel')
        try:
            top = self.winfo_toplevel()
            top.configure(bg=th['winbg'])
            if top is not self.app:
                dark_titlebar(top, self.app.is_dark)
        except Exception:
            pass
        self._rebuild()

    # ----- 标签栏绘制 -----
    def _rebuild(self):
        for it in self.items:
            try:
                it.destroy()
            except Exception:
                pass
        self.items = []
        th = self.app.colors
        self.tab_strip.configure(bg=th['winbg'])
        fam = pick_font(self.app.settings['body_font'])
        for entry in self.tabs:
            item = tk.Frame(self.tab_strip, bg=th['winbg'], cursor='hand2')
            lbl = tk.Label(item, text='  %s  ' % entry['title'], bg=th['winbg'], fg=th['muted'],
                           font=(fam, 9), padx=2, pady=5)
            lbl.pack(side='left')
            closable = True
            x = tk.Label(item, text='✕', bg=th['winbg'], fg=th['muted'],
                         font=(fam, 9), padx=6, pady=5, cursor='hand2')
            x.pack(side='left')
            item.pack(side='left', padx=1, pady=(4, 0))
            for w in (item, lbl):
                w.bind('<Button-1>', lambda e, en=entry: self._tab_press(e, en))
                w.bind('<B1-Motion>', self._tab_motion)
                w.bind('<ButtonRelease-1>', self._tab_release)
                w.bind('<Button-3>', lambda e, en=entry: self._tab_menu(e, en))
                w.bind('<Button-2>', lambda e, en=entry: self._close_entry(en))
            x.bind('<Button-1>', lambda e, en=entry: self._close_entry(en))
            x.bind('<Button-3>', lambda e, en=entry: self._tab_menu(e, en))
            self.items.append(item)
        self._style_items()

    def _style_items(self):
        th = self.app.colors
        for entry, item in zip(self.tabs, self.items):
            sel = entry is self.active
            bg = th['tab_sel'] if sel else th['winbg']
            fg = th['fg'] if sel else th['muted']
            item.configure(bg=bg)
            for c in item.winfo_children():
                c.configure(bg=bg, fg=fg)

    def _apply_order(self):
        for it in self.items:
            it.pack_forget()
        for it in self.items:
            it.pack(side='left', padx=1, pady=(4, 0))

    def _close_entry(self, entry):
        self.app.close_entry_in(self, entry)
        return 'break'

    # ----- 拖拽 / 分离 -----
    def _tab_press(self, e, entry):
        self.app.activate(self)
        self.select(entry)
        self._drag = {'entry': entry, 'sx': e.x_root, 'sy': e.y_root, 'moved': False, 'detach': False}
        return 'break'

    def _tab_motion(self, e):
        d = self._drag
        if not d:
            return
        if not d['moved'] and abs(e.x_root - d['sx']) < 8 and abs(e.y_root - d['sy']) < 8:
            return
        d['moved'] = True
        bar = self.tabbar
        bx, by, bw, bh = bar.winfo_rootx(), bar.winfo_rooty(), bar.winfo_width(), bar.winfo_height()
        inside = (bx <= e.x_root <= bx + bw) and (by - 8 <= e.y_root <= by + bh + 8)
        d['detach'] = not inside
        # 拖到其它窗口（如分离窗口拖回主窗口）
        target = None
        if d['detach'] and d.get('entry', {}).get('view') is not None:
            target = self.app.find_drop_workspace(e.x_root, e.y_root, exclude=self)
        d['target'] = target
        try:
            self.winfo_toplevel().configure(cursor=('hand2' if (d['detach'] and target) else ('fleur' if d['detach'] else 'hand2')))
        except Exception:
            pass
        if target is not None:
            try:
                self.app.highlight_drop_workspace(target)
            except Exception:
                pass
            return
        try:
            self.app.highlight_drop_workspace(None)
        except Exception:
            pass
        if inside:
            self._reorder_to(e.x_root)

    def _reorder_to(self, x_root):
        d = self._drag
        if not d or not self.tabs:
            return
        x = x_root - self.tab_strip.winfo_rootx()
        target = len(self.tabs) - 1
        for i, it in enumerate(self.items):
            if x < it.winfo_x() + it.winfo_width() / 2.0:
                target = i
                break
        cur = self.tabs.index(d['entry'])
        if target != cur:
            self.tabs.insert(target, self.tabs.pop(cur))
            self.items.insert(target, self.items.pop(cur))
            self._apply_order()

    def _tab_release(self, e):
        d = self._drag
        self._drag = None
        try:
            self.winfo_toplevel().configure(cursor='')
        except Exception:
            pass
        if not d:
            return
        try:
            self.app.highlight_drop_workspace(None)
        except Exception:
            pass
        if d['moved'] and d['detach']:
            target = self.app.find_drop_workspace(e.x_root, e.y_root, exclude=self)
            if target is not None:
                self.app.move_entry_to(self, d['entry'], target)
            else:
                self.app.detach_entry(self, d['entry'])
        return 'break'

    def _tab_menu(self, e, entry):
        th = self.app.colors
        m = tk.Menu(self, tearoff=0, bg=th['fieldbg'], fg=th['fg'], activebackground=th['sel'],
                    activeforeground=th['fg'], bd=1, relief='solid',
                    font=(pick_font(self.app.settings['body_font']), 9))
        has_doc = entry.get('view') is not None
        m.add_command(label=T('关闭'), command=lambda: self.app.close_entry_in(self, entry))
        m.add_command(label=T('关闭其他'), command=lambda: self.app.close_others_in(self, entry))
        m.add_command(label=T('全部关闭'), command=lambda: self.app.close_all_in(self))
        m.add_separator()
        m.add_command(label=T('分离到新窗口'), command=lambda: self.app.detach_entry(self, entry),
                      state=('normal' if has_doc else 'disabled'))
        targets = [ws for ws in self.app._workspaces if ws is not self]
        if targets:
            move = tk.Menu(m, tearoff=0)
            merge = tk.Menu(m, tearoff=0)
            for i, ws in enumerate(targets, 1):
                title = '%d. %s' % (i, ws.winfo_toplevel().title())
                move.add_command(label=title, command=lambda dst=ws: self.app.move_entry_to(self, entry, dst))
                merge.add_command(label=title, command=lambda dst=ws: self.app.merge_windows(self, dst))
            m.add_cascade(label=T('移动标签到窗口'), menu=move, state='normal' if has_doc else 'disabled')
            m.add_cascade(label=T('合并窗口到'), menu=merge)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            try:
                m.grab_release()
            except Exception:
                pass
        return 'break'


class WindowToolbar:
    def __init__(self, ws):
        self.ws = ws
        self.top = ws.winfo_toplevel()
        self.app = ws.app
        self.toolbar_hidden = False
        self._build_toolbar()

    def destroy(self):
        for tip in self._tooltips:
            tip.destroy()
        self.show_tb_btn.destroy()
        self.toolbar.destroy()

    def rebuild(self):
        self.destroy()
        self._build_toolbar()
        if self.toolbar_hidden:
            self.hide_toolbar()

    # ---------- 工具栏 ----------
    def _rebuild_icons(self):
        if HAS_PIL:
            try:
                self._icons = {n: load_icon(g, self.app.colors['icon']) for n, g in
                               (('open', ICON_OPEN), ('edit', ICON_EDIT), ('settings', ICON_SETTINGS),
                                ('info', ICON_INFO), ('zoom_in', ICON_ZOOM_IN), ('zoom_out', ICON_ZOOM_OUT),
                                ('hide', ICON_HIDE), ('show', ICON_SHOW),
                                ('refresh', ICON_REFRESH), ('history', ICON_HISTORY),
                                ('outline', ICON_OUTLINE), ('print', ICON_PRINT))}
            except Exception:
                self._icons = {}
        else:
            self._icons = {}

    def _build_toolbar(self):
        self.toolbar = tk.Frame(self.top, bg=self.app.colors['winbg'], height=40)
        self.toolbar.grid(row=0, column=0, sticky='ew')
        self.toolbar.grid_propagate(False)
        self._tooltips = []
        self._icons = {}
        self._rebuild_icons()
        self._first_left = True
        self.open_btn = self._icon_button(self.app.open_file, T('打开文件 (Ctrl+O)'), 'open', T('打开'), 'left')
        self.edit_btn = self._icon_button(self.app.open_in_editor, T('在编辑器中打开'), 'edit', T('编辑'), 'left')
        self.refresh_btn = self._icon_button(lambda: self.app.reload(force=True), T('刷新 (F5)'), 'refresh', T('刷新'), 'left')
        self.history_btn = self._icon_button(self.app.show_history_menu, T('打开历史记录'), 'history', T('历史'), 'left')
        self.outline_btn = self._icon_button(self.app.toggle_outline, T('显示/隐藏标题索引'), 'outline', T('索引'), 'left')
        self.print_btn = self._icon_button(lambda: self.app.print_document(), T('打印 (Ctrl+P)'), 'print', T('打印'), 'left')
        self._tool_button(T('设置'), self.app.show_settings, T('设置'), 'settings')
        self._tool_button(T('关于'), self.app.show_about, T('关于'), 'info')
        # 右侧：隐藏 + 缩放（紧挨在一起）
        self._icon_button(self.hide_toolbar, T('隐藏工具栏'), 'hide', T('隐藏'), 'right')
        self._icon_button(lambda: self.app.zoom(-1), T('缩小字号 (Ctrl+-)'), 'zoom_out', T('缩小'), 'right')
        self._icon_button(lambda: self.app.zoom(1), T('放大字号 (Ctrl++)'), 'zoom_in', T('放大'), 'right')
        self.show_tb_btn = self._make_icon_widget(self.top, self.show_toolbar, 'show', T('显示'),
                                                  active_style=True)
        self._tooltips.append(self._tooltip(self.show_tb_btn, T('显示工具栏')))

    def _make_icon_widget(self, parent, cmd, icon_name, fallback, size=32, active_style=False):
        th = self.app.colors
        bg = th['btnbg'] if active_style else th['winbg']
        f = tk.Frame(parent, width=size, height=size, bg=bg, cursor='hand2', bd=0, highlightthickness=0)
        f.pack_propagate(False)
        img = self._icons.get(icon_name) if self._icons else None
        lbl = tk.Label(f, image=(img or ''), text=('' if img else fallback), bg=bg, fg=th['fg'],
                       bd=0, compound='center', font=(pick_font(self.app.settings['body_font']), 8))
        lbl.place(relx=0.5, rely=0.5, anchor='center')

        def base_bg():
            c = self.app.colors
            return c['btnbg'] if active_style else c['winbg']

        def on_enter(e=None):
            c = self.app.colors
            f.configure(bg=c['hover'])
            lbl.configure(bg=c['hover'])
        def on_leave(e=None):
            b = base_bg()
            f.configure(bg=b)
            lbl.configure(bg=b)
        def on_click(e=None):
            self.app.activate(self.ws)
            cmd()
            return 'break'
        for w in (f, lbl):
            w.bind('<Enter>', on_enter)
            w.bind('<Leave>', on_leave)
            w.bind('<Button-1>', on_click)
        f._lbl = lbl
        f._icon_name = icon_name
        f._fallback = fallback
        f._active_style = active_style
        f._base_bg = bg
        return f

    def _icon_button(self, cmd, tip, icon_name, fallback, side='left'):
        f = self._make_icon_widget(self.toolbar, cmd, icon_name, fallback, size=32, active_style=False)
        if side == 'left':
            if self._first_left:
                f.pack(side='left', padx=(8, 0), pady=4)
                self._first_left = False
            else:
                f.pack(side='left', padx=0, pady=4)
        else:
            f.pack(side='right', padx=0, pady=4)
        self._tooltips.append(self._tooltip(f, tip))
        return f

    def _tool_button(self, text, cmd, tip, icon_name=None, side='left'):
        return self._icon_button(cmd, tip, icon_name or text, text, side)

    def _tooltip(self, widget, text):
        th = self.app.colors
        tip = tk.Toplevel(self.top, bg=th['border'])
        tip.withdraw()
        tip.overrideredirect(True)
        tip.attributes('-topmost', True)
        lbl = tk.Label(tip, text=text, bg=th['tip_bg'], fg=th['tip_fg'],
                       font=(pick_font(self.app.settings['body_font']), 9), padx=8, pady=4)
        lbl.pack()

        def show(e):
            try:
                if not widget.winfo_exists():
                    return
                tip.deiconify()
                tip.geometry('+%d+%d' % (widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height() + 4))
            except Exception:
                pass
        widget.bind('<Enter>', show, add='+')
        widget.bind('<Leave>', lambda e: tip.withdraw(), add='+')
        tip._lbl = lbl
        return tip

    def hide_toolbar(self):
        try:
            self.toolbar.grid_remove()
        except Exception:
            pass
        self.toolbar_hidden = True
        try:
            self.show_tb_btn.place(relx=1.0, x=-4, y=4, anchor='ne')
            self.show_tb_btn.lift()
        except Exception:
            pass

    def show_toolbar(self):
        try:
            self.show_tb_btn.place_forget()
        except Exception:
            pass
        try:
            self.toolbar.grid()
            self.toolbar.lift()
        except Exception:
            pass
        self.toolbar_hidden = False

    def toggle_toolbar(self):
        if getattr(self, 'toolbar_hidden', False):
            self.show_toolbar()
        else:
            self.hide_toolbar()

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        i18n.set_lang(self.settings.get('lang', 'zh'))
        load_highlight_cfg()
        self.callouts = load_callouts()
        self._workspaces = []
        self._hl_ws = None
        self._closing = False
        # Tk 和 WebView2 的对象只能在 UI 线程释放。Python 的循环回收
        # 可能由任意分配对象的线程触发，尤其是后台解析大量行内标记时。
        self._manage_gc = gc.isenabled()
        if self._manage_gc:
            gc.disable()
            self._gc_round = 0
            self._gc_job = self.after(750, self._collect_ui_cycles)
        self._reader = ThreadPoolExecutor(max_workers=2, thread_name_prefix='md-reader')
        try:
            self._wv_ok = bool(_wv2 is not None and _wv2.available())
        except Exception:
            self._wv_ok = False
        self._wv_dir = os.path.join(APP_DIR, 'WebView2')
        self._pan_events = {}
        self._native_events = []
        self._native_job = self.after(12, self._dispatch_native)

        self.title(APP_NAME)
        self.minsize(560, 400)
        self.option_add('*Font', ('Microsoft YaHei UI', 10))
        try:
            ic = make_app_icon()
            if ic:
                self.iconphoto(True, ic)
        except Exception:
            pass
        try:
            if self.settings['geometry']:
                self.geometry(self.settings['geometry'])
        except Exception:
            pass

        self._setup_style()
        self.apply_theme()
        self._build_body()
        self._startup_job = self.after(80, self._startup)

    # ---------- 启动 ----------
    def _collect_ui_cycles(self):
        self._gc_round += 1
        if self._gc_round % 60 == 0:
            gc.collect(2)
        elif self._gc_round % 8 == 0:
            gc.collect(1)
        elif gc.get_count()[0] >= gc.get_threshold()[0]:
            gc.collect(0)
        self._gc_job = self.after(750, self._collect_ui_cycles)

    def destroy(self):
        self.after_cancel(self._startup_job)
        self.after_cancel(self._native_job)
        for ws in self._workspaces:
            if ws.zoom_job:
                self.after_cancel(ws.zoom_job)
        if getattr(self, '_inbox', None):
            self.after_cancel(self._inbox_job)
            self._inbox.close()
        if self._manage_gc:
            self.after_cancel(self._gc_job)
        self._reader.shutdown(wait=True, cancel_futures=True)
        try:
            super().destroy()
        finally:
            if self._manage_gc:
                gc.collect()
                gc.enable()

    def activate(self, ws):
        if ws in self._workspaces:
            self.ws = ws

    def bind_pan(self, widget, callback):
        if sys.platform != 'win32':
            return
        from windows_drop import accept_pan, remove_pan

        def enqueue(distance, begin):
            # 多个原生移动消息合并为一帧，不在系统回调中调用 Tcl。
            total, reset = self._pan_events.get(callback, (0, False))
            self._pan_events[callback] = (distance if begin else total + distance, reset or begin)

        hwnd = widget.winfo_id()
        accept_pan(hwnd, enqueue)
        widget.bind('<Destroy>', lambda e: remove_pan(hwnd), add='+')

    def _dispatch_native(self):
        # 在 Tk 事件循环处理原生消息，避免在系统回调里打开文件或销毁窗口。
        self._native_job = self.after(12, self._dispatch_native)
        if self._pan_events:
            pans, self._pan_events = self._pan_events, {}
            for callback, (distance, begin) in pans.items():
                callback(distance, begin)
        events, self._native_events = self._native_events, []
        for callback, args in events:
            callback(*args)

    def _open_dropped(self, ws, paths):
        if ws not in self._workspaces:
            return
        for path in paths:
            if path.lower().endswith(MD_EXTENSIONS) and os.path.isfile(path):
                self.activate(ws)
                self.open_file(path)

    def _setup_window(self, ws):
        top = ws.winfo_toplevel()
        top.rowconfigure(1, weight=1)
        top.columnconfigure(0, weight=1)
        ws.grid(row=1, column=0, sticky='nsew')
        ws.tools = WindowToolbar(ws)
        if sys.platform == 'win32':
            from windows_drop import accept_files
            def dropped(paths):
                self._native_events.append((self._open_dropped, (ws, paths)))
            def mapped(event):
                if event.widget is top:
                    accept_files(top.winfo_id(), dropped)
            top.bind('<Map>', mapped, add='+')
        top.protocol('WM_DELETE_WINDOW', lambda: self._destroy_workspace(ws))
        top.bind('<FocusIn>', lambda e: self.activate(ws))
        top.bind('<Activate>', lambda e: self.activate(ws))

        def invoke(command):
            self.activate(ws)
            command()
            return 'break'

        ws.invoke = invoke
        ws.shortcuts = {
            '<Control-o>': self.open_file, '<Control-O>': self.open_file,
            '<Control-p>': self.print_document, '<Control-P>': self.print_document,
            '<Control-w>': self.close_tab, '<Control-Tab>': lambda: self.cycle_tab(1),
            '<Control-Shift-Tab>': lambda: self.cycle_tab(-1),
            '<Control-equal>': lambda: self.zoom(1), '<Control-plus>': lambda: self.zoom(1),
            '<Control-minus>': lambda: self.zoom(-1), '<Control-0>': lambda: self.zoom(0),
            '<F5>': self.reload, '<F1>': self.show_about,
        }
        for seq, command in ws.shortcuts.items():
            top.bind(seq, lambda e, cmd=command: invoke(cmd))
        self.activate(ws)

    def receive_files(self, inbox):
        self._inbox = inbox
        self._inbox_job = self.after(180, self.receive_files, inbox)
        for paths in inbox.collect():
            target = self.ws
            for path in paths:
                if os.path.isfile(path):
                    self.activate(target)
                    self.open_file(path)
            top = self.ws.winfo_toplevel()
            top.deiconify()
            top.lift()
            top.focus_force()

    def _startup(self):
        self.report_callback_exception = self._on_error
        for a in sys.argv[1:]:
            if os.path.isfile(a):
                self.open_file(a)

    def _on_error(self, exc, cb, tb):
        import traceback
        txt = ''.join(traceback.format_exception(exc, cb, tb))
        print(txt, file=sys.stderr, flush=True)
        try:
            with open(os.path.join(app_base_dir(), 'error.log'), 'a', encoding='utf-8') as f:
                f.write(time.strftime('%Y-%m-%d %H:%M:%S\n') + txt + '\n')
        except Exception:
            pass
        messagebox.showerror(APP_NAME + T(' - 发生错误'), txt, parent=self)

    # ---------- 样式 / 主题 ----------
    def _setup_style(self):
        style = ttk.Style(self)
        style.theme_use('clam')

    def apply_theme(self, mode=None):
        s = self.settings
        if mode:
            s['theme_mode'] = mode
        mode = s.get('theme_mode') or s.get('theme') or 'system'
        dark = (mode == 'dark') or (mode == 'system' and system_is_dark())
        self.is_dark = dark
        key = 'dark' if dark else 'light'
        base = base_colors_for(mode, s.get('theme_name') or '')
        for k, v in (s.get('custom_colors') or {}).items():     # 旧格式兼容
            if isinstance(v, str) and k in base:
                base[k] = v
        prof = (s.get('theme_profiles') or {}).get(key) or {}
        for k, v in prof.items():
            if k in base and isinstance(v, str) and v.startswith('#'):
                base[k] = v
        base['tip_fg'] = contrast_color(base.get('tip_bg', '#ffffe1'))
        for k in ('body_font', 'code_font', 'font_size'):
            if prof.get(k):
                s[k] = prof[k]
        self.colors = base
        self._restyle()

    # ---------- 配置访问 ----------
    def callout_style(self, ctype):
        c = (self.callouts.get(ctype) or {})
        d = DEFAULT_CALLOUTS.get(ctype) or {'fg': self.colors['fg'], 'bg': self.colors['quote_bg'], 'bar': self.colors['quote_bar']}
        fg = c.get('fg') or d['fg']
        return {'fg': fg, 'bg': c.get('bg') or d['bg'], 'bar': c.get('bar') or fg,
                'name': (c.get('name') or d.get('name') or '')}

    def tok_color(self, k, lang=''):
        colors = lang_colors(lang)
        return colors.get(k) or self.colors['tok_' + k]

    def webview_available(self):
        return bool(getattr(self, '_wv_ok', False) and self.settings.get('html_webview', False))

    def need_ctrl_click(self, url):
        return (not url.startswith('#')) and bool(self.settings.get('ctrl_click', True))

    def open_path(self, path):
        if path.lower().endswith(MD_EXTENSIONS):
            self.open_file(path)
        else:
            try:
                os.startfile(path)
            except Exception as ex:
                messagebox.showerror(APP_NAME, T('无法打开文件：\n%s\n%s') % (path, ex), parent=self)

    def _restyle(self):
        th, s, style = self.colors, self.settings, ttk.Style(self)
        self.configure(bg=th['winbg'])
        style.configure('.', font=(s['body_font'], 10), background=th['winbg'], foreground=th['fg'],
                        fieldbackground=th['fieldbg'], troughcolor=th['bg'],
                        selectbackground=th['sel'], selectforeground=th['fg'],
                        bordercolor=th['border'], lightcolor=th['winbg'], darkcolor=th['border'])
        self.option_add('*TCombobox*Listbox.background', th['fieldbg'])
        self.option_add('*TCombobox*Listbox.foreground', th['fg'])
        self.option_add('*TCombobox*Listbox.selectBackground', th['sel'])
        self.option_add('*TCombobox*Listbox.selectForeground', th['fg'])
        style.configure('TButton', padding=(10, 4), background=th['btnbg'], foreground=th['fg'],
                        bordercolor=th['border'], lightcolor=th['btnbg'], darkcolor=th['btnbg'], focuscolor=th['fg'])
        style.map('TButton', background=[('active', th['hover']), ('pressed', th['sel'])],
                  foreground=[('disabled', th['muted'])])
        style.configure('Tool.TButton', padding=(8, 5), borderwidth=0, focuscolor=th['fg'],
                        background=th['btnbg'], lightcolor=th['btnbg'], darkcolor=th['btnbg'], bordercolor=th['btnbg'])
        style.map('Tool.TButton', background=[('active', th['hover']), ('pressed', th['sel'])],
                  foreground=[('disabled', th['muted'])])
        style.configure('Flat.TNotebook', background=th['toolbg'], borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure('Flat.TNotebook.Tab', padding=(14, 6), background=th['toolbg'],
                        foreground=th['muted'], borderwidth=0, focuscolor=th['fg'])
        style.map('Flat.TNotebook.Tab', background=[('selected', th['tab_sel'])],
                  foreground=[('selected', th['fg']), ('active', th['fg'])])
        style.configure('TNotebook', background=th['winbg'], borderwidth=0, tabmargins=(0, 0, 0, 0),
                        bordercolor=th['border'], lightcolor=th['winbg'], darkcolor=th['border'])
        style.configure('TNotebook.Tab', background=th['winbg'], foreground=th['muted'], padding=(12, 6),
                        borderwidth=0, focuscolor=th['fg'], bordercolor=th['border'])
        style.map('TNotebook.Tab', background=[('selected', th['tab_sel']), ('active', th['hover'])],
                  foreground=[('selected', th['fg']), ('active', th['fg'])])
        style.configure('Status.TLabel', background=th['toolbg'], foreground=th['muted'],
                        font=(s['body_font'], 9), borderwidth=0, relief='flat', padding=(8, 2))
        style.configure('TCheckbutton', background=th['winbg'], foreground=th['fg'],
                        indicatorbackground=th['fieldbg'], indicatorforeground=th['fg'],
                        focuscolor=th['winbg'], upperbordercolor=th['border'], lowerbordercolor=th['border'])
        style.map('TCheckbutton', background=[('active', th['winbg'])],
                  indicatorbackground=[('selected', th['fieldbg']), ('active', th['fieldbg'])],
                  indicatorforeground=[('selected', th['fg'])])
        style.configure('TRadiobutton', background=th['winbg'], foreground=th['fg'],
                        indicatorbackground=th['fieldbg'], indicatorforeground=th['fg'],
                        focuscolor=th['winbg'], upperbordercolor=th['border'], lowerbordercolor=th['border'])
        style.map('TRadiobutton', background=[('active', th['winbg'])],
                  indicatorbackground=[('selected', th['fieldbg']), ('active', th['fieldbg'])],
                  indicatorforeground=[('selected', th['fg'])])
        style.configure('TCombobox', fieldbackground=th['fieldbg'], background=th['fieldbg'],
                        arrowcolor=th['fg'], foreground=th['fg'],
                        bordercolor=th['border'], lightcolor=th['border'], darkcolor=th['border'],
                        selectbackground=th['sel'], selectforeground=th['fg'])
        style.map('TCombobox', fieldbackground=[('readonly', th['fieldbg'])],
                  foreground=[('readonly', th['fg'])],
                  background=[('active', th['hover']), ('readonly', th['fieldbg'])],
                  selectbackground=[('readonly', th['sel'])], selectforeground=[('readonly', th['fg'])],
                  arrowcolor=[('readonly', th['fg'])])
        style.configure('TEntry', fieldbackground=th['fieldbg'], foreground=th['fg'], padding=3,
                        insertcolor=th['fg'], selectbackground=th['sel'], selectforeground=th['fg'],
                        bordercolor=th['border'], lightcolor=th['border'], darkcolor=th['border'])
        style.configure('TSpinbox', fieldbackground=th['fieldbg'], background=th['fieldbg'],
                        foreground=th['fg'], arrowcolor=th['fg'], arrowsize=12,
                        bordercolor=th['border'], lightcolor=th['border'], darkcolor=th['border'])
        style.map('TSpinbox', fieldbackground=[('readonly', th['fieldbg'])],
                  foreground=[('readonly', th['fg'])])
        style.configure('TLabel', background=th['winbg'], foreground=th['fg'])
        style.configure('TLabelframe', background=th['winbg'], foreground=th['fg'], borderwidth=1,
                        bordercolor=th['border'], lightcolor=th['border'], darkcolor=th['border'])
        style.configure('TLabelframe.Label', background=th['winbg'], foreground=th['fg'])
        style.configure('TFrame', background=th['winbg'])
        style.configure('TScrollbar', background=th['hover'], troughcolor=th['bg'], bordercolor=th['bg'],
                        arrowcolor=th['fg'], lightcolor=th['bg'], darkcolor=th['bg'], gripcount=0)
        style.map('TScrollbar', background=[('active', th['border']), ('pressed', th['sel'])])
        style.configure('Vertical.TScrollbar', background=th['hover'], troughcolor=th['bg'],
                        bordercolor=th['bg'], arrowcolor=th['fg'], width=14,
                        lightcolor=th['bg'], darkcolor=th['bg'])
        style.configure('Flat.TSeparator', background=th['border'])
        style.configure('TSeparator', background=th['border'])

        if hasattr(self, '_empty') and self._empty.winfo_exists():
            self._empty.configure(bg=th['bg'])
            self._empty_lbl.configure(bg=th['bg'], fg=th['muted'])
        for ws in self._workspaces:
            ws.tools.rebuild()
            ws.refresh_theme()
            for v in ws.doc_views():
                v.th = th
                v.restore(v.top_fraction())
                v.render(v.blocks, v.base_dir)
        try:
            dark_titlebar(self, self.is_dark)
        except Exception:
            pass

    # ---------- 主体 ----------
    def _build_body(self):
        self.ws = Workspace(self, self)
        self._workspaces = [self.ws]
        self._setup_window(self.ws)
        self._empty = tk.Frame(self.ws.page_area, bg=self.colors['bg'])
        self._empty_lbl = tk.Label(self._empty, text=T('按 Ctrl+O 或点击「打开文件」选择一个 .md 文件'),
                                   fg=self.colors['muted'], bg=self.colors['bg'], font=('Microsoft YaHei UI', 11))
        self._empty_lbl.pack(expand=True)
        for wd in (self._empty, self._empty_lbl):
            wd.bind('<Button-3>', lambda e: self.show_viewer_menu(self._empty, e, None))
        self.ws.add_tab(self._empty, T('欢迎使用'), path=None, view=None)

    # ---------- 工作区事件 ----------
    def on_workspace_changed(self, ws):
        try:
            v = ws.active.get('view') if ws.active else None
            ws.update_status(v)
            ws.refresh_outline(v)
            top = ws.winfo_toplevel()
            top.title(('%s - %s' % (os.path.basename(v.path), APP_NAME)) if v else APP_NAME)
        except Exception:
            pass

    def set_language(self, lang):
        """切换界面语言：重建工具栏、刷新各工作区与文档内文字、立即生效并保存。"""
        i18n.set_lang(lang)
        self.settings['lang'] = i18n.get_lang()
        save_settings(self.settings)
        for ws in self._workspaces:
            ws.on_language_changed()
        self.apply_theme()
        for ws in list(getattr(self, '_workspaces', [])):
            self.on_workspace_changed(ws)

    def set_outline_visible(self, visible=None, ws=None):
        ws = ws or self.ws
        if visible is None:
            visible = not ws.outline_visible
        ws.set_outline_visible(visible)
        self.settings['outline_visible'] = bool(visible)
        save_settings(self.settings)

    def toggle_outline(self):
        self.set_outline_visible()

    @property
    def status_label(self):
        return self.ws.status_label

    @property
    def status_path(self):
        return self.ws.status_path

    def close_entry_in(self, ws, entry):
        if entry is None:
            return
        ws.close_entry(entry)
        if not ws.tabs and len(self._workspaces) > 1:
            self._destroy_workspace(ws)

    def close_others_in(self, ws, keep):
        for e in list(ws.tabs):
            if e is keep:
                continue
            ws.close_entry(e)
        if not ws.tabs and len(self._workspaces) > 1:
            self._destroy_workspace(ws)

    def close_all_in(self, ws):
        for e in list(ws.tabs):
            ws.close_entry(e)
        if not ws.tabs and len(self._workspaces) > 1:
            self._destroy_workspace(ws)

    def _destroy_workspace(self, ws):
        if ws not in self._workspaces:
            return
        if len(self._workspaces) == 1:
            self.on_close()
            return
        top = ws.winfo_toplevel()
        for v in ws.doc_views():
            self.remember_view(v)
        if ws.zoom_job:
            self.after_cancel(ws.zoom_job)
        self._workspaces.remove(ws)
        if self._hl_ws is ws:
            self._hl_ws = None
        if self.ws is ws:
            self.activate(self._workspaces[-1])
        if top is self:
            # Tk 根窗口承载事件循环。隐藏它，其他窗口仍可独立使用。
            self.withdraw()
            ws.tools.destroy()
            ws.destroy()
        else:
            top.destroy()

    def find_drop_workspace(self, x_root, y_root, exclude=None):
        widget = self.winfo_containing(x_root, y_root)
        if widget is None:
            return None
        top = widget.winfo_toplevel()
        return next((w for w in self._workspaces
                     if w is not exclude and w.winfo_toplevel() is top), None)

    def highlight_drop_workspace(self, ws):
        try:
            if getattr(self, '_hl_ws', None) is ws:
                return
            prev = getattr(self, '_hl_ws', None)
            if prev is not None and prev.winfo_exists():
                prev.tab_strip.configure(bg=self.colors['winbg'])
            self._hl_ws = ws
            if ws is not None:
                ws.tab_strip.configure(bg=self.colors['sel'])
        except Exception:
            pass

    def move_entry_to(self, src_ws, entry, dst_ws):
        if (src_ws is dst_ws or dst_ws not in self._workspaces or
                entry not in src_ws.tabs or not entry.get('view')):
            return
        old = entry['view']
        # Tk 不能更改控件的父窗口。先在目标窗口接好文档，再释放原标签。
        new = DocView(dst_ws.page_area, self)
        new.path, new.base_dir = old.path, old.base_dir
        new.blocks, new.line_count, new.mtime = old.blocks, old.line_count, old.mtime
        new._pending_anchor = old._pending_anchor
        new.restore(old.top_fraction())
        dst_ws.add_tab(new, entry['title'], path=entry['path'], view=new)
        if new.blocks is not None:
            new.render(new.blocks, new.base_dir)
        if old._load or new.blocks is None:
            self._load_view(new)
        self.activate(dst_ws)
        self.close_entry_in(src_ws, entry)
        top = dst_ws.winfo_toplevel()
        top.deiconify()
        top.lift()
        new.text.focus_set()

    def merge_windows(self, src, dst):
        active = src.active
        entries = [e for e in src.tabs if e.get('view')]
        for entry in entries:
            self.move_entry_to(src, entry, dst)
        if active and active.get('path'):
            hit = self._find_tab(active['path'])
            if hit:
                dst.select(hit[1])
        if src in self._workspaces and not src.doc_views():
            self._destroy_workspace(src)

    def detach_entry(self, ws, entry):
        if entry not in ws.tabs or not entry.get('view'):
            return
        top = tk.Toplevel(self)
        top.geometry('980x700+%d+%d' % (ws.winfo_rootx() + 32, ws.winfo_rooty() + 8))
        top.minsize(560, 400)
        top.configure(bg=self.colors['winbg'])
        target = Workspace(top, self)
        target.zoom_delta = target.zoom_target = ws.zoom_delta
        target.set_outline_visible(ws.outline_visible)
        self._workspaces.append(target)
        self._setup_window(target)
        dark_titlebar(top, self.is_dark)
        self.move_entry_to(ws, entry, target)
        return target

    def current_view(self):
        if not getattr(self, 'ws', None) or not self.ws.active:
            return None
        v = self.ws.active.get('view')
        return v if isinstance(v, DocView) else None

    def _find_tab(self, path):
        p = os.path.normcase(os.path.abspath(path))
        for ws in self._workspaces:
            for e in ws.tabs:
                if e.get('path') and os.path.normcase(e['path']) == p:
                    return ws, e
        return None

    # ---------- 查看器右键菜单 ----------
    def show_viewer_menu(self, widget, event, view=None):
        th = self.colors
        m = tk.Menu(self, tearoff=0, bg=th['fieldbg'], fg=th['fg'], activebackground=th['sel'],
                    activeforeground=th['fg'], bd=1, relief='solid',
                    font=(pick_font(self.settings['body_font']), 9))
        has_sel = False
        try:
            has_sel = bool(widget.get('sel.first', 'sel.last'))
        except Exception:
            has_sel = False
        m.add_command(label=T('复制'), accelerator='Ctrl+C',
                      command=lambda: self.copy_widget_selection(widget),
                      state=('normal' if has_sel else 'disabled'))
        m.add_separator()
        m.add_command(label=T('打开文件…'), accelerator='Ctrl+O', command=self.open_file)
        cur = view if (view is not None and hasattr(view, 'path')) else self.current_view()
        m.add_command(label=T('在编辑器中打开'), command=lambda: self.open_in_editor(view),
                      state=('normal' if (cur or self.current_view()) else 'disabled'))
        m.add_command(label=T('刷新'), accelerator='F5', command=lambda: self.reload(force=True),
                      state=('normal' if (cur or self.current_view()) else 'disabled'))
        m.add_command(label=T('打印…'), accelerator='Ctrl+P', command=lambda: self.print_document(view),
                      state=('normal' if (cur or self.current_view()) else 'disabled'))
        hm = self._make_recent_menu(m)
        m.add_cascade(label=T('打开历史记录'), menu=hm)
        m.add_separator()
        m.add_command(label=(T('隐藏标题索引') if self.ws.outline_visible else T('显示标题索引')),
                      command=self.toggle_outline)
        m.add_command(label=(T('显示工具栏') if self.ws.tools.toolbar_hidden else T('隐藏工具栏')),
                      command=self.ws.tools.toggle_toolbar)
        m.add_separator()
        m.add_command(label=T('设置…'), command=self.show_settings)
        m.add_command(label=T('关于'), command=self.show_about)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                m.grab_release()
            except Exception:
                pass

    def copy_widget_selection(self, widget):
        try:
            sel = widget.get('sel.first', 'sel.last')
        except Exception:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(sel)
        except Exception:
            pass

    # ---------- 打开历史记录 ----------
    def _add_recent(self, path):
        try:
            recent = [p for p in (self.settings.get('recent') or []) if p != path]
            recent.insert(0, path)
            self.settings['recent'] = recent[:20]
            save_settings(self.settings)
        except Exception:
            pass

    def _make_recent_menu(self, parent, limit=15):
        th = self.colors
        m = tk.Menu(parent, tearoff=0, bg=th['fieldbg'], fg=th['fg'], activebackground=th['sel'],
                    activeforeground=th['fg'], bd=1, relief='solid',
                    font=(pick_font(self.settings['body_font']), 9))
        recent = [p for p in (self.settings.get('recent') or []) if os.path.isfile(p)]
        if not recent:
            m.add_command(label=T('（暂无历史记录）'), state='disabled')
        else:
            for p in recent[:limit]:
                m.add_command(label=os.path.basename(p) + '    ' + p,
                              command=lambda p=p: self.open_file(p))
            m.add_separator()
            m.add_command(label=T('清除历史记录'), command=self._clear_history)
        return m

    def show_history_menu(self):
        m = self._make_recent_menu(self)
        btn = self.ws.tools.history_btn
        if btn is not None and btn.winfo_exists():
            x = btn.winfo_rootx()
            y = btn.winfo_rooty() + btn.winfo_height()
        else:
            x, y = self.winfo_rootx() + 100, self.winfo_rooty() + 60
        try:
            m.tk_popup(x, y)
        finally:
            try:
                m.grab_release()
            except Exception:
                pass

    def _clear_history(self):
        self.settings['recent'] = []
        save_settings(self.settings)

    # ---------- 记忆查看位置 ----------
    def remember_view(self, view):
        try:
            if view is None or not hasattr(view, 'path') or not view.path:
                return
            if not self.settings.get('restore_pos', True):
                return
            pos = self.settings.setdefault('positions', {})
            pos[os.path.normpath(view.path)] = round(float(view.top_fraction()), 6)
        except Exception:
            pass

    def _remember_all_positions(self):
        for ws in list(getattr(self, '_workspaces', [])):
            try:
                for v in ws.doc_views():
                    self.remember_view(v)
            except Exception:
                pass

    # ---------- 打开 / 关闭 ----------
    def open_file(self, path=None):
        target = self.ws
        if not path:
            path = filedialog.askopenfilename(
                title=T('打开 Markdown 文件'), parent=target.winfo_toplevel(),
                initialdir=self.settings['last_dir'] or os.path.expanduser('~'),
                filetypes=[(T('Markdown 文件'), '*.md *.markdown *.mdown *.mkd *.text'),
                           (T('所有文件'), '*.*')])
        if not path:
            return
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            messagebox.showerror(APP_NAME, T('文件不存在：\n%s') % path, parent=self)
            return
        hit = self._find_tab(path)
        if hit:
            ws, e = hit
            self.activate(ws)
            ws.select(e)
            try:
                ws.winfo_toplevel().deiconify()
                ws.winfo_toplevel().lift()
            except Exception:
                pass
            return
        if target not in self._workspaces:
            target = self.ws
        v = DocView(target.page_area, self)
        v.path = path
        v.base_dir = os.path.dirname(path)
        v.blocks, v.line_count, v.mtime = None, 0, None
        target.add_tab(v, os.path.basename(path), path=path, view=v)
        if self.settings.get('restore_pos', True):
            v.restore((self.settings.get('positions') or {}).get(path, 0))
        self._load_view(v)

    def _load_view(self, v):
        if v._load:
            v._load.cancel()
        v._load = self._reader.submit(load_document, v.path)
        if v.blocks is None:
            v.text.configure(background=v.th['bg'], foreground=v.th['muted'])
            v.text.delete('1.0', 'end')
            v.text.insert('end', '  …  ' + os.path.basename(v.path))

        def poll():
            if not v._load.done():
                v._later('load', 12, poll)
                return
            job, v._load = v._load, None
            first = v.blocks is None
            ws = v.workspace
            entry = next(e for e in ws.tabs if e.get('view') is v)
            try:
                blocks, lines, mtime = job.result()
            except Exception as ex:
                if first:
                    ws.close_entry(entry)
                    messagebox.showerror(APP_NAME, T('无法读取文件：\n%s') % ex, parent=self)
                elif ws.active is entry:
                    ws.status_label.configure(text=T('刷新失败：%s') % ex)
                return
            if first:
                self.settings['last_dir'] = v.base_dir
                self._add_recent(v.path)
            else:
                v.restore(v.top_fraction())
            v.line_count, v.mtime = lines, mtime
            v.render(blocks, v.base_dir)
            if ws.active is entry:
                ws.update_status(v)

        v._later('load', 5, poll)

    def reload(self, force=False):
        v = self.current_view()
        if v:
            self._load_view(v)

    def cycle_tab(self, d):
        self.ws.cycle(d)

    def close_tab(self):
        if self.current_view():
            self.close_entry_in(self.ws, self.ws.active)

    def _close_view(self, v):
        for ws in self._workspaces:
            for e in ws.tabs:
                if e.get('view') is v:
                    self.close_entry_in(ws, e)
                    return

    def on_close(self):
        self._closing = True
        try:
            self.settings['geometry'] = self.ws.winfo_toplevel().geometry()
        except Exception:
            pass
        self._remember_all_positions()
        save_settings(self.settings)
        self.destroy()

    # ---------- 编辑器 / 链接 ----------
    def open_in_editor(self, view=None):
        v = view if (view is not None and hasattr(view, 'path')) else self.current_view()
        if not v:
            messagebox.showinfo(APP_NAME, T('请先打开一个文件。'), parent=self)
            return
        cmd_t = self.settings.get('editor') or ''
        path = v.path
        try:
            if cmd_t.strip():
                if '{file}' in cmd_t:
                    cmdline = cmd_t.replace('{file}', path)
                    subprocess.Popen(cmdline, shell=True)
                else:
                    subprocess.Popen([cmd_t.strip('"'), path])
            else:
                os.startfile(path)
        except Exception as ex:
            messagebox.showerror(APP_NAME, T('无法启动编辑器：\n%s\n\n可在「设置」中修改编辑器命令。') % ex, parent=self)

    def on_link(self, url, view):
        """点击链接：#锚点 → 文档内跳转；本地 .md → 查看器内新标签打开；本地其他 → 系统默认程序；http → 浏览器"""
        if url.startswith('#'):
            if not view.jump_anchor(url[1:]):
                self.status_label.configure(text=T('未找到锚点：%s') % url)
            return
        if _is_url(url):
            webbrowser.open(url)
            return
        path = view._resolve(url)
        if path and os.path.isfile(path):
            if path.lower().endswith(MD_EXTENSIONS):
                self.open_file(path)
                anchor = url.partition('#')[2]
                if anchor:
                    v = self.current_view()
                    if v:
                        v.jump_anchor(anchor)
            else:
                os.startfile(path)
            return
        self.status_label.configure(text=T('文件不存在：%s') % path)

    # ---------- 缩放 ----------
    def zoom(self, d, ws=None):
        ws = ws or self.ws
        target = max(-6, min(14, ws.zoom_target + d)) if d else 0
        if target == ws.zoom_target:
            return
        ws.zoom_target = target
        if not ws.zoom_job:
            ws.zoom_job = self.after(16, self._apply_zoom, ws)

    def _apply_zoom(self, ws):
        ws.zoom_job = None
        if ws not in self._workspaces or ws.zoom_target == ws.zoom_delta:
            return
        ws.zoom_delta = ws.zoom_target
        if ws.active and ws.active.get('view'):
            ws.active['view'].apply_font_zoom()
        ws.status_label.configure(text=T('字号 %d') % (self.settings['font_size'] + ws.zoom_delta))

    # ---------- 打印 ----------
    def _set_status_msg(self, msg):
        try:
            self.ws.status_label.configure(text=msg)
        except Exception:
            pass

    def print_document(self, view=None):
        """把当前文档渲染成排版好的 HTML 打印视图，并尝试直接发送到默认打印机。"""
        v = view if (view is not None and hasattr(view, 'path')) else self.current_view()
        if not v or not getattr(v, 'path', None):
            messagebox.showinfo(APP_NAME, T('请先打开一个文件再打印。'), parent=self)
            return None
        try:
            text = read_text(v.path)
            blocks = parse(text)
            title = os.path.basename(v.path)
            html = build_print_html(blocks, v.base_dir, title, self)
            out_dir = os.path.join(tempfile.gettempdir(), 'MdViewerPrint')
            os.makedirs(out_dir, exist_ok=True)
            safe = re.sub(r'[^\w\u4e00-\u9fff.-]+', '_', os.path.splitext(title)[0]) or 'document'
            out = os.path.join(out_dir, safe + '.html')
            with open(out, 'w', encoding='utf-8') as fh:
                fh.write(html)
        except Exception as ex:
            messagebox.showerror(APP_NAME, T('生成打印内容失败：\n%s') % ex, parent=self)
            return None
        sent = False
        try:
            execute = ctypes.windll.shell32.ShellExecuteW
            execute.restype = ctypes.c_void_p
            rc = execute(None, 'print', out, None, None, 0)
            sent = bool(rc and rc > 32)
        except Exception:
            sent = False
        if sent:
            self._set_status_msg(T('已发送到默认打印机'))
        else:
            try:
                os.startfile(out)
                self._set_status_msg(T('已打开打印视图，请在浏览器中按 Ctrl+P 打印'))
            except Exception as ex:
                messagebox.showerror(APP_NAME, T('无法打开打印视图：\n%s\n%s') % (out, ex), parent=self)
        return out

    # ---------- 设置 ----------
    def show_settings(self):
        dlg = SettingsDialog(self)
        self.wait_window(dlg)

    # ---------- 关于 ----------
    def show_about(self):
        AboutDialog(self)


class SettingsDialog(tk.Toplevel):
    PAGES = [('viewer', '查看器'), ('language', '语言'), ('theme', '主题'), ('highlight', '代码高亮'),
             ('callouts', T('引用高亮')), ('security', T('安全')), ('about', T('关于'))]
    THEME_STYLES = [('跟随系统', 'system'), ('亮色', 'light'), ('暗色', 'dark')]

    def _styles(self):
        return [(T('跟随系统'), 'system'), (T('亮色'), 'light'), (T('暗色'), 'dark')]

    def __init__(self, master):
        super().__init__(master)
        self.master_app = master
        self.title(T('设置'))
        self.transient(master.ws.winfo_toplevel())
        self.grab_set()
        th, s = master.colors, master.settings
        self.configure(bg=th['winbg'])
        try:
            dark_titlebar(self, master.is_dark)
        except Exception:
            pass
        self.var = {}
        self.prof_vars = {'light': {}, 'dark': {}}
        self.hl_langs = {}
        self.hl_cur = None
        self.callout_data = {}
        self.cal_cur = None
        self._pages = {}
        self.pages = [(k, T(t)) for k, t in self.PAGES]
        self._font_list = self._fonts()

        outer = ttk.Frame(self, padding=(14, 14, 14, 8))
        outer.pack(fill='both', expand=True)
        left = tk.Frame(outer, bg=th['listbg'], highlightthickness=1, highlightbackground=th['border'])
        left.pack(side='left', fill='y')
        self.listbox = tk.Listbox(left, width=14, height=len(self.pages), bd=0, highlightthickness=0,
                                  activestyle='none', exportselection=False,
                                  bg=th['listbg'], fg=th['fg'],
                                  selectbackground=th['sel'], selectforeground=th['fg'],
                                  font=(pick_font(s['body_font']), 10))
        for _, title in self.pages:
            self.listbox.insert('end', '  ' + title)
        self.listbox.pack(fill='both', expand=True, padx=2, pady=2)
        self.listbox.bind('<<ListboxSelect>>', self._on_select)

        self.page_holder = ttk.Frame(outer)
        self.page_holder.pack(side='left', fill='both', expand=True, padx=(14, 0))
        self.page_holder.pack_propagate(False)

        for key, _title in self.pages:
            build = getattr(self, '_page_' + key)
            f = build(self.page_holder)
            f.columnconfigure(1, weight=1)
            self._pages[key] = f

        btns = ttk.Frame(self, padding=(0, 4, 14, 12))
        btns.pack(fill='x')
        ttk.Button(btns, text=T('取消'), width=9, command=self.destroy).pack(side='right')
        ttk.Button(btns, text=T('确定'), width=9, command=self.ok).pack(side='right', padx=(0, 8))

        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.bind('<Escape>', lambda e: self.destroy())
        sw = max(760, min(900, self.winfo_screenwidth() - 80))
        sh = max(620, min(720, self.winfo_screenheight() - 80))
        self.geometry('%dx%d' % (sw, sh))
        self.minsize(720, 600)
        self.update_idletasks()
        self.geometry('+%d+%d' % (max(0, master.winfo_rootx() + 80), max(0, master.winfo_rooty() + 40)))
        self._show(0)

    # ================= 页面切换 =================
    def _on_select(self, e=None):
        sel = self.listbox.curselection()
        if sel:
            self._show(sel[0])

    def _show(self, idx):
        for f in self._pages.values():
            f.pack_forget()
        key = self.pages[idx][0]
        self._pages[key].pack(fill='both', expand=True)

    # ================= 小组件 =================
    def _color_field(self, parent, var, row, col, label):
        ttk.Label(parent, text=label).grid(row=row, column=col, sticky='w', padx=(0, 6), pady=3)
        ttk.Entry(parent, textvariable=var, width=10).grid(row=row, column=col + 1, sticky='w', pady=3)
        sw = tk.Button(parent, text='', width=3, bd=1, relief='solid', cursor='hand2')
        sw.grid(row=row, column=col + 2, sticky='w', padx=(4, 10), pady=3)

        def pick():
            from tkinter import colorchooser
            cur = var.get().strip()
            c = colorchooser.askcolor(color=cur if cur.startswith('#') else None, parent=self)[1]
            if c:
                var.set(c)

        def upd(*a):
            v = var.get().strip()
            try:
                sw.configure(bg=v if v.startswith('#') else '#ffffff')
            except Exception:
                pass
        sw.configure(command=pick)
        var.trace_add('write', upd)
        upd()
        return sw

    def _fonts(self):
        try:
            fs = sorted({f for f in tkfont.families() if not f.startswith('@')}, key=str.lower)
            return fs or ['Microsoft YaHei UI']
        except Exception:
            return ['Microsoft YaHei UI', 'Consolas', 'Segoe UI', 'Arial']

    # ================= 页面：查看器 =================
    def _page_viewer(self, parent):
        th = self.master_app.colors
        s = self.master_app.settings
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text=T('编辑器命令'), font=(pick_font(s['body_font']), 11, 'bold')).grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 4))
        self.var['editor'] = tk.StringVar(value=s.get('editor', ''))
        ttk.Entry(f, textvariable=self.var['editor']).grid(row=1, column=0, columnspan=2, sticky='ew', pady=3)
        ttk.Label(f, text=T('用「在编辑器中打开」时执行；{file} 会替换为当前文件路径。\n留空则用系统默认程序打开。例如：notepad.exe "{file}" 或 code "{file}"'),
                  foreground=th['muted']).grid(row=2, column=0, columnspan=2, sticky='w', pady=(0, 14))
        ttk.Label(f, text=T('图片最大宽度（像素）')).grid(row=3, column=0, sticky='w', pady=4)
        self.var['image_width'] = tk.StringVar(value=str(s.get('image_width', 760)))
        ttk.Spinbox(f, from_=0, to=4000, increment=20, textvariable=self.var['image_width'], width=8).grid(row=3, column=1, sticky='w', pady=4)
        ttk.Label(f, text=T('0 表示不限制'), foreground=th['muted']).grid(row=4, column=1, sticky='w')
        self.var['restore_pos'] = tk.BooleanVar(value=bool(s.get('restore_pos', True)))
        ttk.Checkbutton(f, text=T('记忆上次查看位置'), variable=self.var['restore_pos']).grid(
            row=5, column=0, columnspan=2, sticky='w', pady=(18, 2))
        ttk.Label(f, text=T('勾选后，重新打开文件会滚动到上次离开时的位置。'), foreground=th['muted']).grid(
            row=6, column=0, columnspan=2, sticky='w')
        self.var['html_webview'] = tk.BooleanVar(value=bool(s.get('html_webview', False)))
        cb = ttk.Checkbutton(f, text=T('使用 WebView2 渲染 HTML 块（如 <details> 折叠块）（实验性，并不稳定）'), variable=self.var['html_webview'])
        cb.grid(row=7, column=0, columnspan=2, sticky='w', pady=(18, 2))
        wv_note = (T('本机已检测到 WebView2 运行时。') if getattr(self.master_app, '_wv_ok', False)
                   else T('未检测到 WebView2 运行时，该项不可用（HTML 块将以代码形式显示）。'))
        ttk.Label(f, text=wv_note + T('取消勾选则把 HTML 块按源代码显示。'), foreground=th['muted']).grid(
            row=8, column=0, columnspan=2, sticky='w')
        self._wv_warn = ttk.Label(f, text=T('⚠ WebView2 渲染为实验性功能，并不稳定，可能与部分主题或文档不兼容。'),
                                  foreground='#c43c3c')
        self._wv_warn.grid(row=9, column=0, columnspan=2, sticky='w', pady=(2, 0))
        if not getattr(self.master_app, '_wv_ok', False):
            cb.configure(state='disabled')

        def on_wv_toggle(*a):
            try:
                if self.var['html_webview'].get():
                    self._wv_warn.grid()
                else:
                    self._wv_warn.grid_remove()
            except Exception:
                pass
        self.var['html_webview'].trace_add('write', on_wv_toggle)
        on_wv_toggle()
        return f

    # ================= 页面：语言 =================
    def _page_language(self, parent):
        th = self.master_app.colors
        s = self.master_app.settings
        f = ttk.Frame(parent, padding=(6, 4))
        ttk.Label(f, text=T('界面语言'), font=(pick_font(s['body_font']), 11, 'bold')).pack(anchor='w')
        ttk.Label(f, text=T('选择语言'), foreground=th['muted']).pack(anchor='w', pady=(10, 3))
        cur = i18n.get_lang()
        names = [nm for _c, nm in LANG_NAMES]
        cur_name = dict(LANG_NAMES).get(cur, names[0])
        self.var['lang'] = tk.StringVar(value=cur_name)
        cb = ttk.Combobox(f, textvariable=self.var['lang'], state='readonly', width=18, values=names)
        cb.pack(anchor='w')
        ttk.Label(f, text=T('切换语言并点击「确定」后，界面会立即更新。'), foreground=th['muted']).pack(anchor='w', pady=(10, 0))
        return f

    # ================= 页面：主题 =================
    def _page_theme(self, parent):
        th = self.master_app.colors
        s = self.master_app.settings
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(0, weight=1)

        g1 = ttk.LabelFrame(f, text=T('主题配置'), padding=(10, 8))
        g1.grid(row=0, column=0, sticky='ew')
        g1.columnconfigure(1, weight=1)
        ttk.Button(g1, text=T('导入主题（添加到主题文件夹）…'), command=self._import_theme).grid(row=0, column=0, columnspan=2, sticky='w', pady=3)
        ttk.Label(g1, text=T('选择主题')).grid(row=1, column=0, sticky='w', pady=3, padx=(0, 12))
        self.var['theme_name'] = tk.StringVar(value=s.get('theme_name') or T('默认'))
        self.theme_cb = ttk.Combobox(g1, textvariable=self.var['theme_name'], state='readonly',
                                     values=[T('默认')] + list_theme_files())
        self.theme_cb.grid(row=1, column=1, sticky='ew', pady=3)
        self.theme_cb.bind('<<ComboboxSelected>>', lambda e: self._on_theme_pick())
        ttk.Label(g1, text=T('主题风格')).grid(row=2, column=0, sticky='w', pady=3, padx=(0, 12))
        cur_style = dict((v, k) for k, v in self._styles()).get(s.get('theme_mode') or s.get('theme') or 'system', T('跟随系统'))
        self.var['theme_style'] = tk.StringVar(value=cur_style)
        ttk.Combobox(g1, textvariable=self.var['theme_style'], state='readonly',
                     values=[k for k, _ in self._styles()], width=12).grid(row=2, column=1, sticky='w', pady=3)

        g2 = ttk.LabelFrame(f, text=T('主题详细配置（亮色 / 暗色各一份）'), padding=(6, 6))
        g2.grid(row=1, column=0, sticky='nsew', pady=(10, 0))
        f.rowconfigure(1, weight=1)
        self.nb_profile = ttk.Notebook(g2)
        self.nb_profile.pack(fill='both', expand=True)
        for key, title in (('light', T('亮色')), ('dark', T('暗色'))):
            tab_outer = ttk.Frame(self.nb_profile)
            self.nb_profile.add(tab_outer, text='  %s  ' % title)
            self._build_profile_tab(tab_outer, key)
        try:
            self.nb_profile.select(1 if self.master_app.is_dark else 0)
        except Exception:
            pass
        return f

    def _profile_base(self, key):
        s = self.master_app.settings
        base = dict(THEMES[key])
        tc = load_theme_file(s.get('theme_name') or '')
        if tc:
            base.update({k: v for k, v in tc.items() if isinstance(v, str) and v.startswith('#')})
        prof = (s.get('theme_profiles') or {}).get(key) or {}
        for k, v in prof.items():
            if k in base and isinstance(v, str) and v.startswith('#'):
                base[k] = v
        return base

    def _build_profile_tab(self, tab_outer, key):
        s = self.master_app.settings
        prof = (s.get('theme_profiles') or {}).get(key) or {}
        base = self._profile_base(key)
        pv = self.prof_vars[key]
        th = self.master_app.colors
        canvas = tk.Canvas(tab_outer, highlightthickness=0, bd=0, bg=th['winbg'])
        vsb = ttk.Scrollbar(tab_outer, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        tab = ttk.Frame(canvas, padding=(8, 6))
        win = canvas.create_window((0, 0), window=tab, anchor='nw')

        def on_cfg(e=None):
            try:
                canvas.configure(scrollregion=canvas.bbox('all'))
                canvas.itemconfigure(win, width=max(10, canvas.winfo_width()))
            except Exception:
                pass
        tab.bind('<Configure>', on_cfg)
        canvas.bind('<Configure>', on_cfg)

        def on_wheel(e):
            try:
                canvas.yview_scroll(-1 if getattr(e, 'delta', 0) > 0 else 1, 'units')
            except Exception:
                pass
        canvas.bind('<MouseWheel>', on_wheel)
        tab.bind('<MouseWheel>', on_wheel)
        tab.columnconfigure(0, weight=1)

        gv = ttk.LabelFrame(tab, text=T('查看器'), padding=(10, 6))
        gv.grid(row=0, column=0, sticky='ew')
        ttk.Button(gv, text=T('导出自定义主题…'), command=lambda k=key: self._export_theme(k)).grid(
            row=0, column=0, columnspan=6, sticky='w', pady=(0, 6))
        pv['body_font'] = tk.StringVar(value=prof.get('body_font') or s.get('body_font') or 'Microsoft YaHei UI')
        pv['code_font'] = tk.StringVar(value=prof.get('code_font') or s.get('code_font') or 'Consolas')
        pv['font_size'] = tk.StringVar(value=str(prof.get('font_size') or s.get('font_size') or 13))
        ttk.Label(gv, text=T('字体')).grid(row=1, column=0, sticky='w', padx=(0, 8), pady=3)
        ttk.Combobox(gv, textvariable=pv['body_font'], values=self._font_list, width=24).grid(row=1, column=1, columnspan=2, sticky='w', pady=3)
        ttk.Label(gv, text=T('代码块字体')).grid(row=2, column=0, sticky='w', padx=(0, 8), pady=3)
        ttk.Combobox(gv, textvariable=pv['code_font'], values=self._font_list, width=24).grid(row=2, column=1, columnspan=2, sticky='w', pady=3)
        ttk.Label(gv, text=T('字体大小')).grid(row=3, column=0, sticky='w', padx=(0, 8), pady=3)
        ttk.Spinbox(gv, from_=8, to=48, textvariable=pv['font_size'], width=6).grid(row=3, column=1, sticky='w', pady=3)

        for i, (ck, label) in enumerate(READER_COLORS):
            v = tk.StringVar(value=base.get(ck, '#ffffff'))
            pv[ck] = v
            self._color_field(gv, v, 4 + i, 0, label)

        gp = ttk.LabelFrame(tab, text=T('程序'), padding=(10, 6))
        gp.grid(row=1, column=0, sticky='ew', pady=(8, 0))
        for i, (ck, label) in enumerate(PROGRAM_COLORS):
            v = tk.StringVar(value=base.get(ck, '#ffffff'))
            pv[ck] = v
            self._color_field(gp, v, i, 0, label)

    def _on_theme_pick(self):
        name = self.var['theme_name'].get()
        if not name or name == T('默认'):
            tc = None
        else:
            tc = load_theme_file(name) or {}
        for key in ('light', 'dark'):
            pv = self.prof_vars.get(key) or {}
            base = dict(THEMES[key])
            if tc:
                base.update({k: v for k, v in tc.items() if isinstance(v, str) and v.startswith('#')})
            for ck, var in pv.items():
                if ck in base and isinstance(base[ck], str) and base[ck].startswith('#'):
                    var.set(base[ck])

    def _import_theme(self):
        import shutil
        fn = filedialog.askopenfilename(parent=self, title=T('导入主题'), filetypes=[(T('主题 JSON'), '*.json'), (T('所有文件'), '*.*')])
        if not fn:
            return
        try:
            with open(fn, 'r', encoding='utf-8') as fh:
                json.load(fh)
            name = os.path.splitext(os.path.basename(fn))[0]
            os.makedirs(THEMES_DIR, exist_ok=True)
            shutil.copyfile(fn, os.path.join(THEMES_DIR, name + '.json'))
        except Exception as ex:
            messagebox.showerror(T('导入主题'), T('导入失败：\n%s') % ex, parent=self)
            return
        self.theme_cb.configure(values=[T('默认')] + list_theme_files())
        self.var['theme_name'].set(name)
        self._on_theme_pick()
        messagebox.showinfo(T('导入主题'), T('已添加主题「%s」到主题文件夹。') % name, parent=self)

    def _export_theme(self, key):
        fn = filedialog.asksaveasfilename(parent=self, title=T('导出自定义主题（%s）') % (T('暗色') if key == 'dark' else T('亮色')),
                                          defaultextension='.json', initialfile='theme_%s.json' % key,
                                          filetypes=[(T('主题 JSON'), '*.json')])
        if not fn:
            return
        pv = self.prof_vars[key]
        colors = {}
        for ck, var in pv.items():
            if ck in ('body_font', 'code_font', 'font_size'):
                continue
            val = var.get().strip()
            if val.startswith('#'):
                colors[ck] = val
        data = {'name': os.path.splitext(os.path.basename(fn))[0], 'mode': key, 'colors': colors,
                'body_font': pv['body_font'].get().strip(), 'code_font': pv['code_font'].get().strip(),
                'font_size': pv['font_size'].get().strip()}
        try:
            with open(fn, 'w', encoding='utf-8') as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except Exception as ex:
            messagebox.showerror(T('导出自定义主题'), T('导出失败：\n%s') % ex, parent=self)
            return
        messagebox.showinfo(T('导出自定义主题'), T('已导出到：\n%s') % fn, parent=self)

    # ================= 页面：代码高亮 =================
    def _page_highlight(self, parent):
        th = self.master_app.colors
        s = self.master_app.settings
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)

        lf = tk.Frame(f, bg=th['listbg'], highlightthickness=1, highlightbackground=th['border'])
        lf.grid(row=0, column=0, sticky='nsw', padx=(0, 10))
        self.hl_lb = tk.Listbox(lf, width=16, height=16, bd=0, highlightthickness=0, activestyle='none',
                                exportselection=False, bg=th['listbg'], fg=th['fg'],
                                selectbackground=th['sel'], selectforeground=th['fg'],
                                font=(pick_font(s['body_font']), 10))
        self.hl_lb.pack(fill='both', expand=True, padx=2, pady=2)
        self.hl_lb.bind('<<ListboxSelect>>', self._hl_on_select)
        lb_btns = ttk.Frame(f)
        lb_btns.grid(row=1, column=0, sticky='w', pady=(6, 0))
        ttk.Button(lb_btns, text=T('添加'), width=7, command=self._hl_add).pack(side='left', padx=(0, 4))
        ttk.Button(lb_btns, text=T('删除'), width=7, command=self._hl_del).pack(side='left')

        rf = ttk.Frame(f)
        rf.grid(row=0, column=1, sticky='nsew')
        rf.columnconfigure(0, weight=1)
        rf.rowconfigure(1, weight=1)
        self.hl_title = ttk.Label(rf, text=T('编辑代码高亮'), font=(pick_font(s['body_font']), 11, 'bold'))
        self.hl_title.grid(row=0, column=0, sticky='w', pady=(0, 4))
        self.hl_kw_text = tk.Text(rf, height=6, width=40, wrap='word', bd=1, relief='solid',
                                  bg=th['fieldbg'], fg=th['fg'], insertbackground=th['fg'],
                                  selectbackground=th['sel'], selectforeground=th['fg'],
                                  font=(pick_font(s['code_font']), 9))
        self.hl_kw_text.grid(row=1, column=0, sticky='nsew', pady=(2, 8))
        ttk.Label(rf, text=T('关键字（空格分隔）。颜色留空则跟随主题。'), foreground=th['muted']).grid(row=2, column=0, sticky='w')
        cf = ttk.Frame(rf)
        cf.grid(row=3, column=0, sticky='w', pady=(4, 0))
        self.hl_color_vars = {}
        for i, (k, lab) in enumerate((('kw', T('关键字')), ('str', T('字符串')), ('num', T('数字')), ('com', T('注释')))):
            v = tk.StringVar(value='')
            self.hl_color_vars[k] = v
            self._color_field(cf, v, i // 2, (i % 2) * 3, lab)

        bar = ttk.Frame(f)
        bar.grid(row=2, column=0, columnspan=2, sticky='w', pady=(12, 0))
        ttk.Button(bar, text=T('导入配置…'), command=self._hl_import).pack(side='left', padx=(0, 6))
        ttk.Button(bar, text=T('导出配置…'), command=self._hl_export).pack(side='left', padx=(0, 6))
        ttk.Button(bar, text=T('恢复默认'), command=self._hl_reset).pack(side='left')
        ttk.Label(f, text=T('导入的配置会保存到主文件夹（highlight.json）；列表可添加/删除语言。'),
                  foreground=th['muted']).grid(row=3, column=0, columnspan=2, sticky='w', pady=(8, 0))

        self._hl_init()
        self._hl_refresh()
        return f

    def _hl_init(self):
        self.hl_langs = {}
        for k, v in (HL_CFG.get('languages') or {}).items():
            self.hl_langs[k] = {'keywords': v.get('keywords') or '',
                                'colors': dict(v.get('colors') or {})}
        for k in DEFAULT_LANGS:
            self.hl_langs.setdefault(k, {'keywords': '', 'colors': {}})
        self.hl_cur = None

    def _hl_refresh(self, select=None):
        self.hl_lb.delete(0, 'end')
        for k in self.hl_langs:
            self.hl_lb.insert('end', '  ' + k)
        if not self.hl_langs:
            self.hl_cur = None
            self._hl_fill(None)
            return
        idx = list(self.hl_langs).index(select) if select in self.hl_langs else 0
        self.hl_lb.selection_set(idx)
        self.hl_lb.see(idx)
        self.hl_cur = None
        new = list(self.hl_langs)[idx]
        self.hl_cur = new
        self._hl_fill(new)

    def _hl_save_cur(self):
        if not self.hl_cur:
            return
        kw = ' '.join(self.hl_kw_text.get('1.0', 'end').split())
        colors = {k: v.get().strip() for k, v in self.hl_color_vars.items() if v.get().strip().startswith('#')}
        self.hl_langs[self.hl_cur] = {'keywords': kw, 'colors': colors}

    def _hl_fill(self, lang):
        if lang is None:
            self.hl_title.configure(text=T('编辑代码高亮（请先添加语言）'))
            self.hl_kw_text.delete('1.0', 'end')
            for v in self.hl_color_vars.values():
                v.set('')
            return
        self.hl_title.configure(text=T('编辑代码高亮 — %s') % lang)
        d = self.hl_langs.get(lang) or {}
        kw = d.get('keywords') or lang_keywords(lang)
        self.hl_kw_text.delete('1.0', 'end')
        self.hl_kw_text.insert('1.0', kw)
        cols = d.get('colors') or {}
        for k, v in self.hl_color_vars.items():
            v.set(cols.get(k, ''))

    def _hl_on_select(self, e=None):
        sel = self.hl_lb.curselection()
        if not sel:
            return
        new = list(self.hl_langs)[sel[0]]
        if new == self.hl_cur:
            return
        self._hl_save_cur()
        self.hl_cur = new
        self._hl_fill(new)

    def _hl_add(self):
        from tkinter import simpledialog
        name = simpledialog.askstring(T('添加语言'), T('语言名称（如 python / c++ / html）：'), parent=self)
        if not name or not name.strip():
            return
        key = norm_lang(name)
        self._hl_save_cur()
        if key not in self.hl_langs:
            self.hl_langs[key] = {'keywords': '', 'colors': {}}
        self._hl_refresh(select=key)

    def _hl_del(self):
        sel = self.hl_lb.curselection()
        if not sel:
            return
        key = list(self.hl_langs)[sel[0]]
        if not messagebox.askyesno(T('删除语言'), T('删除代码高亮配置「%s」？') % key, parent=self):
            return
        if self.hl_cur == key:
            self.hl_cur = None
        del self.hl_langs[key]
        self._hl_refresh()

    def _hl_from_ui_all(self):
        self._hl_save_cur()
        return {'languages': {k: {'keywords': v.get('keywords') or None,
                                  'colors': v.get('colors') or {}}
                              for k, v in self.hl_langs.items()},
                'hash_not_comment': HL_CFG.get('hash_not_comment')}

    def _hl_import(self):
        import shutil
        fn = filedialog.askopenfilename(parent=self, title=T('导入代码高亮配置'),
                                        filetypes=[(T('高亮配置 JSON'), '*.json'), (T('所有文件'), '*.*')])
        if not fn:
            return
        try:
            with open(fn, 'r', encoding='utf-8') as fh:
                json.load(fh)
            os.makedirs(APP_DIR, exist_ok=True)
            shutil.copyfile(fn, HIGHLIGHT_FILE)
            load_highlight_cfg()
            self._hl_init()
            self._hl_refresh()
        except Exception as ex:
            messagebox.showerror(T('导入代码高亮配置'), T('导入失败：\n%s') % ex, parent=self)

    def _hl_export(self):
        fn = filedialog.asksaveasfilename(parent=self, title=T('导出代码高亮配置'), defaultextension='.json',
                                          initialfile='highlight.json', filetypes=[(T('高亮配置 JSON'), '*.json')])
        if not fn:
            return
        try:
            with open(fn, 'w', encoding='utf-8') as fh:
                json.dump(self._hl_from_ui_all(), fh, ensure_ascii=False, indent=2)
        except Exception as ex:
            messagebox.showerror(T('导出代码高亮配置'), T('导出失败：\n%s') % ex, parent=self)

    def _hl_reset(self):
        self.hl_langs = {k: {'keywords': '', 'colors': {}} for k in DEFAULT_LANGS}
        self.hl_cur = None
        self._hl_refresh()

    # ================= 页面：引用高亮 =================
    def _page_callouts(self, parent):
        th = self.master_app.colors
        s = self.master_app.settings
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(1, weight=1)
        ttk.Label(f, text=T('引用高亮（Callout）'), font=(pick_font(s['body_font']), 11, 'bold')).grid(row=0, column=0, columnspan=2, sticky='w')
        ttk.Label(f, text=T('以 > [!TYPE]（如 > [!WARNING]）开头的引用会使用对应配色；按需添加/删除类型。'),
                  foreground=th['muted']).grid(row=1, column=0, columnspan=2, sticky='nw', pady=(2, 6))
        f.rowconfigure(2, weight=1)

        lf = tk.Frame(f, bg=th['listbg'], highlightthickness=1, highlightbackground=th['border'])
        lf.grid(row=2, column=0, sticky='nsw', padx=(0, 10))
        self.cal_lb = tk.Listbox(lf, width=16, height=14, bd=0, highlightthickness=0, activestyle='none',
                                 exportselection=False, bg=th['listbg'], fg=th['fg'],
                                 selectbackground=th['sel'], selectforeground=th['fg'],
                                 font=(pick_font(s['body_font']), 10))
        self.cal_lb.pack(fill='both', expand=True, padx=2, pady=2)
        self.cal_lb.bind('<<ListboxSelect>>', self._cal_on_select)
        lb_btns = ttk.Frame(f)
        lb_btns.grid(row=3, column=0, sticky='w', pady=(6, 0))
        ttk.Button(lb_btns, text=T('添加'), width=7, command=self._cal_add).pack(side='left', padx=(0, 4))
        ttk.Button(lb_btns, text=T('删除'), width=7, command=self._cal_del).pack(side='left')

        rf = ttk.Frame(f)
        rf.grid(row=2, column=1, sticky='nsew')
        rf.columnconfigure(1, weight=1)
        self.cal_title = ttk.Label(rf, text=T('编辑引用高亮'), font=(pick_font(s['body_font']), 11, 'bold'))
        self.cal_title.grid(row=0, column=0, columnspan=3, sticky='w', pady=(0, 8))
        self.cal_name = tk.StringVar(value='')
        self.cal_fg = tk.StringVar(value='')
        self.cal_bg = tk.StringVar(value='')
        ttk.Label(rf, text=T('名称')).grid(row=1, column=0, sticky='w', padx=(0, 8), pady=4)
        ttk.Entry(rf, textvariable=self.cal_name, width=24).grid(row=1, column=1, sticky='w', pady=4)
        ttk.Label(rf, text=T('高亮色')).grid(row=2, column=0, sticky='w', padx=(0, 8), pady=4)
        ttk.Entry(rf, textvariable=self.cal_fg, width=10).grid(row=2, column=1, sticky='w', pady=4)
        sw1 = tk.Button(rf, text='', width=3, bd=1, relief='solid', cursor='hand2')
        sw1.grid(row=2, column=2, sticky='w', padx=(4, 0), pady=4)
        ttk.Label(rf, text=T('背景色')).grid(row=3, column=0, sticky='w', padx=(0, 8), pady=4)
        ttk.Entry(rf, textvariable=self.cal_bg, width=10).grid(row=3, column=1, sticky='w', pady=4)
        sw2 = tk.Button(rf, text='', width=3, bd=1, relief='solid', cursor='hand2')
        sw2.grid(row=3, column=2, sticky='w', padx=(4, 0), pady=4)
        for var, sw in ((self.cal_fg, sw1), (self.cal_bg, sw2)):
            def pick(v=var):
                from tkinter import colorchooser
                cur = v.get().strip()
                c = colorchooser.askcolor(color=cur if cur.startswith('#') else None, parent=self)[1]
                if c:
                    v.set(c)
            def upd(*a, v=var, sw=sw):
                val = v.get().strip()
                try:
                    sw.configure(bg=val if val.startswith('#') else '#ffffff')
                except Exception:
                    pass
            sw.configure(command=pick)
            var.trace_add('write', upd)
            upd()
        ttk.Label(rf, text=T('「名称」替代原有的 [!xxxxx] 并单独换行显示；\n留空则显示类型名。左侧竖条颜色跟随「高亮色」。'),
                  foreground=th['muted']).grid(row=4, column=0, columnspan=3, sticky='w', pady=(6, 0))

        bar = ttk.Frame(f)
        bar.grid(row=4, column=0, columnspan=2, sticky='w', pady=(12, 0))
        ttk.Button(bar, text=T('导入配置…'), command=self._cal_import).pack(side='left', padx=(0, 6))
        ttk.Button(bar, text=T('导出配置…'), command=self._cal_export).pack(side='left', padx=(0, 6))
        ttk.Button(bar, text=T('恢复默认'), command=self._cal_reset).pack(side='left')
        ttk.Label(f, text=T('导入的配置会保存到主题文件夹（themes/callouts.json）。'),
                  foreground=th['muted']).grid(row=5, column=0, columnspan=2, sticky='w', pady=(8, 0))

        self._cal_init()
        self._cal_refresh()
        return f

    def _cal_init(self):
        data = {}
        for t in sorted(self.master_app.callouts):
            st = self.master_app.callout_style(t)
            data[t] = {'name': st.get('name', ''), 'fg': st['fg'], 'bg': st['bg']}
        self.callout_data = data
        self.cal_cur = None

    def _cal_refresh(self, select=None):
        self.cal_lb.delete(0, 'end')
        for t in self.callout_data:
            self.cal_lb.insert('end', '  ' + t)
        if not self.callout_data:
            self.cal_cur = None
            self.cal_title.configure(text=T('编辑引用高亮（请先添加类型）'))
            self.cal_name.set('')
            self.cal_fg.set('')
            self.cal_bg.set('')
            return
        idx = list(self.callout_data).index(select) if select in self.callout_data else 0
        self.cal_lb.selection_set(idx)
        self.cal_lb.see(idx)
        self.cal_cur = list(self.callout_data)[idx]
        self._cal_fill(self.cal_cur)

    def _cal_save_cur(self):
        if not self.cal_cur:
            return
        fg, bg = self.cal_fg.get().strip(), self.cal_bg.get().strip()
        self.callout_data[self.cal_cur] = {
            'name': self.cal_name.get().strip(),
            'fg': fg if fg.startswith('#') else self.callout_data[self.cal_cur].get('fg', ''),
            'bg': bg if bg.startswith('#') else self.callout_data[self.cal_cur].get('bg', '')}

    def _cal_fill(self, t):
        self.cal_title.configure(text=T('编辑引用高亮 — [!%s]') % t)
        d = self.callout_data.get(t) or {}
        self.cal_name.set(d.get('name', ''))
        self.cal_fg.set(d.get('fg', ''))
        self.cal_bg.set(d.get('bg', ''))

    def _cal_on_select(self, e=None):
        sel = self.cal_lb.curselection()
        if not sel:
            return
        new = list(self.callout_data)[sel[0]]
        if new == self.cal_cur:
            return
        self._cal_save_cur()
        self.cal_cur = new
        self._cal_fill(new)

    def _cal_add(self):
        from tkinter import simpledialog
        name = simpledialog.askstring(T('添加引用类型'), T('类型名称（如 WARNING / NOTE / TIP）：'), parent=self)
        if not name or not name.strip():
            return
        key = name.strip().upper()
        self._cal_save_cur()
        if key not in self.callout_data:
            d = DEFAULT_CALLOUTS.get(key)
            if d:
                self.callout_data[key] = {'name': d.get('name', ''), 'fg': d['fg'], 'bg': d['bg']}
            else:
                th = self.master_app.colors
                self.callout_data[key] = {'name': '', 'fg': th['heading'], 'bg': th['quote_bg']}
        self._cal_refresh(select=key)

    def _cal_del(self):
        sel = self.cal_lb.curselection()
        if not sel:
            return
        key = list(self.callout_data)[sel[0]]
        if not messagebox.askyesno(T('删除引用类型'), T('删除引用高亮配置「[!%s]」？') % key, parent=self):
            return
        if self.cal_cur == key:
            self.cal_cur = None
        del self.callout_data[key]
        self._cal_refresh()

    def _cal_from_ui_all(self):
        self._cal_save_cur()
        return {t: {'name': d.get('name', ''), 'fg': d.get('fg', ''), 'bg': d.get('bg', '')}
                for t, d in self.callout_data.items() if d.get('name') or d.get('fg') or d.get('bg')}

    def _cal_import(self):
        import shutil
        fn = filedialog.askopenfilename(parent=self, title=T('导入引用高亮配置'),
                                        filetypes=[(T('引用高亮配置 JSON'), '*.json'), (T('所有文件'), '*.*')])
        if not fn:
            return
        try:
            with open(fn, 'r', encoding='utf-8') as fh:
                json.load(fh)
            os.makedirs(THEMES_DIR, exist_ok=True)
            shutil.copyfile(fn, CALLOUT_FILE)
            self.master_app.callouts = load_callouts()
            self._cal_init()
            self._cal_refresh()
        except Exception as ex:
            messagebox.showerror(T('导入引用高亮配置'), T('导入失败：\n%s') % ex, parent=self)

    def _cal_export(self):
        fn = filedialog.asksaveasfilename(parent=self, title=T('导出引用高亮配置'), defaultextension='.json',
                                          initialfile='callouts.json', filetypes=[(T('引用高亮配置 JSON'), '*.json')])
        if not fn:
            return
        try:
            with open(fn, 'w', encoding='utf-8') as fh:
                json.dump(self._cal_from_ui_all(), fh, ensure_ascii=False, indent=2)
        except Exception as ex:
            messagebox.showerror(T('导出引用高亮配置'), T('导出失败：\n%s') % ex, parent=self)

    def _cal_reset(self):
        self.callout_data = {k: {'name': v.get('name', ''), 'fg': v['fg'], 'bg': v['bg']} for k, v in DEFAULT_CALLOUTS.items()}
        self.cal_cur = None
        self._cal_refresh()

    # ================= 页面：安全 =================
    def _page_security(self, parent):
        th = self.master_app.colors
        s = self.master_app.settings
        f = ttk.Frame(parent, padding=(6, 4))
        ttk.Label(f, text=T('安全'), font=(pick_font(s['body_font']), 11, 'bold')).pack(anchor='w')
        self.var['ctrl_click'] = tk.BooleanVar(value=bool(s.get('ctrl_click', True)))
        cb = ttk.Checkbutton(f, text=T('按住 Ctrl 访问超链接'), variable=self.var['ctrl_click'])
        cb.pack(anchor='w', pady=(12, 4))
        ttk.Label(f, text=T('勾选后：鼠标悬停在超链接上时，提示中会显示「按住 Ctrl 访问超链接」，\n并且需要按住 Ctrl 点击才会打开链接。\n取消勾选：单击超链接即可打开。\n文件内标题跳转（#锚点）始终无需 Ctrl。'),
                  foreground=th['muted']).pack(anchor='w')
        return f

    # ================= 页面：关于 =================
    def _page_about(self, parent):
        th = self.master_app.colors
        s = self.master_app.settings
        f = ttk.Frame(parent, padding=(6, 4))
        top = ttk.Frame(f)
        top.pack(anchor='w', pady=(4, 10))
        try:
            ic = make_app_icon()
            if ic:
                self._about_ic = ic
                ttk.Label(top, image=ic).pack(side='left', padx=(0, 16))
        except Exception:
            pass
        info = ttk.Frame(top)
        info.pack(side='left')
        ttk.Label(info, text=APP_NAME, font=(pick_font(s['body_font']), 16, 'bold')).pack(anchor='w')
        ttk.Label(info, text=T('版本 %s') % APP_VERSION).pack(anchor='w', pady=2)
        ttk.Label(info, text=T('只读 Markdown 查看器 · 多标签 · 原生 Windows 界面'), foreground=th['muted']).pack(anchor='w')
        ttk.Label(f, text=T('快捷键'), font=(pick_font(s['body_font']), 11, 'bold')).pack(anchor='w', pady=(8, 2))
        keys = [('Ctrl+O', T('打开文件')), ('Ctrl+W', T('关闭当前标签')), ('Ctrl+Tab / Ctrl+Shift+Tab', T('切换标签')),
                (T('Ctrl+加号 / Ctrl+减号 / Ctrl+滚轮'), T('放大 / 缩小字号')), ('Ctrl+0', T('重置字号')),
                ('F5', T('重新加载')),
                (T('悬停超链接'), T('显示指向地址')), (T('Ctrl+单击超链接'), T('打开链接（可在「安全」中关闭）')),
                (T('单击图片'), T('打开对应文件')), (T('单击 #锚点'), T('在文档内跳转'))]
        grid = ttk.Frame(f)
        grid.pack(anchor='w', fill='x')
        for i, (k, v) in enumerate(keys):
            ttk.Label(grid, text=k, font=(pick_font(s['code_font']), 9)).grid(row=i, column=0, sticky='w', padx=(0, 16), pady=1)
            ttk.Label(grid, text=v).grid(row=i, column=1, sticky='w', pady=1)
        ttk.Label(f, text='Python %s · tkinter %s · Pillow %s' % (
            sys.version.split()[0], tk.TkVersion, T('已启用') if HAS_PIL else T('未安装')),
            foreground=th['muted']).pack(anchor='w', pady=(12, 0))
        return f

    # ================= 应用 =================
    def apply(self):
        m = self.master_app
        s = m.settings
        old_lang = i18n.get_lang()
        lname = self.var['lang'].get()
        for code, nm in LANG_NAMES:
            if nm == lname:
                s['lang'] = code
        i18n.set_lang(old_lang)
        s['editor'] = self.var['editor'].get().strip()
        try:
            s['image_width'] = max(0, int(self.var['image_width'].get()))
        except Exception:
            pass
        mode = dict((k, v) for k, v in self._styles()).get(self.var['theme_style'].get(), 'system')
        s['theme_mode'] = mode
        s['theme'] = mode
        tname = self.var['theme_name'].get().strip()
        s['theme_name'] = '' if tname in ('', T('默认')) else tname
        profiles = {}
        for key in ('light', 'dark'):
            pv = self.prof_vars[key]
            prof = {}
            for ck, var in pv.items():
                if ck in ('body_font', 'code_font'):
                    prof[ck] = var.get().strip() or ('Consolas' if ck == 'code_font' else 'Microsoft YaHei UI')
                elif ck == 'font_size':
                    try:
                        prof[ck] = max(8, min(48, int(var.get())))
                    except Exception:
                        pass
                else:
                    val = var.get().strip()
                    if val.startswith('#'):
                        prof[ck] = val
            profiles[key] = prof
        s['theme_profiles'] = profiles
        s['custom_colors'] = {}
        s['ctrl_click'] = bool(self.var['ctrl_click'].get())
        s['restore_pos'] = bool(self.var['restore_pos'].get())
        try:
            s['html_webview'] = bool(self.var['html_webview'].get())
        except Exception:
            pass

        # 代码高亮配置
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            with open(HIGHLIGHT_FILE, 'w', encoding='utf-8') as fh:
                json.dump(self._hl_from_ui_all(), fh, ensure_ascii=False, indent=2)
            load_highlight_cfg()
        except Exception:
            pass

        # 引用高亮配置
        try:
            cfgs = {}
            for t, d in self._cal_from_ui_all().items():
                fg = d.get('fg') or ''
                cfgs[t] = {'fg': fg, 'bg': d.get('bg') or '', 'bar': fg, 'name': d.get('name') or ''}
            save_callouts(cfgs)
            m.callouts = load_callouts()
        except Exception:
            pass

        for ws in m._workspaces:
            ws.zoom_delta = ws.zoom_target = 0
        save_settings(s)
        if s.get('lang', 'zh') != old_lang:
            m.set_language(s.get('lang', 'zh'))
        else:
            m.apply_theme()
        m.on_workspace_changed(m.ws)

    def ok(self):
        self.apply()
        self.destroy()


class AboutDialog(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title(T('关于'))
        self.transient(master.ws.winfo_toplevel())
        self.resizable(False, False)
        self.grab_set()
        th = master.colors
        self.configure(bg=th['winbg'])
        try:
            dark_titlebar(self, master.is_dark)
        except Exception:
            pass
        pad = ttk.Frame(self, padding=22)
        pad.pack(fill='both', expand=True)
        try:
            ic = make_app_icon()
            if ic:
                self._ic = ic
                ttk.Label(pad, image=ic).grid(row=0, column=0, rowspan=4, padx=(0, 18))
        except Exception:
            pass
        ttk.Label(pad, text='%s' % APP_NAME, font=('Microsoft YaHei UI', 14, 'bold')).grid(row=0, column=1, sticky='w')
        ttk.Label(pad, text=T('版本 %s') % APP_VERSION).grid(row=1, column=1, sticky='w', pady=2)
        ttk.Label(pad, text=T('只读 Markdown 查看器  ·  多标签  ·  原生 Windows 界面'), style='Status.TLabel').grid(row=2, column=1, sticky='w')
        ttk.Label(pad, text='Python %s  ·  tkinter %s  ·  Pillow %s' % (
            sys.version.split()[0], tk.TkVersion, T('已启用') if HAS_PIL else T('未安装')), style='Status.TLabel').grid(row=3, column=1, sticky='w', pady=(4, 0))
        ttk.Button(pad, text=T('确定'), command=self.destroy, width=8).grid(row=4, column=0, columnspan=2, pady=(18, 0))
        ttk.Separator(self, orient='horizontal', style='Flat.TSeparator').pack(fill='x', side='bottom')
        self.bind('<Escape>', lambda e: self.destroy())
        self.bind('<Return>', lambda e: self.destroy())
        self.update_idletasks()
        self.geometry('+%d+%d' % (master.ws.winfo_rootx() + 160, master.ws.winfo_rooty() + 140))


def _global_excepthook(exc, cb, tb):
    import traceback
    txt = ''.join(traceback.format_exception(exc, cb, tb))
    try:
        with open(os.path.join(app_base_dir(), 'error.log'), 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S\n') + txt + '\n')
    except Exception:
        pass
    try:
        _r = tk.Tk(); _r.withdraw()
        messagebox.showerror(APP_NAME + T(' - 发生错误'), txt, parent=_r)
        _r.destroy()
    except Exception:
        print(txt)


if __name__ == '__main__':
    sys.excepthook = _global_excepthook
    enable_dpi_awareness()
    inbox = None
    if os.name == 'nt':
        from viewer_instance import FileInbox
        try:
            inbox = FileInbox()
            if inbox.forward(sys.argv[1:]):
                sys.exit(0)
        except OSError:
            # 本地目录不可用时仍能正常打开文档。
            inbox = None
    app = App()
    if inbox and inbox.owner:
        app.receive_files(inbox)
    app.report_callback_exception = _global_excepthook
    app.mainloop()
