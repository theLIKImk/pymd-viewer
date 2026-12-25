# -*- coding: utf-8 -*-
"""
webview2_host.py —— 轻量 WebView2 嵌入宿主（仅用 ctypes 调用 bin/WebView2Loader.dll + COM 接口，零第三方依赖）

用途：在 tkinter 窗口中嵌入原生 WebView2 控件（HWND 子窗口），渲染 HTML 片段
（如 Markdown 中的 <details>/<summary> 等 HTML 块）。多个宿主共享同一个 WebView2 环境。

接口定义与 WebView2 SDK 1.0.2210.55 的 WebView2.h 一致：
  ICoreWebView2Environment  {B96D755E-0319-4E92-A296-23436F46A1FC}
  ICoreWebView2Controller   {4D00C0D1-9434-4EB6-8078-8697A560334F}
  ICoreWebView2             {76ECEACB-0462-4D94-AC83-423A6793775E}
  ICoreWebView2Settings     {E562E4F0-D7FA-43AC-8D71-C05150499F00}
"""
import ctypes
import os
import sys
import uuid

HRESULT = ctypes.c_long
S_OK = 0
E_NOINTERFACE = ctypes.c_long(-2147467262).value
IID_IUNKNOWN = uuid.UUID('{00000000-0000-0000-C000-000000000046}').bytes_le

IID_ICoreWebView2Environment = uuid.UUID('{B96D755E-0319-4E92-A296-23436F46A1FC}').bytes_le
IID_ICoreWebView2Controller = uuid.UUID('{4D00C0D1-9434-4EB6-8078-8697A560334F}').bytes_le
IID_ICoreWebView2 = uuid.UUID('{76ECEACB-0462-4D94-AC83-423A6793775E}').bytes_le
IID_ICoreWebView2Settings = uuid.UUID('{E562E4F0-D7FA-43AC-8D71-C05150499F00}').bytes_le
IID_ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler = uuid.UUID('{4E8A3389-C9D8-4BD2-B6B5-124FEE6CC14D}').bytes_le
IID_ICoreWebView2CreateCoreWebView2ControllerCompletedHandler = uuid.UUID('{6C4819F3-C9B7-4260-8127-C9F5BDE7F68C}').bytes_le
IID_ICoreWebView2WebMessageReceivedEventHandler = uuid.UUID('{57213F19-00E6-49FA-8E07-898EA01ECBD2}').bytes_le

QUERYINTERFACE = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
ADDREF = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
RELEASE = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
INVOKE3 = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, HRESULT, ctypes.c_void_p)
INVOKE_MSG = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


class _ComObj(ctypes.Structure):
    _fields_ = [('lpVtbl', ctypes.c_void_p), ('ref', ctypes.c_long)]


# 原生 COM 指针不计入 Python 引用计数。异步创建过程中即使标签已关闭，
# 也必须保留 vtable 及 ctypes 回调，直到原生调用方 Release。
_pinned_handlers = {}


class _Handler:
    """手工实现的 COM 回调对象（IUnknown + 一个 Invoke 方法）。"""

    def __init__(self, iid, invoke_proto, invoke_cb):
        self._iid = iid
        self._qi = QUERYINTERFACE(self._query_interface)
        self._add = ADDREF(self._add_ref)
        self._rel = RELEASE(self._release)
        self._inv = invoke_proto(invoke_cb)
        vtbl = (ctypes.c_void_p * 4)(
            ctypes.cast(self._qi, ctypes.c_void_p).value,
            ctypes.cast(self._add, ctypes.c_void_p).value,
            ctypes.cast(self._rel, ctypes.c_void_p).value,
            ctypes.cast(self._inv, ctypes.c_void_p).value,
        )
        self._vtbl = vtbl
        self._obj = _ComObj(lpVtbl=ctypes.cast(vtbl, ctypes.c_void_p).value, ref=1)
        self.ptr = ctypes.cast(ctypes.byref(self._obj), ctypes.c_void_p).value

    def _query_interface(self, this, riid, ppv):
        try:
            g = ctypes.string_at(riid, 16)
        except Exception:
            return E_NOINTERFACE
        if g == self._iid or g == IID_IUNKNOWN:
            self._add_ref(this)
            ppv[0] = this
            return S_OK
        ppv[0] = None
        return E_NOINTERFACE

    def _add_ref(self, this):
        self._obj.ref += 1
        _pinned_handlers[self.ptr] = self
        return self._obj.ref

    def _release(self, this):
        self._obj.ref -= 1
        if self._obj.ref == 1:
            _pinned_handlers.pop(self.ptr, None)
        return self._obj.ref


