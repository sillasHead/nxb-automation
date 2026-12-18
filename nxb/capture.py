"""Captura via PrintWindow(PW_RENDERFULLCONTENT) no HWND de render.
Funciona em segundo plano e com a janela coberta; NÃO funciona minimizada.
O frame sai normalizado para 1600x900 para que templates e coordenadas independam do tamanho da janela."""
import ctypes
import cv2, numpy as np, win32gui, win32ui
from . import CANON_W, CANON_H
from .window import BsWindow, BlueStacksNotRunning

_PW_CLIENTONLY, _PW_RENDERFULLCONTENT = 1, 2


class CaptureError(RuntimeError):
    pass


def content_rect(img) -> tuple:
    """Retângulo 16:9 do Android dentro do render, descontando faixas pretas (letterbox). Só corta o excesso esperado pela
    proporção (nunca 'come' conteúdo escuro do jogo); a posição da faixa é detectada (topo/baixo ou esquerda/direita)."""
    h, w = img.shape[:2]
    ratio = CANON_W / CANON_H
    if abs(w / h - ratio) < 0.004:
        return 0, 0, w, h
    if w / h < ratio:                     # sobra altura: faixas em cima/embaixo
        ch = round(w / ratio); extra = h - ch
        top = 0
        while top < extra and img[top].max() < 12: top += 1
        bot = 0
        while bot < extra - top and img[h - 1 - bot].max() < 12: bot += 1
        if top + bot < extra - 1:             # sem faixas pretas: o jogo preenche (esticado) toda a área; usa tudo e normaliza
            return 0, 0, w, h
        return 0, min(top, extra), w, ch
    cw = round(h * ratio); extra = w - cw    # sobra largura: faixas nas laterais
    left = 0
    while left < extra and img[:, left].max() < 12: left += 1
    right = 0
    while right < extra - left and img[:, w - 1 - right].max() < 12: right += 1
    if left + right < extra - 1:
        return 0, 0, w, h
    return min(left, extra), 0, cw, h


class Capture:
    def __init__(self, win: BsWindow):
        self.win = win
        self._size = None
        self._res = None

    def _alloc(self, w, h):
        self._free()
        hwnd = self.win.render
        self._hdc = win32gui.GetWindowDC(hwnd)
        self._dc = win32ui.CreateDCFromHandle(self._hdc)
        self._mdc = self._dc.CreateCompatibleDC()
        self._bmp = win32ui.CreateBitmap()
        self._bmp.CreateCompatibleBitmap(self._dc, w, h)
        self._mdc.SelectObject(self._bmp)
        self._size = (w, h)

    def _free(self):
        if self._size is None:
            return
        win32gui.DeleteObject(self._bmp.GetHandle())
        self._mdc.DeleteDC(); self._dc.DeleteDC()
        win32gui.ReleaseDC(self.win.render, self._hdc)
        self._size = None

    def grab(self) -> np.ndarray:
        """Retorna BGR 900x1600."""
        if not self.win.alive():
            raise BlueStacksNotRunning("O BlueStacks foi fechado durante a execução.")
        if self.win.minimized():
            raise CaptureError("Janela minimizada: captura impossível (restaure-a, mesmo que coberta).")
        w, h = self.win.client_size()
        if w < 100 or h < 100:
            raise CaptureError(f"Área de render com tamanho inválido ({w}x{h}).")
        if self._size != (w, h):
            self._alloc(w, h)
        if not ctypes.windll.user32.PrintWindow(self.win.render, self._mdc.GetSafeHdc(),
                                                _PW_CLIENTONLY | _PW_RENDERFULLCONTENT):
            raise CaptureError("PrintWindow falhou.")
        img = np.frombuffer(self._bmp.GetBitmapBits(True), np.uint8).reshape(h, w, 4)[:, :, :3]
        x0, y0, cw, ch = self.win.content = content_rect(img)
        img = img[y0:y0 + ch, x0:x0 + cw]
        if (cw, ch) != (CANON_W, CANON_H):
            img = cv2.resize(img, (CANON_W, CANON_H), interpolation=cv2.INTER_AREA)
        else:
            img = img.copy()
        return img

    def close(self):
        self._free()
