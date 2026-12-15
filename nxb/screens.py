"""Registro de telas conhecidas. Uma tela é reconhecida por ÂNCORAS: elementos de UI estáticos (títulos, botões,
molduras) — nunca personagens, animações ou números, que variam entre contas/momentos.
Todas as âncoras de uma tela precisam bater. Templates em assets/templates/. Coordenadas canônicas 1600x900."""
import logging, time
from dataclasses import dataclass, field
import cv2
from .engine_paths import ROOT
from .vision import find as _find, load_template

log = logging.getLogger("nxb")


@dataclass
class Screen:
    name: str
    anchors: list            # [(template, roi, threshold)]
    close: tuple | None = None   # template do botão que dispensa a tela (popups)
    min_match: int | None = None  # nº mínimo de âncoras (None = todas). Útil quando uma âncora muda de estado (aba ativa)
    alt: list = field(default_factory=list)   # conjuntos ALTERNATIVOS de âncoras (ex.: outro idioma): [[(tpl, roi, th), ...], ...]
    tap_close: tuple | None = None   # popups que fecham com um toque em qualquer lugar: ponto NEUTRO (sem botões) para tocar
    forbidden: list = field(default_factory=list)  # [(x, y, w, h)] regiões onde NUNCA clicar (ex.: Log out)


