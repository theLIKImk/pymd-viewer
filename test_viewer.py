"""Run with python test_viewer.py on a desktop with Tk."""
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

import mdviewer as viewer


class ViewerTest(unittest.TestCase):
    def setUp(self):
        settings = dict(viewer.DEFAULTS, positions={}, outline_visible=True, outline_width=220)
        for mock in (patch.object(sys, 'argv', ['test']), patch.object(viewer, 'save_settings'),
                     patch.object(viewer, 'load_settings', return_value=settings)):
            mock.start()
            self.addCleanup(mock.stop)
        self.app = viewer.App()
        self.addCleanup(self.app.destroy)
        self.app.geometry('980x700+3000+3000')
        self.errors = []
        self.app._on_error = lambda typ, exc, tb: self.errors.append(exc)
        self.app._wv_ok = False
        self.ws = self.app.ws
        self.wait(lambda: self.ws.outline_scroll.winfo_ismapped(), .12)

    def wait(self, ready, minimum=0):
        start = time.monotonic()
        while time.monotonic() - start < 12:
            self.app.update()
            if self.errors:
                raise self.errors[0]
            if time.monotonic() - start >= minimum and ready():
                return
            time.sleep(.005)
        self.fail('Tk did not settle')

    def test_navigation(self):
        path = Path(__file__).with_name('big_test.md')
        start = time.monotonic()
        self.app.open_file(str(path))
        v = self.app.current_view()
        ws = self.ws
        self.wait(lambda: v._has_content and not v._rendering)
        print('Document and outline ready in %.3fs' % (time.monotonic() - start))
        self.assertEqual(ws.outline_lb.size(), 401)
        self.assertLess(ws.outline_scroll.get()[1], 1)
        ws.outline_lb.event_generate('<MouseWheel>', delta=-40)
        self.wait(lambda: ws.outline_lb.yview()[0] > 0)
        ws.outline_lb.see(200)
        ws.outline_lb.selection_set(200)
        ws._outline_on_click()
        self.wait(lambda: .42 < v.top_fraction() < .58, .15)
        pos = v.top_fraction()
        ws.outline_sep.event_generate('<ButtonPress-1>', x=2, y=5)
        ws.outline_sep.event_generate('<B1-Motion>', x=82, y=5)
        ws.outline_sep.event_generate('<ButtonRelease-1>', x=82, y=5)
        self.wait(lambda: ws.outline_panel.winfo_width() == 300 and not v._rendering, .25)
        self.assertEqual(self.app.settings['outline_width'], 300)
        self.assertEqual(ws.outline_lb.curselection(), (200,))
        self.assertAlmostEqual(v.top_fraction(), pos, delta=.02)
        self.app.zoom(1)
        self.app.zoom(-1)
        self.app.reload(True)
        self.app.reload(True)
        self.wait(lambda: not v._load and not v._rendering and not v._jobs, .3)
        self.assertAlmostEqual(v.top_fraction(), pos, delta=.02)
        self.assertEqual(len(v._deferred), 1200)
        self.assertLess(sum(bool(w.children) for w in v.text.winfo_children()), 50)
        before = v.top_fraction()
        v.text.event_generate('<MouseWheel>', delta=-120)
        self.wait(lambda: v.top_fraction() > before and 'wheel' not in v._jobs)
        for fraction in (.9, .05, .55, .99, 0):
            v.text.yview_moveto(fraction)
            self.wait(lambda: v._visible_frames and 'viewport' not in v._jobs, .08)
            self.assertLess(len(v.text.window_names()), 40)
            self.assertAlmostEqual(v.top_fraction(), fraction, delta=.015)
        self.app.close_tab()
        self.assertEqual(ws.outline_lb.size(), 0)
        self.app.open_file(str(path))
        self.app.close_tab()
        self.wait(lambda: not ws.doc_views(), .1)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows gestures')
    def test_touch_and_in_place_zoom(self):
        import ctypes as c
        import windows_drop as native
        app, ws = self.app, self.ws
        app.open_file(str(Path(__file__).with_name('big_test.md')))
        view = app.current_view()
        self.wait(lambda: view._has_content and not view._rendering and view._visible_frames)

        def swipe(widget):
            hwnd = widget.winfo_id()
            self.assertIn(hwnd, native._pans)
            sequence = iter([(410, 1), (330, 0), (290, 2), (270, 4)])

            def read(handle, ptr):
                info = c.cast(ptr, c.POINTER(native._GestureInfo)).contents
                info.id = 4
                info.y, info.flags = next(sequence)
                return True

            with (patch.object(native._user, 'GetGestureInfo', side_effect=read),
                  patch.object(native._user, 'CloseGestureInfoHandle') as close):
                for _ in range(4):
                    native._on_message(hwnd, 0x119, 0, 1, 2, 0)
                self.assertEqual(close.call_count, 4)
            self.wait(lambda: not app._pan_events)

        swipe(ws.outline_lb)
        self.assertGreater(ws.outline_lb.yview()[0], 0)
        self.assertEqual(view.top_fraction(), 0)
        swipe(view.text)
        self.assertGreater(view.top_fraction(), 0)
        view.text.yview_moveto(.5)
        self.wait(lambda: bool(view._fits), .3)
        before = view.top_fraction()
        swipe(next(iter(view._fits)))
        self.assertGreater(view.top_fraction(), before)
        self.wait(lambda: True, .15)
        first = view.text.index('@0,0')
        body = view._font()
        old = body.cget('size')
        with patch.object(view, 'render', side_effect=AssertionError('full rebuild')):
            for _ in range(3):
                view.text.event_generate('<Control-MouseWheel>', delta=120)
            self.wait(lambda: ws.zoom_job is None and 'fit' not in view._jobs)
            self.assertEqual(body.cget('size'), old + 3)
            self.assertEqual(view.text.index('@0,0').split('.')[0], first.split('.')[0])
            app.zoom(0)
            self.wait(lambda: ws.zoom_job is None)
            self.assertEqual(body.cget('size'), old)
        app.close_tab()
        self.assertEqual(set(native._pans), {ws.outline_lb.winfo_id()})

    def test_windows(self):
        from tempfile import TemporaryDirectory
        from concurrent.futures import ThreadPoolExecutor
        from viewer_instance import FileInbox

        root = self.ws
        app = self.app
        folder = Path(__file__).parent
        app.open_file(str(folder / 'big_test.md'))
        second = app.detach_entry(root, root.active)
        self.wait(lambda: second.tools.toolbar.winfo_ismapped())
        self.assertIs(app.ws, second)
        with patch.object(viewer.filedialog, 'askopenfilename', return_value=str(folder / '示例.md')):
            second.tools.open_btn.event_generate('<Button-1>')
        self.assertEqual(len(second.doc_views()), 2)
        third = app.detach_entry(second, second.active)
        self.wait(lambda: third.tools.toolbar.winfo_ismapped())
        self.assertIs(app.ws, third)
        app.toggle_outline()
        app.zoom(1)
        self.assertTrue(second.outline_visible)
        self.assertFalse(third.outline_visible)
        self.assertEqual(second.zoom_delta, 0)
        self.wait(lambda: third.zoom_delta == 1)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        inbox = FileInbox(tmp.name)
        self.addCleanup(inbox.close)
        self.assertTrue(inbox.owner)
        app.receive_files(inbox)
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(FileInbox(tmp.name).forward, [str(folder / 'BUILD.md')])
            self.wait(future.done)
            self.assertTrue(future.result())
        self.assertEqual(len(third.doc_views()), 2)
        app._destroy_workspace(root)
        self.assertEqual(len(app._workspaces), 2)
        self.assertEqual(app.state(), 'withdrawn')
        app.merge_windows(third, second)
        self.wait(lambda: all(v.blocks is not None for v in second.doc_views()))
        self.assertEqual(app._workspaces, [second])
        self.assertEqual(len(second.doc_views()), 3)
        self.assertEqual(Path(app.current_view().path).name, 'BUILD.md')
        app.open_file(str(folder / 'BUILD.md'))
        self.assertEqual(len(second.doc_views()), 3)
        second.invoke(second.shortcuts['<Control-w>'])
        self.assertEqual(len(second.doc_views()), 2)
        app.apply_theme('dark')
        self.wait(lambda: second.tools.toolbar.winfo_ismapped())
        self.assertEqual(second.tools.toolbar.cget('background'), app.colors['winbg'])
        self.assertTrue(all(v.th is app.colors for v in second.doc_views()))

    @unittest.skipUnless(sys.platform == 'win32', 'Windows shell')
    def test_drop_print_and_zoom(self):
        import ctypes as c
        import struct
        import tempfile
        import windows_drop

        def drop(ws, paths):
            hwnd = windows_drop._user.GetAncestor(ws.winfo_id(), 2)
            self.assertIn(hwnd, windows_drop._handlers)
            names = '\0'.join(str(p) for p in paths) + '\0\0'
            data = struct.pack('<5I', 20, 0, 0, 0, 1) + names.encode('utf-16-le')
            kernel = c.windll.kernel32
            kernel.GlobalAlloc.restype = kernel.GlobalLock.restype = c.c_void_p
            handle = c.c_void_p(kernel.GlobalAlloc(0x42, len(data)))
            c.memmove(kernel.GlobalLock(handle), data, len(data))
            kernel.GlobalUnlock(handle)
            c.windll.user32.SendMessageW(c.c_void_p(hwnd), 0x233, handle, 0)

        folder = Path(__file__).parent
        sample = folder / '示例-html块.md'
        drop(self.ws, [folder / 'BUILD.md', sample, folder / 'mdviewer.py'])
        self.wait(lambda: len(self.ws.doc_views()) == 2 and self.app.current_view()._has_content)
        target = self.app.detach_entry(self.ws, self.ws.active)
        self.wait(lambda: target.winfo_ismapped())
        drop(target, [folder / 'big_test.md'])
        self.wait(lambda: len(target.doc_views()) == 2)
        v = target.doc_views()[0]
        target.select(target.tabs[0])
        self.wait(lambda: v._has_content and not v._rendering)
        with tempfile.TemporaryDirectory() as temp, patch.object(tempfile, 'gettempdir', return_value=temp), \
                patch.object(c.windll.shell32, 'ShellExecuteW', return_value=33) as send:
            html = Path(self.app.print_document(v)).read_text(encoding='utf8')
            send.assert_called_once()
            self.assertEqual(html.count('<details open'), 2)
            self.assertIn('<table>', html)
            self.assertIn('<strong>双击标签关闭</strong>', html)
        for delta in [120] * 20 + [-120] * 11:
            v.text.event_generate('<Control-MouseWheel>', delta=delta)
        self.wait(lambda: target.zoom_job is None and not v._rendering)
        self.assertEqual(target.zoom_delta, 3)
        self.assertEqual(self.ws.zoom_delta, 0)

    def test_details(self):
        fragment = '<details>\n<summary>标题</summary>\n\n**加粗**\n\n<details>\n\n- `<b>`\n\n</details>\n</details>'
        html = viewer.expand_html_block(fragment, '')
        self.assertIn('<strong>加粗</strong>', html)
        self.assertIn('<li><code>&lt;b&gt;</code></li>', html)
        self.assertEqual(html.count('</details>'), 2)

    def test_nested(self):
        self.app.open_file(str(Path(__file__).with_name('示例.md')))
        v = self.app.current_view()
        self.wait(lambda: v._has_content and not v._rendering)
        v.render(viewer.parse('> # Heading\n>\n> > nested\n\n```python\nprint(1)\n```'), v.base_dir)
        self.wait(lambda: not v._rendering, .1)
        self.assertEqual(len(v.text.window_names()), 2)
        with patch.object(self.app, 'webview_available', return_value=True):
            v.render([('html', '<div>test</div>')], v.base_dir)
            self.assertEqual(len(v._wv_pending), 1)
            v.render(viewer.parse('# After HTML'), v.base_dir)
        self.wait(lambda: not v._rendering, .08)
        self.assertFalse(v._wv_hosts)


if __name__ == '__main__':
    unittest.main()
