"""Jogo OFICIAL (15/12): repete fases da Ninja Way Mission em Auto pelo botão Try Again (3♥).
Ciclo: cards -> detalhe (Next) -> squad -> OK ♥3 -> batalha -> Result (Touch; Level Up se subir) -> "Confirm Mission" -> Try Again ♥3.
Cada alvo: aba + card (coordenadas canônicas 1600x900) e o nome da fase, conferido por OCR antes de gastar.
Gasta SÓ corações. Sem corações, volta à lista ("Yes") e ESPERA recuperar (nunca toca em "+" nem em nada pago).
Popup "Repetition Clear Reward" (fim da repetição do próprio jogo): toca OK e segue."""
import logging, re, time
from nxb import config, ocr
from nxb.combate import Combate
from nxb.engine_paths import ROOT
from nxb.engine import Flow as BaseFlow
from nxb.recovery import Unrecoverable
from nxb.vision import find
from nxb.hud import read_hearts

log = logging.getLogger("nxb")

TITLE = "Repetir fases da Ninja Way Mission — jogo oficial"
DESCRIPTION = ("Varredura das 5 abas da Ninja Way Mission (25 fases): repete, em Auto e pelo Try Again (3♥), só as que ainda "
               "não estão 'Acquired'. Aceita o estoque de LP (autorizado). Comece com a lista de cards aberta.")
STEPS = ["aba", "card", "Next", "OK ♥3", "batalha (Auto)", "Result / Level Up", "Try Again"]
STATUS = "em teste"

COST = 3
ALVOS = [
    {"nome": "battle1", "tag": "Naruto's Return B1", "aba": (165, 327), "carta": (243, 600)},
    {"nome": "battle2", "tag": "Naruto's Return B2", "aba": (165, 327), "carta": (523, 600)},
    {"nome": "battle3", "tag": "Naruto's Return B3", "aba": (165, 327), "carta": (805, 600)},
    {"nome": "battle1", "tag": "Invading Akatsuki B1", "aba": (453, 327), "carta": (243, 600)},
    {"nome": "battle5", "tag": "The Reunion B5", "aba": (743, 327), "carta": (1368, 600)},
    {"nome": "battle4", "tag": "The Reunion B4", "aba": (743, 327), "carta": (1087, 600)},
]
SAIDA = ROOT / "logs" / "repetir_fase"
BACK = (52, 45)
TOUCH = (800, 840)
BTN_TRY, BTN_YES = (570, 685), (1030, 685)
BTN_OK, BTN_NEXT, BTN_MODE = (800, 840), (1148, 842), (797, 833)
BTN_POP_REP = (800, 688)            # OK do "Repetition Clear Reward"
POP_REP_ROI = (540, 120, 520, 75)   # título do popup
MODE_ROI = (690, 810, 220, 50)      # "Manual" / "Semi-Auto" / "Auto" (precisa ser EXATAMENTE Auto: semi não usa skills)
LEVELUP_LP = (900, 610, 200, 60)    # "28/28" no popup de Level Up
BATTLE_NAME = (60, 290, 290, 35)    # nome da fase no painel de detalhe
RESULT_EXP = (0, 420, 420, 90)
# Popup "Confirm LP Acceptance" (LP do estoque do Shrine, NÃO é shinobite): o Yes só restaura corações do estoque.
ESTOQUE_TITULO = (520, 110, 560, 70)
ESTOQUE_PERG = (330, 255, 940, 60)
ESTOQUE_LP = (450, 480, 700, 80)
BTN_ESTOQUE_YES = (1050, 700)
# Varredura: abas da Ninja Way Mission e cards (Battle 1-5) em x canônico
ABAS = [("Naruto's Return", (165, 327)), ("Invading Akatsuki", (453, 327)), ("The Reunion", (743, 327)),
        ("Immortal Foes", (1033, 327)), ("Rogue Shinobi", (1337, 327))]
CARTAS_X = [243, 523, 805, 1087, 1368]
CARD_TITULO = (-110, 412, 220, 50)     # deslocamentos a partir do x do card ("Battle N")
CARD_STATUS = (-115, 768, 230, 40)     # "Acquired" / "Acquired after N clear(s)"
LIMITE_CLEARS = 30                     # varredura: clears máximos por fase antes de desistir (segurança)
VARREDURA = [{"nome": f"battle{i + 1}", "tag": f"{aba} B{i + 1}", "aba": pos, "carta": (x, 600), "tab": aba}
             for aba, pos in ABAS for i, x in enumerate(CARTAS_X)]


