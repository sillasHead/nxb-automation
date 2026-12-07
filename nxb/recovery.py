"""Recuperação de telas desconhecidas. Escada, da ação mais segura à mais drástica:
  1. registrar (screenshot + texto lido por OCR) em logs/unknown/ — base para ensinarmos a tela depois;
  2. se o texto indica erro/aviso e há um botão SEGURO (whitelist), tocá-lo;
  3. voltar ao jogo pela Home do BlueStacks (cobre app em segundo plano);
  4. reiniciar o jogo (CLEAR ALL + ícone). Só se `allow_restart`;
  5. desistir (exceção) — nunca ficar clicando às cegas.
Whitelist/blacklist de botões são palavras normalizadas (minúsculo, sem espaços). A lista só cresce por ensino do usuário."""
import json, logging
from datetime import datetime
import cv2
from . import ocr
from .engine_paths import ROOT
from .guard import open_game, outside_ok, restart_game
from .screens import in_bs_home, in_recents

log = logging.getLogger("nxb")

ERROR_HINTS = ("couldnotstart", "couldnotcomplete", "pleaseretry", "storagebusy", "erro", "error", "failed", "failure", "network", "connection", "connect", "timeout", "timedout",
               "unexpected", "problem", "bug", "disconnected", "maintenance", "retry", "tryagain")
# Em ordem de preferência (o jogo pode estar em PT-BR ou EN: o botão "Tentar novamente" apareceu em PT no print real).
ANDROID_CRASH = ("isntresponding", "notresponding", "hasstopped", "keepsstopping", "stopped", "naorespondendo", "parou")  # diálogos do Android
SAFE_BUTTONS = ("tentarnovamente", "retry", "tryagain", "reconnect", "returntotitle", "backtotitle", "close", "fechar", "ok")
NEVER_CLICK = ("aposentadoria", "retire", "desistir", "surrender", "cancelconnection", "cancelarconexao", "downloadupdate", "update", "atualizar", "logout", "delete", "reset", "buy", "purchase", "confirmpurchase", "gem", "exchange", "summon")


# Palavras que indicam GASTO/compra/confirmação de troca. Se qualquer uma aparecer no texto do popup, NENHUM botão é tocado
# automaticamente (nem "OK"): o popup precisa ser ensinado. Na dúvida, parar é melhor que gastar.
SPEND_HINTS = ("shinobite", "recupere", "recover", "recuperar", "buy", "purchase", "price", "spend", "consume", "use", "exchange", "confirm", "pay", "cost",
               "comprar", "compra", "gastar", "usar", "consumir", "trocar", "confirmar", "pagar", "custo", "r$", "us$")
UPDATE_HINTS = ("updaterequired", "newversionisavailable", "newversion", "atualizacaoobrigatoria", "novaversao")
MAINTENANCE_HINTS = ("undergoingmaintenance", "maintenance", "manutencao", "emmanutencao")


def is_maintenance(text: str) -> bool:
    return any(h in text for h in MAINTENANCE_HINTS)


