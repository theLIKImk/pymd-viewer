# -*- coding: utf-8 -*-
"""启动 App，打开 md，截图后自动关闭。python shot.py [md] [out.png] [scroll]
截图失败不影响程序；程序自身的异常会打到 stderr 和 error.log。"""
import os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
import mdviewer


def main():
    md = sys.argv[1] if len(sys.argv) > 1 else '示例.md'
    out = sys.argv[2] if len(sys.argv) > 2 else '_shot.png'
    scroll = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    mdviewer.enable_dpi_awareness()
    app = mdviewer.App()
    app.geometry('1000x760+40+30')
    app.report_callback_exception = lambda *a: (traceback.print_exception(*a), app.destroy())

    def go():
        try:
            app.open_file(os.path.abspath(md))
            app.update()
            if scroll:
                app.current_view().text.yview_moveto(scroll)
        except Exception:
            traceback.print_exc()
            app.destroy()

    def shot():
        try:
            from PIL import ImageGrab
            app.update()
            x, y = app.winfo_rootx(), app.winfo_rooty()
            w, h = app.winfo_width(), app.winfo_height()
            img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
            img.save(out)
            print('saved', out, img.size, flush=True)
        except Exception:
            traceback.print_exc()
        finally:
            app.destroy()

    app.after(200, go)
    app.after(1500, shot)
    app.mainloop()


if __name__ == '__main__':
    main()