class Flow(BaseFlow):
    name = "repetir_fase"
    start = "identify"

    def recarregar_config(self):
        """O motor chama quando a configuração muda (interface): vale na próxima rodada, sem reiniciar."""
        self.combate.recarregar()

    def __init__(self):
        self.combate = Combate(self.name, SAIDA)   # skill de velocidade, selo e fuga: igual ao Attack Mission (nxb/combate.py)
        self.max_rounds = config.flow_get(self.name, "rodadas", 15)
        # [fluxo.repetir_fase] alvo: "selecionada" = a fase aberta no detalhe; "varrer" = todas as abas (só o que falta);
        # nome exato de um item de ALVOS = só esse; vazio = lista ALVOS inteira
        escolhido = config.flow_get(self.name, "alvo", "")
        if escolhido == "selecionada":
            self.alvos = [{"nome": None, "tag": "fase selecionada", "aba": None, "carta": None}]
        elif escolhido == "varrer":
            self.alvos = VARREDURA
        else:
            self.alvos = [a for a in ALVOS if a["tag"] == escolhido] or ALVOS
        if escolhido and escolhido not in ("selecionada", "varrer") and self.alvos is ALVOS:
            raise Unrecoverable(f"Alvo '{escolhido}' não existe em ALVOS. Use um destes: {[a['tag'] for a in ALVOS]}")
        self.idx = min(max(config.flow_get(self.name, "alvo_inicial", 0), 0), len(self.alvos) - 1)   # 0 = primeiro alvo
        self.rounds = config.flow_get(self.name, "rodadas_feitas", 0)   # rodadas já feitas no primeiro alvo (retomada)
        self.hearts = None          # sabido (lido ou descontado); None = preciso ler na lista
        self.hearts_max = None      # máximo de corações lido no HUD (ex.: 44)
        self.counted = True
        self.clears_alvo = 0        # varredura: clears já feitos nesta fase (para o limite)
        self.aba_selecionada = None  # varredura: aba que está aberta na lista (clica só ao trocar)
        self.acquired = set()        # varredura: fases vistas 'Acquired' nesta execução (para o painel)

    @property
    def alvo(self):
        return self.alvos[self.idx]

    def _done(self):
        return self.rounds >= self.max_rounds

    def _popup_repeticao(self, ctx):
        return any("repetition" in w.norm for w in ocr.read(ctx.snap(), POP_REP_ROI))

    def _popup_estoque(self, ctx):
        """'Confirm LP Acceptance' (LP do estoque do Shrine): aceita SEMPRE (autorizado). Não é shinobite."""
        snap = ctx.snap()
        titulo = "".join(w.norm for w in ocr.read(snap, ESTOQUE_TITULO)).lower().replace(" ", "")
        if "acceptance" not in titulo:
            return False
        texto = "".join(w.norm for w in ocr.read(snap, ESTOQUE_PERG) + ocr.read(snap, ESTOQUE_LP)).lower().replace(" ", "")
        if "shrine" not in texto and "stockpiled" not in texto:
            raise Unrecoverable("Popup 'Confirm LP Acceptance' que não é o do estoque do Shrine. Não toquei (não gasto shinobite).")
        # Primeiro número da linha 'Stockpiled LP' = estoque disponível (ex.: 726 -> 689). Zerado/ilegível: não gasta.
        lp = [w.norm for w in ocr.read(snap, ESTOQUE_LP) if w.norm.isdigit()]
        if not lp or int(lp[0]) == 0:
            raise Unrecoverable("O estoque do Shrine acabou (ou não foi lido). Não gasto shinobite; parei.")
        log.info("Popup 'Confirm LP Acceptance' (estoque: %s LP): aceito (restaura corações do estoque).", lp[0])
        ctx.allow = {"hearts"}
        try:
            ctx.click(*BTN_ESTOQUE_YES); ctx.control.sleep(2.0)
        finally:
            ctx.allow = set()
        self.hearts = None      # volta a ser lido na lista
        ctx.stats.inc("estoque_aceitos")
        return True

    def _ler_card(self, ctx, nome, cx):
        """Lê o título e o status do card. None = card não existe nesta aba; 0 = já 'Acquired'; N = faltam N clears."""
        for _ in range(3):
            snap = ctx.snap()
            tx, ty, tw, th = CARD_TITULO
            titulo = "".join(w.norm for w in ocr.read(snap, (cx + tx, ty, tw, th))).lower().replace(" ", "")
            if nome in titulo:
                sx, sy, sw, sh = CARD_STATUS
                status = "".join(w.norm for w in ocr.read(snap, (cx + sx, sy, sw, sh))).lower().replace(" ", "")
                m = re.search(r"after(\d+)", status)
                if m:
                    return int(m.group(1))
                if "acquired" in status:
                    return 0
                log.info("Status do card %s não lido (li '%s'); faço 1 clear.", nome, status)
                return 1
            ctx.control.sleep(1.0)
        return None

    def _pular(self):
        self.idx += 1
        self.rounds = 0
        self.clears_alvo = 0
        if self.idx >= len(self.alvos):
            log.info("Varredura concluída: todas as abas verificadas.")
            return None
        return "cards"

    def _espera_resultado(self, ctx):
        """Rodada sem resultado registrado: espera até 12 s pela tela de Result antes de encerrar."""
        end = time.monotonic() + 12
        while time.monotonic() < end:
            scr = ctx.screen()
            if scr in ("of_result", "of_level_up") or find(ctx.frame, "of_result_logo", 0.8, (0, 10, 380, 120)):
                return True
            ctx.control.sleep(1.0)
        return False

    def state_identify(self, ctx):
        end = time.monotonic() + 60
        while time.monotonic() < end:
            if self._popup_estoque(ctx):
                continue
            if self._popup_repeticao(ctx):
                log.info("Popup 'Repetition Clear Reward': toco OK.")
                ctx.click(*BTN_POP_REP); ctx.control.sleep(1.5)
                continue
            scr = ctx.screen()
            state = {"of_confirm": "confirm", "of_result": "result", "of_level_up": "result", "of_squad": "squad",
                     "stage_list": "stage", "of_ninja_way": "cards", "of_battle": "battle"}.get(scr)
            if find(ctx.frame, "of_result_logo", 0.8, (0, 10, 380, 120)):     # 2ª tela do Result (só os itens)
                state = "result"
            if state:
                # Fim do alvo: só passa a finish quando a batalha já foi contada (resultado/popup tratados).
                if self._done() and state not in ("result", "confirm"):
                    if not self.counted and self._espera_resultado(ctx):
                        return "result"     # a rodada ainda não tem resultado registrado: conta antes de encerrar
                    return "finish"
                return state
            ctx.control.sleep(1.0)
        ctx.failure_shot("repetir_fase_desconhecida", sub="unknown")
        raise Unrecoverable("Tela que não conheço por mais de 60 s (print em logs/unknown). Não toquei em nada.")

    def state_cards(self, ctx):
        if self._done():
            return "finish"
        a = self.alvo
        if a["aba"] is None:
            raise Unrecoverable("Modo 'selecionada': abra a fase no detalhe antes de iniciar (estou na lista de cards). Não toquei.")
        if "tab" in a:      # varredura: pula o que já está 'Acquired' e roda só o que falta
            ctx.stats["alvo_atual"] = a["tag"]
            ctx.stats["fases_total"] = len(self.alvos)
            if self.aba_selecionada != a["tab"]:      # clica na aba só ao trocar de aba
                ctx.click(*a["aba"]); ctx.control.sleep(1.5)
                self.aba_selecionada = a["tab"]
            r = self._ler_card(ctx, a["nome"], a["carta"][0])
            if r is None:       # confere de novo com a aba certa aberta (o jogo pode ter voltado à aba padrão)
                ctx.click(*a["aba"]); ctx.control.sleep(1.5)
                self.aba_selecionada = a["tab"]
                r = self._ler_card(ctx, a["nome"], a["carta"][0])
            if r is None:
                log.info("%s: card não encontrado nesta aba; pulo.", a["tag"])
                return self._pular()
            if r == 0:
                self.acquired.add(a["tag"])
                ctx.stats["fases_acquired"] = len(self.acquired)
                ctx.stats["faltam"] = 0
                log.info("%s: já 'Acquired'; pulo.", a["tag"])
                return self._pular()
            self.max_rounds = 1     # um clear por vez; a lista é conferida de novo a cada clear
            ctx.stats["faltam"] = r
            log.info("%s: faltam %d clear(s) para o próximo prêmio (ainda sem 'Acquired').", a["tag"], r)
        if "tab" not in a:
            ctx.click(*a["aba"]); ctx.control.sleep(1.5)
        if not ctx.click_and_confirm(*a["carta"], lambda c: c.screen() == "stage_list", timeout=6):
            raise Unrecoverable(f"Não abri o card {a['tag']}.")
        return "stage"

    def _read_hearts(self, ctx):
        have, maxh = read_hearts(ctx)
        if have is None:
            raise RuntimeError("Não consegui ler os corações no topo da tela.")
        self.hearts = have
        self.hearts_max = maxh
        return have

    def state_stage(self, ctx):
        if self._done():
            return "finish"
        name = "".join(w.norm for w in ocr.read(ctx.snap(), BATTLE_NAME)).replace(" ", "")
        if self.alvo["nome"] is None:            # modo "selecionada": a fase aberta vira o alvo
            m = re.search(r"battle\d", name)        # Battle N tem nome; outros tipos de fase (missões etc.) seguem sem nome
            self.alvo["nome"] = m.group(0) if m else ""
            self.alvo["tag"] = f"fase selecionada ({m.group(0)})" if m else "fase selecionada"
            log.info("Fase selecionada: %s.", self.alvo["tag"])
        if self.alvo["nome"] not in name:
            # outra fase aberta (sobra de execução anterior): volto à lista pela seta (só navegação, nada é gasto)
            if getattr(self, "_voltei_fase_errada", False):
                raise Unrecoverable(f"A fase aberta não é {self.alvo['tag']} (li '{name}'). Não toquei.")
            self._voltei_fase_errada = True
            log.info("Fase aberta é '%s', não %s: volto à lista.", name, self.alvo["tag"])
            ctx.click_and_confirm(*BACK, lambda c: c.screen() != "stage_list", timeout=6)
            return "identify"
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
            return "finish"
        if self._read_hearts(ctx) < COST:
            # corações insuficientes: tenta o OK; se o jogo pedir o estoque do Shrine, aceita. Sem popup, volta.
            if self._spend(ctx, BTN_OK, "of_squad", tentar_sem_popup=True):
                return "wait_battle"
            ctx.click_and_confirm(*BACK, lambda c: c.screen() != "of_squad", timeout=6)
            return "identify"
        return self._spend(ctx, BTN_OK, "of_squad")

    def state_confirm(self, ctx):
        if self._done():
            if not ctx.click_and_confirm(*BTN_YES, lambda c: c.screen() != "of_confirm", timeout=8):
                raise RuntimeError("O 'Yes' do Confirm Mission não respondeu.")
            return "finish"
        # Esta tela não mostra os corações no topo: não lê. Toca o Try Again; se faltar corações, o jogo pede o
        # estoque do Shrine (aceito pelo _spend). Sem popup de estoque, sai da missão, mas só se ainda for esta tela.
        if self._spend(ctx, BTN_TRY, "of_confirm", tentar_sem_popup=True):
            return "wait_battle"
        if ctx.screen() != "of_confirm":
            raise Unrecoverable("Apareceu um popup que não é o do estoque depois do Try Again. Não toquei (não gasto gema).")
        if not ctx.click_and_confirm(*BTN_YES, lambda c: c.screen() != "of_confirm", timeout=8):
            raise RuntimeError("O 'Yes' do Confirm Mission não respondeu.")
        ctx.control.sleep(2.0)
        return "identify"

    def _spend(self, ctx, button, screen, tentar_sem_popup=False):
        """Único ponto que gasta corações (ou o estoque do Shrine, quando o jogo pede por falta de corações).
        Um toque só confirmado pela saída da tela; se aparecer o popup do estoque, aceita e toca de novo.
        tentar_sem_popup: sem popup de estoque, não é erro: devolve False (quem chama decide)."""
        for tentativa in range(3):
            ctx.allow = {"hearts"}
            try:
                ok = ctx.click_and_confirm(*button, lambda c: c.screen() != screen, timeout=8)
            finally:
                ctx.allow = set()
            if ok:
                break
            if not self._popup_estoque(ctx):      # aceito: self.hearts volta a None (relido na lista)
                if tentar_sem_popup:
                    return False
                raise RuntimeError("O botão que inicia a batalha não respondeu.")
        else:
            raise RuntimeError("O estoque do Shrine não liberou a batalha em 3 tentativas.")
        if self.hearts is not None:
            self.hearts -= COST
            # painel: mesmo formato do hud.py ("10/44"); número puro quebrava a interface
            ctx.stats["coracoes"] = f"{self.hearts}/{self.hearts_max}" if self.hearts_max else str(self.hearts)
        return "wait_battle"

    def state_wait_battle(self, ctx):
        end = time.monotonic() + 90
        while time.monotonic() < end:
            if self._popup_estoque(ctx):
                continue
            # tela de batalha: as 2 âncoras, ou só o botão de pausa (as âncoras da câmera podem sumir sob efeitos/intro)
            if ctx.screen() == "of_battle" or find(ctx.frame, "of_battle_pause", 0.8, (1450, 180, 150, 140)):
                self.rounds += 1; self.counted = False
                ctx.stats.inc("rounds_started")
                log.info("%s: rodada %d/%d iniciada (corações restantes: %s).", self.alvo["tag"], self.rounds, self.max_rounds, self.hearts)
                return "battle"
            ctx.control.sleep(1.0)
        ctx.failure_shot("repetir_fase_wait_battle", sub="unknown")
        raise Unrecoverable("A batalha não começou em 90 s (print em logs/unknown). Não toco em mais nada.")

    def _ensure_auto(self, ctx):
        for _ in range(3):
            mode = "".join(w.norm for w in ocr.read(ctx.snap(), MODE_ROI)).replace(" ", "").replace("-", "")
            if mode == "auto" or mode not in ("manual", "semiauto"):     # ilegível (efeitos): não toca às cegas
                return
            log.info("Modo '%s': toco para chegar no Auto.", mode)
            ctx.click(*BTN_MODE); ctx.control.sleep(1.5)

    def state_battle(self, ctx):
        t0 = time.monotonic(); checked = 0.0; last_screen = 0.0
        self.combate.reset()
        while time.monotonic() - t0 < 420:
            f = ctx.snap()      # já solta trap sozinho (nxb/engine.py: Ctx._soltar_trap)
            if self.combate.tick(ctx, f, so_na_batalha=True):   # skill de velocidade, selo e fuga (só com o botão de pausa na tela)
                continue
            if time.monotonic() - last_screen >= 2.0:
                last_screen = time.monotonic()
                scr = ctx.screen()
                if scr in ("of_result", "of_level_up", "of_confirm", "of_ninja_way", "stage_list"):
                    self.combate.resumo(ctx, self.rounds)
                    return "identify"      # o jogo pode pular o resultado e voltar direto à lista
                if scr == "of_battle" and time.monotonic() - checked > 10:
                    self._ensure_auto(ctx); checked = time.monotonic()
            ctx.control.sleep(0.25)
        raise Unrecoverable("Batalha há mais de 7 min sem chegar ao resultado.")

    def state_result(self, ctx):
        end = time.monotonic() + 90
        while time.monotonic() < end:
            if self._popup_repeticao(ctx):
                log.info("Popup 'Repetition Clear Reward' durante o resultado: toco OK.")
                ctx.click(*BTN_POP_REP); ctx.control.sleep(1.5)
                continue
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
                won = any("exp" in w.norm for w in ocr.read(ctx.frame, RESULT_EXP))
                ctx.stats.inc("wins" if won else "losses")
                log.info("%s %s (rodada %d).", self.alvo["tag"], "VITÓRIA" if won else "DERROTA", self.rounds)
                ctx.failure_shot(f"repetir_fase_r{self.rounds}", sub="resultados" if won else "derrotas")
            if scr == "of_level_up" or find(ctx.frame, "of_result_logo", 0.8, (0, 10, 380, 120)):
                ctx.click(*TOUCH)
            ctx.control.sleep(2.5)
        raise Unrecoverable("Preso nas telas de resultado.")

    def state_finish(self, ctx):
        """Fase concluída (15 rodadas): volta à lista de cards e passa para o próximo alvo; no último, encerra."""
        log.info("%s: %d rodadas concluídas.", self.alvo["tag"], self.rounds)
        if "tab" in self.alvo and self.clears_alvo + self.rounds < LIMITE_CLEARS:
            # varredura: fica na mesma fase; a lista confere o card e sai quando estiver 'Acquired'
            self.clears_alvo += self.rounds
            self.rounds = 0
        else:
            if "tab" in self.alvo:
                log.info("%s: %d clears sem 'Acquired'; passo para a próxima fase.", self.alvo["tag"], LIMITE_CLEARS)
            if self.idx + 1 >= len(self.alvos):
                log.info("Todos os alvos concluídos.")
                return None
            self.idx += 1
            self.rounds = 0
            self.clears_alvo = 0
        for _ in range(10):
            if self._popup_repeticao(ctx):
                ctx.click(*BTN_POP_REP); ctx.control.sleep(1.5)
                continue
            scr = ctx.screen()
            if scr == "of_ninja_way":
                log.info("Próximo alvo: %s.", self.alvo["tag"])
                return "cards"
            if scr in ("stage_list", "of_squad"):
                ctx.click_and_confirm(*BACK, lambda c: c.screen() != scr, timeout=6)
            elif scr in ("of_result", "of_level_up", "of_battle"):
                ctx.control.sleep(2.0)
            else:
                ctx.control.sleep(1.5)
        raise Unrecoverable("Não voltei à lista de cards entre os alvos.")
