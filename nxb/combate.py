"""Comportamento de batalha compartilhado pelos fluxos (aprendido no Attack Mission em 18/12/2026, vale para qualquer missão):
skill de velocidade (com atraso e reserva de chakra em % do máximo), observação de selo/TARGET e fuga em círculos no joystick.
Tudo relativo (% do chakra máximo, ícones fixos do jogo): funciona em qualquer conta/personagem.

Configuração: [fluxo.<nome>] no config.toml; senão [batalha]; senão o padrão abaixo (ver `valor`).
Uso num fluxo:  self.combate = Combate(self.name, SAIDA)  ·  no início da batalha  self.combate.reset()
                a cada quadro da batalha:  if self.combate.tick(ctx, f): continue   (True = acabou de fugir)
                ao fim:  self.combate.resumo(ctx, n)"""
import logging, re, time
import cv2, numpy as np
from . import config, ocr
from .engine_paths import ROOT
from .vision import find

log = logging.getLogger("nxb")

JOYSTICK = (300, 660)                   # joystick: qualquer ponto do lado esquerdo inferior (ensinado pelo usuário 18/12)
ROI_EFEITOS = (185, 108, 330, 64)       # fileira de ícones de efeito embaixo da vida/chakra
ROI_PAUSA = (1450, 180, 150, 140)       # botão de pausa: só existe na batalha
_TSELO = None


def _template_selo():
    global _TSELO
    if _TSELO is None:
        _TSELO = cv2.imread(str(ROOT / "assets" / "templates" / "am_selo_status.png"))
    return _TSELO


def valor(fluxo, chave, padrao):
    """[fluxo.<nome>] > [batalha] > padrão."""
    v = config.CFG.get("fluxo", {}).get(fluxo, {}).get(chave)
    if v is None:
        v = config.CFG.get("batalha", {}).get(chave)
    return padrao if v is None else v


def chakra_pct(f):
    """Chakra em % do máximo (o '76 / 1996' embaixo da vida, canto superior esquerdo) ou None. Em %, porque o máximo
    muda de conta para conta."""
    # recorte maior em escala 2: testado em 13 prints de batalha, todos lidos certo; recortes justos repetem dígitos
    ws = [w for w in ocr.read(f, (150, 10, 400, 110), 2.0) if 70 <= w.center[1] <= 115]
    s = re.sub(r"[^\d/]", "", "".join(w.text for w in sorted(ws, key=lambda w: w.x)))
    m = re.fullmatch(r"(\d{1,5})/(\d{3,5})", s)
    if not m or int(m.group(1)) > int(m.group(2)) or int(m.group(2)) == 0:
        return None
    return 100.0 * int(m.group(1)) / int(m.group(2))


def selado(f):
    """Selado = o ícone de efeito 'chakra selado' (hexágono roxo com X vermelho) na fileira embaixo da vida. A posição
    na fileira muda com a quantidade de efeitos, então procura na fileira toda. EXATAMENTE esse ícone (outros debuffs também
    são hexágonos, alguns com X). Três testes: 1) o ícone inteiro >= 0,90; 2) o DESENHO do miolo (chama de chakra) >= 0,90;
    3) o X vermelho no canto. Medido 18/12: selos reais 0,96-1,0 / 1,00; outro hexágono roxo 0,52 / 0,43."""
    m = find(f, "am_selo_status", 0.90, ROI_EFEITOS)
    if not m:
        return False
    t = _template_selo()
    c = f[m.y:m.y + t.shape[0], m.x:m.x + t.shape[1]]
    if c.shape[:2] != t.shape[:2]:
        return False
    if float(cv2.matchTemplate(c[4:34, 4:32], t[8:30, 8:28], cv2.TM_CCOEFF_NORMED).max()) < 0.90:
        return False
    h = cv2.cvtColor(f[m.y + 20:m.y + 38, max(0, m.x - 4):m.x + 12], cv2.COLOR_BGR2HSV)
    return float((((h[..., 0] < 10) | (h[..., 0] > 170)) & (h[..., 1] > 150) & (h[..., 2] > 150)).mean()) > 0.2


def target(f):
    """'TARGET' vermelho no canto superior direito = um shinobi inimigo lutando com o nosso. Medido 18/12: ~0,3 com, 0 sem."""
    h = cv2.cvtColor(f[78:112, 1285:1410], cv2.COLOR_BGR2HSV)
    return float((((h[..., 0] < 8) | (h[..., 0] > 172)) & (h[..., 1] > 150) & (h[..., 2] > 150)).mean()) > 0.15


