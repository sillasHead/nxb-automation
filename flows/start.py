"""Fluxo inicial: do estado atual (qualquer tela conhecida) até a tela inicial do jogo.
title -> toca "Touch Start" -> (notice -> fecha no X) -> home."""
import logging, time
from nxb.engine import Flow
from nxb.screens import SCREENS

log = logging.getLogger("nxb")

# Metadados exibidos no menu (python -m nxb / run.bat sem argumentos)
TITLE = "Iniciar jogo até a tela inicial"
DESCRIPTION = "Abre/volta ao jogo e o leva até a tela inicial, fechando avisos conhecidos. Não gasta nada."
STEPS = ["Home do BlueStacks", "ícone NxB", "título (Touch Start)", "carregando progresso salvo", "título de novo (Touch Start)",
         "download de recursos (às vezes)", "NOW LOADING", "Notice (fecha no X, às vezes)", "tela inicial"]
STATUS = "pronto"
TOUCH_START = (800, 852)   # texto "Touch Start" (centro). Longe do "Log out" (região proibida em screens.py).


class Flow(Flow):
    name = "start"
    start = "identify"

    def state_identify(self, ctx):
        scr = ctx.screen()
        log.info("tela atual: %s", scr)
        if scr == "home":
            return None
        if scr == "title":
            return "touch_start"
        if scr == "loading":
            return "wait_loading"
        if scr and SCREENS[scr].close:
            return "dismiss"
        if scr is None:
            return "wait_unknown"
        raise RuntimeError(f"Tela '{scr}' sem ação definida neste fluxo.")

    def state_wait_unknown(self, ctx):
        """Tela desconhecida no boot (ex.: download de recursos após atualização, com arte/texto variáveis).
        Se a tela está MUDANDO sozinha, é transitória: espera (até 120 s) sem clicar. Se fica parada, é erro -> recuperação."""
        from nxb.vision import changed
        end = time.monotonic() + 120
        prev = ctx.snap().copy(); still = 0
        while time.monotonic() < end:
            ctx.control.sleep(2.0)
            if ctx.screen():
                return "identify"
            cur = ctx.frame.copy()
            still = 0 if changed(prev, cur, thresh=0.5) else still + 1
            prev = cur
            if still >= 8:   # ~16 s sem nenhuma mudança: não é carregamento
                break
        raise RuntimeError("Tela desconhecida parada no boot.")

    def state_touch_start(self, ctx):
        ctx.click(*TOUCH_START)
        ctx.stats.inc("touch_start")
        end, n = time.monotonic() + 90, 0
        while time.monotonic() < end:  # pode haver carregamentos/telas ainda não ensinadas: registra para aprendermos
            ctx.control.sleep(1.0)
            scr = ctx.screen()
            if scr and scr != "title":
                return "identify"
            n += 1
            if n % 3 == 0:
                ctx.failure_shot(f"after_touch_{n:03d}", sub="launch")
            if scr == "title" and n % 10 == 0:
                ctx.click(*TOUCH_START)
        raise RuntimeError("Nenhuma tela conhecida 90 s após o Touch Start.")

    def state_wait_loading(self, ctx):
        end = time.monotonic() + 120
        while ctx.screen() == "loading":
            if time.monotonic() > end:
                raise RuntimeError("Carregamento > 120 s (travado?).")
            ctx.control.sleep(1.0)
        return "identify"

    def state_dismiss(self, ctx):
        scr = SCREENS[ctx.screen()]
        m = ctx.find(scr.close, 0.9)
        ok = ctx.click_and_confirm(*m.center, lambda c: c.screen() != scr.name, timeout=4.0)
        if not ok:
            raise RuntimeError(f"Não consegui fechar '{scr.name}'")
        ctx.stats.inc("popups_dismissed")
        ctx.control.sleep(1.5)
        return "identify"