def _method(ptr, index, restype, *argtypes):
    """按 vtable 下标（不含 IUnknown 3 个方法）取接口方法函数；调用时第一个参数传接口指针作为 this。"""
    if isinstance(ptr, int):
        ptr = ctypes.c_void_p(ptr)
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    fnptr = ctypes.cast(ctypes.c_void_p(vtbl), ctypes.POINTER(ctypes.c_void_p))[index + 3]   # 跳过 QI/AddRef/Release
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(fnptr)


def _com_addref(ptr):
    """对 COM 接口指针调用 AddRef（回调传入的接口是借用引用，需 AddRef 才能跨回调保留）。"""
    if isinstance(ptr, int):
        ptr = ctypes.c_void_p(ptr)
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    fnptr = ctypes.cast(ctypes.c_void_p(vtbl), ctypes.POINTER(ctypes.c_void_p))[1]
    proto = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
    return proto(fnptr)(ptr)


def _com_release(ptr):
    if not ptr:
        return
    if isinstance(ptr, int):
        ptr = ctypes.c_void_p(ptr)
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    fnptr = ctypes.cast(ctypes.c_void_p(vtbl), ctypes.POINTER(ctypes.c_void_p))[2]
    proto = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
    return proto(fnptr)(ptr)


class RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long), ('right', ctypes.c_long), ('bottom', ctypes.c_long)]


_loader = None


def loader_path():
    if getattr(sys, 'frozen', False):
        base = getattr(sys, '_MEIPASS', None) or os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(base, 'bin', 'WebView2Loader.dll')
    return p if os.path.isfile(p) else None


def runtime_available():
    """系统是否安装了 WebView2 Runtime（读注册表）。"""
    if sys.platform != 'win32':
        return False
    try:
        import winreg
        for root, key in ((winreg.HKEY_LOCAL_MACHINE,
                           r'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'),
                          (winreg.HKEY_LOCAL_MACHINE,
                           r'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'),
                          (winreg.HKEY_CURRENT_USER,
                           r'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}')):
            try:
                with winreg.OpenKey(root, key) as k:
                    pv = winreg.QueryValueEx(k, 'pv')[0]
                if pv and pv != '0.0.0.0':
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def available():
    return bool(runtime_available() and loader_path())


def _get_loader():
    global _loader
    if _loader is None:
        lp = loader_path()
        if not lp:
            raise OSError('WebView2Loader.dll not found')
        _loader = ctypes.WinDLL(lp)
        fn = _loader.CreateCoreWebView2EnvironmentWithOptions
        fn.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p]
        fn.restype = HRESULT
    return _loader


# ---------------- 共享的 WebView2 环境 ----------------
_env = None
_env_creating = False
_env_waiters = []
_env_handler = None
_COM_INITED = False


def _ensure_com():
    global _COM_INITED
    if not _COM_INITED:
        _COM_INITED = True
        try:
            ctypes.windll.ole32.CoInitializeEx(None, 2)      # COINIT_APARTMENTTHREADED
        except Exception:
            pass


def _env_done(this, result, env_ptr):
    global _env, _env_creating
    _env_creating = False
    if result == S_OK and env_ptr:
        _com_addref(env_ptr)
        _env = env_ptr
    waiters = list(_env_waiters)
    _env_waiters.clear()
    for cb in waiters:
        cb(_env)
    return S_OK