SCREENS: dict[str, Screen] = {
    # ---------- jogo OFICIAL (15/12; inglês). Prefixo of_: não mexe nas telas da versão beta.
    # "Confirm Mission" (depois do Result): [Try Again ♥N] repete a fase e GASTA corações; [Yes] volta à lista.
    "of_ninja_way": Screen("of_ninja_way", anchors=[("of_nw_title", (120, 100, 400, 90), 0.85), ("of_nw_tab", (30, 280, 300, 90), 0.85)]),
    "of_confirm": Screen("of_confirm", anchors=[("of_confirm_title", (600, 110, 400, 100), 0.85), ("of_try_again", (460, 630, 230, 90), 0.85)],
                         forbidden=[(455, 635, 235, 100, "hearts")]),
    "of_level_up": Screen("of_level_up", anchors=[("of_levelup_title", (360, 150, 880, 210), 0.75), ("of_levelup_lvl", (370, 480, 320, 130), 0.8)]),
    "of_result": Screen("of_result", anchors=[("of_result_logo", (0, 10, 380, 120), 0.8), ("of_result_time", (20, 90, 300, 80), 0.8)]),
    "of_squad": Screen("of_squad", anchors=[("of_squad_title", (580, 90, 440, 100), 0.85), ("of_squad_change", (1350, 780, 230, 120), 0.85)],
                       forbidden=[(690, 795, 220, 95, "hearts")]),
    "of_battle": Screen("of_battle", anchors=[("of_battle_pause", (1450, 180, 150, 140), 0.75), ("of_battle_cam", (1320, 310, 150, 130), 0.75)]),
    "notice": Screen("notice",
                     alt=[[("pt/notice_title", (600, 0, 400, 90), 0.85), ("notice_close", (1440, 0, 160, 130), 0.9)]], anchors=[("notice_title", (650, 0, 300, 80), 0.9), ("notice_close", (1440, 0, 160, 130), 0.9)],
                     close="notice_close"),
    # Menu hambúrguer aberto (grade 3x3 de atalhos) — sobreposição, vem ANTES das telas que cobre.
    "menu_open": Screen("menu_open", anchors=[("menu_home", (1100, 0, 260, 220), 0.9), ("menu_settings", (930, 340, 260, 240), 0.9),
                                              ("menu_close", (1450, 0, 150, 120), 0.9)]),
    # Hub de missões: 5 abas; a ativa muda de aparência, então basta 4 de 5 inativas. Cards variam por aba/evento.
    "mission_hub": Screen("mission_hub", min_match=4, alt=[[(f"pt/tab_{t}", (0, 120, 1600, 110), 0.85) for t in trio] for trio in   # 3 abas inativas, cobrindo qualquer aba ativa
                          (("special", "enhance", "regular"), ("recommended", "event", "special"), ("recommended", "event", "enhance"))], anchors=[
        ("tab_recommended", (0, 120, 1600, 110), 0.9), ("tab_regular", (0, 120, 1600, 110), 0.9),
        ("tab_event", (0, 120, 1600, 110), 0.9), ("tab_special", (0, 120, 1600, 110), 0.9),
        ("tab_enhance", (0, 120, 1600, 110), 0.9)]),
    # Lista de estágios de uma missão (genérica: Roundup e afins). Título/lista variam; botões inferiores são fixos.
    "stage_list": Screen("stage_list", min_match=2, alt=[[("pt/stage_next", (900, 740, 500, 160), 0.85), ("pt/stage_info", (760, 620, 560, 120), 0.85)],
                                                         # (ROI larga: sem "Bônus de queda"/"Restrictions" o botão Informação fica mais à direita;
                                                         #  3/12: lista de bilhete com Insta-Achieve ACESO/amarelo não casava a variante abaixo)
                                                         # layout sem "Bônus de queda" (ex.: Ninja Card Evolution): Próximo + Insta-Achieve
                                                         [("pt/stage_next", (900, 740, 500, 160), 0.85), ("stage_insta", (580, 740, 450, 160), 0.85)],
                                                         # sem botão Informação e Insta-Achieve aceso (Cultivação, 3/12): Próximo + rótulo "Objetivo"
                                                         [("pt/stage_next", (900, 740, 500, 160), 0.85), ("pt/stage_objetivo", (760, 220, 320, 100), 0.85)]], anchors=[
        ("stage_next", (900, 740, 500, 160), 0.85), ("stage_info", (760, 620, 300, 120), 0.85),
        ("stage_insta", (580, 740, 450, 160), 0.85)],
        forbidden=[(285, 775, 335, 100), (635, 775, 335, 100)]),   # Ticket Achieve, Insta-Achieve: proibidos até o usuário liberar
    # Collecting Resources: Chakra / Ryo / LP(corações) com botões Accept. Linhas e valores variam; título e botão superior são fixos.
    "collecting": Screen("collecting", alt=[[("pt/collect_title", (100, 90, 560, 100), 0.85), ("pt/collect_btn", (840, 100, 460, 90), 0.85)]], anchors=[("collect_title", (100, 90, 560, 100), 0.9), ("collect_btn", (840, 100, 460, 90), 0.9)]),
    # Seleção de squad ("Choose shinobi to deploy"). O botão OK (♥ custo) INICIA a batalha e gasta corações -> proibido salvo flow com allow={"hearts"}.
    # Personagens/POW variam por conta: âncoras só no título, no rótulo Rations e no botão Change Squad.
    "squad_select": Screen("squad_select", alt=[[("pt/squad_title_b", (520, 100, 560, 80), 0.85), ("pt/squad_rations_b", (20, 790, 200, 100), 0.85), ("pt/squad_change", (1220, 770, 300, 130), 0.8)],
                                                 [("pt/squad_title", (520, 100, 560, 80), 0.85), ("pt/squad_rations", (20, 790, 200, 100), 0.85), ("pt/squad_change", (1220, 770, 300, 130), 0.85)]], anchors=[("squad_title", (560, 100, 480, 80), 0.9), ("squad_rations", (20, 790, 200, 100), 0.9),
                                                     ("squad_change", (1220, 770, 300, 130), 0.9)],
                           forbidden=[(690, 795, 220, 95, "hearts")]),
    # Batalha (modo automático: botão inferior "Manual" <-> "Auto"). Âncoras: pausa e botão de golpe (fixos); o resto da tela varia muito.
    "battle": Screen("battle", alt=[[("battle_pause_b", (1420, 150, 180, 200), 0.8), ("battle_attack", (1320, 640, 260, 260), 0.8)]],
                     anchors=[("battle_pause", (1420, 150, 180, 200), 0.8), ("battle_attack", (1320, 640, 260, 260), 0.8)]),
    # Resultado da batalha (vitória): "Result" + "Touch"; há 2 telas seguidas (resumo e drops), ambas fecham tocando em "Touch".
    "result": Screen("result", alt=[[("result_title_b", (0, 40, 480, 180), 0.75), ("result_touch_b", (560, 760, 480, 140), 0.75)]],
                     anchors=[("result_title", (0, 30, 480, 200), 0.8), ("result_touch", (560, 760, 480, 140), 0.8)],
                     tap_close=(800, 840)),
    # Confirmação "Retire battle?" (após tocar Aposentadoria): [Cancelar] [Aposentadoria(verde)]. Desiste da batalha pendente,
    # sem recompensas nem reembolso de LP. Só confirmada pela regra de último recurso da verificação pendente.
    "retire_confirm": Screen("retire_confirm", anchors=[("retire_title", (560, 100, 480, 120), 0.85), ("verif_close", (1300, 40, 200, 160), 0.75)],
                             forbidden=[(840, 600, 400, 160)]),
    # Level Up (após o Result): "Nível do jogador 14 -> 15", "Max LP 33 -> 34". Fecha com um toque (área neutra, embaixo).
    "level_up": Screen("level_up", anchors=[("levelup_title", (200, 120, 1200, 280), 0.75), ("levelup_maxlp", (380, 560, 340, 160), 0.8)],
                       tap_close=(800, 860)),
    # Fama (após o Level Up/Result): "Nível da Fama N", barra x/500, "Ganhou N pontos de fama." Fecha no OK.
    "fame": Screen("fame", anchors=[("pt/fama_title", (600, 170, 400, 130), 0.8), ("pt/fama_nivel", (520, 300, 400, 130), 0.8)],
                   close="fama_ok"),
    # "Fame Level Up!" (subiu o nível de fama: "Fama Nível N: <efeito> Efeito adquirido."). SEM botão: fecha com um toque na área
    # vazia do pergaminho (visto 3/12 depois de uma vitória; antes da tela "fame" normal).
    "fame_levelup": Screen("fame_levelup", anchors=[("pt/fama_title", (600, 170, 400, 130), 0.8),
                                                    ("pt/fama_efeito", (500, 380, 600, 180), 0.85)], tap_close=(800, 620)),
    # "Battle recovery complete" ("Your account has been updated with the results confirmed by the server."): vem depois da
    # verificação pendente ser resolvida (3/12, após uma desistência). Só informa: fecha no OK.
    # 8/12 (irmão e usuário): erro 503 "Server confirmation" com OK, pode surgir SOBRE qualquer tela (Coleta, Result...). Só informa: toca no OK.
    "server_confirm": Screen("server_confirm", anchors=[("server_503_body", (300, 360, 1010, 90), 0.85),   # o CORPO é igual em todas as variações; o título muda
                                                       ("recovered_ok", (620, 660, 360, 110), 0.85)], close="recovered_ok"),
    "battle_recovered": Screen("battle_recovered", anchors=[("recovered_title", (480, 100, 640, 120), 0.85),
                                                            ("recovered_ok", (620, 660, 360, 110), 0.85)], close="recovered_ok"),
    # Erro 503 na tela de título ("The server could not complete the request (503)... Retry connection"): tocar no botão.
    "title_retry": Screen("title_retry", anchors=[("title_retry", (520, 480, 560, 160), 0.85)], tap_close=(800, 572)),
    # Carregamento ("NOW LOADING"): arte e texto variam, só o rótulo é fixo. Transitória: apenas aguardar.
    "loading": Screen("loading", anchors=[("loading_text", (1100, 780, 500, 120), 0.85)]),
    # Tela de título ("Touch Start"). Contém o botão "Log out": proibido clicar.
    "title": Screen("title", anchors=[("title_logo", (300, 150, 1000, 500), 0.9)],
                    forbidden=[(1240, 720, 300, 90)]),
    # Recompensa de login diário (popup sobre a home; fecha tocando em qualquer lugar). ANTES de "home": a home escurecida casa por baixo.
    "login_bonus": Screen("login_bonus", anchors=[("login_bonus_title", (300, 40, 1000, 140), 0.85), ("login_bonus_note", (250, 700, 1100, 100), 0.85)],
                          tap_close=(800, 748)),
    # Erro "Battle could not start" (503 storage_busy) sobre a seleção de squad. Os corações NÃO são gastos. Botão: "Tentar novamente".
    # ANTES de squad_select (o squad escurecido aparece por baixo).
    "battle_error": Screen("battle_error", anchors=[("err_battle_title", (520, 110, 560, 110), 0.85), ("pt/err_retry", (560, 660, 480, 110), 0.8)]),
    # "Battle verification pending" (503 ao ENVIAR o resultado; aparece depois da batalha, ex. na home). "Tentar novamente" costuma
    # sumir e voltar (usuário): fechar no X. O resultado fica salvo e é verificado depois pelo jogo.
    "battle_verification": Screen("battle_verification", anchors=[("verif_title", (480, 100, 660, 130), 0.8), ("verif_close", (1300, 40, 200, 160), 0.75)],
                                  # variante "battle_not_finished": botões "Aposentadoria" (Retire = DESISTE da batalha; proibido) e
                                  # "Tentar novamente". O X fecha sem desistir.
                                  forbidden=[(380, 600, 360, 130)],
                                  close="verif_close"),
    # "Defense Results" (popup após login: ataques à base enquanto offline). Fecha no botão OK (tocar no título NÃO fecha).
    "defense_results": Screen("defense_results", anchors=[("defense_title", (560, 180, 480, 120), 0.85), ("defense_sub", (560, 270, 480, 100), 0.85)],
                              close="defense_ok"),
    # "Recover LP" (aberta pelo "+" do coração): oferece LP item ou Shinobite. NUNCA confirmar; só fechar no X. Antes de "home" (o HUD de trás casa).
    "recover_lp": Screen("recover_lp", alt=[[("pt/recover_title", (640, 120, 320, 80), 0.85), ("recover_close", (1320, 50, 160, 130), 0.9)]], anchors=[("recover_title", (640, 120, 320, 80), 0.9), ("recover_close", (1320, 50, 160, 130), 0.9)],
                         close="recover_close", forbidden=[(395, 635, 350, 105), (855, 635, 350, 105)]),
    # LOJA (aberta pelo "+" da gema): compra de shinobite/itens. TODO o conteúdo é proibido; sair só pela seta/menu.
    "shop": Screen("shop", anchors=[("shop_shinobite_item", (0, 200, 460, 200), 0.85), ("pt/shop_tipos", (0, 130, 460, 90), 0.85)],
                   forbidden=[(0, 110, 1600, 790)]),
    # "Missões — There are no attempts remaining today." [OK] [X]: a missão acabou as tentativas do dia. O jogo SAI da missão e
    # mostra isto sobre a tela inicial (visto 2/12 ao concluir o último estágio Once-a-Day da Ninjutsu Missão de reforço).
    "mission_no_attempts": Screen("mission_no_attempts", anchors=[("pt/missions_title", (640, 110, 320, 100), 0.85),
                                                                  ("no_attempts_text", (480, 380, 640, 100), 0.85),
                                                                  ("no_attempts_ok", (620, 660, 360, 100), 0.85)],
                                  close="no_attempts_ok"),
    # "Não é suficiente LP. This mission needs N LP. Current LP: M" [Recupere LP] [X] — sobre a seleção de squad, quando o OK é
    # tocado sem corações. "Recupere LP" leva à recuperação PAGA (gemas): SEMPRE proibido. Fechar só no X.
    "not_enough_lp": Screen("not_enough_lp", anchors=[("pt/lp_short_title", (540, 110, 520, 100), 0.85),
                                                      ("lp_short_text", (560, 360, 480, 90), 0.85),
                                                      ("lp_short_close", (1300, 40, 200, 160), 0.85)],
                            close="lp_short_close", forbidden=[(480, 660, 640, 100)]),
    # ---------- SUMMON (cuidado: abre num banner PREMIUM cujo "10x" custa 500 gemas vermelhas, no MESMO lugar do 10x de Ryo)
    # Confirmação "Ryo Invoque." / "Usar Ryo para chamar?" (Ryo antes -> depois, ícones de moeda): [Não] [Sim]. Sim GASTA Ryo.
    "summon_confirm": Screen("summon_confirm", anchors=[("pt/summon_confirm_title", (560, 110, 480, 100), 0.85),
                                                        ("pt/summon_confirm_q", (560, 310, 480, 100), 0.85),
                                                        ("summon_coin", (440, 450, 160, 120), 0.85)],
                             close="summon_confirm_close", forbidden=[(905, 630, 255, 115, "ryo")]),
    # Resultado do Ryo Summon 10x: 10 itens (2x5), [OK] e [Invoque novamente (moeda 10000)] — este GASTA Ryo (abre a confirmação?).
    "summon_result": Screen("summon_result", anchors=[("summon_result_ok", (470, 730, 300, 140), 0.85),
                                                      ("pt/summon_again", (860, 750, 280, 60), 0.85),
                                                      ("summon_again_cost", (870, 780, 250, 70), 0.85)],
                            forbidden=[(870, 750, 240, 100, "ryo")]),
    # Ryo Summon (aba "Outro" ativa + título "Ryo Summon" + custo do 10x com MOEDA). 1x nunca; 10x só com allow {"ryo"}.
    "summon_ryo": Screen("summon_ryo", anchors=[("summon_ryo_title", (262, 160, 300, 75), 0.85),
                                                ("pt/summon_outro_on", (0, 150, 260, 700), 0.85),
                                                ("summon_ryo_10x_cost", (1390, 810, 200, 70), 0.9)],
                         forbidden=[(1380, 530, 220, 160), (1380, 735, 220, 165, "ryo"), (1385, 150, 200, 75)]),
    # Summon em QUALQUER outra aba/banner (Tempo Limitado = premium). Botões de invocar e Troca: SEMPRE proibidos aqui.
    "summon": Screen("summon", anchors=[("pt/summon_taxa", (500, 85, 320, 80), 0.85), ("pt/summon_troca", (1370, 140, 230, 90), 0.85)],
                     forbidden=[(1370, 520, 230, 380), (1370, 140, 230, 90), (1370, 380, 230, 340)]),
    # Tela inicial (nome provisório até o usuário confirmar). Âncoras: só UI fixa do HUD, nunca o personagem de fundo.
    "home": Screen("home",
                   anchors=[("home_menu", (1380, 0, 220, 90), 0.9), ("home_plus1", (560, 0, 110, 80), 0.9),
                            ("home_plus2", (815, 0, 110, 80), 0.9)]),
}

