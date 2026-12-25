"""Forward Explorer launches to the active viewer in this Windows session."""
import ctypes
import json
import msvcrt
import os
from pathlib import Path
import time
import uuid


class FileInbox:
    def __init__(self, directory=None):
        session = ctypes.c_ulong()
        ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
        base = Path(directory or os.environ.get('LOCALAPPDATA') or Path.home())
        self.folder = base / 'pymdviewer' / ('open-%d' % session.value)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = (self.folder / 'viewer.lock').open('a+b')
        self.lock.seek(0)
        try:
            msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.lock.close()
            self.owner = False
        else:
            self.owner = True

    def forward(self, args):
        if self.owner:
            return False
        paths = [os.path.abspath(p) for p in args if os.path.isfile(p)]
        request = self.folder / (uuid.uuid4().hex + '.json')
        temp = request.with_suffix('.tmp')
        temp.write_text(json.dumps(paths, ensure_ascii=False), encoding='utf-8')
        temp.replace(request)
        # 如果原窗口恰好退出或无响应，撤回请求并在本进程打开。
        for _ in range(60):
            time.sleep(.05)
            if not request.exists():
                return True
        try:
            request.unlink()
        except FileNotFoundError:
            return True
        return False

    def collect(self):
        try:
            requests = list(self.folder.glob('*.json'))
        except OSError:
            return
        for request in requests:
            try:
                data = json.loads(request.read_text(encoding='utf-8'))
                request.unlink()
            except (OSError, ValueError):
                continue
            if isinstance(data, list) and all(isinstance(p, str) for p in data):
                yield data

    def close(self):
        self.lock.close()
