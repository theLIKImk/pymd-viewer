# pymd viewer 构建指南

本文说明如何从源码运行、如何把 `pymd viewer` 打包成单文件 `exe`，以及如何重新生成源码发布包。

## 1. 环境要求

| 项目 | 要求 | 说明 |
| --- | --- | --- |
| 系统 | Windows 10 / 11（x64） | 使用 Windows 原生 API（DWM 深色标题栏、Segoe MDL2 图标字体、WebView2） |
| Python | 3.10 及以上（开发/验证用 3.13） | 运行源码必需；仅使用 `pymd viewer.exe` 时不需要 Python |
| PyInstaller | 6.x（验证用 6.22.3） | 仅构建 exe 时需要，`build_exe.bat` 会自动检测并安装 |
| Pillow | 可选（验证用 11.x） | 工具栏/占位图标、jpg/webp 图片缩放；未安装时仍可运行（仅 PNG/GIF 原图、工具栏显示文字回退） |
| WebView2 Runtime | 可选 | 仅「使用 WebView2 渲染 HTML 块」开启时需要（实验性，默认关闭）；Windows 11 自带、Windows 10 随 Edge 安装 |

> 核心运行（Markdown 解析与渲染、多标签、主题、设置、打印、多语言）**不需要任何第三方 Python 包**。

## 2. 源码结构

```
mdviewer/
├── mdviewer.py            主程序入口（解析渲染、工作区、工具栏、主题、设置窗口）
├── mdparse.py             Markdown 解析器（块级 + 行内）
├── i18n.py                界面多语言（简体中文 / English）
├── webview2_host.py       WebView2 嵌入宿主（纯 ctypes COM，可选 HTML 块渲染）
├── bin/WebView2Loader.dll WebView2 加载器（x64，来自 WebView2 SDK 1.0.2210.55）
├── THIRD-PARTY-NOTICES.txt 第三方许可声明（WebView2 SDK 的 LICENSE.txt / NOTICE.txt 原文）
├── app.ico                应用图标（多尺寸）
├── pymd viewer.spec       PyInstaller 规格文件
├── build_exe.bat          一键构建 exe（Windows 批处理）
├── PyMDViewer.bat         以 Python 方式启动
├── package_src.py         生成源码发布包（release/*.zip）
├── test_mdparse.py        解析器单元测试
├── shot.py                启动并截图（自动化验证辅助，非运行依赖）
├── 示例.md                功能示例
├── 示例-html块.md         <details> HTML 块示例（WebView2 开启时使用）
├── img/demo.png           示例图片
├── 技术文档.md            完整技术文档
└── BUILD.md               本文件
```

## 3. 直接运行源码

```bat
:: 方式一：双击或在命令行执行
PyMDViewer.bat
PyMDViewer.bat "D:\docs\readme.md"

:: 方式二：直接调用 Python（支持传多个文件路径）
python mdviewer.py
python mdviewer.py "readme.md" "技术文档.md"
```

运行解析器单元测试：

```bat
python test_mdparse.py
```

## 4. 一键构建 exe（推荐）

在源码目录双击 `build_exe.bat`，或命令行执行：

```bat
build_exe.bat
:: 自动化/CI 场景可加 --no-pause，结束时不等待按键
build_exe.bat --no-pause
```

脚本流程：

1. 检查 `python` 是否在 PATH 且版本 ≥ 3.10
2. 检查 PyInstaller，缺失时自动 `python -m pip install pyinstaller`
3. 清理旧的 `build\` 与 `dist\`
4. `python -m PyInstaller --noconfirm --clean "pymd viewer.spec"`
5. 检查 `dist\pymd viewer.exe` 是否生成，输出路径与大小

产物：`dist\pymd viewer.exe`（单文件、无控制台窗口，约 30 MB）及同目录的 `dist\THIRD-PARTY-NOTICES.txt`（第三方许可声明）。

运行产物：

```bat
"dist\pymd viewer.exe"
"dist\pymd viewer.exe" "D:\docs\readme.md"
```

## 5. 手动构建（等价命令）

不使用 spec 文件时等价于：

```bat
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "pymd viewer" ^
  --icon app.ico ^
  --add-data "bin\WebView2Loader.dll;bin" ^
  --hidden-import webview2_host ^
  --hidden-import i18n ^
  --hidden-import mdparse ^
  mdviewer.py
