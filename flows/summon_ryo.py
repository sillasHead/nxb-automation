"""Ryo Summon 10x em lotes: Summon -> aba Outro -> Ryo Summon -> 10x (10000 Ryo) -> Sim -> resultado (10 itens) -> Invoque
novamente / OK. Gasta só Ryo (moeda, NÃO premium). Os itens de cada lote são reconhecidos pelo ícone (nxb/summon_items.py) e somados.

CUIDADO (por isso tantas checagens): o Summon abre num banner PREMIUM ("Tempo Limitado") cujo botão "10x" custa 500 GEMAS
VERMELHAS e fica EXATAMENTE onde fica o 10x de Ryo. O 10x só é tocado quando, no MESMO frame: a tela é "summon_ryo" (título
"Ryo Summon" + aba Outro ativa + custo com MOEDA "10000"). A confirmação só é aceita se disser "Usar Ryo para chamar?", com ícone de
moeda, e o saldo cair exatamente o custo do lote."""
import json, logging, re, time
import cv2
from nxb import config, ocr
from nxb.engine import Flow
from nxb.engine_paths import ROOT
from nxb.nav import go_home
from nxb.recovery import Unrecoverable
from nxb.summon_items import Library, SLOTS
from nxb.vision import find, find_any
from nxb.screens import is_screen

log = logging.getLogger("nxb")

TITLE = "Ryo Summon 10x — recursos com Ryo (materiais, gemas, chakra)"
DESCRIPTION = ("Faz Ryo Summon 10x (10.000 Ryo cada) quantas vezes você pedir em Rodadas (= lotes de 10x). Só gasta Ryo, nunca "
               "gemas vermelhas. Ao final mostra quanto ganhou de cada item. Para sozinho se o Ryo não der para o próximo lote "
               "ou se o chakra for passar do máximo (config.toml [fluxo.summon_ryo]).")
STEPS = ["tela inicial", "Summon", "aba Outro", "Ryo Summon", "10x (conferir moeda e 10000)", "Sim (conferir Ryo antes/depois)",
         "resultado: ler os 10 itens", "Invoque novamente (até o nº de lotes)", "OK"]
STATUS = "em teste"

COST = 10000
RYO_ROI = (1215, 20, 200, 42)       # saldo de Ryo no HUD
CHAKRA_ROI = (1000, 24, 150, 36)    # saldo de chakra no HUD (texto branco sobre barra texturizada: lido binarizado)
GRID_ROI = (180, 200, 1240, 410)    # grade de itens do resultado
LOG_FILE = ROOT / "logs" / "summon.jsonl"


