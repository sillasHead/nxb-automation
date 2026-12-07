"""Farm da Roundup Mission, estágio "Super Difficulty [Shura EX]" (3 corações por rodada), em modo Auto.
Decide SEMPRE pela tela atual (pode começar de qualquer lugar, inclusive no meio de uma batalha)."""
import logging, re, time
import cv2
from nxb import config, ocr
from nxb.engine import Flow
from nxb.nav import go_home
from nxb.results import Results
from nxb.screens import SCREENS
from nxb.vision import find_any, changed
from nxb.engine_paths import ROOT
ctx_root = lambda: ROOT

log = logging.getLogger("nxb")

TITLE = "Farm Roundup Mission — Super Difficulty [Shura EX]"
DESCRIPTION = ("Repete o estágio Shura EX (3♥) em modo Auto. Confere corações antes de cada rodada, conta vitórias/derrotas, "
               "para em telas desconhecidas. Rodadas e comportamento em config.toml [farm].")
STEPS = ["tela inicial", "Mission (ou banner Roundup)", "aba Evento", "Roundup Mission", "rolar até Shura EX", "Próximo",
         "conferir corações", "OK ♥3", "carregamento", "batalha (Auto)", "Result (toques)", "repetir", "aceitar LP armazenado"]
STATUS = "em teste"

HEARTS_ROI = (465, 20, 135, 48)   # só "31/33" (sem o ícone e sem o cronômetro acima); lido ampliado 2.5x
AUTO_BTN = (797, 833)
JOYSTICK = (250, 722)
DIRECOES = {"cima": (0, -1), "baixo": (0, 1), "esquerda": (-1, 0), "direita": (1, 0), "cima-direita": (0.71, -0.71),
            "cima-esquerda": (-0.71, -0.71), "baixo-direita": (0.71, 0.71), "baixo-esquerda": (-0.71, 0.71)}
ULT_ROI = (1400, 420, 200, 240)    # botão da ultimate (abaixo do "+"); pronta = desenho completo             # centro do direcional da batalha
TOUCH = (800, 840)
COLLECT_BTN = (940, 810)          # "Coleta de recursos" na tela inicial
LP_ACCEPT = (1365, 740)           # botão Aceite da linha de LP na Coleta de recursos (verde = habilitado quando falta coração)


def _hearts_binarized(frame):
    """Texto branco do HUD isolado (binarizado, ampliado, com margem): o OCR separava "26/33" em "26/" + "6/33"."""
    x, y, w, h = HEARTS_ROI
    g = cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
    _, b = cv2.threshold(g, 170, 255, cv2.THRESH_BINARY_INV)
    b = cv2.resize(b, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
    b = cv2.copyMakeBorder(b, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    t = "".join(w.text for w in ocr.read(cv2.cvtColor(b, cv2.COLOR_GRAY2BGR)))
    m = re.search(r"(\d+)\s*/\s*(\d+)", t)
    return (int(m.group(1)), int(m.group(2))) if m else None


def read_ok_cost(frame):
    """Custo em corações escrito no botão OK da seleção de squad ("♥ 12"); None se ilegível."""
    ws = sorted(ocr.read(frame, (720, 830, 180, 50), scale=2.0), key=lambda w: w.x)
    nums = [int(re.sub(r"\D", "", w.text)) for w in ws if re.sub(r"\D", "", w.text)]
    return nums[-1] if nums and 0 < nums[-1] <= 99 else None


OK_ICON_ROI = (720, 825, 120, 60)       # ícone do custo no botão OK da seleção de squad (coração ou bilhete)
STAGE_TICKET_ROI = (20, 780, 260, 80)   # saldo de bilhetes no canto inferior esquerdo da lista de estágios


def read_ticket_cost(frame):
    """Custo em bilhetes no botão OK (ícone de bilhete + "1"). O OCR lê o "1" fino às vezes como L/I/|."""
    t = "".join(w.text for w in ocr.read(frame, (790, 835, 60, 40), scale=2.0))
    t = re.sub(r"[LlI|!\]]", "1", t)
    d = re.sub(r"\D", "", t)
    return int(d) if d and 0 < int(d) <= 20 else None


def read_tickets(frame):
    """Saldo de bilhetes na lista de estágios (None se não há o ícone de bilhete = estágios de coração)."""
    from nxb.vision import find
    if not find(frame, "stage_ticket_icon", 0.85, STAGE_TICKET_ROI):
        return None
    import numpy as np
    x, y, w, h = 150, 800, 100, 45
    g = cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)      # texto branco sobre faixa escura: binariza
    b = 255 - ((g > 170).astype(np.uint8) * 255)
    b = cv2.copyMakeBorder(cv2.resize(b, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC), 20, 20, 20, 20,
                           cv2.BORDER_CONSTANT, value=255)
    reads = []
    for img, sc in ((cv2.cvtColor(b, cv2.COLOR_GRAY2BGR), 1.0), (frame[y:y + h, x:x + w], 2.0), (frame[y:y + h, x:x + w], 3.0)):
        d = re.sub(r"\D", "", "".join(t.text for t in ocr.read(img, scale=sc)))
        if d: reads.append(int(d))
    if not reads:
        return -1                    # -1 = há bilhetes mas não li o número
    from collections import Counter
    v, n = Counter(reads).most_common(1)[0]
    return v if n >= 2 else min(reads)   # sem maioria: o menor (3/12: "19" foi lido como 97)


def ok_costs_hearts(frame):
    """O botão OK da seleção de squad mostra o CORAÇÃO (ícone vermelho/laranja ~250 px saturados) antes do custo?
    Estágios pagos com bilhete mostram outro ícone (bege, sem saturação)."""
    hsv = cv2.cvtColor(frame[835:880, 745:800], cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 0] < 20) | (hsv[..., 0] > 165)) & (hsv[..., 1] > 150) & (hsv[..., 2] > 150)
    return int(m.sum()) >= 80


def read_hearts(ctx):
    r = _read_hearts(ctx)
    if r[0] is not None:
        ctx.stats["coracoes"] = f"{r[0]}/{r[1]}"   # painel da interface
    return r


def _read_hearts(ctx):
    r = _hearts_binarized(ctx.snap())
    if r and r[0] <= r[1]:
        return r
    words = ocr.read(ctx.frame, HEARTS_ROI, scale=2.5)
    # usa o trecho COM a barra (o OCR às vezes devolve fragmentos repetidos, ex.: "15/33" + "15")
    cands = [w for w in words if "/" in w.text] or words
    t = max(cands, key=lambda w: w.score).text if cands else ""
    if "/" not in t:
        t = "".join(w.text for w in words)
    m = re.search(r"(\d+)\s*/\s*(\d+)", t)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


