"""Attack Mission > Team Battle (jogo oficial, aprendido em 18/12/2026).
Caminho: home > Mission > Regular > Attack Mission > aba Team Battle > botão Team Battle > lista de equipes.
Na lista entra na equipe de MENOR número de bracelete (com vaga) > "Caution" Yes (1 shuriken verde, não é shinobite).
"Can't Join" (lotou / missão já começou): OK e tenta de novo (a lista se atualiza sozinha; tentativa que falha não gasta).
Sala "Choose shinobi to deploy": espera encher. Faltando `sair_com_segundos` com menos de `jogadores_minimos`, volta pela
seta (sem confirmação e sem gasto) e tenta outra equipe. Batalha em Auto; a skill de velocidade é tocada sempre que estiver
pronta (configurável). Result: "Win Bonus" = vitória. Para quando as derrotas passam das vitórias (a partir de N derrotas).

Robustez a atualizações do jogo: cada tela é reconhecida pelo TEXTO (OCR) e o toque vai onde o texto foi achado, não em
coordenadas fixas. Tela que não conheço: grava o print em logs/attack_mission/ e para SEM tocar em nada."""
import logging, re, time
import cv2, numpy as np, win32con
from nxb import config, ocr
from nxb.combate import Combate
from nxb.engine import Flow as BaseFlow
from nxb.engine_paths import ROOT
from nxb.recovery import Unrecoverable
from nxb.results import TooManyLosses
from nxb.vision import find

log = logging.getLogger("nxb")

TITLE = "Attack Mission (Team Battle) — jogo oficial"
DESCRIPTION = ("Entra em equipes do Team Battle (a de menor bracelete), espera a sala encher (sai se faltar gente no fim da "
               "contagem), joga em Auto usando a skill de velocidade e conta vitórias/derrotas. Gasta só shurikens verdes. "
               "Comece em qualquer tela do caminho (home, Mission, Attack Mission ou lista).")
STEPS = ["Mission", "Regular", "Attack Mission", "Team Battle", "equipe (menor bracelete)", "Caution: Yes",
         "sala (4 jogadores)", "batalha (Auto + skill)", "Result"]
STATUS = "em teste"

BACK = (52, 45)
BTN_MISSION_HOME = (1345, 350)
BTN_MODE = (797, 833)
MODE_ROI = (680, 800, 240, 70)           # "Auto" / "Manual" / "Semi-Auto"
TOUCH = (800, 840)
TITULO_POPUP = (400, 110, 800, 100)
COUNTDOWN_ROI_NUM = (740, 5, 130, 70)    # contagem da sala, topo central
ROI_LISTA = (200, 170, 1250, 620)        # as até 8 equipes (2 colunas x 4 linhas)
# Templates (assets/templates/am_*.png, 18/12): checagens de milissegundos nos momentos em que a velocidade importa.
# Se o jogo mudar o visual e o template não casar, o fluxo cai no reconhecimento por texto (mais lento, mas segue).
ROI_TITULO_T = (600, 110, 400, 110)      # títulos "Caution" / "Can't Join"
ROI_YES_T = (840, 620, 380, 140)
ROI_SALA_T = (560, 100, 480, 90)         # "Choose shinobi to deploy"
ROI_LOADING_T = (1200, 820, 320, 80)     # "NOW LOADING"
BTN_YES = (1030, 685)
BTN_OK_POPUP = (800, 673)
PROIBIDAS = ("shinobite", "purchase", "buy", "recover", "insta", "ticket", "logout", "shop")   # nunca tocar OK/Yes nesses popups
SAIDA = ROOT / "logs" / "attack_mission"



def _txt(ws, x0=0, y0=0, x1=1600, y1=900):
    return "".join(w.norm for w in ws if x0 <= w.center[0] <= x1 and y0 <= w.center[1] <= y1)


def _acha(ws, alvo, x0=0, y0=0, x1=1600, y1=900):
    for w in ws:
        if alvo in w.norm and x0 <= w.center[0] <= x1 and y0 <= w.center[1] <= y1:
            return w
    return None


