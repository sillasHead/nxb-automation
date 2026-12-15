"""Jogo OFICIAL (15/12): repete a Battle 4 (Ninja Way Mission > Naruto's Return) em Auto.
Ciclo: lista -> Next -> squad -> OK ♥3 -> batalha -> Result (Touch, 2x; Level Up se subir) -> "Confirm Mission" -> Try Again ♥3.
Gasta SÓ corações. Sem corações, volta à lista ("Yes") e ESPERA recuperar (nunca toca em "+" nem em nada pago)."""
import logging, re, time
from nxb import config, ocr
from nxb.engine import Flow as BaseFlow
from nxb.recovery import Unrecoverable
from nxb.vision import find
from flows.roundup_shura_ex import read_hearts

log = logging.getLogger("nxb")

TITLE = "Repetir a Battle 4 (Naruto's Return) — jogo oficial"
DESCRIPTION = ("Repete a Battle 4 da Ninja Way Mission em Auto pelo botão Try Again (3♥). Comece com o jogo na Ninja Way Mission, "
               "no detalhe da fase ou em qualquer tela do ciclo. Sem corações, espera recuperarem.")
STEPS = ["Battle 4", "Next", "OK ♥3", "batalha (Auto)", "Result / Level Up", "Try Again"]
STATUS = "em teste"

COST = 3
TOUCH = (800, 840)
BTN_TRY, BTN_YES = (570, 685), (1030, 685)
BTN_OK, BTN_NEXT, BTN_MODE = (800, 840), (1148, 842), (797, 833)
MODE_ROI = (690, 810, 220, 50)      # "Manual" / "Semi-Auto" / "Auto" (precisa ser EXATAMENTE Auto: semi não usa skills)
LEVELUP_LP = (900, 610, 200, 60)    # "28/28" no popup de Level Up
BATTLE_NAME = (60, 290, 290, 35)    # "Battle 4" no painel de detalhe da fase