class Flow(Flow):
    name = "roundup_shura_ex"
    start = "identify"
    interrupts = {"battle_verification": "close_verification", "battle_error": "server_error", "battle_recovered": "battle_recovered",
                  "mission_no_attempts": "no_attempts", "not_enough_lp": "lp_short"}
    user_selects_stage = False
    tickets_ok = False          # estágios pagos com bilhete: só o "Repetir o estágio selecionado" gasta
    resource = None             # "hearts" | "ticket" (custo do estágio, visto no botão OK)
    tickets_out = False
    stage_key = "roundup_shura_ex"   # chave do aprendizado (tempo até o andar final) — um por estágio   # True em fluxos onde o USUÁRIO escolhe o estágio (a seleção de squad aberta é confiável)

    def __init__(self):
        self.results = Results()
        self.rounds = 0
        self.max_rounds = config.flow_get(self.name, "rodadas", 3)
        self.cost = config.flow_get(self.name, "custo_coracoes", 3)   # 0 = fluxo sem gasto de corações
        self.counted = False      # vitória da rodada atual já contada?
        self.saw_failed = False
        self.stage_ok = False     # o Shura EX foi selecionado POR ESTE fluxo antes de chegar na seleção de squad?

    # ---------- roteamento pela tela atual
    def state_identify(self, ctx):
        scr = ctx.screen()
        log.info("tela atual: %s | rodadas %d/%s | vitórias %d derrotas %d", scr, self.rounds, self.max_rounds or "∞",
                 self.results.wins, self.results.losses)
        if scr == "squad_select" and not self.stage_ok:
            return "squad_back"          # não sei de qual estágio é este squad: volta e escolhe o Shura EX antes de gastar
        if scr == "battle_verification":
            return "close_verification"
        if scr in ("title", "title_retry", "notice", "login_bonus", "defense_results", "recover_lp", "shop", "menu_open", "collecting"):
            return "boot"
        if scr == "mission_no_attempts":
            return "no_attempts"
        if scr == "not_enough_lp":
            return "lp_short"
        if scr == "level_up":
            return "level_up"
        if scr == "fame":
            return "fame"
        if scr == "fame_levelup":
            return "fame_levelup"
        if scr == "battle_recovered":
            return "battle_recovered"
        if scr == "retire_confirm":
            return "retire_prompt"
        return {"battle_error": "server_error", "battle": "battle", "result": "result", "squad_select": "squad", "stage_list": "stage",
                "loading": "wait_transition", None: "wait_transition"}.get(scr, "to_roundup")

    def state_no_attempts(self, ctx):
        """"There are no attempts remaining today.": a missão esgotou as tentativas do dia (o jogo já saiu dela). Fecha e ENCERRA
        (aceitando o LP armazenado, se configurado) — insistir só reabriria a missão vazia."""
        ctx.failure_shot("missao_sem_tentativas", sub="resultados")
        m = ctx.find("no_attempts_ok", 0.85, (620, 660, 360, 100))
        ctx.click_and_confirm(*(m.center if m else (800, 710)), lambda c: c.screen() != "mission_no_attempts", timeout=5)
        log.warning("Parei: a missão não tem mais tentativas hoje (limite diário). %d rodadas feitas.", self.rounds)
        ctx.stats["fim"] = "missão sem tentativas hoje"
        self.max_rounds = max(self.rounds, 1)
        return "restore_lp"

    def state_level_up(self, ctx):
        """Subiu de nível (o máximo de corações aumenta e eles são restaurados): registra e fecha com um toque."""
        ctx.stats.inc("level_ups"); ctx.failure_shot("level_up", sub="resultados")
        log.info("LEVEL UP! (corações restaurados e máximo aumentado)")
        ctx.click_and_confirm(800, 860, lambda c: c.screen() != "level_up", timeout=4)
        ctx.control.sleep(1.5)
        return "identify"

    def state_retire_prompt(self, ctx):
        """"Retire battle?" aberto SEM o script ter pedido (4/12: depois de 3x 503 "Battle could not start", a 3ª tentativa gastou
        os corações, a batalha não abriu e o jogo mostrou isto sobre a seleção de squad). Aposentadoria = perde a batalha pendente
        (sem reembolso) -> NÃO toca. Toca "Cancelar" (volta ao squad, nada gasto) e recomeça pela tela. Repetindo: para e avisa."""
        n = getattr(self, "_retire_prompts", 0) + 1; self._retire_prompts = n
        ctx.failure_shot("retire_inesperado", sub="learn")
        if n > 2:
            from nxb.recovery import Unrecoverable
            raise Unrecoverable("O jogo insiste em perguntar 'Retire battle?' (batalha pendente no servidor). Não desisto sozinho: "
                                "escolha no jogo (Cancelar/Aposentadoria) e rode de novo.")
        b = next((w for w in ocr.read(ctx.snap(), (380, 600, 380, 160)) if "cancel" in w.norm), None)
        log.warning("'Retire battle?' apareceu sem eu pedir (%d/2): toco 'Cancelar' (nunca Aposentadoria) e recomeço pela tela.", n)
        ctx.click_and_confirm(*(b.center if b else (568, 688)), lambda c: c.screen() != "retire_confirm", timeout=5)
        ctx.control.sleep(1.5)
        return "identify"

    def state_battle_recovered(self, ctx):
        """"Battle recovery complete": o servidor aplicou o resultado da batalha pendente (depois da verificação). Só fecha no OK."""
        ctx.stats.inc("batalha_recuperada"); ctx.failure_shot("batalha_recuperada", sub="resultados")
        log.info("Servidor confirmou o resultado da batalha pendente ('Battle recovery complete'): OK.")
        # 7/12 (irmão): o jogo deixou de responder ao OK e o fluxo repetia o mesmo popup para sempre. Agora escala: OK -> X -> reabrir o jogo.
        import time as _t
        now = _t.time()
        self._rec_n = (getattr(self, "_rec_n", 0) + 1) if now - getattr(self, "_rec_t", 0) < 180 else 1
        self._rec_t = now
        n = self._rec_n
        gone = lambda c: c.screen() != "battle_recovered"
        if n >= 4:
            if config.get("erros", "permitir_reiniciar_jogo"):
                from nxb.guard import restart_game
                log.warning("O popup 'Battle recovery complete' não fecha (%d vezes): reabrindo o jogo.", n)
                ctx.failure_shot("batalha_recuperada_travada", sub="resultados")
                restart_game(ctx); self._rec_n = 0
                return "identify"
            from nxb.recovery import Unrecoverable
            raise Unrecoverable("O popup 'Battle recovery complete' não fecha com OK nem com X e reiniciar o jogo está desativado.")
        if n == 3:
            x = ctx.find("verif_close", 0.8, (1100, 60, 500, 220))
            log.warning("OK não fechou o popup: tentando o X.")
            ctx.click_and_confirm(*(x.center if x else (1401, 115)), gone, timeout=5)
        else:
            m = ctx.find("recovered_ok", 0.85, (620, 660, 360, 110))
            ctx.click_and_confirm(*(m.center if m else (800, 710)), gone, timeout=5)
        ctx.control.sleep(1.5)
        return "identify"

    def state_fame_levelup(self, ctx):
        """"Fame Level Up!" (sem botão): registra e fecha com um toque na área vazia do pergaminho."""
        ctx.stats.inc("fame_levelups"); ctx.failure_shot("fama_nivel", sub="resultados")
        log.info("Subiu o nível de FAMA.")
        ctx.click_and_confirm(800, 620, lambda c: c.screen() != "fame_levelup", timeout=4)
        ctx.control.sleep(1.5)
        return "identify"

    def state_fame(self, ctx):
        """Tela de Fama (pontos/nível de fama ganhos): registra e fecha no OK."""
        ctx.stats.inc("fame_screens"); ctx.failure_shot("fama", sub="resultados")
        m = ctx.find("fama_ok", 0.8, (600, 540, 400, 150))
        ctx.click_and_confirm(*(m.center if m else (800, 612)), lambda c: c.screen() != "fame", timeout=4)
        ctx.control.sleep(1.5)
        return "identify"

    def state_boot(self, ctx):
        """Título, carregamento e popups de entrada (ex.: depois de reabrir o jogo): usa o fluxo `start` até a tela inicial."""
        from flows.start import Flow as StartFlow
        log.info("Levando o jogo até a tela inicial (fluxo start).")
        StartFlow().run(ctx)
        return "identify"

    def state_wait_transition(self, ctx):
        """Carregamentos e animações (ex.: "Concluído") entre telas: espera até 40 s por uma tela conhecida.
        Tela do jogo não ensinada, com o cabeçalho do jogo (ex.: menu Shinobi): vai à home pelo menu do jogo."""
        from nxb.screens import in_game_ui
        if in_game_ui(ctx.snap()):
            return "to_roundup"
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
        # defesa: rolar a aba Evento (o card pode ter mudado de posição) e tentar o banner da tela inicial
        ctx.click(745, 177); ctx.control.sleep(1.5)
        for _ in range(3):
            ctx.ptr.drag(1300, 600, 300, 600, duration=0.5); ctx.control.sleep(1.2)
            m = ctx.find("roundup_title", 0.85)
            if m and ctx.click_and_confirm(*m.center, lambda c: c.screen() == "stage_list", timeout=6):
                return "stage"
        go_home(ctx)
        b = ctx.find("home_roundup_banner", 0.85)
        if b and ctx.click_and_confirm(*b.center, lambda c: c.screen() == "stage_list", timeout=6):
            return "stage"
        ctx.failure_shot("roundup_nao_encontrada")
        from nxb.recovery import Unrecoverable
        raise Unrecoverable("Roundup Mission não encontrada (abas Evento/Recomendado e banner da tela inicial). "
                            "O evento pode ter acabado ou mudado de aparência. Print em logs/failures.")

    # ---------- lista de estágios
    def state_stage(self, ctx):
        if config.reload_if_changed():   # você salvou o config.toml: vale a partir desta rodada
            self.max_rounds = config.flow_get(self.name, "rodadas", 3)
            self.cost = config.flow_get(self.name, "custo_coracoes", 3)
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
        if self.cost > 0:
            have, mx = read_hearts(ctx)
            log.info("corações: %s/%s (custo %d)", have, mx, self.cost)
            if have is None:
                raise RuntimeError("Não consegui ler os corações no topo da tela.")
            if mx and self.cost > mx:
                from nxb.recovery import Unrecoverable
                raise Unrecoverable(f"Custo do estágio ({self.cost}♥) maior que o máximo de corações ({mx}): nunca daria para jogar. "
                                    "Confira custo_coracoes no config.toml.")
            if have < self.cost:
                return "no_hearts"
        n = find_any(ctx.snap(), "stage_next", 0.85)
        if not n or not ctx.click_and_confirm(*n.center, lambda c: c.screen() == "squad_select", timeout=6):
            raise RuntimeError("Próximo não levou à seleção de squad.")
        self.stage_ok = True
        return "squad"

    def _leave_squad(self, ctx):
        b = ctx.find("hud_back", 0.9, (0, 0, 180, 110))
        if b: ctx.click_and_confirm(*b.center, lambda c: c.screen() != "squad_select", timeout=5)
        ctx.control.sleep(1.0)

    def state_lp_short(self, ctx):
        """"Não é suficiente LP" (o OK foi tocado sem corações; nada foi gasto). Fecha SÓ no X ("Recupere LP" é pago e proibido),
        aprende o custo real pelo texto ("needs N LP"), volta à lista e trata a falta de corações."""
        f = ctx.snap()
        txt = " ".join(w.text for w in ocr.read(f, (560, 360, 480, 130)))
        m = re.search(r"needs\s*(\d+)", txt) or re.search(r"(\d+)\s*LP", txt)
        if m and int(m.group(1)) != self.cost:
            log.warning("O jogo diz que este estágio custa %s♥ (o config diz %d♥). Uso o real.", m.group(1), self.cost)
            self.cost = int(m.group(1))
        x = ctx.find("lp_short_close", 0.85, (1300, 40, 200, 160))
        if not x or not ctx.click_and_confirm(*x.center, lambda c: c.screen() != "not_enough_lp", timeout=5):
            raise RuntimeError("Não consegui fechar o aviso 'Não é suficiente LP' pelo X.")
        ctx.control.sleep(1.0)
        if ctx.screen() == "squad_select":
            self._leave_squad(ctx)
        return "no_hearts"

    def state_squad_back(self, ctx):
        b = ctx.find("hud_back", 0.9, (0, 0, 180, 110))
        if not b or not ctx.click_and_confirm(*b.center, lambda c: c.screen() != "squad_select", timeout=5):
            raise RuntimeError("Não consegui voltar da seleção de squad para a lista de estágios.")
        return "identify"

    # ---------- seleção de squad -> OK (gasta corações)
    def state_squad(self, ctx):
        # Custo REAL do estágio: "♥ N" no próprio botão OK (o do config pode estar errado — 2/12: config 3♥, estágio 12♥,
        # 8 corações -> o jogo barrou com "Não é suficiente LP" e ofereceu "Recupere LP", que é pago).
        from nxb.vision import find
        if find(ctx.snap(), "ok_ticket_icon", 0.85, OK_ICON_ROI):
            return self._squad_ticket(ctx)
        if not ok_costs_hearts(ctx.snap()):
            ctx.control.sleep(1.0)
            if find(ctx.snap(), "ok_ticket_icon", 0.85, OK_ICON_ROI):
                return self._squad_ticket(ctx)
            if not ok_costs_hearts(ctx.frame):
                # Há estágios pagos com OUTRO recurso (ex.: bilhete na "Missão de Aquisição do Item do Conselho de Ligação", 3/12).
                # Este fluxo só sabe gastar corações: não toca no OK e volta, sem presumir regras do outro recurso.
                ctx.failure_shot("custo_nao_coracao", "unknown")
                self._leave_squad(ctx)
                from nxb.recovery import Unrecoverable
                raise Unrecoverable("Este estágio não custa corações (bilhete ou outro recurso): o fluxo ainda não sabe "
                                    "gastar esse recurso. Não toquei no OK. Print em logs/unknown.")
        real = read_ok_cost(ctx.snap())
        if real and real != self.cost:
            log.warning("Custo real deste estágio: %d♥ (o config diz %d♥). Uso o real.", real, self.cost)
            self.cost = real
        have, _ = read_hearts(ctx) if self.cost > 0 else (None, None)
        if self.cost > 0 and (have is None or have < self.cost):
            log.info("Corações %s < custo %d: volto à lista de estágios.", have, self.cost)
            self._leave_squad(ctx)
            return "no_hearts"
        self.resource = "hearts"
        return self._press_ok(ctx, have, f"corações antes: {have}")

    def _press_ok(self, ctx, have, what):
        ctx.allow = {"hearts"}       # único ponto do fluxo que pode gastar o custo do estágio (corações ou bilhete)
        try:
            ok = ctx.click_and_confirm(800, 840, lambda c: c.screen() != "squad_select", timeout=8)
        finally:
            ctx.allow = set()
        if not ok:
            raise RuntimeError("OK da seleção de squad não iniciou a batalha.")
        self.stage_ok = self.user_selects_stage
        self._hearts_before = have; self._battle_seen = False
        log.info("OK tocado (%s); aguardando a batalha começar.", what)
        return "wait_battle_start"

    def _squad_ticket(self, ctx):
        """Estágio pago com BILHETE (ícone de bilhete no OK; ex.: Missão de Aquisição do Item do Conselho de Ligação, 3/12).
        Só no fluxo que permite (tickets_ok) e com o saldo lido na lista de estágios (canto inferior esquerdo) >= custo."""
        from nxb.recovery import Unrecoverable
        if not self.tickets_ok or not config.flow_get(self.name, "gastar_bilhetes", True):
            self._leave_squad(ctx)
            raise Unrecoverable("Este estágio custa BILHETE e este fluxo não gasta bilhetes (use 'Repetir o estágio selecionado'). "
                                "Não toquei no OK.")
        cost = read_ticket_cost(ctx.frame)
        have = getattr(self, "_tickets", None)
        if cost is None or have is None or have < cost:
            log.warning("Bilhetes: tenho %s, custo %s: não inicio (acabaram ou não consegui ler).", have, cost)
            self._leave_squad(ctx)
            self.tickets_out = True
            return "restore_lp"
        self.resource = "ticket"
        r = self._press_ok(ctx, None, f"bilhetes antes: {have}, custo {cost}")
        self._tickets = have - cost; ctx.stats["bilhetes"] = self._tickets; ctx.stats.inc("bilhetes_gastos", cost)
        return r

    def state_close_verification(self, ctx):
        """"Battle verification pending" (o servidor não confirmou o fim de uma batalha). Receita do usuário:
          ciclos 1-2: "Tentar novamente" (re-confirma sem desistir); se o popup voltar, fecha no X e tenta a ação de novo;
          depois: "Aposentadoria" -> confirma "Retire battle?" (desiste da batalha pendente; resolveu ao vivo); persistiu -> para.
        Reabrir o jogo NÃO resolve este caso (usuário)."""
        cyc = getattr(self, "_verif_cycles", 0) + 1; self._verif_cycles = cyc
        ctx.stats.inc("verification_pending")

        def gone_for(secs):   # o popup some por alguns segundos e VOLTA (observado): só conta se ficar sumido
            end = time.monotonic() + secs
            while time.monotonic() < end:
                if ctx.screen() == "battle_verification":
                    return False
                ctx.control.sleep(1.0)
            return True

        if cyc > 2:   # "Tentar novamente" não resolveu: reabrir o jogo também não resolve (usuário) -> Aposentadoria
            if not getattr(self, "_retired", False):
                # Último recurso (decisão do usuário): "Aposentadoria" = desiste da batalha pendente (corações já gastos), UMA vez.
                self._retired = True
                b = next((w for w in ocr.read(ctx.snap(), (380, 600, 380, 160)) if "aposent" in w.norm or "retire" in w.norm), None)
                if b and ctx.screen() == "battle_verification":
                    log.warning("Verificação pendente persiste: usando 'Aposentadoria' (desiste da batalha pendente, como orientado).")
                    ctx.stats.inc("retire_used"); ctx.ptr.click(*b.center)     # região proibida para cliques normais: toque explícito
                    ctx.control.sleep(2.5)
                    if ctx.screen() == "retire_confirm":                        # "Retire battle?" -> confirma (botão verde)
                        c = next((w for w in ocr.read(ctx.frame, (820, 600, 420, 160)) if "aposent" in w.norm or "retire" in w.norm), None)
                        if c:
                            ctx.ptr.click(*c.center)
                    ctx.control.sleep(5.0)
                    return "identify"
            raise RuntimeError("Verificação de batalha pendente continua (mesmo após reabrir e 'Aposentadoria'): parei.")
        btn = next((w for w in ocr.read(ctx.snap(), (820, 600, 420, 160)) if "tentar" in w.norm or "novamente" in w.norm), None)
        log.warning("Verificação pendente (ciclo %d/3): 'Tentar novamente'.", cyc)
        ctx.click(*(btn.center if btn else (1030, 690)))
        ctx.control.sleep(5.0)
        if gone_for(15):
            log.info("Verificação confirmada (popup sumiu por 15 s)."); return "identify"
        m = ctx.find("verif_close", 0.8, (1300, 40, 200, 160))
        if m:
            log.warning("O popup voltou: fechando no X e tentando a ação de novo.")
            ctx.click(*m.center); ctx.control.sleep(2.0)
        return "identify"

    def state_server_error(self, ctx):
        """503 "Battle could not start": corações NÃO foram gastos. Espera um pouco e toca "Tentar novamente" (até N vezes)."""
        import random
        n = getattr(self, "_err503", 0) + 1; self._err503 = n
        lim = config.get("farm", "erro_servidor_tentativas")
        if n > lim and config.get("erros", "nunca_parar"):
            # servidor fora do ar: reabrir o jogo não resolve. Espera alguns minutos e recomeça a contagem (corações não foram gastos).
            wait_long = random.uniform(240, 420)
            log.warning("Servidor ocupado (503) %d vezes seguidas: espero %.0f min e tento de novo (nunca_parar).", lim, wait_long / 60)
            ctx.stats.inc("server_503_longa"); ctx.control.sleep(wait_long); n = self._err503 = 1
        if n > lim:
            raise RuntimeError(f"Servidor ocupado (503) {lim} vezes seguidas: parei. Tente mais tarde.")
        wait = random.uniform(*config.get("farm", "erro_servidor_espera_s"))
        log.warning("Erro 503 (servidor ocupado), tentativa %d/%d: tento de novo em %.0f s.", n, lim, wait)
        ctx.stats.inc("server_503")
        ctx.control.sleep(wait)
        m = find_any(ctx.snap(), "err_retry", 0.8)
        if m:
            ctx.allow = {"hearts"}               # "Tentar novamente" reinicia a batalha (gasta corações se der certo)
            try:   # confirma que o popup FECHOU antes de voltar a esperar a batalha (senão o mesmo erro conta 2x)
                ctx.click_and_confirm(*m.center, lambda c: c.screen() != "battle_error", timeout=6, retries=2)
            finally:
                ctx.allow = set()
        return "wait_battle_start"

    def state_wait_battle_start(self, ctx):
        end = time.monotonic() + 60
        while time.monotonic() < end:
            scr = ctx.screen()
            if scr == "battle_error":
                return "server_error"
            if scr == "battle_verification":
                return "close_verification"
            if scr == "retire_confirm":
                return "retire_prompt"
            if scr in ("home", "stage_list", "mission_hub") and time.monotonic() > end - 50:
                # 3/12: verificação pendente/servidor devolveu o jogo à home -> esperar batalha aqui seria inútil (e o erro
                # repetido encerrava o fluxo). Volta a decidir pela tela (a batalha não começou: nada foi gasto).
                log.warning("Esperando a batalha, mas a tela é '%s': a batalha não começou. Recomeço pela tela atual.", scr)
                return "identify"
            if scr == "battle":
                self._err503 = 0; self._verif_cycles = 0; self._retire_prompts = 0
                self.rounds += 1; ctx.stats.inc("rounds_started")     # só conta quando a batalha começa de verdade
                log.info("Rodada %d iniciada (corações antes: %s).", self.rounds, getattr(self, "_hearts_before", None))
                return "battle"
            ctx.control.sleep(0.4)
        raise RuntimeError("A batalha não começou em 60 s.")

    # ---------- batalha
    def _mode(self, ctx) -> str:
        """Modo do botão inferior por IMAGEM (~2 ms; separação 1,0 vs 0,2-0,3); OCR só se nenhum template casar."""
        from nxb.vision import find
        f = ctx.snap()
        a = find(f, "battle_auto", 0.8, (600, 780, 400, 110)); m = find(f, "battle_manual", 0.8, (600, 780, 400, 110))
        if a or m:
            return "auto" if (a and (not m or a.score >= m.score)) else "manual"
        txt = " ".join(w.norm for w in ocr.read(f, (600, 790, 400, 90)))
        return "auto" if "auto" in txt else "manual" if "manual" in txt else "?"

    def _ensure_auto(self, ctx):
        """Liga o Auto e CONFIRMA lendo o botão; tenta até 3 vezes (com wake entre as tentativas)."""
        for attempt in range(3):
            mode = self._mode(ctx)
            if mode == "auto":
                return True
            if mode == "manual":
                ctx.click(*AUTO_BTN); ctx.control.sleep(1.5)
                if self._mode(ctx) == "auto":
                    log.info("Modo Auto ligado."); return True
            ctx.ptr.wake(); ctx.control.sleep(1.0)
        log.warning("Não consegui confirmar o modo Auto após 3 tentativas (vou checar de novo em 30 s).")
        return False

    def _enemies(self, ctx):
        """Contador de inimigos-personagem (ícone de chama, ex.: "3/4")."""
        t = "".join(w.text for w in ocr.read(ctx.snap(), (960, 65, 110, 55), scale=2.5))
        m = re.search(r"(\d)\s*/\s*(\d)", t)
        return m.group(0) if m else None

    @staticmethod
    def _speed_buff(frame) -> bool:
        """Buff de velocidade ativo = ícone do sapato em QUALQUER posição da fileira de buffs do líder (0,98 com buff, <0,4 sem)."""
        from nxb.vision import find
        return bool(find(frame, "buff_speed", 0.8, (180, 110, 340, 65)))

    @staticmethod
    def _chakra(frame):
        """Fração (0-1) da barra AZUL de chakra do líder (gasta ao usar skills; no Auto ele usa skills sempre que luta)."""
        band = frame[98:108, 194:415].astype(int)
        blue = ((band[:, :, 0] > 180) & (band[:, :, 2] < 120) & (band[:, :, 1] > 120)).mean(axis=0)
        return float((blue > 0.5).mean())

    @staticmethod
    def _target_hp(frame):
        """Fração (0-1) da barra verde de vida do alvo (canto superior direito)."""
        band = frame[60:74, 1105:1415].astype(int)
        green = ((band[:, :, 1] > 150) & (band[:, :, 2] < 140)).mean(axis=0)
        return float((green > 0.5).mean())

    def _dash_delay(self):
        """Atraso (s) entre o contador chegar a 0/N e usar o dash, aprendido das batalhas anteriores DESTE estágio (qualquer fluxo) em
        logs/battle_events.jsonl: intervalo "0/N -> TARGET do chefe". Ignora batalhas retomadas no meio (0/N nos primeiros 30 s).
        Usa a MEDIANA menos a antecedência; como o intervalo varia (medido: 5,9-11,2 s), há a reserva em _maybe_dash: se o chefe
        aparecer antes, o dash é usado na hora."""
        import json
        lead = config.get("farm", "dash_antecedencia_s")
        p = ctx_root() / "logs" / "battle_events.jsonl"
        gaps, fluxo, zero = [], None, None
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                try: r = json.loads(line)
                except ValueError: continue
                if r.get("ev") == "inicio":
                    fluxo, zero = (r.get("fluxo"), r.get("estagio", r.get("fluxo"))), None
                elif fluxo[1] != self.stage_key:
                    continue                     # aprendizado separado por MISSÃO/estágio (o mesmo para qualquer fluxo que a jogue)
                elif r["ev"] == "inimigos" and str(r.get("valor", "")).startswith("0/"):
                    zero = r["t"] if (r["t"] >= 30 and not self._repos_dir()) else None
                elif r["ev"] == "reposicionado" and self._repos_dir():
                    # aprende separado pelo buff de velocidade REALMENTE ativo no canto (ícone do sapato) — o Auto também usa a
                    # skill, então o estado varia; vale o estado medido NESTA batalha (self._buff_now)
                    want_v = bool(getattr(self, "_buff_now", False))
                    if "buff" not in r:
                        continue           # medições antigas (sem o estado do buff) não servem
                    had = r["buff"]
                    same = r.get("direcao") == "+".join(self._repos_dir()) and bool(had) == want_v
                    zero = r["t"] if same else None
                elif r["ev"] == "buff_renovado" and not r.get("ok", True) and zero is not None:
                    zero = None                     # o buff caiu e não voltou no trecho: tempo não representativo
                elif r["ev"] in ("sem_progresso", "auto_parado", "preso_apos_canto") and zero is not None:
                    zero = None                     # travou no caminho: tempo não representa o normal
                elif r["ev"] == "target_aparece" and zero is not None:
                    gaps.append(r["t"] - zero); zero = None
        gaps = [g for g in gaps if g >= 2][-12:]
        if gaps:
            import statistics
            base = statistics.median(gaps)
        else:   # sem medições deste caso ainda: valores típicos medidos (canto->chefe ~5,4-8,3 s com buff, 4-9 s sem)
            base = (6.0 if getattr(self, "_buff_now", False) else 7.0) if self._repos_dir() else config.get("farm", "dash_atraso_padrao_s")
        return max(0.0, base - lead), len(gaps)

    def _dcfg(self, key, default=None):
        """Opções do canto/dash valem POR ESTÁGIO (o mapa muda): [fluxo.<estágio>] (ex.: roundup_shura_ex, também quando o farm
        alternado está no Shura EX); senão [fluxo.<este fluxo>]/[farm]."""
        from nxb.config import CFG
        v = CFG.get("fluxo", {}).get(self.stage_key or "", {}).get(key)
        return v if v is not None else config.flow_get(self.name, key, default)

    def _repos_dir(self):
        """Canto = lista de direções percorridas EM SEQUÊNCIA. O direcional segue a visão do jogo (mapa em diagonal): "cima" anda
        na diagonal do mapa; diagonais do direcional andam ao longo dos eixos do mapa (explicação do usuário)."""
        d = self._dcfg("dash_reposicionar", None)
        return [d] if isinstance(d, str) else d

    def _reposition(self, ctx):
        """Ao chegar a 0/N: Manual -> corre até o canto (direções em sequência) -> Auto de novo. NÃO usa o dash aqui: o caminho até
        o andar final passa a começar sempre do mesmo lugar, e o tempo "canto -> chefe" é medido (battle_events.jsonl)."""
        secs = self._dcfg("dash_reposicionar_s", 1.5)
        t_ini = time.monotonic()
        ok = False; seen = []
        for i in range(6):                       # passa para MANUAL e confere por imagem (no Auto o direcional é ignorado)
            mode = self._mode(ctx); seen.append(mode)
            if mode == "manual":
                ok = True; break
            if mode == "?":                      # botão encoberto (efeitos): NÃO toca às cegas (poderia desfazer o Manual)
                ctx.control.sleep(0.25); continue
            if i >= 2:
                ctx.ptr.wake()                   # toques ignorados: reativa a entrada (como nos outros cliques)
            ctx.ptr._last = time.monotonic()
            ctx.ptr.click(*AUTO_BTN, hold=0.12)
            ctx.control.sleep(0.6)               # a troca Auto->Manual leva um instante para aparecer no botão
        if not ok:
            shot = ctx.failure_shot("manual_falhou")
            log.warning("Não consegui passar para Manual (leituras: %s): reposicionamento cancelado. Print: %s", seen, shot)
            self._event(ctx, "canto_cancelado", leituras=seen)
            self._repos_canceled = True          # sem canto: dash só quando o chefe aparecer; sem checagem de "preso após canto"
            self._ensure_auto(ctx); return
        jx, jy = JOYSTICK
        import math
        tilt = math.radians(self._dcfg("dash_reposicionar_inclinacao_graus", 0.0))
        for name in self._repos_dir():
            dx, dy = DIRECOES[name]
            if tilt:   # mapa com inclinação dominante: gira a direção (negativo = mais para a esquerda)
                dx, dy = dx * math.cos(tilt) - dy * math.sin(tilt), dx * math.sin(tilt) + dy * math.cos(tilt)
            if self._dcfg("dash_reposicionar_balanco", True):
                ctx.ptr.hold_wiggle(jx, jy, dx, dy, hold=secs,         # zigue-zague para não grudar na parede
                                    sway=math.radians(self._dcfg("dash_reposicionar_balanco_graus", 45)))
            else:
                ctx.ptr.hold_drag(jx, jy, jx + 110 * dx, jy + 110 * dy, hold=secs)
        veloc = bool(self._dcfg("skill_velocidade_no_canto", True) and config.get("farm", "usar_skill_inicio"))
        if veloc:   # trecho canto -> chefe SEMPRE com o buff de velocidade: o tempo até o chefe fica previsível
            ctx.click(*config.get("farm", "skill_inicio_botao")); ctx.stats.inc("skill_canto")
            ctx.control.sleep(0.4)
        buff = self._speed_buff(ctx.snap())     # ícone do sapato na fileira de buffs (posição varia): buff de velocidade ativo?
        self._buff_now = buff
        self._ensure_auto(ctx)
        self._zero_t = time.monotonic()
        self._event(ctx, "reposicionado", direcao="+".join(self._repos_dir()), demora_s=round(self._zero_t - t_ini, 1),
                    veloc=veloc, buff=buff)

    def _maybe_dash(self, ctx, enemies, now):
        """Usa a skill de dash pouco ANTES de entrar no andar final (o chefe ainda não apareceu), para entrar atacando."""
        if self._zero_t is None:
            return
        if self._repos_dir() and not getattr(self, "_repos_done", False):   # canto: independe do dash (serve para medir)
            self._repos_done = True
            self._reposition(ctx)
            if hasattr(self, "_dash_wait"): del self._dash_wait   # recalcula o atraso a partir do canto
            return
        if getattr(self, "_tg_now", False) and getattr(self, "_repos_done", False):
            self._boss_seen = True
        if (self._repos_dir() and getattr(self, "_repos_done", False) and not getattr(self, "_boss_seen", False)
                and not getattr(self, "_repos_canceled", False) and not getattr(self, "_post_corner_unstuck", False)
                and now - self._zero_t > self._dcfg("chefe_apos_canto_max_s", 12)):
            # o chefe costuma aparecer 5-9 s após o canto; passou disso = preso no caminho -> destrava já (não espera os 30 s)
            self._post_corner_unstuck = True
            self._event(ctx, "preso_apos_canto", segundos=round(now - self._zero_t, 1))
            self._unstick(ctx)
            # depois de destravar: velocidade de novo e dash REARMADO para a hora em que o chefe aparecer (reserva)
            if self._dcfg("skill_velocidade_no_canto", True) and config.get("farm", "usar_skill_inicio"):
                ctx.click(*config.get("farm", "skill_inicio_botao")); ctx.stats.inc("buff_renovado")
            self._dash_done = False; self._dash_reserve_only = True
        if not config.get("farm", "usar_dash_final") or self._dash_done:
            return
        if self._repos_dir() and getattr(self, "_repos_done", False) and getattr(self, "_buff_now", False)                 and self._dcfg("skill_velocidade_no_canto", True):
            # do canto ao dash o trecho deve ser TODO com o buff de velocidade (tempo previsível): se o buff acabar, reativa
            if not self._speed_buff(ctx.frame) and now - getattr(self, "_buff_retap_t", 0) > 1.5:
                self._buff_retap_t = now
                ctx.click(*config.get("farm", "skill_inicio_botao")); ctx.stats.inc("buff_renovado")
                ctx.control.sleep(0.3)
                ok = self._speed_buff(ctx.snap())
                self._event(ctx, "buff_renovado", ok=ok)
                if not ok:
                    self._buff_broken = True    # skill em recarga: trecho sem buff -> batalha fora do aprendizado
        if not hasattr(self, "_dash_wait"):
            self._dash_wait, n = self._dash_delay()
            log.info("Dash: vou usar %.1f s após o canto/0/N (buff de velocidade %s; aprendido de %d batalhas).",
                     self._dash_wait, "ativo" if getattr(self, "_buff_now", False) else "inativo", n)
        boss_here = getattr(self, "_tg_now", False)
        if (getattr(self, "_dash_reserve_only", False) or getattr(self, "_repos_canceled", False)) and not boss_here:
            return                                   # após destravar: só dispara quando o chefe aparecer
        if now - self._zero_t >= self._dash_wait or boss_here:   # reserva: o chefe apareceu antes do previsto -> dash já
            self._dash_done = True
            ctx.click(*config.get("farm", "dash_botao"))
            ctx.stats.inc("dash")
            self._event(ctx, "dash", atraso=round(now - self._zero_t, 1), motivo="chefe_apareceu" if boss_here and now - self._zero_t < self._dash_wait else "tempo")

    def _give_up(self, ctx, secs) -> bool:
        """Chefe do andar final há tempo demais (ele se bufa e se cura sem parar; acabaria no tempo esgotado = derrota de qualquer
        jeito, ~4 min depois): botão de pausa (quadrado) -> "Aposentadoria" -> confirma. Ensinado pelo usuário em 3/12.
        Cada toque é conferido por OCR; se o diálogo não for o esperado, toca "Retomar" e segue a batalha."""
        from nxb.vision import find
        self._giveups = getattr(self, "_giveups", 0) + 1
        f = ctx.snap()
        p = find(f, "battle_pause_btn", 0.8, (1440, 170, 170, 160))
        if not p:
            log.warning("Desistir: botão de pausa não encontrado; sigo a batalha."); return False
        log.warning("Chefe há %.0f s no andar final sem morrer (curando-se?): desistindo da batalha (pausa -> Aposentadoria).", secs)
        self._event(ctx, "desistiu", segundos=round(secs), alvo=round(self._target_hp(f), 2))
        ctx.failure_shot("desistencia", sub="derrotas")
        ctx.click(*p.center)
        dlg = None
        for _ in range(10):
            ctx.control.sleep(0.5)
            ws = ocr.read(ctx.snap(), (250, 40, 1100, 820))
            if any("pausa" in w.norm or "pause" in w.norm for w in ws):
                dlg = ws; break
        if not dlg:
            log.warning("Desistir: o diálogo 'Pausa' não abriu; sigo a batalha."); return False
        ret = next((w for w in dlg if "aposent" in w.norm or "retire" in w.norm), None)
        if not ret:
            back = next((w for w in dlg if "retomar" in w.norm or "resume" in w.norm), None)
            log.warning("Desistir: 'Aposentadoria' não encontrada na pausa; retomando a batalha.")
            if back: ctx.ptr.click(*back.center)
            return False
        ctx.ptr.click(*ret.center)                       # toque explícito (decisão do usuário), conferido acima por OCR
        ctx.stats.inc("desistencias")
        for _ in range(8):                               # confirmação "Retire battle?" (se aparecer) -> botão verde
            ctx.control.sleep(0.6)
            scr = ctx.screen()
            if scr == "retire_confirm":
                c = next((w for w in ocr.read(ctx.frame, (820, 600, 420, 160)) if "aposent" in w.norm or "retire" in w.norm), None)
                if c: ctx.ptr.click(*c.center)
                break
            if scr != "battle" and scr is not None:
                break
        ctx.failure_shot("desistencia_depois", sub="learn")
        return True

    def _maybe_ultimate(self, ctx, e=None, tg=False):
        """Usa a ultimate quando ela está PRONTA e estamos no andar final (contador de inimigos-personagem em 0/N).
        Mapas sem contador: não usa (não sabemos qual é o andar final). config [farm] usar_ultimate."""
        if not config.get("farm", "usar_ultimate"):
            return
        if not e or not e.startswith("0/") or not tg:   # andar final E chefe na tela (TARGET)
            return
        from nxb.vision import find
        m = find(ctx.frame, "battle_ult_ready", 0.78, ULT_ROI)
        if m:
            log.info("Andar final (%s) e ultimate pronta (%.2f): usando.", e, m.score)
            ctx.click(*m.center); ctx.stats.inc("ultimates"); self._event(ctx, "ultimate")
            self._full_check_t = time.monotonic()     # a fase rápida roda por até 5 s DEPOIS de cada verificação completa
            ctx.control.sleep(0.05 if (enemies or "").startswith("1/") else 0.5)

    def _unstick(self, ctx):
        """Auto "parado": Manual -> direcional (uma volta, ou 4 direções) -> Auto. Se acontecer mais de N vezes na mesma batalha,
        o personagem não responde a comandos (bug relatado): reinicia o jogo, se permitido."""
        self._unsticks = getattr(self, "_unsticks", 0) + 1
        if self._unsticks > config.get("farm", "destravar_max_por_batalha"):
            if config.get("erros", "permitir_reiniciar_jogo"):
                from nxb.guard import restart_game
                log.error("Personagem continua parado após %d destravamentos: reiniciando o jogo (a rodada é perdida).",
                          self._unsticks - 1)
                ctx.stats.inc("restart_stuck"); self._unsticks = 0
                restart_game(ctx)
                raise RuntimeError("Jogo reiniciado por personagem travado.")   # o Flow recomeça decidindo pela tela
            raise RuntimeError("Personagem não responde (destravamento falhou várias vezes) e reiniciar o jogo está desativado.")
        log.warning("Auto parado (personagens sem se mover). Manual -> direcional -> Auto (%d).", self._unsticks)
        ctx.stats.inc("unstick")
        if self._mode(ctx) == "auto":
            ctx.click(*AUTO_BTN); ctx.control.sleep(1.0)
        jx, jy = JOYSTICK
        secs = config.get("farm", "destravar_segundos")
        ctx.control.checkpoint()
        if config.get("farm", "destravar_modo") == "circulo":
            ctx.ptr.circle(jx, jy, r=90, duration=secs)
        else:
            for dx, dy in ((0, -90), (90, 0), (0, 90), (-90, 0)):
                ctx.control.checkpoint(); ctx.ptr.hold_drag(jx, jy, jx + dx, jy + dy, hold=secs)
        self._ensure_auto(ctx)

    def _event(self, ctx, kind, **kw):
        """Linha do tempo da batalha em logs/battle_events.jsonl (para estudar o momento do dash, etc.)."""
        import json
        rec = {"t": round(time.monotonic() - self._bt0, 1), "fluxo": self.name, "estagio": self.stage_key, "rodada": self.rounds,
               "ev": kind, **kw}
        with open(ctx_root() / "logs" / "battle_events.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        log.info("batalha t=%.1fs: %s %s", rec["t"], kind, kw or "")

    def state_battle(self, ctx):
        self._battle_seen = True
        if hasattr(self, "_dash_wait"): del self._dash_wait
        """Acompanha a batalha (amostra a cada 1 s): Auto ligado (a cada 30 s), Auto PARADO (centro sem movimento, medido a cada 1,5 s),
        congelamento, ultimate no andar final e a linha do tempo de eventos (contador de inimigos, barra TARGET)."""
        from nxb.vision import find
        resume = getattr(self, "_resume", False); self._resume = False
        if not resume:
            self._unsticks = 0; self.saw_failed = False
        self._ensure_auto(ctx)          # o botão Auto já funciona ao entrar na batalha; a skill só depois que ela começa de fato
        if not resume and config.get("farm", "usar_skill_inicio"):   # skill de velocidade logo após o Auto
            ctx.control.sleep(config.get("farm", "skill_inicio_espera_s"))
            ctx.click(*config.get("farm", "skill_inicio_botao")); ctx.stats.inc("skill_inicio")
            self._skill_now = True
        if not resume:
            self._bt0 = time.monotonic()
        t0 = self._bt0; last_auto = time.monotonic(); last_center = last_auto
        stuck_lim = config.get("farm", "auto_parado_segundos"); frozen_lim = config.get("farm", "travado_segundos")
        prev_full, same_since = ctx.frame.copy(), time.monotonic()
        prev_c, still_since = ctx.frame[130:660, 400:1200].copy(), None
        enemies, target = getattr(self, "_last_enemies", None) if resume else None, False
        self._sig, progress_t = None, time.monotonic()
        if not resume:
            self._zero_t = None; self._dash_done = False; self._repos_done = False; self._buff_broken = False
            self._boss_t0 = None; self._giveups = 0
        self._post_corner_unstuck = False; self._dash_reserve_only = False
        self._repos_canceled = False; self._boss_seen = False
        self._event(ctx, "retomada" if resume else "inicio")
        if getattr(self, "_skill_now", False):
            self._skill_now = False; self._event(ctx, "skill_inicio")
        while True:
            # FASE RÁPIDA: falta só o último inimigo-personagem (1/N) e há canto configurado -> só procura "0/" (template, ~2 ms)
            # a cada ~0,15 s, sem as verificações pesadas; ao ver o 0/, reposiciona NA HORA (o Auto sai do andar em ~2 s).
            if (self._repos_dir() and not self._repos_done and enemies and enemies.startswith("1/")
                    and time.monotonic() - getattr(self, "_full_check_t", 0) < 5.0):   # 1/N: a batalha não acaba antes do chefe
                f = ctx.snap()
                if find(f, "enemies_zero", 0.85, (960, 65, 110, 55)):
                    enemies = self._last_enemies = "0/" + enemies.split("/")[1]
                    self._zero_t = time.monotonic()
                    self._event(ctx, "inimigos", valor=enemies, rapido=True)
                    self._repos_done = True
                    self._reposition(ctx)
                    if hasattr(self, "_dash_wait"): del self._dash_wait
                    progress_t = time.monotonic()
                    continue
                ctx.control.sleep(0.1)
                continue
            # FASE RÁPIDA DO DASH: andar final (0/N), dash ainda não usado e canto (se houver) já feito -> a cada ~0,1 s só
            # captura + "ainda é batalha?" (~7 ms) + barra TARGET (~2 ms). O loop completo (identify + OCR) levava 0,4-1 s por volta:
            # o TARGET era percebido tarde. Dispara no 1º TARGET OU no tempo aprendido (o que vier primeiro; um cancela o outro).
            if (enemies and enemies.startswith("0/") and not self._dash_done and config.get("farm", "usar_dash_final")
                    and self._zero_t is not None and hasattr(self, "_dash_wait")
                    and (not self._repos_dir() or self._repos_done)
                    and time.monotonic() - getattr(self, "_full_check_t", 0) < 1.5):
                from nxb.screens import is_screen
                f = ctx.snap()
                if is_screen(f, "battle"):
                    tg = bool(find(f, "battle_target", 0.75, (1150, 40, 400, 110)))
                    if tg != target:
                        self._event(ctx, "target_aparece" if tg else "target_some", inimigos=enemies, rapido=True); target = tg
                    self._tg_now = tg
                    self._maybe_dash(ctx, enemies, time.monotonic())
                    ctx.control.sleep(0.1)
                    continue
            scr = ctx.screen()
            if scr != "battle":
                ctx.stats["battle_s_last"] = round(time.monotonic() - t0)
                self._event(ctx, "fim", tela=scr)
                return "after_battle"
            now = time.monotonic()
            if now - t0 > 420:
                raise RuntimeError("Batalha passou de 7 min.")
            if changed(prev_full, ctx.frame, thresh=0.3):
                prev_full, same_since = ctx.frame.copy(), now
            elif now - same_since > frozen_lim:
                raise RuntimeError(f"Batalha congelada: imagem idêntica por {frozen_lim} s (jogo/BlueStacks travado?).")
            e = None
            if enemies and not enemies.startswith("0/") and find(ctx.frame, "enemies_zero", 0.85, (960, 65, 110, 55)):
                e = self._enemies(ctx) or enemies          # template viu "0/": confirma por OCR (evita confundir com "1/")
            elif now - getattr(self, "_cnt_t", 0) >= 3.0 or enemies is None:
                e = self._enemies(ctx); self._cnt_t = now
            if e and e != enemies:
                self._event(ctx, "inimigos", valor=e); enemies = self._last_enemies = e
                if e.startswith("0/"):
                    self._zero_t = now
            tg = bool(find(ctx.frame, "battle_target", 0.75, (1150, 40, 400, 110)))
            if tg != target:
                self._event(ctx, "target_aparece" if tg else "target_some", inimigos=enemies); target = tg
            # PROGRESSO (mapas com contador): contador de inimigos, barra TARGET e vida do alvo. O personagem pode "parecer" lutar
            # (ex.: batendo numa barreira, com números de dano na tela) sem progredir: nada disso muda.
            boss = self._target_hp(ctx.frame) if tg else None
            chakra = round(self._chakra(ctx.frame), 2)
            sig = (enemies, tg, None if boss is None else round(boss, 2), chakra)
            moving = False
            if tg:   # lutando com um alvo (ex.: chefe se curando/bufado, vida parada): movimento na tela também é progresso
                c2 = ctx.frame[130:660, 400:1200]
                pc = getattr(self, "_prog_c", None)
                moving = pc is not None and float(cv2.absdiff(c2, pc).mean()) > 4.0
                self._prog_c = c2.copy()
            if sig != getattr(self, "_sig", None) or moving:
                self._sig, progress_t = sig, now
            elif now - progress_t >= config.get("farm", "sem_progresso_segundos"):
                # (mapas sem contador: só o chakra conta; andares longos sem inimigos podem dar falso positivo — destravar é inofensivo)
                self._event(ctx, "sem_progresso", inimigos=enemies, alvo=sig[2], chakra=chakra)
                self._unstick(ctx); progress_t = time.monotonic(); last_auto = progress_t
            if not enemies and now - last_center >= 1.5:      # (era 3 s: destravava só ~12-15 s depois de parar)
                c = ctx.frame[130:660, 400:1200]
                if float(cv2.absdiff(c, prev_c).mean()) < 2.0:
                    still_since = still_since or now
                    if now - still_since >= stuck_lim:
                        self._event(ctx, "auto_parado")
                        self._unstick(ctx); still_since = None; last_auto = time.monotonic()
                else:
                    still_since = None
                prev_c = c.copy(); last_center = now
            if now - last_auto > 30:
                self._ensure_auto(ctx); last_auto = now
            if tg and enemies and enemies.startswith("0/"):     # chefe do andar final na tela
                if getattr(self, "_boss_t0", None) is None:
                    self._boss_t0 = now
                lim = self._dcfg("desistir_chefe_segundos", 0)
                if (lim and now - self._boss_t0 >= lim and getattr(self, "_giveups", 0) < 2
                        and (boss is None or boss > 0.15)):     # quase morto: não desiste
                    if self._give_up(ctx, now - self._boss_t0):
                        return "after_battle"
                    self._boss_t0 = time.monotonic() - lim + 20  # não deu: tenta de novo em 20 s (máx. 2x)
            self._maybe_ultimate(ctx, enemies, tg)
            self._tg_now = tg
            self._maybe_dash(ctx, enemies, now)
            self._full_check_t = time.monotonic()     # fases rápidas (canto em 1/N, dash em 0/N) rodam entre verificações completas
            if enemies and enemies.startswith("0/") and not self._dash_done:
                ctx.control.sleep(0.2); continue              # fase crítica (0/N -> chefe): volta rápida, sem a pausa de 1 s
            ctx.control.sleep(1.0)

    def state_after_battle(self, ctx):
        """Entre o fim da batalha e o Result há animações ("Concluído", personagens). Só a tela Result conta como vitória."""
        end = time.monotonic() + 45
        from nxb.vision import find
        while time.monotonic() < end:
            scr = ctx.screen()
            if find(ctx.frame, "failed_text", 0.7, (200, 250, 1200, 450)):   # "Failed" fica ~1 s na tela
                if not self.saw_failed:
                    log.info("Tela 'Failed' vista: derrota."); self.saw_failed = True
            if scr in ("result", "level_up", "fame", "fame_levelup"):
                return scr
            if scr == "battle":
                self._resume = True                 # falso fim (transição): continua a MESMA batalha, sem repetir skill/dash
                return "battle"
            if scr and scr not in ("loading",):
                return "identify"
            ctx.control.sleep(0.4)
        shot = ctx.failure_shot("fim_de_batalha_desconhecido", sub="unknown")
        raise RuntimeError(f"Fim de batalha não reconhecido (DERROTA ou tempo esgotado?). Screenshot: {shot}")

    # ---------- resultado
    @staticmethod
    def is_victory(frame) -> bool:
        """A DERROTA também mostra a tela "Result" (com as estrelas antigas do estágio). Só a vitória mostra "EXP obtida" e
        "Nível do jogador" (medido: vitória 135,2 s com EXP; derrota 7,3 s sem EXP)."""
        t = " ".join(w.norm for w in ocr.read(frame, (0, 200, 760, 600)))
        return any(k in t for k in ("exp", "nivel", "niveldojogador", "playerlevel", "level"))

    def _read_drop(self, ctx):
        """Quantidade do item principal (1º ícone da tela de drops, ex. "x97500") -> stats e logs/drops.jsonl (economia real)."""
        if getattr(self, "_drop_done", None) == self.rounds:
            return
        t = "".join(w.text for w in ocr.read(ctx.frame, (690, 255, 150, 145), scale=2.0)).replace(",", "").replace(".", "")
        m = re.search(r"(\d{4,6})", t)
        if not m:
            return
        qty = int(m.group(1)); self._drop_done = self.rounds
        ctx.stats["drop_total"] = ctx.stats.get("drop_total", 0) + qty
        import json
        with open(ctx_root() / "logs" / "drops.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "fluxo": self.name, "rodada": self.rounds,
                                 "qtd": qty, "custo": self.cost}) + "\n")
        log.info("Drop: x%d (total nesta execução: x%d).", qty, ctx.stats["drop_total"])

    def _read_items(self, ctx):
        """Itens da tela de recompensa (opção [farm] reconhecer_itens): soma por nome em ctx.stats["itens"] (painel) e grava
        logs/itens.jsonl. Uma vez por rodada; qualquer falha aqui só é registrada (nunca atrapalha o farm)."""
        if getattr(self, "_items_done", None) == self.rounds:
            return
        from nxb import drop_items as D
        try:
            prev, end = None, time.monotonic() + 8
            while time.monotonic() < end:                  # a grade aparece com animação (baús abrindo, fumaça)
                f = ctx.snap()
                if D.is_exp_screen(f):
                    return
                g = cv2.cvtColor(f[240:700, 640:1520], cv2.COLOR_BGR2GRAY).astype(int)
                if prev is not None and abs(g - prev).mean() < 2.0 and D.tile_tops(f):
                    break
                prev = g; ctx.control.sleep(0.5)
            else:
                return
            if ctx.screen() != "result" or not D.has_grid(ctx.frame):
                return
            self._items_done = self.rounds
            got = D.scan(ctx)
            tot = ctx.stats.setdefault("itens", {}); lote = {}
            for it, q in got:
                if q:
                    lote[it["nome"]] = lote.get(it["nome"], 0) + q
                    tot[it["nome"]] = tot.get(it["nome"], 0) + q
            ctx.stats["itens"] = tot
            import json
            with open(ctx_root() / "logs" / "itens.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "fluxo": self.name, "rodada": self.rounds,
                                     "modo": ctx.stats.get("modo"), "custo": self.cost, "itens": lote}, ensure_ascii=False) + "\n")
            log.info("Itens: %s", ", ".join(f"{n} ×{q}" for n, q in lote.items()) or "nenhum lido")
        except Exception as e:                             # reconhecimento é extra: nunca derruba o farm
            from nxb.control import Stopped, Resumed
            if isinstance(e, (Stopped, Resumed)):
                raise                                      # parar/retomar pedido pelo usuário segue normalmente
            log.warning("Itens do resultado: falha ao ler (%s).", e)

    def state_result(self, ctx):
        if not self.counted and not getattr(self, "_battle_seen", False):
            self.counted = True   # resultado de uma batalha que este fluxo não acompanhou (ex.: começou no meio): não conta
            log.info("Tela de resultado de uma batalha não acompanhada: não conto vitória/derrota.")
        if not self.counted:
            self.counted = True
            won = self.is_victory(ctx.snap()) and not self.saw_failed
            ctx.stats.inc("wins" if won else "losses")
            log.info("%s (rodada %d). Total: %d vitórias, %d derrotas.", "VITÓRIA" if won else "DERROTA", self.rounds,
                     self.results.wins + won, self.results.losses + (not won))
            if not won:
                ctx.failure_shot(f"derrota_rodada{self.rounds}", sub="derrotas")
            self.results.record(won)           # pode levantar TooManyLosses -> o script para e explica
        for i in range(4):
            if ctx.screen() != "result":
                break
            if config.get("farm", "reconhecer_itens"):
                self._read_items(ctx)          # espera a animação parar e lê a grade (antes do print, que sai mais nítido)
            ctx.failure_shot(f"{self.name}_r{self.rounds}_tela{i + 1}", sub="resultados")   # recompensas, para comparar missões
            self._read_drop(ctx)
            ctx.click(*TOUCH); ctx.control.sleep(2.5)
        return "identify"

    # ---------- corações
    def state_no_hearts(self, ctx):
        if self.cost <= 0:
            return "to_roundup"
        have, mx = read_hearts(ctx)
        log.warning("Corações insuficientes (%s/%s, custo %d).", have, mx, self.cost)
        if config.flow_get(self.name, "aceitar_lp_armazenado", True) and self._accept_stored_lp(ctx):
            return "to_roundup"
        if not config.flow_get(self.name, "esperar_coracoes", True):
            return None
        log.info("Esperando os corações recuperarem (checo a cada 2 min)...")
        while True:
            ctx.control.sleep(120)
            have, _ = read_hearts(ctx)
            if have is not None and have >= self.cost:
                return "to_roundup"

    def state_restore_lp(self, ctx):
        if self.resource == "ticket":     # estágio de bilhete: não há LP a recolher; deixa o jogo na lista da missão
            log.info("Bilhetes: %s gastos nesta execução, %s restantes%s.", ctx.stats.get("bilhetes_gastos", 0),
                     ctx.stats.get("bilhetes", "?"), " (acabaram)" if self.tickets_out else "")
        elif self.cost > 0 and config.flow_get(self.name, "aceitar_lp_armazenado", True):
            self._accept_stored_lp(ctx)
        log.info("Farm encerrado: %d rodadas, %d vitórias, %d derrotas.", self.rounds, self.results.wins, self.results.losses)
        return None

    def _after_accept(self, ctx):
        """Ainda na Coleta, depois de aceitar o LP (o farm alternado relê o estoque e decide o modo)."""

    def _accept_stored_lp(self, ctx) -> bool:
        """Coleta de recursos -> Aceite da linha de LP (grátis). Só toca se houver LP armazenado (+N > 0) e se o coração não estiver cheio."""
        go_home(ctx)
        if not ctx.click_and_confirm(*COLLECT_BTN, lambda c: c.screen() == "collecting", timeout=6):
            log.warning("Não abri a Coleta de recursos."); return False
        before, mx = read_hearts(ctx)
        txt = " ".join(w.text for w in ocr.read(ctx.snap(), (1240, 680, 260, 110)))
        m = re.search(r"\+\s*([\d.,]+)", txt)
        amount = int(re.sub(r"\D", "", m.group(1))) if m else 0
        stored = " ".join(w.text for w in ocr.read(ctx.frame, (455, 675, 265, 40), scale=2.0))
        log.info("Coleta de recursos: corações %s/%s, LP armazenado %s, aceitável +%d.", before, mx, stored, amount)
        import json
        with open(ctx_root() / "logs" / "lp_medicoes.jsonl", "a", encoding="utf-8") as fh:   # para medirmos as taxas reais
            fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "coracoes": before, "max": mx,
                                 "armazenado": stored, "aceitavel": amount}) + "\n")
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
            self._after_accept(ctx)
        go_home(ctx)
        return ok
