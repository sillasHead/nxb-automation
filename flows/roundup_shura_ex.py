"""Farm da Roundup Mission, estágio "Super Difficulty [Shura EX]" (3 corações por rodada), em modo Auto.
Decide SEMPRE pela tela atual (pode começar de qualquer lugar, inclusive no meio de uma batalha)."""
import logging, re, time
from nxb import config, ocr
from nxb.engine import Flow
from nxb.nav import go_home
from nxb.results import Results
from nxb.screens import SCREENS
from nxb.vision import find_any, changed

log = logging.getLogger("nxb")

TITLE = "Farm Roundup Mission — Super Difficulty [Shura EX]"
DESCRIPTION = ("Repete o estágio Shura EX (3♥) em modo Auto. Confere corações antes de cada rodada, conta vitórias/derrotas, "
               "para em telas desconhecidas. Rodadas e comportamento em config.toml [farm].")
STEPS = ["tela inicial", "Mission (ou banner Roundup)", "aba Evento", "Roundup Mission", "rolar até Shura EX", "Próximo",
         "conferir corações", "OK ♥3", "carregamento", "batalha (Auto)", "Result (toques)", "repetir", "aceitar LP armazenado"]
STATUS = "em teste"

HEARTS_ROI = (465, 20, 135, 48)   # só "31/33" (sem o ícone e sem o cronômetro acima); lido ampliado 2.5x
AUTO_BTN = (797, 833)
TOUCH = (800, 840)
COLLECT_BTN = (940, 810)          # "Coleta de recursos" na tela inicial
LP_ACCEPT = (1365, 740)           # botão Aceite da linha de LP na Coleta de recursos (verde = habilitado quando falta coração)


def read_hearts(ctx):
    t = "".join(w.text for w in ocr.read(ctx.snap(), HEARTS_ROI, scale=2.5))
    m = re.search(r"(\d+)\s*/\s*(\d+)", t)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


