"""Localiza a janela do BlueStacks e os HWNDs filhos. Os handles mudam a cada execução: sempre resolver dinamicamente."""
import ctypes, time
from dataclasses import dataclass
import psutil, win32con, win32gui, win32process

ctypes.windll.user32.SetProcessDPIAware()  # coordenadas em pixels físicos


class WindowNotFound(RuntimeError):
    pass


class BlueStacksNotRunning(WindowNotFound):
    pass


@dataclass
class BsWindow:
    top: int      # janela de nível superior (moldura, anúncios, barra lateral)
    input: int    # filho "HD-Player": recebe as mensagens de mouse
    render: int   # filho "BlueStacksApp": superfície do jogo, alvo do PrintWindow

    def alive(self) -> bool:
        return all(win32gui.IsWindow(h) for h in (self.top, self.input, self.render))

    def minimized(self) -> bool:
        return bool(win32gui.IsIconic(self.top))

    def client_size(self) -> tuple[int, int]:
        _, _, w, h = win32gui.GetClientRect(self.render)
        return w, h


def find_window(instance_title: str = "BlueStacks App Player") -> BsWindow:
    """Procura a janela do HD-Player. Para multi-instância, passe o título da instância."""
    found: list[BsWindow] = []

    def on_top(h, _):
        if win32gui.GetWindowText(h) != instance_title:
            return
        try:
            if psutil.Process(win32process.GetWindowThreadProcessId(h)[1]).name() != "HD-Player.exe":
                return
        except psutil.Error:
            return
        kids: dict[str, int] = {}

        def on_child(c, _):
            if win32gui.GetClassName(c) == "BlueStacksApp":
                kids["render"] = c
            elif win32gui.GetWindowText(c) == "HD-Player":
                kids["input"] = c
        win32gui.EnumChildWindows(h, on_child, None)
        if len(kids) == 2:
            found.append(BsWindow(h, kids["input"], kids["render"]))

    win32gui.EnumWindows(on_top, None)
    if not found:
        raise BlueStacksNotRunning(f"Janela '{instance_title}' (HD-Player.exe) não encontrada ou sem jogo carregado.")
    return found[0]


def ensure_ready(instance_title: str = "BlueStacks App Player", timeout: float = 15.0) -> BsWindow:
    """Defesa de partida: BlueStacks fechado -> BlueStacksNotRunning; minimizado -> restaura e maximiza."""
    win = find_window(instance_title)  # levanta BlueStacksNotRunning se não houver janela/jogo
    if win.minimized():
        win32gui.ShowWindow(win.top, win32con.SW_RESTORE)
    if win32gui.GetWindowPlacement(win.top)[1] != win32con.SW_SHOWMAXIMIZED:
        win32gui.ShowWindow(win.top, win32con.SW_SHOWMAXIMIZED)
    end = time.monotonic() + timeout
    while any(v < 100 for v in win.client_size()):
        if time.monotonic() > end:
            raise WindowNotFound("Janela do BlueStacks não ficou utilizável após restaurar.")
        time.sleep(0.25)
    time.sleep(0.5)
    return win
