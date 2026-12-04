"""Repete o estágio que o USUÁRIO deixou selecionado na lista de estágios (qualquer missão).
Usa a mesma lógica de batalha do farm (Auto, destravamento, vitória/derrota, corações), mas não navega nem escolhe estágio."""
import logging
from nxb import config
from nxb.vision import find_any
from flows.roundup_shura_ex import Flow as FarmBase, read_hearts, read_tickets

log = logging.getLogger("nxb")
from nxb.rotas import pow_digits


def selected_stage(frame):
    """(nº do estágio, POW alvo) da linha com BORDA VERDE na lista; None se não houver linha marcada.
    Estágio "Once-a-Day" ("(n/m)" ou, desde 3/12, "N foram embora hoje" = restam N; o fluxo NÃO lê esse texto) SOME da lista ao esgotar e a marcação pula para outro estágio (medido 2/12):
    por isso o fluxo confere a linha marcada antes de CADA rodada."""
    import re
    import cv2
    import numpy as np
    from nxb import ocr
    x0, y0, x1, y1 = 70, 180, 760, 760
    hsv = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    m = (hsv[..., 0] > 35) & (hsv[..., 0] < 80) & (hsv[..., 1] > 150) & (hsv[..., 2] > 150)
    if m.sum() < 1500:
        return None
    ys, _ = np.nonzero(m)
    top, bot = int(np.percentile(ys, 2)), int(np.percentile(ys, 98))
    ws = ocr.read(frame, (x0 + 20, y0 + top, x1 - x0 - 40, max(20, bot - top)))
    raw = " ".join(w.text for w in ws)
    txt = ocr.norm(raw)
    st = re.search(r"(?:stage|est[aá]gio)\s*(\d+)", raw, re.I)   # texto CRU: normalizado, "Stage 2 (1/1)" vira "stage211"
    pw = [pow_digits(w.norm) for w in ws if pow_digits(w.norm)]
    if pw:
        return (st.group(1) if st else "", pw[0])          # chave estável: nº do estágio (se houver) + POW alvo
    return (st.group(1) if st else txt[-20:], None)

TITLE = "Repetir o estágio selecionado (qualquer missão)"
DESCRIPTION = ("Repete o estágio marcado (borda verde) na lista de estágios de qualquer missão. Lê o custo real no botão OK. "
               "Sem corações, busca o LP na Coleta e volta sozinho ao mesmo estágio.")
STEPS = ["lista de estágios (estágio marcado por você)", "conferir o estágio marcado", "Próximo", "conferir corações", "OK",
         "batalha (Auto)", "Result (toques)", "repetir",
         "sem corações: aprender o caminho (1ª vez) -> Coleta (LP) -> voltar pelo caminho -> marcar o estágio"]
STATUS = "em teste"


