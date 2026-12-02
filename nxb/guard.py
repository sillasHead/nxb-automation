"""Defesas de alto nível: garantir que o NxB está em primeiro plano, e reiniciá-lo se preciso.
Navegação pela Home do BlueStacks (botão da moldura + ícone do jogo): não depende da ordem dos apps recentes."""
import logging
from .screens import in_bs_home, in_recents
from .vision import find

log = logging.getLogger("nxb")


def outside_ok(fn):
    """O guard navega de propósito fora do jogo: desliga a detecção GameLeft enquanto roda."""
    import functools
    @functools.wraps(fn)
    def wrapper(ctx, *a, **k):
        prev, ctx.expect_outside = ctx.expect_outside, True
        try:
            return fn(ctx, *a, **k)
        finally:
            ctx.expect_outside = prev
    return wrapper
BTN_HOME, BTN_RECENTS = (244, 17), (276, 17)   # moldura do BlueStacks: dx a partir da borda esquerda da área do jogo, a 96 dpi


class GameNotRunning(RuntimeError):
    pass


def _chrome(ctx, btn, test, what, tries=3):
    for i in range(tries):
        ctx.ptr.chrome_click(*btn); ctx.stats.inc("clicks")
        for _ in range(8):
            ctx.control.sleep(0.4)
            if test(ctx.snap()):
                return
        ctx.ptr.wake()
    raise GameNotRunning(f"Não consegui abrir {what} do BlueStacks.")


@outside_ok
def go_bs_home(ctx):
    if not in_bs_home(ctx.snap()):
        _chrome(ctx, BTN_HOME, in_bs_home, "a Home")
    ctx.control.sleep(2.0)   # a Home do BlueStacks anima ao abrir e ignora cliques nesse intervalo (medido)


@outside_ok
def open_game(ctx, timeout=120.0) -> str | None:
    """Home do BlueStacks -> ícone do NxB -> espera o jogo mostrar uma tela conhecida. Serve para abrir ou retornar."""
    go_bs_home(ctx)
    for attempt in range(1, 4):
        m = find(ctx.snap(), "bs_icon_nxb", 0.85)
        if not m:
            raise GameNotRunning("Ícone do NxB não encontrado na Home do BlueStacks (jogo não instalado?).")
        if ctx.click_and_confirm(*m.center, lambda c: not in_bs_home(c.snap()), retries=1, timeout=4.0):
            break
        # A Home do BlueStacks, quando fica parada, pode ignorar cliques: reabri-la pelo botão Home a "reanima".
        log.warning("Ícone sem resposta (tentativa %d/3): reabrindo a Home do BlueStacks.", attempt)
        ctx.ptr.chrome_click(*BTN_HOME); ctx.control.sleep(2.5)
    else:
        raise GameNotRunning("Clique no ícone do NxB não abriu o jogo.")
    log.info("Jogo aberto; aguardando uma tela conhecida (até %ds)...", timeout)
    import time
    end = time.monotonic() + timeout
    n = 0
    while time.monotonic() < end:
        ctx.control.sleep(1.0)
        scr = ctx.screen()
        if scr:
            return scr
        n += 1
        if n % 4 == 0:  # registra o que aparece durante o carregamento, para aprendermos essas telas
            ctx.failure_shot(f"launch_{n:03d}", sub="launch")
    log.warning("Jogo ativo, mas nenhuma tela conhecida em %ds.", timeout)
    ctx.failure_shot("open_game_unknown")
    return None


@outside_ok
def ensure_game(ctx) -> str | None:
    """Tela conhecida atual; senão volta ao jogo via Home+ícone. None = jogo ativo em tela desconhecida."""
    scr = ctx.screen()
    if scr:
        return scr
    from .screens import in_game_ui
    if in_game_ui(ctx.frame):
        from .nav import go_home, NavError
        log.info("Tela do jogo ainda não ensinada (com o cabeçalho do jogo): voltando à home pelo menu do jogo.")
        try:
            go_home(ctx); return ctx.screen()
        except NavError as e:
            log.warning("Não consegui voltar pelo menu do jogo (%s).", e)
    if game_in_front(ctx):
        log.info("O NxB já está em primeiro plano, numa tela desconhecida: reabrir pelo ícone não resolveria.")
        return ctx.screen()
    log.info("Outro app em primeiro plano: voltando ao jogo pela Home do BlueStacks.")
    return open_game(ctx, timeout=15.0)


@outside_ok
def restart_game(ctx, timeout=120.0) -> str | None:
    """Fecha o NxB (CLEAR ALL dos apps recentes) e o abre de novo. Cuidado: encerra qualquer progresso não salvo."""
    log.warning("Reiniciando o jogo.")
    ctx.stats.inc("game_restarts")
    if not in_recents(ctx.snap()):
        _chrome(ctx, BTN_RECENTS, in_recents, "os apps recentes")
    m = find(ctx.frame, "recents_clear_all", 0.9)
    if not ctx.click_and_confirm(*m.center, lambda c: not in_recents(c.snap()), timeout=5.0):
        raise GameNotRunning("CLEAR ALL não fechou os apps.")
    ctx.control.sleep(2.0)
    return open_game(ctx, timeout)


@outside_ok
def game_in_front(ctx) -> bool | None:
    """O app em primeiro plano é o NxB? Abre os apps recentes: os cards ficam empilhados e o app que estava aberto é o card da
    FRENTE (título mais EMBAIXO, medido). Se for o NxB,
    toca nele para voltar (nada muda no jogo). Retorna None se não deu para saber."""
    from . import ocr
    if in_recents(ctx.snap()) or in_bs_home(ctx.frame):
        return None            # já fora de um app: a ordem dos cards não diz qual estava aberto (tocar de novo a inverte)
    try:
        _chrome(ctx, BTN_RECENTS, in_recents, "os apps recentes", tries=2)
    except GameNotRunning:
        return None
    # títulos dos cards: texto ao lado do ícone (x ~ 500-720), abaixo do "CLEAR ALL"
    words = [w for w in ocr.read(ctx.snap()) if w.y > 150 and 480 <= w.x <= 760 and len(w.norm) >= 4]
    if not words:
        return None
    first = max(words, key=lambda w: w.y)
    is_game = "nxb" in first.norm or "reborn" in first.norm
    log.info("App mais recente: '%s' -> %s.", first.text, "é o NxB" if is_game else "NÃO é o NxB")
    if is_game:
        m = find(ctx.frame, "recents_nxb", 0.85)
        target = m.center if m else first.center
        ctx.click_and_confirm(*target, lambda c: not in_recents(c.snap()), timeout=4.0)
        ctx.control.sleep(1.0)
    return is_game