class Flow(BaseFlow):
    name = "repetir_fase"
    start = "identify"

    def __init__(self):
        self.max_rounds = config.flow_get(self.name, "rodadas", 15)
        self.rounds = 0
        self.hearts = None          # sabido (lido ou descontado); None = preciso ler na lista
        self.counted = True

    def _done(self):
        return self.rounds >= self.max_rounds

    def state_identify(self, ctx):
        end = time.monotonic() + 60
        while time.monotonic() < end:
            scr = ctx.screen()
            state = {"of_confirm": "confirm", "of_result": "result", "of_level_up": "result", "of_squad": "squad",
                     "stage_list": "stage", "of_ninja_way": "cards", "of_battle": "battle"}.get(scr)
            if state:
                return state
            if find(ctx.frame, "of_result_logo", 0.8, (0, 10, 380, 120)):     # 2ª tela do Result (só os itens)
                return "result"
            ctx.control.sleep(1.0)
        ctx.failure_shot("repetir_fase_desconhecida", sub="unknown")
        raise Unrecoverable("Tela que não conheço por mais de 60 s (print em logs/unknown). Não toquei em nada.")

    def state_cards(self, ctx):
        if self._done():
            return None
        m = find(ctx.snap(), "of_battle4", 0.9, (80, 400, 1440, 90))
        if not m or not ctx.click_and_confirm(*m.center, lambda c: c.screen() == "stage_list", timeout=6):
            raise Unrecoverable("Não abri o card Battle 4.")
        return "stage"

    def _read_hearts(self, ctx):
        have, _ = read_hearts(ctx)
        if have is None:
            raise RuntimeError("Não consegui ler os corações no topo da tela.")
        self.hearts = have
        return have

    def state_stage(self, ctx):
        if self._done():
            return None
        name = "".join(w.norm for w in ocr.read(ctx.snap(), BATTLE_NAME))
        if "battle4" not in name.replace(" ", ""):
            raise Unrecoverable(f"A fase aberta não é a Battle 4 (li '{name}'). Não toquei.")
        if self._read_hearts(ctx) < COST:
            log.info("Corações %d < %d: esperando recuperarem (checo a cada 2 min).", self.hearts, COST)
            ctx.stats["modo"] = "esperando corações"
            ctx.control.sleep(120)
            return "identify"
        if not ctx.click_and_confirm(*BTN_NEXT, lambda c: c.screen() == "of_squad", timeout=8):
            raise RuntimeError("Next não levou à seleção de squad.")
        return "squad"

    def state_squad(self, ctx):
        if self._done():
            return None
        if self._read_hearts(ctx) < COST:
            ctx.click_and_confirm(52, 45, lambda c: c.screen() != "of_squad", timeout=6)     # seta de voltar
            return "identify"
        return self._spend(ctx, BTN_OK, "of_squad")

    def state_confirm(self, ctx):
        if self._done() or self.hearts is None or self.hearts < COST:
            if not ctx.click_and_confirm(*BTN_YES, lambda c: c.screen() != "of_confirm", timeout=8):
                raise RuntimeError("O 'Yes' do Confirm Mission não respondeu.")
            ctx.control.sleep(2.0)
            return None if self._done() else "identify"
        return self._spend(ctx, BTN_TRY, "of_confirm")

    def _spend(self, ctx, button, screen):
        """Único ponto que gasta corações. Um toque só confirmado pela saída da tela."""
        ctx.allow = {"hearts"}
        try:
            ok = ctx.click_and_confirm(*button, lambda c: c.screen() != screen, timeout=8)
        finally:
            ctx.allow = set()
        if not ok:
            raise RuntimeError("O botão que inicia a batalha não respondeu.")
        self.hearts -= COST
        ctx.stats["coracoes"] = self.hearts
        return "wait_battle"

    def state_wait_battle(self, ctx):
        end = time.monotonic() + 90
        while time.monotonic() < end:
            if ctx.screen() == "of_battle":
                self.rounds += 1; self.counted = False
                ctx.stats.inc("rounds_started")
                log.info("Rodada %d/%d iniciada (corações restantes: %s).", self.rounds, self.max_rounds, self.hearts)
                return "battle"
            ctx.control.sleep(1.0)
        raise Unrecoverable("A batalha não começou em 90 s (print em logs/unknown). Não toco em mais nada.")

    def _ensure_auto(self, ctx):
        for _ in range(3):
            mode = "".join(w.norm for w in ocr.read(ctx.snap(), MODE_ROI)).replace(" ", "").replace("-", "")
            if mode == "auto" or mode not in ("manual", "semiauto"):     # ilegível (efeitos): não toca às cegas
                return
            log.info("Modo '%s': toco para chegar no Auto.", mode)
            ctx.click(*BTN_MODE); ctx.control.sleep(1.5)

    def state_battle(self, ctx):
        t0 = time.monotonic(); checked = 0.0
        while time.monotonic() - t0 < 420:
            scr = ctx.screen()
            if scr in ("of_result", "of_level_up", "of_confirm"):
                return "identify"
            if scr == "of_battle" and time.monotonic() - checked > 10:
                self._ensure_auto(ctx); checked = time.monotonic()
            ctx.control.sleep(2.0)
        raise Unrecoverable("Batalha há mais de 7 min sem chegar ao resultado.")

    def state_result(self, ctx):
        end = time.monotonic() + 90
        while time.monotonic() < end:
            scr = ctx.screen()
            if scr in ("of_confirm", "stage_list", "of_ninja_way"):
                return "identify"
            if scr == "of_level_up":
                t = "".join(w.text for w in ocr.read(ctx.frame, LEVELUP_LP))
                m = re.search(r"(\d+)\s*/\s*(\d+)", t)
                self.hearts = int(m.group(1)) if m else None
                ctx.stats.inc("level_ups")
                log.info("Level up! Corações: %s.", self.hearts)
            elif scr == "of_result" and not self.counted:
                self.counted = True
                won = any("exp" in w.norm for w in ocr.read(ctx.frame, (0, 420, 420, 90)))
                ctx.stats.inc("wins" if won else "losses")
                log.info("%s (rodada %d).", "VITÓRIA" if won else "DERROTA", self.rounds)
                ctx.failure_shot(f"repetir_fase_r{self.rounds}", sub="resultados" if won else "derrotas")
            if scr == "of_level_up" or find(ctx.frame, "of_result_logo", 0.8, (0, 10, 380, 120)):
                ctx.click(*TOUCH)
            ctx.control.sleep(2.5)
        raise Unrecoverable("Preso nas telas de resultado.")
