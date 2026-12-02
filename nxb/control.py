"""Controle start/pause/stop por atalhos globais (RegisterHotKey) — sem GUI e sem hook de teclado.
Ctrl+Alt+P = pausar/retomar   Ctrl+Alt+S = parar   (Ctrl+C no terminal também para)"""
import ctypes, threading
from ctypes import wintypes

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
WM_HOTKEY, WM_QUIT = 0x312, 0x12


class Stopped(Exception):
    pass


class Control:
    def __init__(self, hotkeys: bool = True):
        self.stop_ev = threading.Event()
        self.run_ev = threading.Event(); self.run_ev.set()   # limpo = pausado
        self._tid = None
        if hotkeys:
            threading.Thread(target=self._hotkey_loop, daemon=True, name="hotkeys").start()

    @property
    def paused(self) -> bool:
        return not self.run_ev.is_set()

    def toggle_pause(self):
        (self.run_ev.clear if self.run_ev.is_set() else self.run_ev.set)()

    def stop(self):
        self.stop_ev.set(); self.run_ev.set()  # acorda quem estiver pausado

    def checkpoint(self):
        """Chamado em todo ponto de espera: bloqueia se pausado, levanta Stopped se parado."""
        while not self.run_ev.wait(0.2):
            if self.stop_ev.is_set():
                break
        if self.stop_ev.is_set():
            raise Stopped()

    def sleep(self, secs: float):
        if self.stop_ev.wait(secs):
            raise Stopped()
        self.checkpoint()

    def _hotkey_loop(self):
        u = ctypes.windll.user32
        self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
        ok = u.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("P")) and \
             u.RegisterHotKey(None, 2, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("S"))
        if not ok:
            return
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.toggle_pause() if msg.wParam == 1 else self.stop()
