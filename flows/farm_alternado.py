"""Farm ALTERNADO da Roundup Mission: Shura EX (3♥, rende mais por coração) + Estágio 4 (20♥, rende mais por hora).
Regra: o LP ARMAZENADO (Coleta de recursos) não pode chegar ao teto (130 -> 170, sobe com o nível), senão o LP que entra (1/min) é perdido.
  - estoque >= estoque_alto  -> modo Estágio 4 (esvazia o estoque rápido, ~720♥/h)
  - estoque <= estoque_baixo -> modo Shura EX (acompanha a entrada de corações, ~70♥/h)
  - a Coleta é conferida a cada `checar_coleta_a_cada` rodadas (o estoque sobe no máximo 1/min).
Defesas: Estágio 4 não encontrado -> segue no Shura EX; Shura EX não encontrado -> tenta o Estágio 4; nenhum dos dois -> para
(evento acabou/mudou?). Coleta ilegível -> mantém o modo atual. Leitura do estoque conferida pela barra laranja."""
import logging, re
import cv2
from nxb import config, ocr
from nxb.nav import go_home
from nxb.vision import find_any
from flows.roundup_shura_ex import Flow as ShuraFlow, read_hearts, COLLECT_BTN
from flows import roundup_estagio4 as E4

log = logging.getLogger("nxb")

TITLE = "Farm alternado — Shura EX + Estágio 4 (máximo do item)"
DESCRIPTION = ("Usa o Estágio 4 (20♥) para gastar o estoque de LP antes que ele encha (teto da Coleta) e o Shura EX (3♥) no resto do tempo. "
               "Limites em config.toml [fluxo.farm_alternado].")
STEPS = ["Coleta: ler estoque de LP", "estoque alto? -> Estágio 4 / baixo? -> Shura EX", "Roundup Mission", "estágio do modo",
         "Próximo", "OK", "batalha (Auto)", "Result (lê o drop)", "a cada N rodadas: Coleta de novo", "repetir"]
STATUS = "em teste"