class Flow(FarmBase):
    name = "repetir_selecionado"
    user_selects_stage = True
    tickets_ok = True     # estágios pagos com bilhete (config [fluxo.repetir_selecionado] gastar_bilhetes)

    def __init__(self):
        super().__init__()
        self.stage_ok = True

    def state_to_roundup(self, ctx):
        """Fora da lista de estágios: volta pela ROTA da missão (aprendida antes) — a desta execução ou a última usada."""
        if self.max_rounds and self.rounds >= self.max_rounds:
            return "restore_lp"
        from nxb import rotas
        route = getattr(self, "_route", None) or rotas.last()
        if not route or not route.get("estagio"):
            raise RuntimeError("Este fluxo repete o estágio selecionado: deixe a LISTA DE ESTÁGIOS da missão aberta e rode de novo.")
        return self._go_back(ctx, route)

    def _remember(self, stage):
        """Esta missão/estágio vira a ÚLTIMA na hora (a interface mostra para onde o fluxo vai). O caminho até ela (aba/card) fica
        "a aprender" e é aprendido quando precisar sair da missão."""
        from nxb import rotas
        if not self._title or not stage:
            self._route = None; return
        route = rotas.get(self._title) or {"titulo": self._title, "aba": None, "card": None,
                                           "aprendida": None}
        route["estagio"] = list(stage); rotas.put(route); self._route = route

    def _go_back(self, ctx, route):
        from nxb import rotas
        from nxb.recovery import Unrecoverable
        try:
            if route.get("aba"):
                log.info("Voltando à missão '%s' (rota: Mission > %s).", route["titulo"], route["aba"])
                rotas.go(ctx, route)
            else:                                   # caminho ainda não aprendido: aprende agora (termina na lista da missão)
                log.info("Voltando à missão '%s' (caminho ainda não aprendido: procurando no hub).", route["titulo"])
                route = rotas.learn(ctx, route["titulo"], route.get("estagio"))
        except rotas.RotaEsgotada as e:          # limite diário da missão: encerra normalmente (aceitando o LP, se configurado)
            log.warning("Parei: %s %d rodadas feitas.", e, self.rounds)
            ctx.stats["fim"] = "missão sem tentativas hoje"
            self.max_rounds = self.rounds or 1
            return "restore_lp"
        except rotas.RotaError as e:
            raise Unrecoverable(f"{e} Abra a missão e rode de novo.")
        self._route = route
        self._sel = tuple(route["estagio"])
        # 4/12: começando FORA da lista (home), _title ficava vazio -> sem corações ele ESPERAVA em vez de ir à Coleta
        self._title = route.get("titulo") or getattr(self, "_title", None)
        ctx.stats["modo"] = f"{self._title} · Stage {self._sel[0]}" if self._sel[0] else (self._title or "—")
        if not rotas.select_stage(ctx, self._sel, selected_stage):
            log.warning("Estágio %s (POW %s) não está mais na lista: esgotou (limite diário)?", *self._sel)
            self.max_rounds = self.rounds or 1        # encerra (restore_lp) sem tocar em outro estágio
            return "restore_lp"
        return "stage"

    def state_stage(self, ctx):
        if config.reload_if_changed():
            self.max_rounds = config.flow_get(self.name, "rodadas", 3)
            self.cost = config.flow_get(self.name, "custo_coracoes", 3)
        if self.max_rounds and self.rounds >= self.max_rounds:
            return "restore_lp"
        self.counted = False
        if self.stage_key == "repetir_selecionado":   # identifica o estágio (missão + alvo de POW da linha marcada) p/ o aprendizado
            from nxb import ocr
            f = ctx.snap()
            title = "".join(w.norm for w in ocr.read(f, (130, 100, 700, 75)))[:40]
            pow_ = [w.norm for w in ocr.read(f, (80, 190, 680, 530)) if w.norm.isdigit() and len(w.norm) >= 3]
            self.stage_key = f"{title}|{'-'.join(pow_[:6])}" or "repetir_selecionado"
            log.info("Estágio (chave do aprendizado): %s", self.stage_key)
        cur = selected_stage(ctx.snap())
        if getattr(self, "_sel", None) is not None and cur != self._sel:
            ctx.control.sleep(1.5); cur = selected_stage(ctx.snap())    # releitura: OCR/animação
        if getattr(self, "_sel", None) is None:
            self._sel = cur
            log.info("Estágio marcado: %s (POW %s).", *(cur or ("?", "?")))
            from nxb import rotas
            self._title = rotas.mission_title(ctx.frame)
            ctx.stats["modo"] = f"{self._title} · Stage {cur[0]}" if cur and cur[0] else (self._title or "—")   # painel
            self._remember(cur)
        elif cur != self._sel and getattr(self, "_route", None):
            from nxb import rotas            # a marcação mudou: tenta marcar de novo o estágio pela linha (nº + POW)
            if rotas.select_stage(ctx, self._sel, selected_stage):
                cur = self._sel
        if cur != self._sel:
            log.warning("O estágio marcado mudou (%s -> %s): o estágio esgotou (limite diário) ou a lista mudou. Encerro sem gastar "
                        "corações em outro estágio.", self._sel, cur)
            return "restore_lp"
        tickets = read_tickets(ctx.snap())       # missão paga com BILHETE: saldo no canto inferior esquerdo
        if tickets is not None:
            exp = getattr(self, "_tickets", None)
            if exp is not None and tickets > exp:   # bilhete não volta sozinho entre rodadas: leitura errada -> fica o esperado
                log.warning("Bilhetes lidos %s > esperados %s: uso %s.", tickets, exp, exp); tickets = exp
            self._tickets = tickets if tickets >= 0 else None; ctx.stats["bilhetes"] = tickets if tickets >= 0 else "?"
            log.info("bilhetes: %s", tickets if tickets >= 0 else "ilegível")
            if tickets == 0:
                log.info("Bilhetes acabaram: encerro."); self.tickets_out = True; self.resource = "ticket"
                return "restore_lp"
        elif self.cost > 0:
            have, mx = read_hearts(ctx)
            log.info("corações: %s/%s (custo %d)", have, mx, self.cost)
            if have is None:
                raise RuntimeError("Não consegui ler os corações no topo da tela.")
            if mx and self.cost > mx:
                from nxb.recovery import Unrecoverable
                raise Unrecoverable(f"Custo do estágio ({self.cost}♥) maior que o máximo de corações ({mx}): confira custo_coracoes.")
            if have < self.cost:
                return "no_hearts"
        n = find_any(ctx.snap(), "stage_next", 0.85)
        if not n or not ctx.click_and_confirm(*n.center, lambda c: c.screen() == "squad_select", timeout=6):
            raise RuntimeError("Próximo não levou à seleção de squad (limite diário do estágio? veja logs/unknown).")
        self.stage_ok = True
        return "squad"

    def state_no_hearts(self, ctx):
        """Sem corações: com a ROTA da missão (aprende na hora se preciso), vai à Coleta aceitar o LP armazenado e volta à
        missão/estágio. Sem rota possível: espera os corações no lugar (como antes)."""
        if getattr(self, "_sel", None) is None and ctx.screen() == "stage_list":
            # começou sem passar pela lista (ex.: aberto em cima do aviso "Não é suficiente LP"): lê missão e estágio agora
            from nxb import rotas
            self._sel = selected_stage(ctx.frame); self._title = rotas.mission_title(ctx.frame)
            self._remember(self._sel)
            log.info("Estágio marcado: %s (POW %s) na missão '%s'.", *(self._sel or ("?", "?")), self._title)
        route0 = getattr(self, "_route", None)
        if route0 and not getattr(self, "_title", None):
            self._title = route0.get("titulo")
        if config.flow_get(self.name, "aceitar_lp_armazenado", True) and getattr(self, "_title", None) and getattr(self, "_sel", None):
            from nxb import rotas
            route = getattr(self, "_route", None)
            if not route or not route.get("aba"):
                try:
                    route = rotas.learn(ctx, self._title, self._sel)   # termina na lista desta missão
                    self._route = route
                except rotas.RotaEsgotada as e:
                    log.warning("Parei: %s", e); ctx.stats["fim"] = "missão sem tentativas hoje"
                    self.max_rounds = self.rounds or 1
                    return "restore_lp"
                except rotas.RotaError as e:        # já saiu da lista: não dá para esperar "no lugar"
                    from nxb.recovery import Unrecoverable
                    raise Unrecoverable(f"{e} Não sei voltar à missão: abra a lista de estágios e rode de novo.")
            if route:
                if not self._accept_stored_lp(ctx):
                    log.info("Sem LP armazenado para aceitar: esperando os corações (checo a cada 2 min)...")
                    while True:
                        ctx.control.sleep(120)
                        have, _ = read_hearts(ctx)
                        if have is not None and have >= self.cost:
                            break
                return self._go_back(ctx, route)
        if not config.flow_get(self.name, "esperar_coracoes", True):
            return None
        log.info("Corações insuficientes: esperando recuperarem (checo a cada 2 min)...")
        while True:
            ctx.control.sleep(120)
            have, _ = read_hearts(ctx)
            if have is not None and have >= self.cost:
                return "stage"
