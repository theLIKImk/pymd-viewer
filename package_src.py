# -*- coding: utf-8 -*-
"""package_src.py —— 生成源码发布包 release/pymd-viewer-<版本>-src.zip

用法：python package_src.py
只打包运行/构建所需的源码与资源，不含 dist/ build/ __pycache__ 及临时文件。
"""
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))

# 需要打包的文件（相对源码根目录）；目录会递归打包其中除缓存外的文件
SRC_FILES = [
    'LICENSE',
    'README.md',
    'mdviewer.py',
    'viewer_instance.py',
    'windows_drop.py',
    'test_viewer.py',
    'big_test.md',
    'mdparse.py',
    'i18n.py',
    'webview2_host.py',
    'bin/WebView2Loader.dll',
    'THIRD-PARTY-NOTICES.txt',
    'app.ico',
    'pymd viewer.spec',
    'build_exe.bat',
    'PyMDViewer.bat',
    'package_src.py',
    'test_mdparse.py',
    'shot.py',
    '示例.md',
    '示例-html块.md',
    'img/demo.png',
    '技术文档.md',
    'BUILD.md',
]
# 目录内需要排除的文件名/模式
EXCLUDE_PARTS = ('__pycache__', '.git', '.idea', '.vscode', 'error.log')
EXCLUDE_SUFFIX = ('.pyc', '.pyo', '.bak', '.tmp', '.png~')


def app_version():
    try:
        with open(os.path.join(ROOT, 'mdviewer.py'), encoding='utf-8') as f:
            m = re.search(r"^APP_VERSION\s*=\s*'([^']+)'", f.read(), re.M)
        if m:
            return m.group(1)
    except Exception:
        pass
    return '0.0'


def collect():
    out = []
    for rel in SRC_FILES:
        p = os.path.join(ROOT, rel)
        if os.path.isdir(p):
            for base, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in EXCLUDE_PARTS]
                for fn in files:
                    if fn.endswith(EXCLUDE_SUFFIX):
                        continue
                    full = os.path.join(base, fn)
                    out.append(os.path.relpath(full, ROOT).replace('\\', '/'))
        elif os.path.isfile(p):
            out.append(rel.replace('\\', '/'))
        else:
            print('[WARN] missing:', rel)
    return out


def main():
    ver = app_version()
    files = collect()
    rel_dir = os.path.join(ROOT, 'release')
    os.makedirs(rel_dir, exist_ok=True)
    out = os.path.join(rel_dir, 'pymd-viewer-%s-src.zip' % ver)
    # 稳定排序 + 固定时间戳，便于比较两次打包
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in sorted(files):
            z.write(os.path.join(ROOT, rel), 'pymd-viewer/' + rel)
    print('version: %s' % ver)
    print('files:   %d' % len(files))
    for rel in sorted(files):
        print('  + pymd-viewer/' + rel)
    print('zip:     %s  (%.1f KB)' % (out, os.path.getsize(out) / 1024.0))
    return 0


if __name__ == '__main__':
    sys.exit(main())