class Flow(BaseFlow):
    name = "attack_mission"
    start = "identify"

    def __init__(self):
        self.recarregar_config()
        self.seguidas = 0
        self.wins = self.losses = self.partidas = 0
        self.recusas = 0
        self.falhas_team = 0
        self.ult_shurikens = None

    def recarregar_config(self):
        """Lê as opções. O motor chama de novo quando a configuração muda (interface): vale no próximo estado, sem
        reiniciar. Placar e contadores não são zerados."""
        g = lambda k, d: config.flow_get(self.name, k, d)
        novo = hasattr(self, "combate")
        self.max_partidas = g("rodadas", 0)                 # 0 = sem limite
        if novo:
            self.combate.recarregar()                       # skill, chakra mínimo (%), fuga: [fluxo.attack_mission] ou [batalha]
        else:
            self.combate = Combate(self.name, SAIDA)
        self.sair_s = g("sair_com_segundos", 5)
        self.min_jog = g("jogadores_minimos", 4)
        self.min_derrotas = g("derrotas_minimas_para_parar", 3)
        self.max_seguidas = g("derrotas_seguidas_para_parar", 4)    # 0 = desligado
        if novo:
            log.info("Attack Mission: configuração recarregada (rodadas %s, sair com %s s, derrotas %s / %s seguidas).",
                     self.max_partidas or "sem limite", self.sair_s, self.min_derrotas, self.max_seguidas)

    # ------------------------------------------------------------------ shurikens (HUD, canto superior esquerdo)
    @staticmethod
    def _shurikens(f):
        """(verdes, gastos) nos 5 slots do HUD. Medido 18/12: slot verde ~33% de pixels verdes; gasto (cinza) ~26% cinza.
        Soma diferente de 5 = não reconheci o HUD (tela escurecida por popup, ou o jogo mudou o layout)."""
        v = c = 0
        for i in range(5):
            cx = 218 + i * 34
            h = cv2.cvtColor(f[25:57, cx - 14:cx + 14], cv2.COLOR_BGR2HSV)
            if ((h[..., 0] > 35) & (h[..., 0] < 95) & (h[..., 1] > 120) & (h[..., 2] > 150)).mean() > 0.15:
                v += 1
            elif ((h[..., 1] < 45) & (h[..., 2] > 110)).mean() > 0.12:
                c += 1
        return v, c

    def state_sem_shuriken(self, ctx):
        """Sem shurikens: espera recarregar (o tempo aparece em cima deles, ex.: '2min31sec'); nunca recupera com shinobite."""
        ws = ocr.read(ctx.snap(), (190, 0, 260, 28), 2.0)
        m = re.search(r"(?:(\d+)min)?(\d+)sec", "".join(w.norm for w in ws))
        espera = (int(m.group(1) or 0) * 60 + int(m.group(2)) + 3) if m else 30
        espera = max(5, min(espera, 300))
        log.info("Sem shurikens: espero %d s até recarregar um (não uso shinobite).", espera)
        ctx.stats.inc("esperas_shuriken")
        ctx.control.sleep(espera)
        return "identify"

    # ------------------------------------------------------------------ utilidades
    def _grava(self, ctx, tag):
        SAIDA.mkdir(parents=True, exist_ok=True)     # a limpeza automática apaga pastas vazias: cria na hora
        p = SAIDA / f"{time.strftime('%Y%m%d_%H%M%S')}_{tag}.png"
        if ctx.frame is not None:
            cv2.imwrite(str(p), ctx.frame)
        return p

    @staticmethod
    def _estrela1(f):
        """Estrela do objetivo 'Eliminate all enemies on the battlefield' (Result, página 1): dourada = cumprido."""
        h = cv2.cvtColor(f[348:384, 790:830], cv2.COLOR_BGR2HSV)
        return float((((h[..., 0] > 12) & (h[..., 0] < 35) & (h[..., 1] > 120) & (h[..., 2] > 150)).mean())) > 0.2

    def _ler(self, ctx, roi=None, scale=1.0):
        return ocr.read(ctx.snap(), roi, scale)

    def _toca_palavra(self, ctx, w):
        x, y = w.center
        ctx.click(x, y)

    def _equipes(self, ws):
        """Equipes da lista: (bracelete, jogadores 'n/4', palavra do número). Só vale com o rótulo 'No. of Players' ao lado
        (um número solto na tela, ex.: dano na batalha, não conta)."""
        rotulos = [w for w in ws if w.norm.startswith("noof")]
        out = []
        for w in ws:
            t = w.text.strip()
            if not re.fullmatch(r"\d{1,6}", t):
                continue
            rot = [r for r in rotulos if abs(r.center[1] - w.center[1]) < 35 and 40 < r.x - w.x < 300]
            if not rot:
                continue
            r = rot[0]
            cnt = [c.text.strip() for c in ws if "/" in c.text and abs(c.center[1] - r.center[1]) < 35 and 0 < c.x - r.x < 260]
            out.append((int(t), cnt[0] if cnt else "?", w))
        return out

    def _popup_info_ok(self, ctx, ws):
        """Popup só informativo (um botão OK, sem Yes/No e sem palavras de compra): toca OK e registra o texto."""
        ok = [w for w in ws if w.norm == "ok" and 560 <= w.center[1] <= 760]
        if not ok or any(w.norm in ("yes", "no") for w in ws):
            return False
        texto = _txt(ws, 200, 100, 1400, 620)
        if any(p in texto for p in PROIBIDAS):
            return False
        log.info("Popup informativo: '%s' -> OK.", " ".join(w.text for w in ws if 100 <= w.center[1] <= 620)[:160])
        self._grava(ctx, "popup_ok")
        self._toca_palavra(ctx, ok[0]); ctx.control.sleep(1.0)
        return True

    # ------------------------------------------------------------------ reconhecer a tela
    def _classifica(self, ws):
        """Estado para as palavras da tela; 'espera' = transição (carregando); None = não conheço."""
        titulo = _txt(ws, *self._box(TITULO_POPUP))
        tudo = _txt(ws)
        if "unknownerror" in tudo or "returningtotitle" in tudo:
            return "erro_missao"
        if "leaderleft" in tudo or "leftthemission" in tudo:
            return "lider_saiu"          # o balão também aparece depois da sala, sobre o mapa da missão (18/12)
        if "reanimation" in tudo and "mission" not in tudo and "menu" not in tudo:
            return "titulo"             # tela de título (depois do erro / reabertura): espera um toque
        if any(p in _txt(ws, 200, 100, 1400, 620) for p in PROIBIDAS) and \
                any(w.norm in ("no", "cancel", "close") and 560 <= w.center[1] <= 780 for w in ws):
            return "recusa"             # popup de compra/recuperação (ex.: shurikens com shinobite): recusar, nunca aceitar
        if "caution" in titulo and "attackmission" in tudo:
            return "caution"
        if "cantjoin" in titulo or "unabletojoin" in tudo:
            return "nao_entrou"
        if "unabletofind" in tudo:
            return "sem_squad"
        if "chooseshinobi" in tudo:
            return "sala"
        if "nowloading" in tudo:            # a lista continua visível por baixo do carregamento: não tocar nela
            return "espera"
        if self._equipes(ws):
            return "lista"
        if _acha(ws, "result", 0, 40, 600, 220):
            return "result"
        if _txt(ws, *self._box(MODE_ROI)) in ("auto", "manual", "semiauto"):
            return "battle"
        if "nowloading" in tudo or "beginningthemission" in tudo:
            return "espera"
        if "createsquad" in tudo and _acha(ws, "teambattle", 820, 780, 1240, 900):
            return "team"
        if _acha(ws, "solobattle", 350, 220, 750, 320) and _acha(ws, "teambattle", 850, 220, 1250, 320):
            return "aba"
        if "assaultthefortresses" in tudo or ("regular" in tudo and "recommended" in tudo):
            return "missions"
        if "presentbox" in tudo or "panelmissions" in tudo:
            return "home"
        return None

    def conhece_tela(self, ctx):
        """Usado pelo preflight do motor: se a tela é do caminho deste fluxo, o motor não navega (não volta à home)."""
        st = self._classifica(self._ler(ctx))
        if st:
            log.info("Preflight: tela reconhecida pelo attack_mission (%s).", st)
        return st is not None

    def state_identify(self, ctx):
        end = time.monotonic() + 60
        while time.monotonic() < end:
            ws = self._ler(ctx)
            st = self._classifica(ws)
            if st == "espera":
                ctx.control.sleep(1.0); continue
            if st:
                return st
            if self._popup_info_ok(ctx, ws):
                continue
            ctx.control.sleep(1.0)
        p = self._grava(ctx, "desconhecida")
        raise Unrecoverable(f"Tela que não conheço há 60 s (print: {p}). Não toquei em nada.")

    @staticmethod
    def _box(roi):
        x, y, w, h = roi
        return x, y, x + w, y + h

    # ------------------------------------------------------------------ navegação até a lista
    def state_home(self, ctx):
        log.info("Home: abro Mission.")
        ctx.click(*BTN_MISSION_HOME); ctx.control.sleep(2.5)
        return "identify"

    def state_missions(self, ctx):
        ws = self._ler(ctx)
        card = _acha(ws, "assaultthefortresses") or _acha(ws, "attackmission", 0, 500, 800, 900)
        if card:
            log.info("Mission > Regular: abro o Attack Mission.")
            self._toca_palavra(ctx, card); ctx.control.sleep(3.0)
            return "identify"
        reg = _acha(ws, "regular", 300, 120, 800, 240)
        if not reg:
            raise RuntimeError("Não achei a aba Regular.")
        self._toca_palavra(ctx, reg); ctx.control.sleep(2.0)
        return "identify"

    def state_aba(self, ctx):
        w = _acha(self._ler(ctx), "teambattle", 850, 220, 1250, 320)
        if not w:
            return "identify"
        log.info("Attack Mission: aba Team Battle.")
        self._toca_palavra(ctx, w); ctx.control.sleep(2.0)
        return "identify"

    def state_team(self, ctx):
        if self.max_partidas and self.partidas >= self.max_partidas:
            log.info("Attack Mission: %d partidas feitas (limite). Fim.", self.partidas)
            return None
        v, c = self._shurikens(ctx.snap())
        if v + c == 5:
            if v != self.ult_shurikens:
                log.info("Shurikens: %d/5.", v); self.ult_shurikens = v
            ctx.stats["shurikens"] = f"{v}/5"
            if v == 0:
                return "sem_shuriken"       # espera recarregar (nunca entra sem shuriken: evita o popup de shinobite)
        else:
            log.warning("Não consegui contar os shurikens no HUD (o layout mudou?): sigo; popup de compra é recusado.")
        # só a área do botão (rápido). Recortado, o OCR às vezes separa 'Team' e 'Battle' (ou lê 'Team i'): aceita os dois
        ws = self._ler(ctx, (700, 760, 640, 140))
        w = _acha(ws, "teambattle")
        t, b = _acha(ws, "team"), _acha(ws, "battle")
        alvo = w.center if w else (((t.center[0] + b.center[0]) // 2, b.center[1]) if t and b else None)
        if not alvo:
            self.falhas_team += 1
            if self.falhas_team >= 5:
                p = self._grava(ctx, "sem_botao_team_battle")
                raise Unrecoverable(f"Não achei o botão Team Battle 5 vezes seguidas (print: {p}). Não toquei.")
            return "identify"
        self.falhas_team = 0
        ctx.click(*alvo)
        end = time.monotonic() + 5         # vai direto para a lista assim que ela aparecer (sem ler a tela inteira)
        while time.monotonic() < end:
            ctx.control.sleep(0.15)
            if self._lista_visivel(ctx.snap()):
                return "lista"
        f = ctx.frame
        g = lambda x, y, w, h: float(cv2.cvtColor(f[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY).mean())
        log.info("Lista não reconhecida pelo atalho (card %.0f, painel %.0f): leio a tela.", g(230, 195, 560, 110),
                 g(300, 660, 1000, 100))
        self._grava(ctx, "lista_atalho_falhou")
        return "identify"

    def state_recusa(self, ctx):
        """Popup que oferece gastar shinobite (ou outra compra): toca No/Cancel e vai esperar shurikens. Nunca Yes."""
        ws = self._ler(ctx)
        self._grava(ctx, "popup_compra_recusado")
        log.warning("Popup de compra: '%s' -> recuso.", " ".join(w.text for w in ws if 100 <= w.center[1] <= 620)[:160])
        self.recusas += 1
        if self.recusas > 2:
            raise Unrecoverable("Popup de compra apareceu 3 vezes: parei para você olhar (nada foi aceito).")
        no = next((w for w in ws if w.norm in ("no", "cancel", "close") and 560 <= w.center[1] <= 780), None)
        if no:
            ctx.ptr.click(*no.center); ctx.stats.inc("clicks")
        else:
            ctx.ptr.key(win32con.VK_ESCAPE)
        ctx.control.sleep(1.5)
        return "sem_shuriken"

    def state_erro_missao(self, ctx):
        """'Error: Unknown error during mission. Returning to title.' (visto 18/12, no meio da batalha): OK leva ao título
        (tela preta, dica, título). Partida perdida pelo erro: não conta como vitória nem derrota."""
        log.warning("Erro do jogo na missão ('Unknown error... Returning to title'): OK; volto pelo título.")
        ctx.stats.inc("erros_missao")
        self._grava(ctx, "erro_missao")
        f = ctx.snap()
        if find(f, "am_erro", 0.85, ROI_TITULO_T):
            ctx.ptr.click(*BTN_OK_POPUP); ctx.stats.inc("clicks")
        else:
            ok = _acha(self._ler(ctx), "ok", 560, 600, 1040, 760)
            if not ok:
                return "identify"
            self._toca_palavra(ctx, ok)
        ctx.control.sleep(4.0)
        return "identify"

    def state_titulo(self, ctx):
        """Título 'Ninja Voltage ReAnimation': parado até um toque (visto 18/12: toque no meio > NOW LOADING > home)."""
        log.info("Tela de título: toco para entrar.")
        ctx.click(800, 400); ctx.control.sleep(5.0)
        return "identify"

    def state_sem_squad(self, ctx):
        """'Unable to find a Squad to join.': Esc e Team Battle de novo (ensinado pelo usuário)."""
        log.info("Nenhuma equipe disponível: Esc e Team Battle de novo.")
        self._grava(ctx, "sem_squad")
        ctx.ptr.key(win32con.VK_ESCAPE); ctx.control.sleep(1.5)
        return "identify"

    # ------------------------------------------------------------------ lista > Caution > entrar
    def state_lista(self, ctx):
        if self.max_partidas and self.partidas >= self.max_partidas:
            log.info("Attack Mission: %d partidas feitas (limite). Fim.", self.partidas)
            return None
        eq = []
        for _ in range(3):              # logo depois do OK a lista pode estar se atualizando
            f = ctx.snap()
            if find(f, "am_nowloading", 0.85, ROI_LOADING_T) or find(f, "am_cantjoin", 0.85, ROI_TITULO_T):
                ctx.control.sleep(0.3); continue
            # só a área da lista e reduzida a 60%: ~0,8 s em vez de 1,4-2,4 s, com a mesma leitura (testado nos prints de 18/12)
            eq = self._equipes(ocr.read(f, ROI_LISTA, 0.6))
            if eq:
                break
            ctx.control.sleep(0.3)
        if not eq:
            return "identify"
        livres = [e for e in eq if not e[1].startswith("4")] or eq
        alvo = min(livres, key=lambda e: e[0])
        ctx.stats.inc("tentativas")
        t0 = time.monotonic()
        # Toque direto (a lista acabou de ser lida): o ctx.click reconheceria a tela inteira antes (~230 ms).
        ctx.ptr.click(*alvo[2].center); ctx.stats.inc("clicks")
        log.info("Lista: %s -> entro na de %d.", ", ".join(f"{b} ({c})" for b, c, _ in eq), alvo[0])
        return self._yes(ctx, t0)

    def _yes(self, ctx, t0):
        """Toca o Yes NO MESMO QUADRO em que o título 'Caution' aparece: confere a tela a cada captura (~40 ms, sem pausa),
        e o template do título leva ~2 ms. Toque cego antes do popup não: com 8 equipes, a posição do Yes cai em cima do
        card da 4ª linha (outra equipe). Enquanto o 'Caution' continuar na tela, toca de novo (o 1º toque pode se perder)."""
        end = t0 + 4; tocou = None
        while time.monotonic() < end:
            f = ctx.snap()
            if find(f, "am_caution", 0.85, ROI_TITULO_T):
                y = find(f, "am_caution_yes", 0.8, ROI_YES_T)
                ctx.ptr.click(*(y.center if y else BTN_YES)); ctx.stats.inc("clicks")
                if tocou is None:
                    tocou = time.monotonic() - t0
                    log.info("Caution: Yes (1 shuriken) %.2f s após tocar na equipe.", tocou)
                ctx.control.sleep(0.15)
                continue
            if find(f, "am_cantjoin", 0.85, ROI_TITULO_T):
                return "nao_entrou"
            if tocou is not None:
                return "aguarda_entrada"        # o popup fechou depois do Yes: carregando / sala / Can't Join
        return "aguarda_entrada" if tocou is not None else "identify"   # sem template (o jogo mudou?): plano B pelo texto

    @staticmethod
    def _lista_visivel(f):
        """Lista SEM popup por cima (barato, sem OCR): o 1º card é papel claro e o vão entre as duas colunas é escuro.
        Qualquer popup cobre o vão com papel claro. Vale com 1 a 8 equipes. Medido 18/12: lista 187-196/69;
        com popup 218/221; as outras telas nunca passam nos dois testes."""
        g = lambda x, y, w, h: float(cv2.cvtColor(f[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY).mean())
        return g(230, 195, 560, 110) > 150 and g(808, 200, 16, 100) < 110

    def state_caution(self, ctx):
        ws = self._ler(ctx, (200, 100, 1250, 700))
        texto = "".join(w.norm for w in ws)
        if "caution" not in texto or "attackmission" not in texto or any(p in texto for p in PROIBIDAS):
            self._grava(ctx, "caution_estranho")
            raise Unrecoverable("O popup 'Caution' não tem o texto esperado. Não toquei.")
        yes = _acha(ws, "yes", 800, 600, 1250, 760)
        ctx.click(*(yes.center if yes else (1030, 685)))
        log.info("Caution: Yes (1 shuriken).")
        ctx.control.sleep(0.5)
        return "aguarda_entrada"

    def state_aguarda_entrada(self, ctx):
        """Depois do Yes: 'NOW LOADING' e então a sala ou 'Can't Join' (templates, rápidos). A lista continua visível por
        baixo do carregamento: não toca nela. Nada reconhecido por ~3 s: decide pelo texto (identify)."""
        end = time.monotonic() + 30; sem_nada = 0
        while time.monotonic() < end:
            f = ctx.snap()
            if find(f, "am_cantjoin", 0.85, ROI_TITULO_T):
                return "nao_entrou"
            if find(f, "am_sala", 0.85, ROI_SALA_T):
                ctx.stats.inc("entradas")
                return "sala"
            if find(f, "am_nowloading", 0.85, ROI_LOADING_T):
                sem_nada = 0
            else:
                sem_nada += 1
                if sem_nada > 30:
                    return "identify"
            ctx.control.sleep(0.1)
        return "identify"

    def state_nao_entrou(self, ctx):
        """'Can't Join' (equipe lotou ou a missão começou): OK e volta direto à lista (ela se atualiza sozinha)."""
        f = ctx.snap()
        if find(f, "am_cantjoin", 0.85, ROI_TITULO_T):
            ctx.ptr.click(*BTN_OK_POPUP); ctx.stats.inc("clicks")
            log.info("Não entrei (Can't Join). OK e tento outra equipe.")
        else:       # outra mensagem (ex.: missão já começou): lê o texto e toca o OK que achar
            ws = self._ler(ctx)
            ok = _acha(ws, "ok", 560, 600, 1040, 760)
            log.info("Não entrei: '%s'. OK e tento de novo.", " ".join(w.text for w in ws if 300 <= w.center[1] <= 560)[:120])
            if not ok:
                return "identify"
            self._toca_palavra(ctx, ok)
        ctx.stats.inc("nao_entrou")
        ctx.control.sleep(0.6)
        return "lista"

    # ------------------------------------------------------------------ sala
    def _contagem(self, ctx):
        """Leitura CONFIÁVEL da contagem ou None. Os números são estilizados: o OCR erra muito ('41' -> '4工', '36' -> '3','2','6'),
        então só vale um único número de 2 dígitos com confiança >= 0,75 (ex.: '29' 1,00; '40' 0,81)."""
        ws = ocr.read(ctx.frame, COUNTDOWN_ROI_NUM)
        if len(ws) == 1 and re.fullmatch(r"\d{2}", ws[0].text.strip()) and ws[0].score >= 0.75:
            v = int(ws[0].text.strip())
            return v if v <= 90 else None
        return None

    def state_sala(self, ctx):
        """Espera a sala encher. O fim da contagem é ESTIMADO pelo relógio a partir das leituras confiáveis
        (a contagem perto do fim tem um dígito só, que o OCR quase nunca lê bem)."""
        ultimo = None; fim = None; cand = None; t_sala = time.monotonic()
        while True:
            ws = self._ler(ctx)
            tudo = _txt(ws)
            if "leaderleft" in tudo or "leftthemission" in tudo:
                return "lider_saiu"
            if "unknownerror" in tudo or "returningtotitle" in tudo:
                return "erro_missao"
            if "chooseshinobi" not in _txt(ws, 300, 100, 1300, 180):
                return "identify"           # começou: decide pela tela
            if time.monotonic() - t_sala > 75:
                # a contagem é ~45-50 s: passou muito disso, algo prende a sala (aviso que não conheço?). Sai e procura outra.
                log.warning("Sala há mais de 75 s sem começar: saio e procuro outra equipe.")
                self._grava(ctx, "sala_presa")
                return "sair_sala"
            jog = sum(1 for w in ws if w.norm.startswith("pow") and w.center[1] > 600)
            seg = self._contagem(ctx)
            agora = time.monotonic()
            if seg is not None:
                est = agora + seg
                if fim is None or abs(est - fim) < 4:
                    fim = est if fim is None else (fim + est) / 2
                elif cand is not None and abs(est - cand) < 4:
                    fim = est; cand = None          # duas leituras concordam entre si e não com a estimativa: troca
                else:
                    cand = est
            resta = (fim - agora) if fim else None
            if jog != ultimo:
                log.info("Sala: %d/4 jogadores (faltam ~%s s).", jog, f"{resta:.0f}" if resta is not None else "?")
                ultimo = jog
            if resta is not None and resta <= self.sair_s and jog < self.min_jog:
                log.info("Sala com %d/4 a ~%.0f s do fim: saio e procuro outra equipe.", jog, resta)
                ctx.stats.inc("saidas_sala")
                return "sair_sala"
            ctx.control.sleep(0.3)

    def state_sair_sala(self, ctx):
        """Seta de voltar (sem confirmação nem custo). Confere que saiu; se algo cobre a tela, tenta Esc."""
        for tentativa in range(3):
            if tentativa == 0:
                ctx.click(*BACK)
            else:
                ctx.ptr.key(win32con.VK_ESCAPE)
            ctx.control.sleep(1.5)
            if not find(ctx.snap(), "am_sala", 0.85, ROI_SALA_T):
                return "identify"
        return "identify"           # ainda na sala: identify reconhece e a sala tenta de novo (com a rede de 75 s)

    def state_lider_saiu(self, ctx):
        """'Squad Leader left the mission.' (balão visto 18/12 sobre a sala e sobre o mapa da missão): um toque no texto fecha
        e o jogo volta à lista de equipes (conferido ao vivo)."""
        log.info("O líder saiu da missão: fecho o aviso e procuro outra equipe.")
        ctx.stats.inc("lider_saiu")
        self._grava(ctx, "lider_saiu")
        for _ in range(4):
            ws = self._ler(ctx)
            if not ("leaderleft" in _txt(ws) or "leftthemission" in _txt(ws)):
                return "identify"
            w = _acha(ws, "leaderleft") or _acha(ws, "squadleader") or _acha(ws, "leftthemission")
            ctx.ptr.click(*(w.center if w else (800, 452))); ctx.stats.inc("clicks")   # texto do balão: não é botão
            ctx.control.sleep(2.0)
        p = self._grava(ctx, "lider_saiu_preso")
        raise Unrecoverable(f"O aviso 'Squad Leader left the mission' não fechou com 4 toques (print: {p}).")

    # ------------------------------------------------------------------ batalha (skill/selo/fuga: nxb/combate.py)
    def state_battle(self, ctx):
        self.partidas += 1
        ctx.stats.inc("rounds_started")
        log.info("Partida %d iniciada (Auto%s).", self.partidas, self.combate.descricao())
        t0 = time.monotonic(); ult_modo = 0.0; sem_modo = 0
        self.combate.reset()
        while time.monotonic() - t0 < 480:
            f = ctx.snap()
            if find(f, "am_erro", 0.85, ROI_TITULO_T):
                # popup de erro por cima da batalha: o 'Auto' continua legível embaixo, então o modo não denuncia (18/12)
                return "erro_missao"
            if self.combate.tick(ctx, f):       # skill de velocidade, observação de selo e fuga (nxb/combate.py)
                continue
            if time.monotonic() - ult_modo > 3.0:
                ult_modo = time.monotonic()
                modo = "".join(w.norm for w in ocr.read(f, MODE_ROI))
                if modo in ("manual", "semiauto"):
                    log.info("Modo '%s': toco para chegar no Auto.", modo)
                    ctx.click(*BTN_MODE)
                if modo in ("auto", "manual", "semiauto"):
                    sem_modo = 0
                else:
                    sem_modo += 1
                    if sem_modo >= 3:       # ~9 s sem o botão de modo: a batalha acabou
                        self.combate.resumo(ctx, self.partidas)
                        return "result"
            ctx.control.sleep(0.4)
        self._grava(ctx, "batalha_longa")
        raise Unrecoverable("Batalha há mais de 8 min.")

    # ------------------------------------------------------------------ resultado
    def state_result(self, ctx):
        # A tela de Result da derrota é parecida com a da vitória (visto em 18/12: o placar só dava vitória). Sinais:
        #   estrela do 1º objetivo ("Eliminate all enemies") dourada na página 1, e "Win Bonus" com moedas/baús na página 2.
        # Vitória exige os dois; se divergirem, conta derrota (parar é o lado seguro) e guarda os prints para aprender.
        venceu = None; viu_result = False; estrela = None; bonus = False; pagina2 = False; valor_bonus = None
        end = time.monotonic() + 90
        while time.monotonic() < end:
            ws = self._ler(ctx); tudo = _txt(ws)
            if _acha(ws, "result", 0, 40, 600, 220):
                if not viu_result:
                    self._grava(ctx, "result")
                viu_result = True
                if estrela is None and ("cleartime" in tudo or "objective" in tudo):
                    estrela = self._estrela1(ctx.frame)
                if "winbonus" in tudo or "shinobidefeat" in tudo:
                    if not pagina2:
                        pagina2 = True; self._grava(ctx, "result_bonus")
                    bonus = bonus or "winbonus" in tudo
                    wb = _acha(ws, "winbonus", 200, 300, 700, 480)
                    if wb:
                        # derrota (visto 18/12): "Win Bonus" continua na tela, mas com valor 0 e sem itens. O valor sobe na
                        # animação da página, então vale o MAIOR lido em todos os quadros dela.
                        # escala 2 só nessa linha: em escala 1 o OCR perde o '0' isolado (testado na tela de derrota)
                        y0 = int(wb.center[1]) - 30
                        v = [int(w.text.strip()) for w in ocr.read(ctx.frame, (40, y0, 380, 60), 2.0)
                             if re.fullmatch(r"\d{1,7}", w.text.strip())]
                        if v:
                            valor_bonus = max(v + ([valor_bonus] if valor_bonus is not None else []))
                ctx.click(*TOUCH); ctx.control.sleep(2.0)
                continue
            if not viu_result:
                if "nowloading" in tudo or not tudo:
                    ctx.control.sleep(1.0); continue
                if self._popup_info_ok(ctx, ws):
                    continue
                ctx.control.sleep(1.0); continue
            break                               # saiu do Result
        if not viu_result:
            self._grava(ctx, "sem_result")
            raise Unrecoverable("A batalha acabou mas não vi a tela de Result (print em logs/attack_mission). Não toquei.")
        if bonus and valor_bonus == 0:
            bonus = False                       # rótulo presente mas valor 0 = derrota
        venceu = bool(bonus and estrela)
        if bool(bonus) != bool(estrela):
            log.warning("Result com sinais divergentes (Win Bonus=%s, estrela do 1º objetivo=%s): conto como derrota.",
                        bonus, estrela)
            self._grava(ctx, "result_divergente")
        log.info("Result: Win Bonus=%s (valor %s), estrela do 1º objetivo=%s, página de recompensas=%s.", bonus, valor_bonus, estrela, pagina2)
        if venceu:
            self.wins += 1; self.seguidas = 0
        else:
            self.losses += 1; self.seguidas += 1
            self._grava(ctx, "derrota_a_conferir")   # tela de derrota ainda não aprendida: fica o print para conferir
        ctx.stats.inc("wins" if venceu else "losses")
        log.info("Attack Mission %s (partida %d). Placar: %d V / %d D.", "VITÓRIA" if venceu else "DERROTA",
                 self.partidas, self.wins, self.losses)
        if self.max_seguidas and self.seguidas >= self.max_seguidas:
            # pega uma quebra no meio de uma execução longa (ex.: o jogo mudou), que o placar total demoraria a mostrar
            raise TooManyLosses(f"{self.seguidas} derrotas seguidas: parei (placar {self.wins} V / {self.losses} D).")
        if self.losses >= self.min_derrotas and self.losses > self.wins:
            raise TooManyLosses(f"Derrotas ({self.losses}) passaram das vitórias ({self.wins}): parei.")
        return "identify"
