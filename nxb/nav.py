"""Navegação entre telas do jogo. go_home: de qualquer tela com o cabeçalho padrão (HUD) volta à tela inicial."""
import logging
from .vision import find

log = logging.getLogger("nxb")


class NavError(RuntimeError):
    pass


def go_home(ctx, max_steps: int = 5):
    """Caminho principal: menu hambúrguer -> Home. Alternativa: seta de voltar (sobe um nível por clique)."""
    for _ in range(max_steps):
        scr = ctx.screen()
        if scr == "home":
            return
        f = ctx.frame
        if scr in ("title", "title_retry", "notice", "login_bonus", "defense_results"):
            # 3/12: o jogo voltou sozinho à tela de título no meio do farm: abre de novo (Touch Start, popups) até a home.
            log.warning("Tela '%s' (o jogo voltou ao início): abrindo o jogo até a tela inicial.", scr)
            from flows.start import Flow as StartFlow
            StartFlow().run(ctx)
            continue
        from .screens import SCREENS
        if scr and scr != "menu_open" and SCREENS.get(scr) and SCREENS[scr].close:   # popup conhecido (ex.: sem tentativas): fecha
            m = find(f, SCREENS[scr].close, 0.85)
            if m:
                ctx.click_and_confirm(*m.center, lambda c: c.screen() != scr, timeout=4.0); ctx.control.sleep(1.0); continue
        if scr == "menu_open":
            m = find(f, "menu_home", 0.9, (1100, 0, 260, 220))
            if not ctx.click_and_confirm(*m.center, lambda c: c.screen() not in ("menu_open",), timeout=5.0):
                raise NavError("Menu aberto, mas o clique em Home não funcionou.")
            ctx.control.sleep(1.0)
            continue
        # Tela de lista desconhecida (ex.: Regular): sobe pela seta de voltar, sem abrir o menu do hambúrguer
        # (o menu não é reconhecido de forma confiável, e o clique repetido no hambúrguer virava um laço).
        if scr is None:
            b = find(f, "hud_back", 0.9, (0, 0, 180, 110))
            if b:
                ctx.click(*b.center); ctx.control.sleep(1.5); continue
        if scr in ("of_ninja_way", "stage_list", "shop", "of_squad"):
            m = find(f, "hud_hamburger", 0.9, (1450, 0, 150, 110))
            if m and ctx.click_and_confirm(*m.center, lambda c: c.screen() == "menu_open", timeout=4.0):
                continue
        b = find(f, "hud_back", 0.9, (0, 0, 180, 110))
        if b:
            ctx.click(*b.center); ctx.control.sleep(1.5); continue
        raise NavError(f"Não sei voltar à tela inicial a partir de '{scr}'.")
    raise NavError("go_home excedeu o número de passos.")
