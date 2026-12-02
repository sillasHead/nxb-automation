"""Repete o estágio que o USUÁRIO deixou selecionado na lista de estágios (qualquer missão).
Usa a mesma lógica de batalha do farm (Auto, destravamento, vitória/derrota, corações), mas não navega nem escolhe estágio."""
import logging
from nxb import config
from nxb.vision import find_any
from flows.roundup_shura_ex import Flow as FarmBase, read_hearts

log = logging.getLogger("nxb")

TITLE = "Repetir o estágio selecionado (qualquer missão)"
DESCRIPTION = ("Deixe a lista de estágios aberta com o estágio desejado selecionado (borda verde) e confira o custo em "
               "config.toml [fluxo.repetir_selecionado]. O fluxo toca Próximo -> OK -> batalha em Auto -> Result e repete.")
STEPS = ["lista de estágios (estágio já selecionado por você)", "Próximo", "conferir corações", "OK", "batalha (Auto)",
         "Result (toques)", "repetir"]
STATUS = "em teste"


class Flow(FarmBase):
    name = "repetir_selecionado"
    user_selects_stage = True

    def __init__(self):
        super().__init__()
        self.stage_ok = True

    def state_to_roundup(self, ctx):
        if self.max_rounds and self.rounds >= self.max_rounds:
            return "restore_lp"
        raise RuntimeError("Este fluxo repete o estágio selecionado: deixe a LISTA DE ESTÁGIOS da missão aberta e rode de novo.")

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
        if self.cost > 0:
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
        """Sem navegar (a missão é escolhida pelo usuário): espera os corações no lugar."""
        if not config.flow_get(self.name, "esperar_coracoes", True):
            return None
        log.info("Corações insuficientes: esperando recuperarem (checo a cada 2 min)...")
        while True:
            ctx.control.sleep(120)
            have, _ = read_hearts(ctx)
            if have is not None and have >= self.cost:
                return "stage"
