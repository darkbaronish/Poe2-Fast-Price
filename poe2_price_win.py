"""poe2-price for Windows (standard library only: tkinter + ctypes).

Press Ctrl+C on an item in Path of Exile 2 → the clipboard changes → the price shows in a small box next
to the mouse cursor for a few seconds. The box stays on top, never takes focus and lets clicks through.
A box is used instead of a toast because Windows hides notifications while a full-screen game runs.

  poe2-price.exe            start (only one copy runs)
  poe2-price.exe --quit     close the running copy
  poe2-price.exe --update   download prices now

Prices: %LOCALAPPDATA%\\poe2-price\\prices.json, refreshed every 24 hours.
"""
import ctypes, ctypes.wintypes as wt, os, sys, threading, time
import tkinter as tk
import tkinter.font as tkfont

if getattr(sys, 'frozen', False):
    sys.path.insert(0, os.path.dirname(sys.executable))
else:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import poe2_price_core as core  # noqa: E402

APPDIR = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'poe2-price')
PRICES = os.path.join(APPDIR, 'prices.json')
SHOW_MS = 7000
POLL_MS = 150
MAIN_TITLE = 'poe2-price-main-window'

user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
user32.GetClipboardSequenceNumber.restype = wt.DWORD
user32.OpenClipboard.argtypes = [wt.HWND]
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

CF_UNICODETEXT = 13
GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_TOPMOST = \
    0x80000, 0x20, 0x80, 0x08000000, 0x8
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
HWND_TOPMOST = wt.HWND(-1)
SWP_NOSIZE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x10, 0x40
WM_CLOSE = 0x10
ERROR_ALREADY_EXISTS = 183


def read_clipboard():
    for _ in range(5):                      # the game may hold the clipboard briefly
        if user32.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        return None
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else None
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


class App:
    def __init__(self):
        self.db = core.PriceDB(PRICES)
        self.root = tk.Tk()
        self.root.title(MAIN_TITLE)
        self.root.withdraw()
        self.root.protocol('WM_DELETE_WINDOW', self.root.destroy)
        self.seq = user32.GetClipboardSequenceNumber()
        self.hide_job = None
        self._build_popup()
        threading.Thread(target=self.db.get, daemon=True).start()   # warm up prices in the background
        self.root.after(POLL_MS, self.poll)
        self.root.after(3600 * 1000, self.hourly)

    def _build_popup(self):
        p = self.popup = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.attributes('-topmost', True)
        p.attributes('-alpha', 0.93)
        p.configure(bg='#16161c', highlightthickness=1, highlightbackground='#c8a95a')
        self.f_title = tkfont.Font(family='Segoe UI', size=12, weight='bold')
        self.f_norm = tkfont.Font(family='Segoe UI', size=10)
        self.f_bold = tkfont.Font(family='Segoe UI', size=10, weight='bold')
        self.f_ital = tkfont.Font(family='Segoe UI', size=9, slant='italic')
        self.frame = tk.Frame(p, bg='#16161c', padx=10, pady=8)
        self.frame.pack()
        p.update_idletasks()
        self.hwnd = user32.GetParent(p.winfo_id()) or p.winfo_id()
        ex = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED | WS_EX_TRANSPARENT |
                              WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST)
        p.attributes('-alpha', 0.93)        # re-apply transparency after WS_EX_LAYERED
        user32.ShowWindow(self.hwnd, SW_HIDE)

    def poll(self):
        try:
            seq = user32.GetClipboardSequenceNumber()
            if seq != self.seq:
                self.seq = seq
                text = read_clipboard()
                if text and text.startswith('Item Class:'):
                    threading.Thread(target=self._lookup, args=(text,), daemon=True).start()
        finally:
            self.root.after(POLL_MS, self.poll)

    def _lookup(self, text):
        try:
            res = core.lookup(text, self.db.get())
        except Exception as e:
            res = ('poe2-price', [(f'error: {e}', False, True)])
        if res:
            self.root.after(0, self.show, *res)

    def show(self, title, lines):
        for w in self.frame.winfo_children():
            w.destroy()
        tk.Label(self.frame, text=title, font=self.f_title, fg='#e8c872', bg='#16161c', anchor='w',
                 justify='left').pack(fill='x')
        for t, b, i in lines:
            font = self.f_bold if b else self.f_ital if i else self.f_norm
            fg = '#ffffff' if b else '#9a9aa6' if i else '#d6d6dc'
            tk.Label(self.frame, text=t, font=font, fg=fg, bg='#16161c', anchor='w',
                     justify='left').pack(fill='x')
        self.popup.update_idletasks()
        w, h = self.popup.winfo_reqwidth(), self.popup.winfo_reqheight()
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        sw, sh = self.popup.winfo_screenwidth(), self.popup.winfo_screenheight()
        x = pt.x + 24 if pt.x + 24 + w < sw else pt.x - 24 - w
        y = min(max(pt.y - h // 2, 0), sh - h)
        self.popup.geometry(f'{w}x{h}+{x}+{y}')
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, x, y, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
        self.hide_job = self.root.after(SHOW_MS, lambda: user32.ShowWindow(self.hwnd, SW_HIDE))

    def hourly(self):
        threading.Thread(target=self.db.get, daemon=True).start()   # re-downloads when older than 24 hours
        self.root.after(3600 * 1000, self.hourly)

    def run(self):
        self.root.mainloop()


def main():
    args = sys.argv[1:]
    if '--quit' in args:
        h = user32.FindWindowW(None, MAIN_TITLE)
        if h:
            user32.PostMessageW(h, WM_CLOSE, 0, 0)
        return
    if '--update' in args:
        core.download(PRICES)
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # correct cursor position and text size on high-DPI screens
    except Exception:
        pass
    kernel32.CreateMutexW(None, False, 'Local\\poe2-price-single-instance')
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return                                           # already running
    App().run()


if __name__ == '__main__':
    main()
