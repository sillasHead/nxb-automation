"""Entrada por PostMessage no HWND "HD-Player": não move o cursor, não rouba foco, funciona com a janela coberta.
Coordenadas são sempre canônicas (1600x900) e convertidas para o client rect atual."""
import random, time
import win32api, win32con, win32gui
from . import CANON_W, CANON_H
from .window import BsWindow


class Pointer:
    def __init__(self, win: BsWindow, jitter: int = 2):
        self.win = win
        self.jitter = jitter  # px canônicos de variação aleatória no ponto do clique
        self._last = 0.0

    def _to_client(self, x, y):
        w, h = self.win.client_size()
        return int(x * w / CANON_W), int(y * h / CANON_H)

    def _post(self, msg, wparam, x, y):
        cx, cy = self._to_client(x, y)
        win32gui.PostMessage(self.win.input, msg, wparam, win32api.MAKELONG(cx, cy))

    def wake(self):
        """O HD-Player às vezes para de aceitar cliques (observado após ociosidade). Mensagens de ativação +
        mouse leave/enter o reativam (validado experimentalmente). Não altera foco real nem cursor."""
        w = self.win
        win32gui.PostMessage(w.top, win32con.WM_ACTIVATE, win32con.WA_ACTIVE, 0)
        win32gui.PostMessage(w.top, win32con.WM_NCACTIVATE, 1, 0)
        win32gui.PostMessage(w.input, win32con.WM_SETFOCUS, 0, 0)
        win32gui.PostMessage(w.input, win32con.WM_MOUSELEAVE, 0, 0)
        time.sleep(0.25)
        self._post(win32con.WM_MOUSEMOVE, 0, CANON_W // 2, CANON_H // 2)
        time.sleep(0.25)

    def click(self, x: float, y: float, hold: float | None = None):
        if time.monotonic() - self._last > 15:
            self.wake()
        self._last = time.monotonic()
        hold = random.uniform(0.05, 0.15) if hold is None else hold
        x += random.randint(-self.jitter, self.jitter)
        y += random.randint(-self.jitter, self.jitter)
        self._post(win32con.WM_MOUSEMOVE, 0, x, y)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, x, y)
        time.sleep(hold)
        self._post(win32con.WM_LBUTTONUP, 0, x, y)

    def drag(self, x1, y1, x2, y2, duration: float = 0.4, steps: int = 12):
        self._post(win32con.WM_MOUSEMOVE, 0, x1, y1)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, x1, y1)
        for i in range(1, steps + 1):
            time.sleep(duration / steps)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON,
                       x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
        self._post(win32con.WM_LBUTTONUP, 0, x2, y2)

    def chrome_click(self, x: int, y: int):
        """Clique em botão da moldura do BlueStacks (ex.: Home x=561, Recentes x=593, y=17 a 96 dpi) na janela de topo."""
        import ctypes
        scale = ctypes.windll.user32.GetDpiForWindow(self.win.top) / 96
        l = win32api.MAKELONG(int(x * scale), int(y * scale))
        t = self.win.top
        win32gui.PostMessage(t, win32con.WM_MOUSEMOVE, 0, l)
        win32gui.PostMessage(t, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, l)
        time.sleep(0.08)
        win32gui.PostMessage(t, win32con.WM_LBUTTONUP, 0, l)
