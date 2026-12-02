"""Robustez entre execuções.
- Trava de instância única (mutex do Windows): duas cópias clicando ao mesmo tempo corromperiam o fluxo.
- Arquivo de estado (logs/run_state.json): só DIAGNÓSTICO/estatísticas. A TELA é a fonte da verdade para decidir o que fazer ao reiniciar;
  nunca retomamos "às cegas" a partir de um estado salvo.
- Aviso sonoro + logs/STATUS.txt quando o script precisa de um humano."""
import ctypes, json, os, time
from datetime import datetime
import win32api, win32event, winerror
from .engine_paths import ROOT

STATE = ROOT / "logs" / "run_state.json"
STATUS = ROOT / "logs" / "STATUS.txt"
_mutex = None


class AlreadyRunning(RuntimeError):
    pass


def acquire_lock():
    global _mutex
    _mutex = win32event.CreateMutex(None, False, "Global\\NxBAutomationSingleton")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        raise AlreadyRunning("Já existe outra instância do script rodando (feche-a antes).")


def release_lock():
    global _mutex
    if _mutex:
        try: win32api.CloseHandle(_mutex)
        except Exception: pass
        _mutex = None


def previous_run() -> dict | None:
    """Estado deixado pela execução anterior (None se não houver)."""
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return None


class RunState:
    def __init__(self, flow: str):
        self.d = {"pid": os.getpid(), "flow": flow, "state": None, "started": _now(), "updated": _now(), "clean_exit": False, "stats": {}}
        STATE.parent.mkdir(exist_ok=True)
        self._write()

    def update(self, state=None, stats=None):
        if state is not None: self.d["state"] = state
        if stats is not None: self.d["stats"] = dict(stats)
        self.d["updated"] = _now(); self._write()

    def finish(self, code: int, reason: str, stats):
        self.d.update(clean_exit=True, exit_code=code, reason=reason, stats=dict(stats), updated=_now()); self._write()

    def _write(self):
        STATE.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), encoding="utf-8")


def _now():
    return datetime.now().isoformat(timespec="seconds")


def notify(msg: str, urgent: bool = True):
    """Precisa de um humano: bipe + arquivo de status (pode ser aberto/monitorado)."""
    STATUS.parent.mkdir(exist_ok=True)
    STATUS.write_text(f"{_now()}  {msg}\n", encoding="utf-8")
    if urgent:
        try:
            for _ in range(3):
                ctypes.windll.user32.MessageBeep(0x10); time.sleep(0.4)
        except Exception:
            pass