```

推荐直接使用 `pymd viewer.spec`（字段含义）：

| 字段 | 值 | 作用 |
| --- | --- | --- |
| `Analysis(['mdviewer.py'])` | 入口脚本 | 分析依赖（`mdparse`、`i18n`、`webview2_host` 被 `mdviewer.py` 直接 import，另列在 `hiddenimports` 防止被裁剪） |
| `datas=[('bin/WebView2Loader.dll', 'bin')]` | 附带 DLL | 冻结后由 `webview2_host.loader_path()` 从 `sys._MEIPASS/bin/` 读取 |
| `hiddenimports=['webview2_host', 'i18n', 'mdparse']` | 隐式导入 | 保证打包进 PYZ |
| `EXE(..., name='pymd viewer')` | 产物名 | 生成 `dist\pymd viewer.exe` |
| `console=False` | 无控制台 | GUI 程序不弹黑框；异常写入 `error.log`（exe 所在目录）与弹窗 |
| `icon=['app.ico']` | 图标 | exe 资源图标与窗口图标来源 |

### 冻结（exe）运行时说明

- `webview2_host.loader_path()`：冻结时优先取 `sys._MEIPASS/bin/WebView2Loader.dll`，源码运行取脚本目录 `bin/WebView2Loader.dll`
- 配置目录：`%APPDATA%\pymdviewer\`（`settings.json`、`themes\`、`highlight.json`、`WebView2\`）
- `error.log`：写到 exe 所在目录（`app_base_dir()`）；源码运行写到 `mdviewer.py` 所在目录
- 单文件 exe 首次启动会解压到 `%TEMP%\_MEIxxxx`，启动稍慢属正常现象

## 6. 构建后验证清单

1. 双击 `dist\pymd viewer.exe`：标题栏显示 `pymd viewer`，工具栏为方形图标按钮，左侧「标题索引」可见
2. 打开 `示例.md`：标题/分割线/表格/图片/引用/代码块正常渲染
3. 打开 `示例-html块.md`：默认 HTML 块以代码显示（WebView2 关闭）；设置 → 查看器勾选「使用 WebView2 渲染 HTML 块」后出现红色不稳定警告，确定后 `<details>` 以可折叠 HTML 渲染
4. 设置 → 语言：切换到 English，界面即时变英文；切回简体中文正常
5. 工具栏「打印」：生成打印 HTML 并尝试发送默认打印机（无关联时用浏览器打开打印视图）
6. 关闭程序，确认 exe 目录无 `error.log`

## 7. 源码发布包

`package_src.py` 把运行所需源码与资源打成一个 zip（根目录 `pymd-viewer/`），**不包含** `dist/`、`build/`、`__pycache__`、截图等临时文件：

```bat
python package_src.py
:: 产物: release\pymd-viewer-<版本>-src.zip
```

版本号取自 `mdviewer.py` 的 `APP_VERSION`。解压后可直接执行 `build_exe.bat` 重新构建 exe。

包含清单：

- `mdviewer.py`、`mdparse.py`、`i18n.py`、`webview2_host.py`
- `bin/WebView2Loader.dll`、`THIRD-PARTY-NOTICES.txt`、`app.ico`
- `pymd viewer.spec`、`build_exe.bat`、`PyMDViewer.bat`、`package_src.py`
- `test_mdparse.py`、`shot.py`
- `示例.md`、`示例-html块.md`、`img/demo.png`
- `技术文档.md`、`BUILD.md`、`THIRD-PARTY-NOTICES.txt`

## 7.1 第三方组件与许可

| 组件 | 位置 | 来源 | 许可 |
| --- | --- | --- | --- |
| `WebView2Loader.dll`（1.0.3856.49，x64，161 KB） | `bin/`；打包后内嵌于 exe 的 `bin/` | NuGet `Microsoft.Web.WebView2` 1.0.2210.55 | BSD 3-Clause（Microsoft Corporation） |
| `app.ico` | 源码根目录 | 本程序自绘生成 | 随本程序 |
| PyInstaller（仅构建时使用） | 构建环境 | PyInstaller 6.x | GPLv2 + bootloader 例外（产物 exe 不受 GPL 约束） |

- `WebView2Loader.dll` 只负责定位并加载系统已安装的 WebView2 Runtime（`msedgewebview2.exe`），本软件不分发 Runtime。
- 该 DLL 缺失时 WebView2 HTML 块渲染不可用（默认本就关闭），其余功能不受影响；从源码运行时没有它仍可正常启动。
- 按 BSD 3-Clause 要求，二进制分发需随附版权声明、条件列表与免责声明：原文完整收录在 `THIRD-PARTY-NOTICES.txt`；`build_exe.bat` 会把它复制到 `dist/`，源码发布包内也包含该文件。分发 `dist\pymd viewer.exe` 时请把 `dist\THIRD-PARTY-NOTICES.txt` 一起发布。

## 8. 常见问题

| 现象 | 处理 |
| --- | --- |
| `python` 不是内部或外部命令 | 安装 Python 3.10+ 并勾选「Add python.exe to PATH」 |
| `Failed to install PyInstaller` | 手动执行 `python -m pip install pyinstaller`，检查网络/镜像源 |
| 打包后启动闪退 | 查看 exe 同目录 `error.log`；或先用源码 `PyMDViewer.bat` 运行排查 |
| exe 被杀毒软件误报 | PyInstaller 单文件打包常见误报，可改用源码运行或对 exe 加白名单 |
| HTML 块不渲染 `<details>` | WebView2 渲染为实验性功能且默认关闭；在 设置 → 查看器 开启，并确认系统已装 WebView2 Runtime；`bin/WebView2Loader.dll` 不可缺失（源码运行时需存在于 `bin/`，exe 已内嵌） |
| 工具栏图标显示为文字 | 未安装 Pillow（`python -m pip install pillow`）时回退为单字文本 |
| 工具栏按钮/设置窗口在暗色下发白 | 确认使用最新源码/最新 exe；旧版配置会在启动时自动迁移（`_ver` → 3） |
| 修改源码后构建仍是旧行为 | 确认最后修改时间，重新执行 `build_exe.bat`（会先清理 `build\`、`dist\`） |
