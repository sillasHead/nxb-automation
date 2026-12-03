"""Controle start/pause/stop por atalhos globais (RegisterHotKey) — sem hook de teclado — e pela interface (nxb/gui.py).
Ctrl+Alt+P = pausar/retomar   Ctrl+Alt+S = parar   (Ctrl+C no terminal também para)
A interface comanda o farm (processo separado) gravando "pause" / "resume" / "stop" em logs/control_cmd.txt."""
import ctypes, threading
from .engine_paths import ROOT

CMD_FILE = ROOT / "logs" / "control_cmd.txt"
from ctypes import wintypes

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
WM_HOTKEY, WM_QUIT = 0x312, 0x12


class Stopped(Exception):
    pass


class Resumed(Exception):
    """Retomado depois de uma pausa: a tela pode ter mudado enquanto o script esperava (o jogo segue sozinho). O Flow recomeça
    pelo estado inicial, que decide pela tela atual (mesmo tratamento de quando o usuário mexe no BlueStacks)."""


class Control:
    def __init__(self, hotkeys: bool = True, file_commands: bool = False):
        self.stop_ev = threading.Event()
        self.run_ev = threading.Event(); self.run_ev.set()   # limpo = pausado
        self._tid = None
        self.raise_on_resume = False      # ligado pelo Flow.run: retomar de pausa -> Resumed
        if hotkeys:
            threading.Thread(target=self._hotkey_loop, daemon=True, name="hotkeys").start()
        if file_commands:
            try:   # comando de ANTES deste processo existir (execução anterior) não vale; um "parar" dado durante a abertura, sim
                import psutil
                if CMD_FILE.stat().st_mtime < psutil.Process().create_time() - 2: CMD_FILE.unlink()
            except OSError: pass
            threading.Thread(target=self._file_loop, daemon=True, name="cmdfile").start()

    @property
    def paused(self) -> bool:
        return not self.run_ev.is_set()

    def toggle_pause(self):
        (self.run_ev.clear if self.run_ev.is_set() else self.run_ev.set)()

    def stop(self):
        self.stop_ev.set(); self.run_ev.set()  # acorda quem estiver pausado

    def checkpoint(self):
        """Chamado em todo ponto de espera: bloqueia se pausado, levanta Stopped se parado."""
        import time as _t
        t0 = _t.monotonic(); blocked = False
        while not self.run_ev.wait(0.2):
            blocked = True
            if self.stop_ev.is_set():
                break
        if self.stop_ev.is_set():
            raise Stopped()
        if blocked and self.raise_on_resume and _t.monotonic() - t0 > 2.0:
            raise Resumed()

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

    def _file_loop(self):
        import logging
        log = logging.getLogger("nxb")
        while not self.stop_ev.wait(0.3):
            try:
                cmd = CMD_FILE.read_text(encoding="utf-8").strip().lower()
                CMD_FILE.unlink()
            except OSError:
                continue
            if cmd == "stop":
                log.info("Parar pedido pela interface."); self.stop()
            elif cmd == "pause" and not self.paused:
                log.info("Pausado pela interface."); self.run_ev.clear()
            elif cmd == "resume" and self.paused:
                log.info("Retomado pela interface."); self.run_ev.set()