# Telas do Android/BlueStacks (fora do jogo). Não contam como "tela do jogo".
SYSTEM_SCREENS = {
    "bs_home": Screen("bs_home", anchors=[("bs_home_search", (250, 40, 1100, 190), 0.9)]),
    "recents": Screen("recents", anchors=[("recents_clear_all", (1000, 40, 260, 80), 0.9)]),
}


def in_recents(frame) -> bool:
    return all(find(frame, t, th, roi) for t, roi, th in SYSTEM_SCREENS["recents"].anchors)


# Telas com o HUD superior: os "+" de coração e de gema vermelha (shinobite) abrem telas que GASTAM premium -> proibidos.
HUD_SCREENS = {"of_ninja_way", "of_squad", "not_enough_lp", "shop", "recover_lp", "home", "mission_hub", "stage_list", "menu_open", "collecting",
               "summon", "summon_ryo", "summon_result", "summon_confirm"}
HUD_FORBIDDEN = [(575, 5, 75, 70), (830, 5, 75, 70)]   # "+" do coração, "+" da gema


def forbidden_regions(name):
    """Regiões proibidas: (x,y,w,h) = sempre; (x,y,w,h,"tag") = proibida salvo se o Flow liberar a tag (ctx.allow), ex. "hearts"."""
    s = SCREENS.get(name)
    return (s.forbidden if s else []) + (HUD_FORBIDDEN if name in HUD_SCREENS else [])


