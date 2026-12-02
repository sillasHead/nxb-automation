"""Localiza a janela do BlueStacks e os HWNDs filhos. Os handles mudam a cada execução: sempre resolver dinamicamente."""
import ctypes, time
from dataclasses import dataclass
import psutil, win32api, win32con, win32gui, win32process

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
    # Área real do Android (x, y, w, h) dentro do client do render. O BlueStacks mantém o Android em 16:9 e preenche o resto com
    # faixas pretas quando a área muda de proporção (ex.: a barra de anúncios muda de largura). Atualizada a cada captura.
    content: tuple | None = None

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


def _work_area(hwnd):
    mon = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
    return win32api.GetMonitorInfo(mon)["Work"]   # (l, t, r, b) sem a barra de tarefas


def _maximized_ok(win) -> bool:
    return (win32gui.GetWindowPlacement(win.top)[1] == win32con.SW_SHOWMAXIMIZED
            and tuple(win32gui.GetWindowRect(win.top)) == tuple(_work_area(win.top)))


def fit_to_screen(win: "BsWindow"):
    """Maximiza pelo BOTÃO DE MAXIMIZAR DO PRÓPRIO BlueStacks (barra superior, a 82 px da borda direita, y=17, a 96 dpi).
    NÃO usar ShowWindow(SW_MAXIMIZE)/SetWindowPos/MoveWindow: o BlueStacks (Qt sem moldura) fica maior que a tela e deslocado
    (observado: origem -318,-49 e 2095 px de largura) e os cliques passam a cair errado. O botão alterna maximizar/restaurar,
    então confirmamos a geometria a cada tentativa."""
    import ctypes
    if win.minimized():
        win32gui.ShowWindow(win.top, win32con.SW_RESTORE); time.sleep(1.0)
    for _ in range(3):
        if _maximized_ok(win):
            return
        scale = ctypes.windll.user32.GetDpiForWindow(win.top) / 96
        w = win32gui.GetClientRect(win.top)[2]
        l = win32api.MAKELONG(int(w - 82 * scale), int(17 * scale))
        win32gui.PostMessage(win.top, win32con.WM_MOUSEMOVE, 0, l); time.sleep(0.2)
        win32gui.PostMessage(win.top, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, l); time.sleep(0.1)
        win32gui.PostMessage(win.top, win32con.WM_LBUTTONUP, 0, l); time.sleep(2.0)
    if not _maximized_ok(win):
        raise WindowNotFound("Não consegui maximizar o BlueStacks pelo botão dele. Maximize manualmente e rode de novo.")


def ensure_ready(instance_title: str = "BlueStacks App Player", timeout: float = 15.0) -> BsWindow:
    """Defesa de partida: BlueStacks fechado -> BlueStacksNotRunning; minimizado/não maximizado -> maximiza pelo botão do BlueStacks."""
    win = find_window(instance_title)  # levanta BlueStacksNotRunning se não houver janela/jogo
    fit_to_screen(win)
    end = time.monotonic() + timeout
    while any(v < 100 for v in win.client_size()):
        if time.monotonic() > end:
            raise WindowNotFound("Janela do BlueStacks não ficou utilizável após restaurar.")
        time.sleep(0.25)
    time.sleep(0.5)
    return win
