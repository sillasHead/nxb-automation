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
        self.wake_enabled = True
        self._down = None   # (x, y) enquanto um toque está pressionado

    def _to_client(self, x, y):
        """Canônico (1600x900) -> client do HD-Player, usando a área real do Android (sem as faixas pretas)."""
        if self.win.content:
            x0, y0, w, h = self.win.content
        else:
            x0 = y0 = 0; w, h = self.win.client_size()
        return int(x0 + x * w / CANON_W), int(y0 + y * h / CANON_H)

    def _post(self, msg, wparam, x, y):
        cx, cy = self._to_client(x, y)
        win32gui.PostMessage(self.win.input, msg, wparam, win32api.MAKELONG(cx, cy))

    def wake(self):
        """O HD-Player às vezes para de aceitar QUALQUER clique (no jogo e na Home do BlueStacks; observado após ociosidade/troca de
        foco). Mensagens de ativação + mouse leave/enter o reativam (validado nos dois casos). Não altera foco real nem cursor."""
        if not self.wake_enabled:
            return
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
        hold = random.uniform(0.1, 0.22) if hold is None else hold   # toques > ~0.4 s viram long-press e falham (medido)
        x += random.randint(-self.jitter, self.jitter)
        y += random.randint(-self.jitter, self.jitter)
        self._post(win32con.WM_MOUSEMOVE, 0, x, y)
        time.sleep(random.uniform(0.12, 0.25))   # "hover" antes de pressionar: o launcher do BlueStacks ignora cliques sem isso (medido)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, x, y)
        self._down = (x, y)
        time.sleep(hold)
        self._post(win32con.WM_LBUTTONUP, 0, x, y)
        self._down = None

    def tap(self, x: float, y: float, hold: float = 0.025):
        """Toque RÁPIDO (sem o 'hover' de 0,12-0,25 s do click): para martelar um botão já visível em batalha (ex.: soltar de trap).
        Não usar em menus/launcher (lá o hover é necessário)."""
        self._last = time.monotonic()
        x += random.randint(-self.jitter, self.jitter)
        y += random.randint(-self.jitter, self.jitter)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, x, y)
        self._down = (x, y)
        time.sleep(hold)
        self._post(win32con.WM_LBUTTONUP, 0, x, y)
        self._down = None

    def key(self, vk: int, hold: float = 0.02):
        """Tecla por PostMessage (WM_KEYDOWN/UP) no HD-Player: sem foco real, sem mexer no teclado do usuário.
        O BlueStacks pode ignorar (mapeamento de teclas dele costuma ler entrada real): quem usa confere o efeito."""
        sc = win32api.MapVirtualKey(vk, 0)
        for hwnd in (self.win.input,):
            win32gui.PostMessage(hwnd, win32con.WM_KEYDOWN, vk, 1 | (sc << 16))
            time.sleep(hold)
            win32gui.PostMessage(hwnd, win32con.WM_KEYUP, vk, 1 | (sc << 16) | (1 << 30) | (1 << 31))

    def release(self):
        """Solta um toque pressionado (ex.: Ctrl+C no meio de um arrasto), para o jogo não ficar com o dedo "preso"."""
        if self._down:
            self._post(win32con.WM_LBUTTONUP, 0, *self._down)
            self._down = None

    def drag(self, x1, y1, x2, y2, duration: float = 0.4, steps: int = 12):
        self._post(win32con.WM_MOUSEMOVE, 0, x1, y1)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, x1, y1)
        self._down = (x2, y2)
        for i in range(1, steps + 1):
            time.sleep(duration / steps)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON,
                       x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
        self._post(win32con.WM_LBUTTONUP, 0, x2, y2)
        self._down = None

    def hold_drag(self, x1, y1, x2, y2, hold: float = 1.5):
        """Pressiona em (x1,y1), arrasta até (x2,y2) e SEGURA `hold` s (ex.: direcional da batalha), depois solta."""
        self._post(win32con.WM_MOUSEMOVE, 0, x1, y1); time.sleep(0.15)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, x1, y1); self._down = (x1, y1)
        for i in range(1, 7):
            time.sleep(0.04)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, x1 + (x2 - x1) * i / 6, y1 + (y2 - y1) * i / 6)
        self._down = (x2, y2)
        end = time.monotonic() + hold
        while time.monotonic() < end:                 # reenvia a posição para o jogo manter o direcional pressionado
            time.sleep(0.15); self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, x2, y2)
        self._post(win32con.WM_LBUTTONUP, 0, x2, y2); self._down = None

    def hold_wiggle(self, cx, cy, dx, dy, hold: float = 2.0, sway: float = 0.35, period: float = 0.5):
        """Segura o direcional na direção (dx,dy) por `hold` s, inclinando levemente para os dois lados (±`sway` da direção,
        em zigue-zague) para soltar o personagem quando ele "gruda" numa parede no caminho até o canto."""
        import math
        r = 110
        self._post(win32con.WM_MOUSEMOVE, 0, cx, cy); time.sleep(0.1)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, cx, cy); self._down = (cx, cy)
        base = math.atan2(dy, dx); t0 = time.monotonic()
        while (el := time.monotonic() - t0) < hold:
            a = base + sway * math.sin(2 * math.pi * el / period)
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, x, y); self._down = (x, y)
            time.sleep(0.04)
        self._post(win32con.WM_LBUTTONUP, 0, *self._down); self._down = None

    def circle(self, cx, cy, r: float = 90, duration: float = 1.5, steps: int = 24):
        """Pressiona no centro do direcional e dá UMA VOLTA completa com raio r, depois solta."""
        import math
        self._post(win32con.WM_MOUSEMOVE, 0, cx, cy); time.sleep(0.15)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, cx, cy); self._down = (cx, cy)
        self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, cx, cy - r); time.sleep(0.05)
        for i in range(1, steps + 1):
            a = -math.pi / 2 + 2 * math.pi * i / steps
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, x, y); self._down = (x, y)
            time.sleep(duration / steps)
        self._post(win32con.WM_LBUTTONUP, 0, *self._down); self._down = None

    def chrome_click(self, dx: int, y: int):
        """Clique num botão da barra superior do BlueStacks (janela de topo). `dx` é a distância, a 96 dpi, a partir da BORDA ESQUERDA
        da área do jogo: a barra de anúncios muda de largura entre maximizado/restaurado, mas os botões ficam fixos em relação ao jogo
        (medido: Home dx=244, Recentes dx=276, y=17)."""
        import ctypes
        scale = ctypes.windll.user32.GetDpiForWindow(self.win.top) / 96
        rl = win32gui.ClientToScreen(self.win.render, (0, 0))[0] - win32gui.ClientToScreen(self.win.top, (0, 0))[0]
        l = win32api.MAKELONG(int(rl + dx * scale), int(y * scale))
        t = self.win.top
        win32gui.PostMessage(t, win32con.WM_MOUSEMOVE, 0, l)
        time.sleep(0.15)
        win32gui.PostMessage(t, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, l)
        time.sleep(0.1)
        win32gui.PostMessage(t, win32con.WM_LBUTTONUP, 0, l)