@outside_ok
def wait_maintenance(ctx, check_every=None, max_wait=None):
    """Servidor em manutenção: NÃO reiniciar em loop. Espera (com jitter) e testa de tempos em tempos reabrindo o jogo.
    Sai quando o texto de manutenção some. Desiste após `max_wait` s."""
    import random, time
    from . import config
    if check_every is None: check_every = tuple(60 * m for m in config.get("manutencao", "checar_a_cada_min"))
    if max_wait is None: max_wait = int(3600 * config.get("manutencao", "esperar_no_max_horas"))
    t0 = time.monotonic(); n = 0
    log.warning("Servidor em manutenção. Aguardando (checagem a cada %d-%d s, máx. %d min).", *check_every, max_wait // 60)
    while time.monotonic() - t0 < max_wait:
        ctx.control.sleep(random.uniform(*check_every)); n += 1
        scr = restart_game(ctx, timeout=60.0) if n % 2 == 0 else ctx.screen()   # a cada 2 checagens, reabre o jogo
        words = ocr.read(ctx.snap())
        if not is_maintenance(" ".join(w.norm for w in words)):
            log.info("Manutenção terminou (tela: %s).", scr)
            return scr or "unknown"
        log.info("Ainda em manutenção (%d min).", int((time.monotonic() - t0) // 60))
    raise Unrecoverable("Servidor em manutenção por mais de %d min: desisto." % (max_wait // 60))


class Unrecoverable(RuntimeError):
    pass


def _record(ctx, words):
    d = ROOT / "logs" / "unknown"; d.mkdir(parents=True, exist_ok=True)
    stem = d / f"{datetime.now():%Y%m%d_%H%M%S}"
    with open(ROOT / "logs" / "telas_a_ensinar.txt", "a", encoding="utf-8") as fh:   # lista legível para o usuário
        fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  logs/unknown/{stem.name}.png  texto: {' | '.join(w.text for w in words[:12])}\n")
    cv2.imwrite(f"{stem}.png", ctx.frame)
    (d / f"{stem.name}.json").write_text(json.dumps([w.text for w in words], ensure_ascii=False, indent=1), encoding="utf-8")
    return stem.name


@outside_ok
def recover(ctx, allow_restart: bool = False) -> str:
    """Tenta chegar a uma tela conhecida. Retorna o nome dela ou levanta Unrecoverable."""
    ctx.stats.inc("recoveries")
    text = sig = ""
    frame = ctx.snap()
    if in_bs_home(frame) or in_recents(frame):
        log.info("Recuperação: estamos fora do jogo (Home/recentes do BlueStacks).")
    else:
        words = ocr.read(frame)
        log.warning("Tela desconhecida #%s. Texto: %s", _record(ctx, words), [w.text for w in words][:15])
        text = " ".join(w.norm for w in words)
        # Mesmo erro repetido: depois de N vezes seguidas, fecha e reabre o jogo e repete o fluxo (config.toml [erros]).
        from . import config
        sig = text[:60]
        prev_sig, n = getattr(ctx, "_err_sig", (None, 0))
        n = n + 1 if sig == prev_sig else 1
        ctx._err_sig = (sig, n)
        if n >= config.get("erros", "max_mesmo_erro_seguido") and allow_restart and sig:
            log.error("A mesma tela de erro apareceu %d vezes seguidas: fechando e reabrindo o jogo.", n)
            ctx._err_sig = (None, 0)
            scr = restart_game(ctx)
            if scr:
                return scr
        if any(h in text for h in UPDATE_HINTS):   # antes do teste de "discord": a tela de update também cita o Discord
            raise Unrecoverable("O jogo exige ATUALIZAÇÃO (nova versão). Instale a atualização manualmente e reabra o jogo; "
                                "o script não instala nada no Android.")
        if is_maintenance(text):
            return wait_maintenance(ctx)
        if any(k in text for k in ANDROID_CRASH):
            log.error("Diálogo de crash/ANR do Android detectado: fechando o app e reabrindo.")
            cands = [w for w in words if w.norm in ("closeapp", "ok", "fecharapp", "fechar")]
            if cands:
                ctx.click(*cands[0].center); ctx.control.sleep(2.0)
            return restart_game(ctx) or "unknown"
        if "discord" in text and "signedin" not in text:
            raise Unrecoverable("Parece que a conta foi deslogada (tela de login). Faça o login manualmente e reinicie o script.")
        # 7/12 (irmão): o título "Server confirmation" do erro 503 contém "confirm" (palavra de gasto) e o OK nunca era tocado.
        # O título é inofensivo: retirado antes do teste de gasto (as demais palavras de gasto continuam valendo).
        text = text.replace("serverconfirmation", "")
        if any(h in text for h in ERROR_HINTS) and not any(h in text for h in SPEND_HINTS):
            # escolhe pelo botão de MAIOR preferência (não pela ordem do OCR: pode haver um "OK" da tela de fundo)
            cands = sorted((w for w in words if w.norm in SAFE_BUTTONS and w.norm not in NEVER_CLICK),
                           key=lambda w: SAFE_BUTTONS.index(w.norm))
            for w in cands[:1]:
                if True:
                    log.info("Mensagem de erro detectada; tocando no botão seguro '%s'.", w.text)
                    ctx.click(*w.center); ctx.control.sleep(2.0)
                    scr = ctx.screen()
                    if scr:
                        return scr
                    break
    from .screens import in_game_ui
    if in_game_ui(ctx.snap()):
        from .nav import go_home, NavError
        log.info("Recuperação: tela do jogo não ensinada; voltando à home pelo menu do jogo.")
        try:
            go_home(ctx)
            if ctx.screen():
                return ctx.screen()
        except NavError as e:
            log.warning("go_home falhou (%s).", e)
    from .guard import game_in_front
    if not (in_bs_home(ctx.snap()) or in_recents(ctx.frame)) and game_in_front(ctx):
        scr = ctx.screen()
        if scr:
            return scr
        # NxB na frente, tela desconhecida. Telas que PARECEM importantes (gasto, recompensa, bônus, evento) -> parar.
        # Outras -> fechar o jogo por completo e reabrir UMA vez por tela; se a mesma tela voltar -> parar.
        important = ("reward", "bonus", "recompensa", "bonus", "event", "evento", "gift", "presente", "campaign", "login")
        if any(h in text for h in SPEND_HINTS + important):
            raise Unrecoverable("Tela desconhecida que parece IMPORTANTE (gasto/recompensa/bônus): parei para você ver "
                                "(screenshot e texto em logs/unknown).")
        seen = getattr(ctx, "_unknown_restarted", set())
        if sig in seen or not allow_restart:
            raise Unrecoverable("A mesma tela desconhecida voltou depois de reabrir o jogo (ou reiniciar está desativado): parei. "
                                "Ela precisa ser ensinada (logs/unknown).")
        seen.add(sig); ctx._unknown_restarted = seen
        log.warning("Tela desconhecida sem sinais de importância: fechando o jogo por completo e reabrindo.")
        scr = restart_game(ctx)
        if scr:
            return scr
    log.info("Recuperação: voltando ao jogo pela Home do BlueStacks.")
    scr = open_game(ctx, timeout=20.0)
    if scr:
        return scr
    # Tela desconhecida NUNCA causa reinício do jogo: reiniciar não ensina a tela e atrapalha (aconteceu várias vezes).
    # Reinício fica só para crash/ANR e para o MESMO erro repetido (acima).
    raise Unrecoverable("Não reconheço esta tela e não sei sair dela com segurança (screenshot e texto em logs/unknown). "
                        "Ela precisa ser ensinada.")
