"""Farm da Roundup Mission, Estágio 4 (20 corações, alvo POW 8900). Mesma lógica do farm do Shura EX; só muda o estágio."""
import logging, re
from nxb import config, ocr
from nxb.vision import find_any
from flows.roundup_shura_ex import Flow as ShuraFlow, read_hearts

log = logging.getLogger("nxb")

TITLE = "Farm Roundup Mission — Estágio 4 (20 corações)"
DESCRIPTION = ("Repete o Estágio 4 (alvo POW 8900, 20♥) em modo Auto. Rende ~2x mais por hora que o Shura EX, mas ~metade por coração. "
               "Rodadas/custo em config.toml [fluxo.roundup_estagio4].")
STEPS = ["tela inicial", "Mission", "aba Evento", "Roundup Mission", "rolar até Estágio 4 (POW 8900)", "Próximo",
         "conferir corações", "OK ♥20", "batalha (Auto)", "Result", "repetir", "aceitar LP armazenado"]
STATUS = "em teste"
POW_ALVO = "8900"


class Flow(ShuraFlow):
    name = "roundup_estagio4"
    stage_key = "roundup_estagio4"

    def __init__(self):
        super().__init__()
        self.cost = config.flow_get(self.name, "custo_coracoes", 20)

    def _select_stage(self, ctx) -> bool:
        """Marca a linha "Estágio 4" (alvo POW 8900) e confere a borda verde (rotas.select_stage: rola só se precisar)."""
        from nxb import rotas
        return rotas.select_stage(ctx, ("Estagio 4", POW_ALVO))

    def state_stage(self, ctx):
        if config.reload_if_changed():
            self.max_rounds = config.flow_get(self.name, "rodadas", 3)
            self.cost = config.flow_get(self.name, "custo_coracoes", 20)
        if self.max_rounds and self.rounds >= self.max_rounds:
            return "restore_lp"
        self.counted = False
        if not self._select_stage(ctx):
            raise RuntimeError("Estágio 4 (POW 8900) não encontrado na lista.")
        have, mx = read_hearts(ctx)
        log.info("corações: %s/%s (custo %d)", have, mx, self.cost)
        if have is None:
            raise RuntimeError("Não consegui ler os corações no topo da tela.")
        if have < self.cost:
            return "no_hearts"
        n = find_any(ctx.snap(), "stage_next", 0.85)
        if not n or not ctx.click_and_confirm(*n.center, lambda c: c.screen() == "squad_select", timeout=6):
            raise RuntimeError("Próximo não levou à seleção de squad.")
        self.stage_ok = True
        return "squad"
