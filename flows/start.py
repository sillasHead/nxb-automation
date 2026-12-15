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
         "download de recursos (às vezes)", "NOW LOADING", "bônus de login (vários; toque)", "Notice (fecha no X, às vezes)", "tela inicial"]
STATUS = "pronto"
TOUCH_START = (800, 852)   # texto "Touch Start" (centro). Longe do "Log out" (região proibida em screens.py).


class Flow(Flow):
    name = "start"
    start = "identify"

    def state_identify(self, ctx):
        scr = ctx.screen()
        log.info("tela atual: %s", scr)
        if scr == "home":
            return "home_settle"
        if scr == "title":
            return "touch_start"
        if scr == "loading":
            return "wait_loading"
        if scr in ("mission_hub", "stage_list", "squad_select", "menu_open", "collecting", "shop", "summon", "summon_ryo", "summon_result"):
            return "go_home"
        if scr == "of_battle":
            return "wait_battle"
        if scr == "title_retry":
            ctx.click(800, 572); ctx.stats.inc("retry_connection"); ctx.control.sleep(5.0); return "identify"
        if scr and SCREENS[scr].tap_close:
            return "tap_close"
        if scr and SCREENS[scr].close:
            return "dismiss"
        if scr is None:
            return "wait_unknown"
        raise RuntimeError(f"Tela '{scr}' sem ação definida neste fluxo.")

    REWARD_HINTS = ("loginbonus", "bonus", "reward", "received", "obtained", "recompensa", "recebido", "presente", "gift")
    from nxb.recovery import SPEND_HINTS as PURCHASE_HINTS   # qualquer palavra de gasto -> não toca em nada
    LOADING_HINTS = ("loading", "download", "mb", "carregando", "saved progress")

    def state_wait_unknown(self, ctx):
        """Tela desconhecida no boot: LÊ o texto logo (OCR a cada ~3 s).
        - popup de bônus/recompensa sem nada de compra: 1º toca no TÍTULO; se o título continuar lá, toca num BOTÃO SEGURO escrito
          (OK/Close/Fechar...). O sucesso é confirmado pelo título ter SUMIDO (não por "a imagem mudou": popups são animados).
          No máximo 2 tentativas por popup; depois disso, erro -> recuperação.
        - carregamento/download -> espera; - qualquer outra coisa por > 20 s -> erro."""
        from nxb import ocr
        from nxb.recovery import SAFE_BUTTONS, NEVER_CLICK
        t0 = time.monotonic(); tries: dict[str, int] = {}
        words = []
        while time.monotonic() - t0 < 120:
            if ctx.screen():
                return "identify"
            words = ocr.read(ctx.frame); text = " ".join(w.norm for w in words)
            title = next((w for w in words if any(h in w.norm for h in self.REWARD_HINTS)), None)
            if title and not any(p in text for p in self.PURCHASE_HINTS):
                n = tries.get(title.norm, 0); tries[title.norm] = n + 1
                if n >= 2:
                    break
                if n == 0:
                    ctx.failure_shot("recompensa_" + title.norm[:20], sub="unknown")   # amostra para aprendermos a tela depois
                    target, how = title, "título"
                else:
                    btns = sorted((w for w in words if w.norm in SAFE_BUTTONS and w.norm not in NEVER_CLICK),
                                  key=lambda w: SAFE_BUTTONS.index(w.norm))
                    if not btns:
                        break
                    target, how = btns[0], f"botão '{btns[0].text}'"
                log.info("Popup '%s': tocando no %s para fechar.", title.text, how)
                ctx.click(*target.center)
                ctx.control.sleep(2.0)
                after = " ".join(w.norm for w in ocr.read(ctx.snap()))
                if title.norm not in after:
                    ctx.stats.inc("rewards_dismissed"); return "identify"
                continue
            if not any(h in text for h in self.LOADING_HINTS) and time.monotonic() - t0 > 20:
                break
            ctx.control.sleep(3.0)
        raise RuntimeError(f"Tela desconhecida no boot (texto: {[w.text for w in words][:8]}).")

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

    def state_home_settle(self, ctx):
        """Os bônus de login aparecem DEPOIS que a home carrega, um após o outro. Só termina quando a home fica estável ~6 s."""
        for _ in range(3):
            ctx.control.sleep(2.0)
            scr = ctx.screen()
            if scr != "home":
                return "identify"
        return None

    def state_go_home(self, ctx):
        from nxb.nav import go_home
        go_home(ctx); return "identify"

    def state_wait_battle(self, ctx):
        """Batalha em andamento (corações já gastos): NUNCA sair; esperar terminar (máx. 7 min)."""
        end = time.monotonic() + 420
        while ctx.screen() == "of_battle":
            if time.monotonic() > end:
                raise RuntimeError("Batalha passou de 7 min.")
            ctx.control.sleep(3.0)
        return "identify"

    def state_tap_close(self, ctx):
        scr = ctx.screen()
        ok = ctx.click_and_confirm(*SCREENS[scr].tap_close, lambda c: c.screen() != scr, timeout=4.0)
        if not ok:
            raise RuntimeError(f"Toque não fechou '{scr}'")
        ctx.stats.inc("rewards_dismissed"); ctx.control.sleep(1.5)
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