class Flow(Flow):
    name = "roundup_shura_ex"
    start = "identify"

    def __init__(self):
        self.results = Results()
        self.rounds = 0
        self.max_rounds = config.get("farm", "rodadas")
        self.cost = config.get("farm", "minimo_coracoes")
        self.counted = False      # vitória da rodada atual já contada?

    # ---------- roteamento pela tela atual
    def state_identify(self, ctx):
        scr = ctx.screen()
        log.info("tela atual: %s | rodadas %d/%s | vitórias %d derrotas %d", scr, self.rounds, self.max_rounds or "∞",
                 self.results.wins, self.results.losses)
        return {"battle": "battle", "result": "result", "squad_select": "squad", "stage_list": "stage",
                "loading": "wait_transition", None: "wait_transition"}.get(scr, "to_roundup")

    def state_wait_transition(self, ctx):
        """Carregamentos e animações (ex.: "Concluído") entre telas: espera até 40 s por uma tela conhecida."""
        end = time.monotonic() + 40
        while time.monotonic() < end:
            scr = ctx.screen()
            if scr and scr != "loading":
                return "identify"
            ctx.control.sleep(1.5)
        raise RuntimeError("Tela desconhecida por mais de 40 s (derrota? popup novo?). Veja logs/unknown.")

    # ---------- navegação até a lista de estágios
    def state_to_roundup(self, ctx):
        if self.max_rounds and self.rounds >= self.max_rounds:
            return "restore_lp"
        go_home(ctx)
        ctx.click(1245, 350)                                   # Mission
        if not ctx.click_and_confirm(*(745, 177), lambda c: c.screen() == "mission_hub", timeout=5) and ctx.screen() != "mission_hub":
            raise RuntimeError("Não cheguei ao hub de missões.")
        for tab in ((745, 177), (175, 177)):                   # Evento, Recomendado
            ctx.click(*tab); ctx.control.sleep(1.5)
            m = ctx.find("roundup_title", 0.85)
            if m:
                if ctx.click_and_confirm(*m.center, lambda c: c.screen() == "stage_list", timeout=6):
                    return "stage"
        raise RuntimeError("Card da Roundup Mission não encontrado nas abas Evento/Recomendado.")

    # ---------- lista de estágios
    def state_stage(self, ctx):
        if self.max_rounds and self.rounds >= self.max_rounds:
            return "restore_lp"
        self.counted = False
        m = find_any(ctx.snap(), "stage_shura_ex", 0.85)
        if not m:
            ctx.ptr.drag(400, 650, 400, 150, duration=0.5); ctx.control.sleep(1.5)
            m = find_any(ctx.snap(), "stage_shura_ex", 0.85)
        if not m:
            raise RuntimeError("Estágio Shura EX não encontrado na lista.")
        ctx.click(300, m.center[1]); ctx.control.sleep(1.2)
        have, mx = read_hearts(ctx)
        log.info("corações: %s/%s (custo %d)", have, mx, self.cost)
        if have is None:
            raise RuntimeError("Não consegui ler os corações no topo da tela.")
        if have < self.cost:
            return "no_hearts"
        n = find_any(ctx.snap(), "stage_next", 0.85)
        if not n or not ctx.click_and_confirm(*n.center, lambda c: c.screen() == "squad_select", timeout=6):
            raise RuntimeError("Próximo não levou à seleção de squad.")
        return "squad"

    # ---------- seleção de squad -> OK (gasta corações)
    def state_squad(self, ctx):
        have, _ = read_hearts(ctx)
        if have is None or have < self.cost:
            return "no_hearts"
        ctx.allow = {"hearts"}                                  # único ponto do fluxo que pode gastar corações
        try:
            ok = ctx.click_and_confirm(800, 840, lambda c: c.screen() != "squad_select", timeout=8)
        finally:
            ctx.allow = set()
        if not ok:
            raise RuntimeError("OK da seleção de squad não iniciou a batalha.")
        self.rounds += 1
        ctx.stats.inc("rounds_started")
        log.info("Rodada %d iniciada (corações antes: %d).", self.rounds, have)
        return "wait_battle_start"

    def state_wait_battle_start(self, ctx):
        end = time.monotonic() + 60
        while time.monotonic() < end:
            if ctx.screen() == "battle":
                return "battle"
            ctx.control.sleep(1.5)
        raise RuntimeError("A batalha não começou em 60 s.")

    # ---------- batalha
    def _ensure_auto(self, ctx):
        txt = " ".join(w.norm for w in ocr.read(ctx.snap(), (600, 790, 400, 90)))
        if "manual" in txt:
            ctx.click(*AUTO_BTN); ctx.control.sleep(1.5)
            txt = " ".join(w.norm for w in ocr.read(ctx.snap(), (600, 790, 400, 90)))
            if "auto" in txt:
                log.info("Modo Auto ligado.")
            else:
                log.warning("Não confirmei o modo Auto (texto: %s).", txt)

    def state_battle(self, ctx):
        self._ensure_auto(ctx)
        t0 = time.monotonic(); last_auto_check = t0
        while True:
            scr = ctx.screen()
            if scr != "battle":
                ctx.stats["battle_s_last"] = round(time.monotonic() - t0)
                return "after_battle"
            if time.monotonic() - t0 > 420:
                raise RuntimeError("Batalha passou de 7 min.")
            if time.monotonic() - last_auto_check > 30:     # o Auto pode desligar sozinho? confere a cada 30 s
                self._ensure_auto(ctx); last_auto_check = time.monotonic()
            ctx.control.sleep(3.0)

    def state_after_battle(self, ctx):
        """Entre o fim da batalha e o Result há animações ("Concluído", personagens). Só a tela Result conta como vitória."""
        end = time.monotonic() + 45
        while time.monotonic() < end:
            scr = ctx.screen()
            if scr == "result":
                return "result"
            if scr == "battle":
                return "battle"
            if scr and scr not in ("loading",):
                return "identify"
            ctx.control.sleep(1.5)
        shot = ctx.failure_shot("fim_de_batalha_desconhecido", sub="unknown")
        raise RuntimeError(f"Fim de batalha não reconhecido (DERROTA ou tempo esgotado?). Screenshot: {shot}")

    # ---------- resultado
    def state_result(self, ctx):
        if not self.counted:
            self.counted = True
            ctx.stats.inc("wins")
            self.results.record(True)          # pode levantar TooManyLosses (não neste caso)
            log.info("VITÓRIA (rodada %d). Total: %d vitórias, %d derrotas.", self.rounds, self.results.wins, self.results.losses)
        for _ in range(4):
            if ctx.screen() != "result":
                break
            ctx.click(*TOUCH); ctx.control.sleep(2.5)
        return "identify"

    # ---------- corações
    def state_no_hearts(self, ctx):
        have, mx = read_hearts(ctx)
        log.warning("Corações insuficientes (%s/%s, custo %d).", have, mx, self.cost)
        if config.get("farm", "aceitar_lp_armazenado") and self._accept_stored_lp(ctx):
            return "to_roundup"
        if not config.get("farm", "esperar_coracoes"):
            return None
        log.info("Esperando os corações recuperarem (checo a cada 2 min)...")
        while True:
            ctx.control.sleep(120)
            have, _ = read_hearts(ctx)
            if have is not None and have >= self.cost:
                return "to_roundup"

    def state_restore_lp(self, ctx):
        if config.get("farm", "aceitar_lp_armazenado"):
            self._accept_stored_lp(ctx)
        log.info("Farm encerrado: %d rodadas, %d vitórias, %d derrotas.", self.rounds, self.results.wins, self.results.losses)
        return None

    def _accept_stored_lp(self, ctx) -> bool:
        """Coleta de recursos -> Aceite da linha de LP (grátis). Só toca se houver LP armazenado (+N > 0) e se o coração não estiver cheio."""
        go_home(ctx)
        if not ctx.click_and_confirm(*COLLECT_BTN, lambda c: c.screen() == "collecting", timeout=6):
            log.warning("Não abri a Coleta de recursos."); return False
        before, mx = read_hearts(ctx)
        txt = " ".join(w.text for w in ocr.read(ctx.snap(), (1240, 680, 260, 110)))
        m = re.search(r"\+\s*([\d.,]+)", txt)
        amount = int(re.sub(r"\D", "", m.group(1))) if m else 0
        log.info("Coleta de recursos: corações %s/%s, LP armazenado aceitável +%d (texto: %s).", before, mx, amount, txt)
        ok = False
        if amount > 0 and before is not None and mx and before < mx:
            ctx.click(*LP_ACCEPT)
            after = before
            for _ in range(6):            # o HUD demora alguns segundos para atualizar os corações (medido)
                ctx.control.sleep(2.0)
                after, _ = read_hearts(ctx)
                if after is not None and after > before:
                    break
            ok = after is not None and after > before
            log.info("Aceitei LP: corações %s -> %s.", before, after)
            ctx.failure_shot("coleta_lp_depois", sub="learn")
        go_home(ctx)
        return ok