def _ensure_env(user_data_dir, callback):
    global _env_creating, _env_handler
    _ensure_com()
    if _env:
        callback(_env)
        return
    _env_waiters.append(callback)
    if _env_creating:
        return
    _env_creating = True
    loader = _get_loader()
    try:
        os.makedirs(user_data_dir, exist_ok=True)
    except Exception:
        pass
    _env_handler = _Handler(IID_ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler, INVOKE3, _env_done)
    hr = loader.CreateCoreWebView2EnvironmentWithOptions(None, user_data_dir, None, _env_handler.ptr)
    if hr != S_OK:
        _env_creating = False
        _env_waiters.clear()
        raise OSError('CreateCoreWebView2EnvironmentWithOptions failed: 0x%08X' % (hr & 0xffffffff))


class WebView2Host:
    """把一个 WebView2 控件挂到给定父 HWND 下。所有方法需在创建它的线程（UI 线程）调用。
    创建后需持续运行消息循环（tkinter mainloop 即可），初始化完成时回调 on_ready(self)。"""

    def __init__(self, parent_hwnd, user_data_dir, on_ready=None, on_message=None, dispatch=None):
        self.parent_hwnd = parent_hwnd
        self.user_data_dir = user_data_dir
        self.on_ready = on_ready
        self.on_message = on_message
        self._dispatch = dispatch
        self._message_token = None
        self.env = None
        self.controller = None
        self.webview = None
        self._ready = False
        self._closed = False
        self._handlers = []
        self._html_pending = None
        self._bounds = (0, 0, 0, 0)
        self._visible = False
        self._failed = False
        self._create_controller()

    def _notify(self, callback, *args):
        if self._closed or callback is None:
            return
        if self._dispatch:
            self._dispatch(self._deliver, (callback, args))
        else:
            self._deliver(callback, args)

    def _deliver(self, callback, args):
        if not self._closed:
            callback(*args)

    def _create_controller(self):
        try:
            _ensure_env(self.user_data_dir, self._start_with_env)
        except Exception:
            self._failed = True
            if os.environ.get('MDVIEWER_WV2_DEBUG'):
                import traceback
                traceback.print_exc()

    def _start_with_env(self, env):
        try:
            if self._closed or self._failed:
                return
            if not env or not ctypes.windll.user32.IsWindow(ctypes.c_void_p(self.parent_hwnd)):
                self._failed = True
                return
            self.env = env
            h = _Handler(IID_ICoreWebView2CreateCoreWebView2ControllerCompletedHandler, INVOKE3,
                         self._controller_created)
            self._handlers.append(h)
            fn = _method(self.env, 0, HRESULT, ctypes.c_void_p, ctypes.c_void_p)   # CreateCoreWebView2Controller
            hr = fn(self.env, self.parent_hwnd, h.ptr)
            if hr != S_OK:
                self._failed = True
        except Exception:
            self._failed = True
            if os.environ.get('MDVIEWER_WV2_DEBUG'):
                import traceback
                traceback.print_exc()

    def _controller_created(self, this, result, ctrl_ptr):
        try:
            if result == S_OK and ctrl_ptr and self._closed:
                _method(ctrl_ptr, 21, HRESULT)(ctrl_ptr)
                return S_OK
            if result != S_OK or not ctrl_ptr:
                self._failed = True
                return S_OK
            self.controller = ctrl_ptr
            _com_addref(self.controller)
            # get_CoreWebView2 (vtable index 22)
            get = _method(self.controller, 22, HRESULT, ctypes.POINTER(ctypes.c_void_p))
            wv = ctypes.c_void_p()
            if get(self.controller, ctypes.byref(wv)) != S_OK or not wv.value:
                self._failed = True
                return S_OK
            self.webview = wv.value
            # settings (vtable 0) → ICoreWebView2Settings
            get_settings = _method(self.webview, 0, HRESULT, ctypes.POINTER(ctypes.c_void_p))
            st = ctypes.c_void_p()
            if get_settings(self.webview, ctypes.byref(st)) == S_OK and st.value:
                # ICoreWebView2Settings: put_IsWebMessageEnabled(3)=1, put_AreDevToolsEnabled(9)=0,
                # put_IsStatusBarEnabled(7)=0, put_AreDefaultContextMenusEnabled(11)=0, put_IsZoomControlEnabled(15)=0
                for idx, val in ((3, 1), (9, 0), (7, 0), (11, 0), (15, 0)):
                    try:
                        _method(st.value, idx, HRESULT, ctypes.c_int)(st.value, val)
                    except Exception:
                        pass
                _com_release(st.value)
            # add_WebMessageReceived (31)
            if self.on_message is not None:
                hm = _Handler(IID_ICoreWebView2WebMessageReceivedEventHandler, INVOKE_MSG,
                              self._msg_received)
                self._handlers.append(hm)
                tok = ctypes.c_int64()
                add = _method(self.webview, 31, HRESULT, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int64))
                if add(self.webview, hm.ptr, ctypes.byref(tok)) == S_OK:
                    self._message_token = tok.value
            self._ready = True
            if self._bounds[2] > 0 and self._bounds[3] > 0:
                self.set_bounds(*self._bounds)
            self.set_visible(self._visible)
            if self._html_pending is not None:
                html, self._html_pending = self._html_pending, None
                self.load_html(html)
            self._notify(self.on_ready, self)
        except Exception:
            self._failed = True
            if os.environ.get('MDVIEWER_WV2_DEBUG'):
                import traceback
                traceback.print_exc()
        return S_OK

    def _msg_received(self, this, sender, args):
        if self._closed or not args:
            return S_OK
        msg = ctypes.c_wchar_p()
        try:
            get = _method(args, 2, HRESULT, ctypes.POINTER(ctypes.c_wchar_p))
            if get(args, ctypes.byref(msg)) == S_OK and msg.value:
                self._notify(self.on_message, msg.value)
        finally:
            if msg:
                ctypes.windll.ole32.CoTaskMemFree(ctypes.cast(msg, ctypes.c_void_p))
        return S_OK

    # ---------- 对外方法 ----------
    @property
    def ready(self):
        return self._ready

    @property
    def failed(self):
        return self._failed

    def load_html(self, html):
        if self._closed:
            return
        if not self._ready:
            self._html_pending = html
            return
        try:
            fn = _method(self.webview, 3, HRESULT, ctypes.c_wchar_p)   # NavigateToString
            fn(self.webview, html)
        except Exception:
            pass

    def set_font_size(self, points):
        """直接更新 HTML 字号，保留折叠状态与控制器。"""
        if not self.ready:
            return
        script = "document.body.style.fontSize='%dpx'" % int(points)
        execute = _method(self.webview, 26, HRESULT, ctypes.c_wchar_p, ctypes.c_void_p)
        execute(self.webview, script, None)

    def set_bounds(self, x, y, w, h):
        self._bounds = (x, y, w, h)
        if not self._ready or not self.controller:
            return
        try:
            fn = _method(self.controller, 3, HRESULT, RECT)
            fn(self.controller, RECT(int(x), int(y), int(x + w), int(y + h)))
        except Exception:
            pass

    def set_visible(self, vis):
        self._visible = bool(vis)
        if not self._ready or not self.controller:
            return
        try:
            fn = _method(self.controller, 1, HRESULT, ctypes.c_int)    # put_IsVisible
            fn(self.controller, 1 if vis else 0)
        except Exception:
            pass

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._ready = False
        self.on_ready = self.on_message = self._dispatch = None
        self._html_pending = None
        if self._start_with_env in _env_waiters:
            _env_waiters.remove(self._start_with_env)
        try:
            if self.webview and self._message_token is not None:
                remove = _method(self.webview, 32, HRESULT, ctypes.c_int64)
                remove(self.webview, self._message_token)
                self._message_token = None
        finally:
            try:
                if self.controller:
                    _method(self.controller, 21, HRESULT)(self.controller)
            finally:
                _com_release(self.webview)
                _com_release(self.controller)
                self.controller = self.webview = self.env = None
                self._handlers.clear()
