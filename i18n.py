# -*- coding: utf-8 -*-
"""
i18n.py —— 界面多语言（简体中文 / English）
T(中文原文) 在英文模式下查 EN 表返回英文；未收录时回退原文。
"""
LANG = 'zh'

LANG_NAMES = [('zh', '简体中文'), ('en', 'English')]

EN = {
    # ---------- 颜色名 / 主题 ----------
    '字体颜色': 'Text color',
    '背景颜色': 'Background',
    '标题颜色': 'Heading color',
    '标题下划线颜色': 'Heading underline',
    '分割线颜色': 'Divider color',
    '引用前高亮色': 'Quote bar color',
    '引用背景块颜色': 'Quote background',
    '勾选框颜色': 'Checkbox color',
    '超链接颜色': 'Link color',
    '代码块颜色': 'Code block background',
    '悬浮提示框颜色': 'Tooltip background',
    '表格表头颜色': 'Table header',
    '表格线条颜色': 'Table border',
    '文本框颜色': 'Input field',
    '选中高亮颜色': 'Selection color',
    '列表背景色': 'List background',
    '按钮颜色': 'Button color',
    '查看器': 'Viewer',
    '主题': 'Theme',
    '代码高亮': 'Syntax',
    '引用高亮': 'Callouts',
    '安全': 'Security',
    '语言': 'Language',
    '关于': 'About',
    '程序': 'Program',
    '跟随系统': 'Follow system',
    '亮色': 'Light',
    '暗色': 'Dark',
    '默认': 'Default',
    # ---------- 文档内容占位 ----------
    '<span class="img-missing">[图片：%s]</span>': '<span class="img-missing">[Image: %s]</span>',
    '（空文档）': '(empty document)',
    '\n按住 Ctrl 访问超链接': '\nHold Ctrl to open the hyperlink',
    '图片不存在': 'Image not found',
    '标题索引': 'Outline',
    '%d 行  |  UTF-8': '%d lines  |  UTF-8',
    '按 Ctrl+O 或点击「打开文件」选择一个 .md 文件': 'Press Ctrl+O or click "Open" to choose a .md file',
    '欢迎使用': 'Welcome',
    # ---------- 标签菜单 ----------
    '关闭': 'Close',
    '关闭其他': 'Close others',
    '全部关闭': 'Close all',
    '分离到新窗口': 'Detach to new window',
    '移动标签到窗口': 'Move tab to window',
    '合并窗口到': 'Merge window into',
    # ---------- 错误 / 提示 ----------
    ' - 发生错误': ' - Error',
    '无法打开文件：\n%s\n%s': 'Cannot open file:\n%s\n%s',
    '无法移回标签页：\n%s': 'Cannot move tab back:\n%s',
    '无法分离标签页：\n%s': 'Cannot detach tab:\n%s',
    '文件不存在：\n%s': 'File not found:\n%s',
    '无法读取文件：\n%s': 'Cannot read file:\n%s',
    '刷新失败：%s': 'Refresh failed: %s',
    '请先打开一个文件。': 'Please open a file first.',
    '无法启动编辑器：\n%s\n\n可在「设置」中修改编辑器命令。': 'Cannot launch editor:\n%s\n\nYou can change the editor command in Settings.',
    '未找到锚点：%s': 'Anchor not found: %s',
    '文件不存在：%s': 'File not found: %s',
    '字号 %d': 'Font size %d',
    '请先打开一个文件再打印。': 'Please open a file before printing.',
    '生成打印内容失败：\n%s': 'Failed to generate print content:\n%s',
    '已发送到默认打印机': 'Sent to the default printer',
    '已打开打印视图，请在浏览器中按 Ctrl+P 打印': 'Print view opened; press Ctrl+P in the browser to print',
    '无法打开打印视图：\n%s\n%s': 'Cannot open print view:\n%s\n%s',
    # ---------- 工具栏 / 菜单 ----------
    '显示': 'Show',
    '打开文件 (Ctrl+O)': 'Open file (Ctrl+O)',
    '打开': 'Open',
    '在编辑器中打开': 'Open in editor',
    '编辑': 'Edit',
    '刷新 (F5)': 'Refresh (F5)',
    '刷新': 'Refresh',
    '打开历史记录': 'Open history',
    '历史': 'History',
    '显示/隐藏标题索引': 'Toggle outline',
    '索引': 'Outline',
    '打印 (Ctrl+P)': 'Print (Ctrl+P)',
    '打印': 'Print',
    '设置': 'Settings',
    '隐藏工具栏': 'Hide toolbar',
    '隐藏': 'Hide',
    '缩小字号 (Ctrl+-)': 'Zoom out (Ctrl+-)',
    '缩小': 'Zoom out',
    '放大字号 (Ctrl++)': 'Zoom in (Ctrl++)',
    '放大': 'Zoom in',
    '显示工具栏': 'Show toolbar',
    '复制': 'Copy',
    '打开文件…': 'Open file…',
    '打印…': 'Print…',
    '隐藏标题索引': 'Hide outline',
    '显示标题索引': 'Show outline',
    '设置…': 'Settings…',
    '（暂无历史记录）': '(no history)',
    '清除历史记录': 'Clear history',
    '打开 Markdown 文件': 'Open Markdown file',
    'Markdown 文件': 'Markdown files',
    '所有文件': 'All files',
    # ---------- 设置窗口 ----------
    '取消': 'Cancel',
    '确定': 'OK',
    '编辑器命令': 'Editor command',
    '用「在编辑器中打开」时执行；{file} 会替换为当前文件路径。\n留空则用系统默认程序打开。例如：notepad.exe "{file}" 或 code "{file}"':
        'Runs when clicking "Open in editor"; {file} is replaced with the file path.\nLeave empty to use the system default program. E.g. notepad.exe "{file}" or code "{file}"',
    '图片最大宽度（像素）': 'Max image width (px)',
    '0 表示不限制': '0 = unlimited',
    '记忆上次查看位置': 'Remember last reading position',
    '勾选后，重新打开文件会滚动到上次离开时的位置。': 'When checked, reopening a file scrolls back to where you left off.',
    '使用 WebView2 渲染 HTML 块（如 <details> 折叠块）（实验性，并不稳定）':
        'Render HTML blocks with WebView2 (e.g. <details> collapsible blocks) (experimental, unstable)',
    '⚠ WebView2 渲染为实验性功能，并不稳定，可能与部分主题或文档不兼容。':
        '⚠ WebView2 rendering is experimental and unstable; it may be incompatible with some themes or documents.',
    '本机已检测到 WebView2 运行时。': 'WebView2 Runtime detected on this machine.',
    '未检测到 WebView2 运行时，该项不可用（HTML 块将以代码形式显示）。':
        'WebView2 Runtime not detected; this option is unavailable (HTML blocks will be shown as code).',
    '取消勾选则把 HTML 块按源代码显示。': 'When unchecked, HTML blocks are shown as source code.',
    # 语言页
    '界面语言': 'Interface language',
    '选择语言': 'Select language',
    '切换语言并点击「确定」后，界面会立即更新。': 'The UI updates immediately after choosing a language and clicking OK.',
    # 主题页
    '主题配置': 'Theme settings',
    '导入主题（添加到主题文件夹）…': 'Import theme (add to themes folder)…',
    '选择主题': 'Select theme',
    '主题风格': 'Theme style',
    '主题详细配置（亮色 / 暗色各一份）': 'Detailed theme (one light / one dark)',
    '导出自定义主题…': 'Export custom theme…',
    '字体': 'Font',
    '代码块字体': 'Code font',
    '字体大小': 'Font size',
    '导入主题': 'Import theme',
    '主题 JSON': 'Theme JSON',
    '导入失败：\n%s': 'Import failed:\n%s',
    '已添加主题「%s」到主题文件夹。': 'Added theme "%s" to the themes folder.',
    '导出自定义主题（%s）': 'Export custom theme (%s)',
    '导出自定义主题': 'Export custom theme',
    '导出失败：\n%s': 'Export failed:\n%s',
    '已导出到：\n%s': 'Exported to:\n%s',
    # 代码高亮页
    '添加': 'Add',
    '删除': 'Remove',
    '编辑代码高亮': 'Edit syntax highlighting',
    '关键字（空格分隔）。颜色留空则跟随主题。': 'Keywords (space-separated). Leave colors empty to follow the theme.',
    '关键字': 'Keyword',
    '字符串': 'String',
    '数字': 'Number',
    '注释': 'Comment',
    '导入配置…': 'Import config…',
    '导出配置…': 'Export config…',
    '恢复默认': 'Restore defaults',
    '导入的配置会保存到主文件夹（highlight.json）；列表可添加/删除语言。':
        'Imported config is saved to the main folder (highlight.json); languages can be added/removed in the list.',
    '编辑代码高亮（请先添加语言）': 'Edit syntax highlighting (add a language first)',
    '编辑代码高亮 — %s': 'Edit syntax highlighting — %s',
    '添加语言': 'Add language',
    '语言名称（如 python / c++ / html）：': 'Language name (e.g. python / c++ / html):',
    '删除语言': 'Delete language',
    '删除代码高亮配置「%s」？': 'Delete syntax highlighting config "%s"?',
    '导入代码高亮配置': 'Import syntax highlighting config',
    '高亮配置 JSON': 'Highlight config JSON',
    '导出代码高亮配置': 'Export syntax highlighting config',
    # 引用高亮页
    '引用高亮（Callout）': 'Quote highlights (Callouts)',
    '以 > [!TYPE]（如 > [!WARNING]）开头的引用会使用对应配色；按需添加/删除类型。':
        'Quotes starting with > [!TYPE] (e.g. > [!WARNING]) use the matching colors; add or remove types as needed.',
    '编辑引用高亮': 'Edit quote highlight',
    '名称': 'Name',
    '高亮色': 'Highlight color',
    '背景色': 'Background color',
    '「名称」替代原有的 [!xxxxx] 并单独换行显示；\n留空则显示类型名。左侧竖条颜色跟随「高亮色」。':
        '"Name" replaces the original [!xxxxx] and is shown on its own line;\nleave empty to show the type name. The left bar color follows "Highlight color".',
    '导入的配置会保存到主题文件夹（themes/callouts.json）。':
        'Imported config is saved to the themes folder (themes/callouts.json).',
    '编辑引用高亮（请先添加类型）': 'Edit quote highlight (add a type first)',
    '编辑引用高亮 — [!%s]': 'Edit quote highlight — [!%s]',
    '添加引用类型': 'Add quote type',
    '类型名称（如 WARNING / NOTE / TIP）：': 'Type name (e.g. WARNING / NOTE / TIP):',
    '删除引用类型': 'Delete quote type',
    '删除引用高亮配置「[!%s]」？': 'Delete quote highlight config "[!%s]"?',
    '导入引用高亮配置': 'Import quote highlight config',
    '引用高亮配置 JSON': 'Quote highlight config JSON',
    '导出引用高亮配置': 'Export quote highlight config',
    # 安全页
    '按住 Ctrl 访问超链接': 'Hold Ctrl to open hyperlinks',
    '勾选后：鼠标悬停在超链接上时，提示中会显示「按住 Ctrl 访问超链接」，\n并且需要按住 Ctrl 点击才会打开链接。\n取消勾选：单击超链接即可打开。\n文件内标题跳转（#锚点）始终无需 Ctrl。':
        'When checked: hovering a hyperlink shows "Hold Ctrl to open hyperlinks" in the tooltip,\nand you must hold Ctrl while clicking to open it.\nWhen unchecked: a single click opens the link.\nIn-document heading jumps (#anchors) never need Ctrl.',
    # 关于页
    '版本 %s': 'Version %s',
    '只读 Markdown 查看器 · 多标签 · 原生 Windows 界面': 'Read-only Markdown viewer · Tabs · Native Windows UI',
    '只读 Markdown 查看器  ·  多标签  ·  原生 Windows 界面': 'Read-only Markdown viewer  ·  Tabs  ·  Native Windows UI',
    '快捷键': 'Shortcuts',
    '打开文件': 'Open file',
    '关闭当前标签': 'Close current tab',
    '切换标签': 'Switch tabs',
    'Ctrl+加号 / Ctrl+减号 / Ctrl+滚轮': 'Ctrl+Plus / Ctrl+Minus / Ctrl+Wheel',
    '放大 / 缩小字号': 'Zoom in / out',
    '重置字号': 'Reset font size',
    '重新加载': 'Reload',
    '悬停超链接': 'Hover hyperlink',
    '显示指向地址': 'Show target URL',
    'Ctrl+单击超链接': 'Ctrl+Click hyperlink',
    '打开链接（可在「安全」中关闭）': 'Open link (can be disabled in Security)',
    '单击图片': 'Click image',
    '打开对应文件': 'Open the file',
    '单击 #锚点': 'Click #anchor',
    '在文档内跳转': 'Jump within the document',
    '已启用': 'Enabled',
    '未安装': 'Not installed',
}


def set_lang(lang):
    global LANG
    LANG = 'en' if str(lang or '').lower().startswith('en') else 'zh'


def get_lang():
    return LANG


def T(s):
    if LANG == 'zh':
        return s
    return EN.get(s, s)