def _chakra_num(frame):
    """Chakra do HUD: binariza o texto branco (o OCR direto picava o número). Nesta fonte o 7 às vezes sai como '/'."""
    import numpy as np
    x, y, w, h = CHAKRA_ROI
    hsv = cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2HSV)
    b = 255 - (((hsv[..., 2] > 185) & (hsv[..., 1] < 70)).astype(np.uint8) * 255)
    b = cv2.copyMakeBorder(cv2.resize(b, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    t = "".join(wd.text for wd in ocr.read(cv2.cvtColor(b, cv2.COLOR_GRAY2BGR))).replace("/", "7")
    d = re.sub(r"\D", "", t)
    return int(d) if d else None


def chakra_max_hud(frame):
    """Máximo de chakra do HUD ("MAX 11500000" acima do saldo). O máximo SOBE com a conta (1,1 mi -> 1,5 -> 3,3 -> 4,2 -> 11,5 mi
    vistos em 2-3/12), por isso não pode ficar fixo no config. Cinza ampliado (o binarizado duplicava dígitos); 2 escalas que
    precisam concordar, senão None (o fluxo cai no chakra_maximo do config)."""
    reads = []
    for fx in (2, 3):
        g = cv2.cvtColor(frame[0:30, 960:1140], cv2.COLOR_BGR2GRAY)
        g = cv2.copyMakeBorder(cv2.resize(g, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC), 20, 20, 20, 20, cv2.BORDER_REPLICATE)
        t = "".join(w.text for w in ocr.read(cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)))
        m = re.search(r"M\w{0,2}X\D*(\d{6,9})", t, re.I)
        reads.append(int(m.group(1)) if m else None)
    return reads[0] if reads[0] and reads[0] == reads[1] else None


def _num(frame, roi, scale=2.5):
    d = re.sub(r"\D", "", "".join(w.text for w in sorted(ocr.read(frame, roi, scale=scale), key=lambda w: w.x)))
    return int(d) if d else None


class Flow(Flow):
    name = "summon_ryo"
    start = "identify"

    def __init__(self):
        self.lib = Library()
        self.batches = 0              # lotes PAGOS nesta execução (contados no Sim)
        self.read_batches = 0         # lotes cujo resultado já foi lido
        self.max_batches = config.flow_get(self.name, "rodadas", 1)
        self.stop_reason = None

    # ---------- leitura do HUD
    def _ryo(self, ctx):
        v = _num(ctx.snap(), RYO_ROI)
        if v is not None: ctx.stats["ryo"] = v
        return v

    def _max_chakra(self, ctx):
        """Máximo lido no HUD (guardado; relido a cada lote, é barato); sem leitura, o do config."""
        v = chakra_max_hud(ctx.snap())
        if v:
            if v != getattr(self, "_mx_hud", None):
                log.info("Máximo de chakra (topo da tela): %s.", f"{v:,}".replace(",", "."))
            self._mx_hud = v
        return getattr(self, "_mx_hud", None) or config.flow_get(self.name, "chakra_maximo", 1500000)

    def _chakra(self, ctx):
        """Chakra do HUD (OCR ~0,8 s). Longe do máximo, 1 leitura basta; perto dele (onde a decisão importa), exige 2 iguais."""
        mx = self._max_chakra(ctx)
        a = _chakra_num(ctx.snap())
        if a is not None and a >= mx * 0.9:
            ctx.control.sleep(0.3); b = _chakra_num(ctx.snap())
            a = a if a == b else None
        return a, mx

    def _want_more(self, ctx) -> bool:
        """Pode pagar mais um lote? (limite de lotes, Ryo mínimo, chakra perto do máximo)."""
        if config.reload_if_changed():
            self.max_batches = config.flow_get(self.name, "rodadas", 1)
        if self.max_batches and self.batches >= self.max_batches:
            self.stop_reason = f"{self.batches} lote(s) feitos, como pedido"; return False
        # saldo de Ryo: o da confirmação (lido e conferido: caiu exatamente o custo) evita ~1 s de OCR por lote
        ryo = self._ryo_known if getattr(self, "_ryo_known", None) is not None else self._ryo(ctx)
        ctx.stats["ryo"] = ryo
        minimo = config.flow_get(self.name, "ryo_minimo", 0)
        if ryo is None:
            raise RuntimeError("Não consegui ler o saldo de Ryo no topo da tela.")
        if ryo - COST < minimo:
            self.stop_reason = f"Ryo insuficiente ({ryo:,} − {COST:,} < mínimo {minimo:,})".replace(",", "."); return False
        if config.flow_get(self.name, "parar_com_chakra_cheio", True):
            fresh = getattr(self, "_ch_fresh", None)           # leitura feita agora há pouco na tela de resultado
            ch, mx = (fresh, self._max_chakra(ctx)) if fresh is not None else self._chakra(ctx)
            self._ch_fresh = None
            if ch is not None: ctx.stats["chakra"] = ch
            self._ch_before = ch
            if ch is not None and mx and ch > mx * 1.01 and not getattr(self, "_warned_max", False):
                self._warned_max = True    # o máximo sobe com o nível da conta (já foi 1.100.000, depois 1.500.000)
                log.warning("Chakra %s acima do máximo (%s; topo da tela ilegível -> config chakra_maximo). "
                            "Sigo conferindo se o chakra de cada lote entra de verdade.", ch, mx)
            if ch is not None and mx and mx >= 100000 and ch <= mx and mx - ch < 10 * 5000:
                self.stop_reason = (f"chakra quase no máximo ({ch:,}/{mx:,}): o chakra do próximo lote se perderia").replace(",", ".")
                return False
        return True

    # ---------- roteamento pela tela atual
    def state_identify(self, ctx):
        scr = ctx.screen()
        log.info("tela atual: %s | lotes %d/%s", scr, self.batches, self.max_batches or "∞")
        if scr == "summon_result":
            return "result"
        if scr == "summon_confirm":
            return "close_confirm"     # confirmação que este fluxo não abriu agora: fecha e confere tudo de novo
        if scr == "summon_ryo":
            return "summon"
        if scr == "summon":
            return "to_ryo"
        if scr == "home":
            return "to_summon"
        if scr in ("title", "title_retry", "notice", "login_bonus", "defense_results", "recover_lp", "shop", "menu_open",
                   "collecting", "level_up", "fame", "fame_levelup", "battle_verification", "battle_recovered"):
            return "boot"
        if scr in (None, "loading"):
            return "wait_transition"
        return "go_home"

    def state_boot(self, ctx):
        from flows.start import Flow as StartFlow
        StartFlow().run(ctx)
        return "identify"

    def state_go_home(self, ctx):
        go_home(ctx); return "identify"

    def state_wait_transition(self, ctx):
        end = time.monotonic() + 40
        while time.monotonic() < end:
            scr = ctx.screen()
            if scr and scr != "loading":
                return "identify"
            ctx.control.sleep(1.0)
        from nxb.screens import in_game_ui
        if in_game_ui(ctx.frame):
            return "go_home"
        raise RuntimeError("Tela desconhecida por mais de 40 s. Veja logs/unknown.")

    # ---------- navegação
    def state_to_summon(self, ctx):
        if not self._want_more(ctx):
            return "finish"
        m = find_any(ctx.snap(), "home_summon", 0.85, (1320, 450, 280, 150))
        if not m:
            ocr_hit = [w for w in ocr.read(ctx.frame, (1320, 450, 280, 150)) if "summon" in w.norm]
            if not ocr_hit:
                raise RuntimeError("Botão Summon não encontrado na tela inicial.")
            cx, cy = ocr_hit[0].center
        else:
            cx, cy = m.center
        if not ctx.click_and_confirm(cx, cy, lambda c: c.screen() in ("summon", "summon_ryo"), timeout=8):
            raise RuntimeError("O toque em Summon não abriu a tela de Summon.")
        return "identify"

    def state_to_ryo(self, ctx):
        """Na tela de Summon (outra aba, ex. Tempo Limitado PREMIUM): só toca na aba Outro e no card Ryo Summon."""
        f = ctx.snap()
        m = find_any(f, "summon_outro_off", 0.85, (0, 150, 260, 750))
        if m:
            ctx.click_and_confirm(*m.center, lambda c: find_any(c.snap(), "summon_outro_on", 0.85, (0, 150, 260, 750)) is not None, timeout=5)
            ctx.control.sleep(1.0)
            if ctx.screen() == "summon_ryo":
                return "summon"
        if find_any(ctx.snap(), "summon_outro_on", 0.85, (0, 150, 260, 750)):
            c = find(ctx.frame, "summon_ryo_card", 0.7, (0, 300, 260, 600))
            if c:
                ctx.click_and_confirm(*c.center, lambda cc: cc.screen() == "summon_ryo", timeout=5)
        if ctx.screen() == "summon_ryo":
            return "summon"
        raise RuntimeError("Não consegui abrir o Ryo Summon (aba Outro / card Ryo Summon).")

    # ---------- gasto (Ryo)
    def state_summon(self, ctx):
        if not self._want_more(ctx):
            return "finish"
        f = ctx.snap()
        from nxb.screens import identify
        cost = find(f, "summon_ryo_10x_cost", 0.9, (1390, 810, 200, 70))
        coin = find(f, "summon_coin_small", 0.9, (1395, 815, 80, 65))   # moeda: 1,0; gema vermelha do premium: 0,63
        if identify(f) != "summon_ryo" or not cost or not coin:
            raise RuntimeError("Antes do 10x: a tela não é o Ryo Summon com custo em moeda (não toquei).")
        x, y = cost.x + cost.w // 2, cost.y - 45          # o "10x" do MESMO botão, acima do custo
        ctx.allow = {"ryo"}
        try:
            ok = ctx.click_and_confirm(x, y, lambda c: c.screen() == "summon_confirm", timeout=5)
        finally:
            ctx.allow = set()
        if not ok:
            raise RuntimeError("O 10x não abriu a confirmação.")
        return "confirm"

    def state_confirm(self, ctx):
        """Só aceita 'Usar Ryo para chamar?' com moeda e saldo caindo EXATAMENTE o custo do lote."""
        f = ctx.snap()
        nums = [int(re.sub(r"\D", "", w.text)) for w in sorted(ocr.read(f, (560, 470, 600, 80), scale=2.0), key=lambda w: w.x)
                if re.sub(r"\D", "", w.text)]
        coins = find(f, "summon_coin", 0.85, (440, 450, 160, 120)) and find(f, "summon_coin", 0.85, (820, 450, 160, 120))
        if len(nums) < 2 or nums[0] - nums[-1] != COST or not coins:
            self._close_confirm(ctx)
            raise Unrecoverable(f"Confirmação do summon inesperada (lido: {nums}, moedas: {bool(coins)}). Não confirmei; veja o print.")
        sim = find_any(f, "summon_sim", 0.85, (880, 620, 300, 140))
        if not sim:
            raise RuntimeError("Botão Sim não encontrado na confirmação.")
        ctx.allow = {"ryo"}
        try:
            ok = ctx.click_and_confirm(*sim.center, lambda c: not is_screen(c.snap(), "summon_confirm"), timeout=6)
        finally:
            ctx.allow = set()
        if not ok:
            raise RuntimeError("O Sim não fechou a confirmação.")
        self._paid(ctx, nums[0], nums[-1])
        return "wait_result"

    def _paid(self, ctx, before=None, after=None):
        self.batches += 1
        ctx.stats.inc("rounds_started"); ctx.stats["lotes"] = self.batches
        ctx.stats["ryo_gasto"] = ctx.stats.get("ryo_gasto", 0) + COST
        if after is not None: ctx.stats["ryo"] = after
        known = getattr(self, "_ryo_known", None)
        self._ryo_known = after if after is not None else (known - COST if known is not None else None)
        log.info("Lote %d pago: %s Ryo (saldo %s -> %s).", self.batches, f"{COST:,}".replace(",", "."), before, after)

    def _close_confirm(self, ctx):
        m = find(ctx.snap(), "summon_confirm_close", 0.85, (1300, 40, 200, 160))
        if m: ctx.click_and_confirm(*m.center, lambda c: c.screen() != "summon_confirm", timeout=4)

    def after_server_popup(self, ctx, state):
        if state == "wait_result":      # "A convocação falhou" (503): o lote não foi cobrado; desfaz a contagem
            self.batches -= 1; ctx.stats["lotes"] = self.batches
            ctx.stats["rounds_started"] -= 1; ctx.stats["ryo_gasto"] -= COST
            self._ryo_known = None
            log.warning("A convocação falhou no servidor (503): lote não contado.")
        return self.start

    def state_close_confirm(self, ctx):
        self._close_confirm(ctx); ctx.control.sleep(1.0)
        return "identify"

    # ---------- resultado
    def state_wait_result(self, ctx):
        end = time.monotonic() + 45
        while time.monotonic() < end:
            if is_screen(ctx.snap(), "summon_result"):
                return "result"
            ctx.control.sleep(0.4)
        raise RuntimeError("O resultado do summon não apareceu em 45 s.")

    def _stable_grid(self, ctx):
        """Espera os ícones pararem de brilhar (revelação animada) — 2 frames iguais na grade."""
        x, y, w, h = GRID_ROI; prev = None
        for _ in range(12):
            g = ctx.snap()[y:y + h, x:x + w].copy()
            if prev is not None and float(cv2.absdiff(g, prev).mean()) < 1.0:
                return ctx.frame
            prev = g; ctx.control.sleep(0.3)
        return ctx.frame

    def state_result(self, ctx):
        if self.read_batches < self.batches:        # lote pago por ESTE fluxo e ainda não lido
            f = self._stable_grid(ctx)
            got = self.lib.read_batch(f)
            self.read_batches = self.batches
            tot = ctx.stats.setdefault("itens", {})
            lote = {}
            for it, q in got:
                tot[it["nome"]] = tot.get(it["nome"], 0) + q; lote[it["nome"]] = lote.get(it["nome"], 0) + q
            exp = lote.get("Chakra", 0); before = getattr(self, "_ch_before", None)
            if exp and before is not None and config.flow_get(self.name, "parar_com_chakra_cheio", True):
                now, mx = self._chakra(ctx); now2 = now
                self._ch_fresh = now                       # reaproveitada pelo _want_more logo abaixo
                delta = (now - before) if now is not None else None
                # O OCR do chakra às vezes erra feio (2/12: leu ~931 mil com 465 mil na tela -> "subiu -465.532" e parou à toa).
                # 12/12: passando de 10 mi um 0 saiu como 8 ("18.041.000") e, com o limite em 90% do máximo, parou na metade.
                # Só conclui "cheio" com 2 leituras iguais, ganho entre 0 e 80% do esperado E o número colado no máximo.
                if delta is not None and 0 <= delta < exp * 0.8 and mx * 0.995 <= now <= mx * 1.01:
                    self.stop_reason = (f"o chakra chegou ao máximo (subiu {delta:,} de {exp:,} esperados)").replace(",", ".")
                    log.warning("Chakra: %s.", self.stop_reason)
                elif delta is None or delta < 0 or delta > exp * 1.5 + 1000:
                    log.info("Leitura do chakra incerta (antes %s, agora %s/%s): sigo.", before, now, now2)
            log.info("Lote %d: %s", self.batches, ", ".join(f"{n} ×{q:,}".replace(",", ".") for n, q in lote.items()))
            LOG_FILE.parent.mkdir(exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "lote": self.batches, "itens": lote,
                                     "ryo": ctx.stats.get("ryo")}, ensure_ascii=False) + "\n")
        else:
            log.info("Resultado de summon já na tela (não pago por esta execução): não conto, só fecho.")
        if not self.stop_reason and self._want_more(ctx) and is_screen(ctx.snap(), "summon_result"):
            return "again"
        return "ok"

    def state_again(self, ctx):
        f = ctx.snap()
        cost = find(f, "summon_again_cost", 0.85, (870, 780, 250, 70))
        from nxb.screens import identify
        if identify(f) != "summon_result" or not cost:
            raise RuntimeError("'Invoque novamente' sem o custo em moeda 10000: não toquei.")
        ctx.allow = {"ryo"}
        try:
            ok = ctx.click_and_confirm(cost.x + cost.w // 2, cost.y - 12,
                                       lambda c: not is_screen(c.snap(), "summon_result"), timeout=6)
        finally:
            ctx.allow = set()
        if not ok:
            raise RuntimeError("'Invoque novamente' não respondeu.")
        end = time.monotonic() + 2.5                    # a confirmação costuma abrir na hora
        while time.monotonic() < end and not is_screen(ctx.snap(), "summon_confirm"):
            ctx.control.sleep(0.2)
        scr = ctx.screen()
        if scr == "summon_confirm":
            return "confirm"
        # sem confirmação: o jogo já invocou (o Ryo foi gasto) -> conta o lote e espera o resultado
        log.warning("'Invoque novamente' invocou SEM pedir confirmação (tela: %s): lote contado pelo toque.", scr)
        self._paid(ctx)
        return "wait_result"

    def state_ok(self, ctx):
        m = find(ctx.snap(), "summon_result_ok", 0.85, (470, 730, 300, 140))
        if not m or not ctx.click_and_confirm(*m.center, lambda c: c.screen() != "summon_result", timeout=6):
            raise RuntimeError("OK do resultado do summon não respondeu.")
        ctx.control.sleep(1.0)
        return "finish" if self.stop_reason else "identify"

    def state_finish(self, ctx):
        tot = ctx.stats.get("itens", {})
        resumo = ", ".join(f"{n} ×{q:,}".replace(",", ".") for n, q in sorted(tot.items(), key=lambda kv: -kv[1])) or "nada"
        log.info("Resumo do summon: %d lote(s), %s Ryo gastos. Itens: %s", self.batches,
                 f"{ctx.stats.get('ryo_gasto', 0):,}".replace(",", "."), resumo)
        log.info("Summon encerrado: %s.", self.stop_reason or "fim")
        return None