def in_bs_home(frame) -> bool:
    return all(find(frame, t, th, roi) for t, roi, th in SYSTEM_SCREENS["bs_home"].anchors)


def find(frame, t, th, roi):
    """Âncora = template casa E o brilho da região é parecido com o do template. Popups escurecem a tela de trás; sem este teste
    a tela de baixo (ex.: home) seria reconhecida "por baixo" do popup."""
    m = _find(frame, t, th, roi)
    if not m:
        return None
    tpl = load_template(t)
    reg = frame[m.y:m.y + m.h, m.x:m.x + m.w]
    ratio = (float(reg.mean()) + 1) / (float(tpl.mean()) + 1)
    return m if 0.9 <= ratio <= 1.12 else None   # tela normal ~1.0 (estável); sob popup 0.82-0.89 (medido; margem estreita)


# POPUPS PRIMEIRO: telas que aparecem POR CIMA de outras precisam ser reconhecidas antes da tela de fundo (senão o script age
# como se o popup não existisse — aconteceu com a verificação pendente sobre a lista de estágios).
_POPUPS = ["server_confirm", "battle_recovered", "fame_levelup", "fame", "level_up", "retire_confirm", "battle_verification", "battle_error", "title_retry", "recover_lp", "login_bonus", "defense_results", "notice", "menu_open", "summon_confirm", "mission_no_attempts", "not_enough_lp"]
SCREENS = {**{k: SCREENS[k] for k in _POPUPS if k in SCREENS}, **{k: v for k, v in SCREENS.items() if k not in _POPUPS}}