class Combate:
    def __init__(self, fluxo, saida):
        self.fluxo = fluxo; self.saida = saida
        self._novo = True
        self.recarregar()
        self.reset()

    def recarregar(self):
        g = lambda k, d: valor(self.fluxo, k, d)
        self.usar_skill = g("usar_skill_velocidade", True)
        bt = config.CFG.get("botoes", {}).get(g("skill_botao", "baixa"), [1220, 815])
        self.skill_xy = (int(bt[0]), int(bt[1]))
        self.atraso = float(g("skill_atraso_s", 2))        # espera depois de a skill ficar pronta (poupa chakra)
        self.chakra_min = float(g("skill_chakra_minimo_pct", 35))   # % do máximo; abaixo disso segura a skill
        self.fugir = bool(g("fugir_quando_selado", False))  # círculos no joystick enquanto selado com TARGET
        if not self._novo:
            log.info("Batalha: configuração recarregada (skill %s, atraso %g s, chakra mín. %g%%, fuga %s).",
                     "sim" if self.usar_skill else "não", self.atraso, self.chakra_min, "sim" if self.fugir else "não")
        self._novo = False

    def descricao(self):
        return f" + skill de velocidade {self.atraso:g} s depois de pronta" if self.usar_skill else ""

    def reset(self):
        self.poupando = False; self.fugindo = False
        self.escuro_desde = None        # início do selo atual COM inimigo (TARGET); é o que dispara a fuga
        self.selos = []; self.prints_selo = 0; self.target_s = 0.0; self.ult_obs = None; self.selo_desde = None
        self.ult_skill = 0.0; self.pronta_desde = None
        self.chakra = None; self.chakra_t = 0.0

    # ------------------------------------------------------------------ skill
    def skill_pronta(self, f):
        """Pronta = ícone sem a fatia cinza de recarga (menos de 14% cinza) e colorido (mais de 60% verde).
        Medido em 18/12: pronta ~10% cinza / ~70% verde; recarregando 19-100% cinza."""
        cx, cy = self.skill_xy
        r = 44
        crop = f[cy - r:cy + r, cx - r:cx + r]
        if crop.shape[:2] != (2 * r, 2 * r):
            return False
        yy, xx = np.mgrid[:2 * r, :2 * r]
        m = ((xx - r) ** 2 + (yy - r) ** 2) < r ** 2
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        cinza = ((hsv[..., 1] < 60) & m).sum() / m.sum()
        verde = ((hsv[..., 0] > 35) & (hsv[..., 0] < 95) & (hsv[..., 1] > 90) & m).sum() / m.sum()
        return cinza < 0.14 and verde > 0.6

    def _skill(self, ctx, f):
        agora = time.monotonic()
        if agora - self.ult_skill <= 1.0:
            return
        if not self.skill_pronta(f):
            self.pronta_desde = None
        elif self.pronta_desde is None:
            self.pronta_desde = agora           # ficou pronta agora: espera o atraso (poupa chakra)
        elif agora - self.pronta_desde >= self.atraso:
            if agora - self.chakra_t > 3.0:     # OCR só quando vai usar a skill (e no máximo a cada 3 s)
                c = chakra_pct(f)
                self.chakra = c if c is not None else self.chakra
                self.chakra_t = time.monotonic()
            if self.chakra is not None and self.chakra < self.chakra_min:
                if not self.poupando:
                    log.info("Chakra em %.0f%% (< %.0f%%): seguro a skill de velocidade.", self.chakra, self.chakra_min)
                    self.poupando = True; ctx.stats.inc("skill_poupada")
            else:
                # toque direto: a tela é a batalha (o ctx.click reconheceria a tela inteira a cada toque)
                ctx.ptr.click(*self.skill_xy); ctx.stats.inc("clicks")
                self.ult_skill = time.monotonic(); self.pronta_desde = None; self.poupando = False
                ctx.stats.inc("skill_usos")

    # ------------------------------------------------------------------ selo / TARGET
    def _grava(self, ctx, tag):
        self.saida.mkdir(parents=True, exist_ok=True)   # a limpeza automática apaga pastas vazias: cria na hora
        if ctx.frame is not None:
            cv2.imwrite(str(self.saida / f"{time.strftime('%Y%m%d_%H%M%S')}_{tag}.png"), ctx.frame)

    def _observa(self, ctx, f):
        """Registra selos (ícone de efeito) e quanto tempo houve um inimigo lutando (TARGET). A fuga usa `escuro_desde`:
        selado E com TARGET. Selado sem inimigo por perto não precisa fugir."""
        agora = time.monotonic()
        tg = target(f)
        if tg and self.ult_obs is not None:
            self.target_s += agora - self.ult_obs
        self.ult_obs = agora
        sel = selado(f)
        if sel and self.selo_desde is None:
            self.selo_desde = agora
            if self.prints_selo < 3:
                self._grava(ctx, "selado_com_target" if tg else "selado"); self.prints_selo += 1
        elif not sel and self.selo_desde is not None:
            dur = agora - self.selo_desde
            self.selos.append(dur)
            log.info("Selado por ~%.0f s%s.", dur, " (com inimigo)" if self.escuro_desde is not None else "")
            self.selo_desde = None
        perigo = sel and tg
        if perigo and self.escuro_desde is None:
            self.escuro_desde = agora
        elif not perigo:
            self.escuro_desde = None

    # ------------------------------------------------------------------ um quadro da batalha
    def tick(self, ctx, f, so_na_batalha=False):
        """Skill + observação de selo + fuga. True = fugiu agora (o fluxo volta ao topo do laço).
        `so_na_batalha`: confere o botão de pausa antes de agir (fluxos em que o laço também vê o Result/popups)."""
        if so_na_batalha and not find(f, "of_battle_pause", 0.8, ROI_PAUSA):
            return False
        if self.usar_skill:
            self._skill(ctx, f)
        self._observa(ctx, f)
        agora = time.monotonic()
        if self.fugir and self.escuro_desde is not None and 1.0 <= agora - self.escuro_desde < 20:
            # selado com um inimigo (TARGET): uma volta no joystick (lado esquerdo inferior; qualquer ponto ali serve).
            # Mexer sobrescreve o Auto; ao soltar, o Auto volta sozinho. Confere de novo a cada volta.
            if not self.fugindo:
                log.info("Selado com TARGET: fujo em círculos até liberar."); ctx.stats.inc("fugas")
                self.fugindo = True
            ctx.ptr.circle(*JOYSTICK, r=110, duration=1.2)
            return True
        self.fugindo = False
        return False

    def resumo(self, ctx, partida):
        log.info("Partida %d: TARGET (inimigo lutando) por %.0f s; selo provável %d vez(es) (%s s).",
                 partida, self.target_s, len(self.selos), ", ".join(f"{d:.0f}" for d in self.selos) or "-")
        ctx.stats.inc("selos", len(self.selos))