def read_stored_lp(ctx):
    """LP armazenado na Coleta de recursos (precisa estar na tela). OCR binarizado, conferido pela barra laranja."""
    f = ctx.snap()
    x, y, w, h = 455, 675, 265, 40
    g = cv2.cvtColor(f[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
    _, b = cv2.threshold(g, 200, 255, cv2.THRESH_BINARY_INV)
    b = cv2.copyMakeBorder(cv2.resize(b, None, fx=2.5, fy=2.5), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    t = "".join(w.text for w in ocr.read(cv2.cvtColor(b, cv2.COLOR_GRAY2BGR)))
    # 4/12: o número branco ("188/220") cobre o FIM da barra; a fração de colunas laranja dava 58% com a barra em 85% -> a
    # leitura certa era descartada e o estoque virava ~98 (o Estágio 4 nunca entrava). Agora: ÚLTIMA coluna laranja em qualquer
    # linha da barra (a borda de cima fica livre do texto).
    band = f[683:710, 462:712].astype(int)
    orange = ((band[:, :, 2] > 180) & (band[:, :, 1] > 70) & (band[:, :, 0] < 120)).any(axis=0)
    cols = orange.nonzero()[0]
    bar = float((cols.max() + 1) / band.shape[1]) if len(cols) else 0.0
    global _CAP
    c = re.search(r"/\s*(\d{3})", t)                   # o TETO ("/170") sai legível mesmo quando o número da frente embaralha
    if c and 100 <= int(c.group(1)) <= 999:
        _CAP = int(c.group(1))                          # o teto sobe com o nível da conta (130 -> 140 -> 170, medido)
    else:                                               # binarizado embaralhou o teto ("2?0"): OCR normal lê "220" bem
        nums = [int(w.norm) for w in ocr.read(f, (x, y, w, h), scale=2.0) if w.norm.isdigit() and len(w.norm) == 3]
        if nums and 100 <= max(nums) <= 999 and max(nums) >= _CAP:
            _CAP = max(nums)
    m = re.search(r"(\d+)\s*/\s*(\d{3})", t)
    if m:
        val, cap = int(m.group(1)), int(m.group(2))
        if val <= cap and abs(val - bar * cap) <= 0.15 * cap:
            return val, cap
    return (round(bar * _CAP), _CAP) if bar > 0 else (None, None)


_CAP = 170   # último teto lido na Coleta (padrão até a 1ª leitura)


class Flow(ShuraFlow):
    name = "farm_alternado"
    stage_key = "roundup_shura_ex"

    def __init__(self):
        super().__init__()
        self.mode = "shura"
        self.rounds_since_check = 10 ** 6          # confere a Coleta logo no começo
        self._load_limits()

    def _load_limits(self):
        self.alto_manual = config.flow_get(self.name, "estoque_alto", 0)       # 0 = automático (teto - margem)
        self.margem = config.flow_get(self.name, "margem_teto", 40)
        self.baixo = config.flow_get(self.name, "estoque_baixo", 40)
        self.check_every = config.flow_get(self.name, "checar_coleta_a_cada", 5)
        self._set_mode(self.mode)

    def _alto(self, cap=None):
        """LP armazenado a partir do qual passa ao Estágio 4: AUTOMÁTICO = teto da Coleta (sobe com o nível) menos a margem
        (`margem_teto`); `estoque_alto` > 0 no config força um valor fixo."""
        if self.alto_manual > 0:
            return self.alto_manual
        return max((cap or _CAP) - self.margem, self.baixo + 10)

    def _set_mode(self, mode):
        if mode != self.mode:
            log.info("MODO: %s -> %s", self.mode, mode)
        self.mode = mode
        self.cost = 20 if mode == "e4" else 3
        self.stage_key = "roundup_estagio4" if mode == "e4" else "roundup_shura_ex"

    # ---- decisão pela Coleta
    def _check_collect(self, ctx):
        self.rounds_since_check = 0
        go_home(ctx)
        if not ctx.click_and_confirm(*COLLECT_BTN, lambda c: c.screen() == "collecting", timeout=6):
            log.warning("Não abri a Coleta de recursos: mantenho o modo %s.", self.mode); return
        stored, cap = read_stored_lp(ctx)
        have, mx = read_hearts(ctx)
        log.info("Coleta: LP armazenado %s/%s (Estágio 4 a partir de %s), corações %s/%s.", stored, cap, self._alto(cap), have, mx)
        if stored is None:
            log.warning("Não consegui ler o estoque: mantenho o modo %s.", self.mode)
        elif stored >= self._alto(cap):
            self._set_mode("e4")
        elif stored <= self.baixo:
            self._set_mode("shura")
        ctx.stats["estoque_ultimo"] = stored
        go_home(ctx)

    def _after_accept(self, ctx):
        """Aceitar o LP TIRA do estoque (3/12: 60 -> 20 e o fluxo seguiu no Estágio 4 até a próxima conferência): relê e decide."""
        stored, cap = read_stored_lp(ctx)
        log.info("Estoque depois de aceitar: %s/%s.", stored, cap)
        if stored is None:
            return
        ctx.stats["estoque_ultimo"] = stored
        if stored >= self._alto(cap):
            self._set_mode("e4")
        elif stored <= self.baixo:
            self._set_mode("shura")

    def state_to_roundup(self, ctx):
        if config.reload_if_changed():
            self.max_rounds = config.flow_get(self.name, "rodadas", 0); self._load_limits()
        if self.max_rounds and self.rounds >= self.max_rounds:
            return "restore_lp"
        if self.rounds_since_check >= self.check_every:
            self._check_collect(ctx)
        return super().state_to_roundup(ctx)

    # ---- estágio conforme o modo, com defesas
    def state_stage(self, ctx):
        if self.max_rounds and self.rounds >= self.max_rounds:
            return "restore_lp"
        if self.rounds_since_check >= self.check_every:
            return "to_roundup"                       # hora de conferir a Coleta (passa pela home)
        self.counted = False
        if self.mode == "e4":
            if not E4.Flow._select_stage(self, ctx):
                log.warning("Estágio 4 (POW 8900) não encontrado: sigo no Shura EX.")
                ctx.failure_shot("estagio4_nao_encontrado"); self._set_mode("shura")
        if self.mode == "shura":
            m = find_any(ctx.snap(), "stage_shura_ex", 0.85)
            for _ in range(3):
                if m: break
                ctx.ptr.drag(400, 650, 400, 150, duration=0.5); ctx.control.sleep(1.2)
                m = find_any(ctx.snap(), "stage_shura_ex", 0.85)
            if not m:
                ctx.failure_shot("shura_ex_nao_encontrado")
                if E4.Flow._select_stage(self, ctx):
                    log.warning("Shura EX não encontrado: usando o Estágio 4."); self._set_mode("e4")
                else:
                    from nxb.recovery import Unrecoverable
                    raise Unrecoverable("Nem o Shura EX nem o Estágio 4 foram encontrados na Roundup Mission (evento acabou ou mudou?).")
            else:
                ctx.click(300, m.center[1]); ctx.control.sleep(1.2)
        ctx.stats["modo"] = "Estágio 4" if self.mode == "e4" else "Shura EX"
        have, mx = read_hearts(ctx)
        log.info("[%s] corações: %s/%s (custo %d)", self.mode, have, mx, self.cost)
        if have is None:
            raise RuntimeError("Não consegui ler os corações no topo da tela.")
        if have < self.cost:
            return "no_hearts"
        n = find_any(ctx.snap(), "stage_next", 0.85)
        if not n or not ctx.click_and_confirm(*n.center, lambda c: c.screen() == "squad_select", timeout=6):
            raise RuntimeError("Próximo não levou à seleção de squad.")
        self.stage_ok = True
        return "squad"

    def state_result(self, ctx):
        new = not self.counted
        nxt = super().state_result(ctx)
        if new:
            self.rounds_since_check += 1
            ctx.stats.inc(f"rodadas_{self.mode}")
        return nxt

    def state_no_hearts(self, ctx):
        """Sem corações para o modo atual: aceita o LP armazenado; no Estágio 4, se o estoque acabou, volta ao Shura EX."""
        if self._accept_stored_lp(ctx):
            return "to_roundup"
        if self.mode == "e4":
            log.info("Estoque não cobre o Estágio 4: modo Shura EX."); self._set_mode("shura")
            return "to_roundup"
        return super().state_no_hearts(ctx)
