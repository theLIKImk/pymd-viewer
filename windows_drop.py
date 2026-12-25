"""Windows 文件拖放和单指平移。原生回调只收集事件，由 Tk 主循环处理。"""
import ctypes as c
from ctypes import wintypes as w

_shell = c.WinDLL('shell32', use_last_error=True)
_controls = c.WinDLL('comctl32', use_last_error=True)
_user = c.WinDLL('user32', use_last_error=True)
_proc = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM,
                      c.c_size_t, c.c_size_t)
_user.GetAncestor.argtypes = (w.HWND, w.UINT)
_user.GetAncestor.restype = w.HWND
_shell.DragAcceptFiles.argtypes = (w.HWND, w.BOOL)
_shell.DragQueryFileW.argtypes = (w.HANDLE, w.UINT, w.LPWSTR, w.UINT)
_shell.DragQueryFileW.restype = w.UINT
_shell.DragFinish.argtypes = (w.HANDLE,)
_controls.SetWindowSubclass.argtypes = (w.HWND, _proc, c.c_size_t, c.c_size_t)
_controls.RemoveWindowSubclass.argtypes = (w.HWND, _proc, c.c_size_t)
_controls.DefSubclassProc.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_controls.DefSubclassProc.restype = c.c_ssize_t
_handlers = {}
_pans = {}


class _GestureConfig(c.Structure):
    _fields_ = [('id', w.DWORD), ('want', w.DWORD), ('block', w.DWORD)]


class _GestureInfo(c.Structure):
    _fields_ = [('size', w.UINT), ('flags', w.DWORD), ('id', w.DWORD),
                ('target', w.HWND), ('x', c.c_short), ('y', c.c_short),
                ('instance', w.DWORD), ('sequence', w.DWORD),
                ('arguments', c.c_ulonglong), ('extra', w.UINT)]


_user.SetGestureConfig.argtypes = (w.HWND, w.DWORD, w.UINT, c.POINTER(_GestureConfig), w.UINT)
_user.GetGestureInfo.argtypes = (w.HANDLE, c.POINTER(_GestureInfo))
_user.CloseGestureInfoHandle.argtypes = (w.HANDLE,)


class _Pan:
    def __init__(self, enqueue):
        self.enqueue = enqueue
        self.previous = None

    def update(self, y, flags):
        if flags & 1 or self.previous is None:  # GF_BEGIN
            self.enqueue(0, True)
        else:
            distance = self.previous - y
            if distance:
                self.enqueue(distance, False)
        self.previous = None if flags & 4 else y  # GF_END


def _enable_pan(hwnd):
    # GID_PAN，允许单指垂直滑动和惯性，禁用水平平移。
    config = _GestureConfig(4, 0x01 | 0x02 | 0x10, 0x04)
    return _user.SetGestureConfig(hwnd, 0, 1, c.byref(config), c.sizeof(config))


def remove_pan(hwnd):
    if _pans.pop(hwnd, None) is not None:
        _controls.RemoveWindowSubclass(hwnd, _on_message, 2)


def accept_pan(hwnd, enqueue):
    if hwnd in _pans:
        return
    if _enable_pan(hwnd) and _controls.SetWindowSubclass(hwnd, _on_message, 2, 0):
        _pans[hwnd] = _Pan(enqueue)


def _paths(drop):
    query = _shell.DragQueryFileW
    try:
        paths = []
        for index in range(query(drop, 0xffffffff, None, 0)):
            size = query(drop, index, None, 0) + 1
            buf = c.create_unicode_buffer(size)
            if query(drop, index, buf, size):
                paths.append(buf.value)
        return paths
    finally:
        _shell.DragFinish(drop)


@_proc
def _on_message(hwnd, msg, wp, lp, key, data):
    if key == 2 and msg == 0x011A:  # WM_GESTURENOTIFY
        _enable_pan(hwnd)
    if key == 2 and msg == 0x0119 and hwnd in _pans:  # WM_GESTURE
        info = _GestureInfo()
        info.size = c.sizeof(info)
        if _user.GetGestureInfo(lp, c.byref(info)) and info.id == 4:
            try:
                _pans[hwnd].update(info.y, info.flags)
            finally:
                _user.CloseGestureInfoHandle(lp)
            return 0
    if key == 1 and msg == 0x0233:  # WM_DROPFILES
        paths = _paths(wp)
        if hwnd in _handlers:
            _handlers[hwnd](paths)
        return 0
    if msg == 0x0082:  # WM_NCDESTROY
        _handlers.pop(hwnd, None)
        _pans.pop(hwnd, None)
        _controls.RemoveWindowSubclass(hwnd, _on_message, key)
    return _controls.DefSubclassProc(hwnd, msg, wp, lp)


def accept_files(child, callback):
    hwnd = _user.GetAncestor(child, 2)  # GA_ROOT
    if hwnd not in _handlers:
        if not _controls.SetWindowSubclass(hwnd, _on_message, 1, 0):
            raise c.WinError(c.get_last_error())
        _shell.DragAcceptFiles(hwnd, True)
    _handlers[hwnd] = callback
