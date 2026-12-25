# -*- mode: python ; coding: utf-8 -*-


import re
from pathlib import Path
from PyInstaller.utils.win32.versioninfo import (
    VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct,
)

source = Path(SPECPATH, "mdviewer.py").read_text(encoding="utf-8")
version = re.search(r"^APP_VERSION = '([0-9.]+)'", source, re.M).group(1)
numbers = tuple(map(int, version.split("."))) + (0,)
metadata = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers, fileType=1),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "pymd viewer"),
            StringStruct("ProductName", "pymd viewer"),
            StringStruct("FileVersion", version),
            StringStruct("ProductVersion", version),
        ])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

a = Analysis(
    ['mdviewer.py'],
    pathex=[],
    binaries=[],
    datas=[('bin/WebView2Loader.dll', 'bin')],
    hiddenimports=['webview2_host', 'i18n', 'mdparse'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='pymd viewer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=metadata,
    icon=['app.ico'],
)