# Tela ESPECÍFICA -> tela genérica que ela especializa (as duas casam; a específica vem antes no registro e vence).
SUBSCREENS = {"summon_ryo": "summon"}
assert all(list(SCREENS).index(k) < list(SCREENS).index(v) for k, v in SUBSCREENS.items())

_drift_last: dict[str, float] = {}


def _hits(s: Screen, frame) -> int:
    """Âncoras que batem no conjunto principal OU no melhor conjunto alternativo (idioma). Para alternativos, todas precisam bater."""
    best = sum(1 for t, roi, th in s.anchors if find(frame, t, th, roi))
    need = s.min_match or len(s.anchors)
    for anchors in s.alt:
        if all(find(frame, t, th, roi) for t, roi, th in anchors):
            return max(best, need)
    return best


def is_screen(frame, name) -> bool:
    """Só as âncoras DESTA tela (~20 ms; identify testa todas, ~0,5 s). Para ESPERAR por uma tela; antes de um toque que gasta,
    use identify (popups por cima têm prioridade lá)."""
    s = SCREENS[name]
    return _hits(s, frame) >= (s.min_match or len(s.anchors))


def identify(frame) -> str | None:
    """Primeira tela cujas âncoras batem. Se uma tela bate PARCIALMENTE (≥ metade, mas não o suficiente),
    suspeita-se de mudança de UI (atualização do jogo): registra screenshot em logs/drift/ (no máx. 1x/min por tela)."""
    partial = None
    for s in SCREENS.values():
        need = s.min_match or len(s.anchors)
        n = _hits(s, frame)
        if n >= need:
            return s.name
        if n * 2 >= len(s.anchors) and n > 0 and partial is None:
            partial = (s, n, need)
    if partial and time.time() - _drift_last.get(partial[0].name, 0) > 60:
        s, n, need = partial; _drift_last[s.name] = time.time()
        d = ROOT / "logs" / "drift"; d.mkdir(parents=True, exist_ok=True)
        p = d / f"{time.strftime('%Y%m%d_%H%M%S')}_{s.name}.png"; cv2.imwrite(str(p), frame)
        log.warning("Possível mudança de UI: '%s' casou %d/%d âncoras (precisa %d). Screenshot: %s", s.name, n, len(s.anchors), need, p)
    return None


def in_game_ui(frame) -> bool:
    """Tela do jogo ainda não ensinada, mas com o cabeçalho padrão (seta de voltar ou hambúrguer/Menu): dá para voltar à home
    DENTRO do jogo (hambúrguer -> Home), sem sair pelo BlueStacks."""
    return bool(find(frame, "hud_hamburger", 0.85, (1450, 0, 150, 110)) or find(frame, "hud_back", 0.85, (0, 0, 180, 110))
                or find(frame, "home_menu", 0.85, (1380, 0, 220, 90)))
