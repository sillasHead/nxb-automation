"""Contexto de execução, máquina de estados e runner.

Um Flow é um conjunto de estados: cada estado é um método `state_<nome>(ctx)` que devolve o nome do próximo
estado (ou None para encerrar). O runner cuida de pausa/parada, erros, logs, estatísticas e screenshot de falha."""
import json, logging, sys, time
from datetime import datetime
from pathlib import Path
import cv2
from .capture import Capture, CaptureError
from .control import Control, Stopped, Resumed
from .inputs import Pointer
from .safety import PremiumGate, PremiumBlocked
from .vision import find, changed, Match
from .guard import ensure_game, GameNotRunning
from .window import ensure_ready, BlueStacksNotRunning, WindowNotFound

from .engine_paths import ROOT
from . import config
log = logging.getLogger("nxb")


def setup_logging(verbose=False):
    (ROOT / "logs").mkdir(exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")
    root = logging.getLogger("nxb"); root.setLevel(logging.DEBUG if verbose else logging.INFO)
    root.handlers.clear()
    for stream in (sys.stdout, sys.stderr):      # console cp1252 quebrava os acentos no farm_console.log
        try: stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception: pass
    from logging.handlers import RotatingFileHandler   # nxb.log chegava a 7 MB+ sem parar de crescer
    for h in (logging.StreamHandler(), RotatingFileHandler(ROOT / "logs" / "nxb.log", maxBytes=2_000_000, backupCount=2, encoding="utf-8")):
        h.setFormatter(fmt); root.addHandler(h)


class GameFrozen(RuntimeError):
    """Toques sem efeito e imagem idêntica por muito tempo: jogo/BlueStacks congelado."""


class UserInterfered(RuntimeError):
    """O usuário mexeu no BlueStacks: depois de esperar ele parar, o fluxo recomeça pelo estado inicial (decide pela tela)."""


class GameLeft(RuntimeError):
    """O jogo deixou o primeiro plano (crash/fechou/voltou à Home do BlueStacks) durante um fluxo."""


class ForbiddenClick(RuntimeError):
    pass


class Stats(dict):
    def inc(self, key, n=1):
        self[key] = self.get(key, 0) + n


class Ctx:
    """Tudo que um Flow precisa: ver (frame/find), agir (click), esperar e confirmar."""
    def __init__(self, control: Control, premium: bool = False):
        self.control = control
        self.gate = PremiumGate(premium)
        self.stats = Stats()
        self.win = ensure_ready()
        self.cap = Capture(self.win)
        self.ptr = Pointer(self.win, jitter=config.get("humanizacao", "variacao_clique_px"))
        self.frame = None
        self.expect_outside = False   # True enquanto o guard navega de propósito pela Home/recentes do BlueStacks
        self.timeout_scale = 1.0      # paciência adaptativa: sobe quando o jogo está lento (ver click_and_confirm)
        self.allow: set[str] = set()   # tags de gasto liberadas pelo Flow (ex.: {"hearts"}). Premium nunca é liberável aqui.

    # --- visão
    def snap(self):
        self.control.checkpoint()
        import ctypes
        if ctypes.windll.user32.IsHungAppWindow(self.win.top):
            if not hasattr(self, "_hung_since"):
                self._hung_since = time.monotonic()
                log.warning("O BlueStacks não está respondendo (janela travada). Aguardando...")
            if time.monotonic() - self._hung_since > config.get("farm", "travado_segundos"):
                from .window import BlueStacksNotRunning
                raise BlueStacksNotRunning("O BlueStacks TRAVOU (janela 'Não respondendo'). Feche e reabra o BlueStacks.")
        elif hasattr(self, "_hung_since"):
            del self._hung_since; log.info("O BlueStacks voltou a responder.")
        self.frame = self.cap.grab()
        if not self.expect_outside:
            from .screens import in_bs_home, in_recents
            if in_bs_home(self.frame) or in_recents(self.frame):
                raise GameLeft("O jogo saiu do primeiro plano (crash/fechamento?): Home/recentes do BlueStacks visível.")
        self._soltar_trap()          # vale para QUALQUER fluxo: toda captura confere se o melee virou o ícone de trap
        return self.frame

    TRAP_ROI = (1300, 620, 300, 280)   # botão de melee (canto inferior direito)

    def _soltar_trap(self):
        """Preso em trap: o botão de melee vira a boca de armadilha (template of_battle_trap). Aperta a barra de espaço (melee
        mapeado no BlueStacks, por PostMessage) ou, se o jogo a ignorar, toca rápido no ícone, até ele sumir. Só age enquanto o
        ícone É visto no frame mais recente; teto de 15 s. Desligável: config [batalha] soltar_trap = false."""
        if getattr(self, "_trap_busy", False) or not config.CFG.get("batalha", {}).get("soltar_trap", True):
            return
        m = find(self.frame, "of_battle_trap", 0.75, self.TRAP_ROI)
        if not m:
            return
        self._trap_busy = True
        try:
            now = time.monotonic()
            if now - getattr(self, "_trap_log", 0) > 20:      # uma linha por episódio, sem inundar o log
                log.info("Preso em trap: solto (barra de espaço ou toque rápido no melee).")
            self._trap_log = now
            self.stats.inc("traps")
            self.ptr._post(0x0200, 0, *m.center)              # hover uma vez; os toques seguintes não precisam
            usar_tecla = getattr(self, "_tecla_ok", None) is not False
            # toques seguidos antes de conferir de novo (o usuário viu, 18/12: com 1 por conferência demora; com o dobro sai
            # de primeira). Configurável: [batalha] trap_toques_por_conferencia
            n = max(1, int(config.CFG.get("batalha", {}).get("trap_toques_por_conferencia", 2)))
            t_tecla = end = time.monotonic(); end += 15
            centro = m.center; sumiu = None
            # Só sai depois de o ícone ficar SUMIDO por 0,4 s seguidos, sem parar de apertar. Antes saía no 1º quadro sem o ícone
            # (ele pisca na animação): o fluxo voltava às leituras dele (~1,5 s) e a trap era apertada em rajadas separadas
            # (visto pelo usuário em 18/12).
            while time.monotonic() < end:
                for _ in range(n):
                    if usar_tecla:
                        self.ptr.key(0x20)
                    else:
                        self.ptr.tap(*centro)
                    self.stats.inc("clicks")
                if usar_tecla and time.monotonic() - t_tecla > 1.5:
                    usar_tecla = False; self._tecla_ok = False
                    log.info("Barra de espaço (PostMessage) não soltou da trap: passo ao toque rápido.")
                m = find(self.snap(), "of_battle_trap", 0.75, self.TRAP_ROI)
                if m:
                    centro = m.center; sumiu = None
                elif sumiu is None:
                    sumiu = time.monotonic()
                elif time.monotonic() - sumiu >= 0.4:
                    break
            if not m and usar_tecla and getattr(self, "_tecla_ok", None) is None:
                self._tecla_ok = True
                log.info("Barra de espaço (PostMessage) soltou da trap: passo a usá-la.")
            if m:
                log.info("Trap ainda ativa após 15 s; sigo o fluxo.")
        finally:
            self._trap_busy = False

    def find(self, template, threshold=0.9, roi=None) -> Match | None:
        return find(self.snap(), template, threshold, roi)

    def wait_for(self, template, timeout=10.0, threshold=0.9, roi=None, poll=0.25) -> Match | None:
        end = time.monotonic() + timeout
        while True:
            m = self.find(template, threshold, roi)
            if m or time.monotonic() >= end:
                return m
            self.control.sleep(poll)

    def wait_gone(self, template, timeout=10.0, threshold=0.9, roi=None, poll=0.25) -> bool:
        end = time.monotonic() + timeout
        while self.find(template, threshold, roi):
            if time.monotonic() >= end:
                return False
            self.control.sleep(poll)
        return True

    # --- ação
    def _yield_to_user(self):
        """Se você estiver usando o BlueStacks (ele em primeiro plano + mouse/teclado nos últimos segundos), pausa até você parar.
        Depois levanta UserInterfered: a tela pode ter mudado, então o fluxo recomeça decidindo pela tela atual."""
        if not config.get("uso_humano", "pausar_se_eu_mexer"):
            return
        import ctypes, win32gui
        class LII(ctypes.Structure): _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        def idle():
            li = LII(ctypes.sizeof(LII)); ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li))
            return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0
        need = config.get("uso_humano", "segundos_sem_mexer_para_retomar")
        paused = False
        while win32gui.GetForegroundWindow() == self.win.top and idle() < need:
            if not paused:
                log.warning("Você está usando o BlueStacks: pausei. Retomo após %ds sem você mexer nele.", need)
                self.stats.inc("user_pauses"); paused = True
            self.control.sleep(1.0)
        if paused:
            log.info("Retomando: vou reconhecer a tela atual de novo (você pode ter mudado de tela).")
            raise UserInterfered()

    def click(self, x, y):
        self.control.checkpoint()
        self._yield_to_user()
        self._check_forbidden(x, y)
        # Toque repetido no MESMO lugar sem a tela ter mudado = o HD-Player pode estar ignorando os toques (visto 3/12: preso no
        # Result tocando "Touch" a cada 2,5 s; um toque com "acordar" resolveu na hora). Acorda antes de tocar de novo.
        small = cv2.resize(self.frame, (160, 90)) if self.frame is not None else None
        last = getattr(self, "_last_tap", None)
        if last and small is not None and abs(last[0] - x) < 40 and abs(last[1] - y) < 40 \
                and float(cv2.absdiff(small, last[2]).mean()) < 3.0:
            self.ptr.wake(); self.stats.inc("wakes")
        self._last_tap = (x, y, small) if small is not None else None
        self.ptr.click(x, y)
        self.stats.inc("clicks")

    def _check_forbidden(self, x, y):
        from .screens import forbidden_regions, identify
        name = identify(self.frame) if self.frame is not None else None
        for reg in forbidden_regions(name):
            fx, fy, fw, fh = reg[:4]
            if len(reg) > 4 and reg[4] in self.allow:
                continue
            if fx <= x <= fx + fw and fy <= y <= fy + fh:
                raise ForbiddenClick(f"Clique ({x},{y}) em região proibida da tela '{name}'.")

    def click_match(self, m: Match):
        """Clica num ponto aleatório (gaussiano, mais perto do centro) dentro da área do botão."""
        import random
        x = m.x + m.w / 2 + max(-m.w * .3, min(m.w * .3, random.gauss(0, m.w * .12)))
        y = m.y + m.h / 2 + max(-m.h * .3, min(m.h * .3, random.gauss(0, m.h * .12)))
        self.click(x, y)

    def pause(self, lo=None, hi=None):
        """Pausa humana aleatória entre ações (respeita pausa/parada). Faixa padrão em config.toml."""
        import random
        d_lo, d_hi = config.get("humanizacao", "pausa_entre_acoes_s")
        lo = d_lo if lo is None else lo; hi = d_hi if hi is None else hi
        self.control.sleep(random.uniform(lo, hi))

    def click_and_confirm(self, x, y, confirm, retries=3, timeout=3.0, **kw) -> bool:
        """Clica e só considera sucesso quando `confirm` (callable(ctx)->bool ou nome de template) é verdadeiro.
        Repete o clique até `retries` vezes; os cliques podem ser descartados logo após mudanças de visibilidade."""
        test = confirm if callable(confirm) else (lambda c: c.find(confirm, **kw) is not None)
        before = self.screen()
        first = self.frame.copy(); t_first = time.monotonic()
        for attempt in range(1, retries + 1):
            self.click(x, y)
            t0 = time.monotonic(); end = t0 + timeout * self.timeout_scale
            while time.monotonic() < end:
                self.control.sleep(0.25)
                if test(self):
                    dt = time.monotonic() - t0   # latência real da resposta do jogo (o jogo tem delays variáveis)
                    self.stats["confirm_s_max"] = round(max(self.stats.get("confirm_s_max", 0), dt), 2)
                    log.debug("confirmado em %.2fs (tentativa %d)", dt, attempt)
                    # jogo lento -> ficar mais paciente; rápido -> relaxar devagar
                    self.timeout_scale = min(4.0, self.timeout_scale * 1.5) if dt > 0.6 * timeout * self.timeout_scale                         else max(1.0, self.timeout_scale * 0.95)
                    return True
            log.warning("clique (%s,%s) sem confirmação, tentativa %d/%d", x, y, attempt, retries)
            self.ptr.wake()
            now = self.screen()
            if not changed(first, self.frame, thresh=0.3) and time.monotonic() - t_first > config.get("farm", "travado_segundos"):
                raise GameFrozen(f"O jogo não responde: {attempt} toques sem nenhuma mudança na imagem por "
                                 f"{config.get('farm', 'travado_segundos')} s (jogo ou BlueStacks congelado).")
            if now != before:  # o jogo é lento e pode empilhar telas: se a tela mudou, NÃO clicar de novo (evita abrir a tela 2x)
                log.warning("a tela mudou (%s -> %s) sem a confirmação esperada; não vou reclicar.", before, now)
                return False
            self.stats.inc("click_retries")
        return False

    def screen(self):
        """Nome da tela atual (ver nxb/screens.py) ou None se desconhecida."""
        from .screens import identify
        return identify(self.snap())

    def premium(self, reason: str):
        self.gate.check(reason)

    def failure_shot(self, tag: str, sub: str = "failures") -> str | None:
        if self.frame is None:
            return None
        d = ROOT / "logs" / sub; d.mkdir(parents=True, exist_ok=True)
        p = d / f"{datetime.now():%Y%m%d_%H%M%S}_{tag}.png"
        cv2.imwrite(str(p), self.frame)
        return str(p)


class Flow:
    interrupts: dict = {}      # {tela: estado} — popups tratados antes de qualquer etapa (ver Flow.run)
    max_game_left = config.get("erros", "max_reinicios_por_hora")   # reaberturas por hora antes de desistir (config.toml)
    _left_times: list = None
    """Subclasse: defina `name`, `start` e métodos `state_<x>(self, ctx) -> próximo estado | None`."""
    name = "flow"
    start = "begin"
    allow_restart = config.get("erros", "permitir_reiniciar_jogo")   # reinício do jogo como último recurso (config.toml)
    max_state_errors = config.get("erros", "max_erros_por_estado")  # erros consecutivos no mesmo estado antes de abortar

    def _recover_game_left(self, ctx, err):
        """Crash/fechamento: reabre o jogo (Home do BlueStacks + ícone) e retoma do estado inicial do fluxo (que deve ser idempotente)."""
        from .guard import open_game
        now = time.time()
        self._left_times = [t for t in (self._left_times or []) if now - t < 3600] + [now]
        ctx.stats.inc("game_left")
        shot = ctx.failure_shot(f"{self.name}_game_left")
        log.error("%s Screenshot: %s", err, shot)
        if len(self._left_times) > self.max_game_left:
            raise RuntimeError(f"O jogo saiu {len(self._left_times)}x na última hora: desisto (instável).")
        ctx.expect_outside = True
        try:
            log.warning("Reabrindo o jogo (tentativa %d/%d na última hora).", len(self._left_times), self.max_game_left)
            open_game(ctx, timeout=180.0)
        finally:
            ctx.expect_outside = False
        return self.start

    def _never_stop(self, ctx, err):
        """Modo `nunca_parar` (config [erros]): em vez de encerrar o fluxo, fecha e reabre o jogo e recomeça do estado inicial.
        Passou de `max_reinicios_por_hora`: espera 10 min (o problema pode ser temporário: rede, manutenção) e tenta de novo.
        Segurança (gasto premium, clique proibido) e derrotas NUNCA passam por aqui."""
        from .guard import open_game, restart_game
        now = time.time()
        self._left_times = [t for t in (self._left_times or []) if now - t < 3600] + [now]
        ctx.stats.inc("reinicios_por_erro")
        shot = ctx.failure_shot(f"{self.name}_nunca_parar")
        log.error("Erro que pararia o fluxo: %s | screenshot: %s", err, shot)
        if len(self._left_times) > self.max_game_left:
            log.warning("Já reabri o jogo %d vezes na última hora: espero 10 min antes de tentar de novo.", len(self._left_times) - 1)
            ctx.control.sleep(600.0)
        if self.allow_restart:
            log.warning("nunca_parar: fechando e reabrindo o jogo para continuar o farm.")
            ctx.expect_outside = True
            try:
                try: restart_game(ctx)
                except Exception: open_game(ctx, timeout=180.0)
            finally:
                ctx.expect_outside = False
        else:
            ctx.control.sleep(60.0)
        return self.start

    def _dismiss_server_popup(self, ctx) -> bool:
        """Erro 503 "Server confirmation" (OK) pode surgir sobre QUALQUER tela e aparece várias vezes: toca no OK (seguro, só informa)
        e deixa o estado atual repetir. Retorna True se havia o popup."""
        if ctx.screen() != "server_confirm":
            return False
        m = ctx.find("recovered_ok", 0.85, (620, 660, 360, 110))
        ctx.stats.inc("server_popups")
        log.warning("Erro do servidor (503, 'Server confirmation') na tela: tocando no OK.")
        ctx.click_and_confirm(*(m.center if m else (800, 710)), lambda c: c.screen() != "server_confirm", timeout=5)
        ctx.control.sleep(1.5)
        return True

    def after_server_popup(self, ctx, state):
        """Estado a seguir depois de fechar o popup 503: recomeça decidindo pela tela (a ação pedida falhou no servidor)."""
        return self.start

    def run(self, ctx: Ctx):
        state, errors = self.start, 0
        ctx.control.raise_on_resume = True
        while state:
            ctx.control.checkpoint()
            # Popups que podem surgir a QUALQUER momento (ex.: verificação pendente): tratados antes de qualquer etapa.
            if self.interrupts and state not in self.interrupts.values():
                scr_now = ctx.screen()
                if scr_now in self.interrupts:
                    log.info("[%s] popup '%s' na tela: tratando antes de '%s'.", self.name, scr_now, state)
                    state = self.interrupts[scr_now]
            if self._dismiss_server_popup(ctx):
                state = self.after_server_popup(ctx, state); continue
            # configuração mudada (interface ou arquivo) vale já no próximo estado, sem reiniciar o fluxo
            if config.reload_if_changed() and hasattr(self, "recarregar_config"):
                self.recarregar_config()
            fn = getattr(self, f"state_{state}", None)
            if fn is None:
                raise RuntimeError(f"Estado inexistente: {state}")
            log.info("[%s] estado: %s", self.name, state)
            if getattr(ctx, "runstate", None): ctx.runstate.update(state, ctx.stats)
            try:
                state = fn(ctx)
                errors = 0
            except (Stopped, PremiumBlocked, WindowNotFound, ForbiddenClick, GameFrozen):
                raise
            except (UserInterfered, Resumed):
                if isinstance(sys.exc_info()[1], Resumed):
                    log.info("Retomado depois de pausa: reconhecendo a tela de novo (o jogo pode ter mudado de tela).")
                state = self.start; errors = 0
                continue
            except GameLeft as e:
                state = self._recover_game_left(ctx, e)
                errors = 0
            except Exception as e:  # inclui CaptureError e falhas de confirmação
                # paradas DEFINITIVAS (derrotas demais, tela importante/irrecuperável) nunca são "tentadas de novo"
                from .recovery import Unrecoverable
                from .results import TooManyLosses
                if isinstance(e, TooManyLosses):
                    raise
                if isinstance(e, Unrecoverable):
                    if not config.get("erros", "nunca_parar"):
                        raise
                    state = self._never_stop(ctx, e); errors = 0
                    continue
                try:
                    if self._dismiss_server_popup(ctx):    # o erro foi causado pelo popup 503: não conta como erro do estado
                        state = self.after_server_popup(ctx, state); continue
                except Exception:
                    pass
                errors += 1
                shot = ctx.failure_shot(f"{self.name}_{state}")
                log.error("erro em '%s' (%d/%d): %s | screenshot: %s", state, errors, self.max_state_errors, e, shot)
                ctx.stats.inc("errors")
                if errors >= self.max_state_errors:
                    if not config.get("erros", "nunca_parar"):
                        raise
                    state = self._never_stop(ctx, e); errors = 0
                    continue
                ctx.control.sleep(2.0)
                if ctx.screen() is None:  # perdidos: escada de recuperação (nxb/recovery.py)
                    from .recovery import recover
                    recover(ctx, allow_restart=self.allow_restart)


def _noop(): pass


def run_flow(flow: Flow, premium=False, hotkeys=True) -> int:
    from . import runstate as rs
    setup_logging()
    try:
        rs.acquire_lock()
    except rs.AlreadyRunning as e:
        log.error("%s", e); return 4
    prev = rs.previous_run()
    if prev and not prev.get("clean_exit"):
        log.warning("A execução anterior ('%s', estado '%s', %s) terminou de forma inesperada. "
                    "Não retomo do estado salvo: decido pela tela atual.", prev.get("flow"), prev.get("state"), prev.get("updated"))
    control = Control(hotkeys, file_commands=True)
    state = rs.RunState(flow.name)
    def cleanup_loop():   # prints antigos de logs/ (config [limpeza])
        from . import limpeza
        while True:
            try: limpeza.limpar()
            except Exception as e: log.debug("limpeza falhou: %s", e)
            if control.stop_ev.wait(1800.0): break
    import threading as _th
    _th.Thread(target=cleanup_loop, daemon=True, name="limpeza").start()
    def heartbeat():   # status ao vivo para a interface (estatísticas mudam no meio de uma batalha longa)
        while not control.stop_ev.wait(2.0) and not state.d.get("clean_exit"):
            try: state.update(stats=ctx.stats if ctx else None, paused=control.paused)
            except Exception: pass
    import threading
    threading.Thread(target=heartbeat, daemon=True, name="heartbeat").start()
    t0 = time.time()
    code, reason = 0, "concluído"
    ctx = None
    try:
        ctx = Ctx(control, premium); ctx.runstate = state
        log.info("Iniciado '%s'. Ctrl+Alt+P pausa/retoma, Ctrl+Alt+S para.", flow.name)
        while True:
            try:
                # O fluxo pode reconhecer telas próprias (por texto) que o screens.py não conhece: aí não navega nada.
                if getattr(flow, "conhece_tela", None) and flow.conhece_tela(ctx):
                    scr = "(reconhecida pelo fluxo)"; break
                scr = ensure_game(ctx); break
            except UserInterfered:     # o usuário mexeu durante a abertura: já esperou; reconhece a tela de novo
                pass
        log.info("Preflight: jogo em primeiro plano, tela = %s", scr)
        flow.run(ctx)
        log.info("Fluxo '%s' concluído.", flow.name)
    except (Stopped, KeyboardInterrupt):
        log.info("Interrompido pelo usuário."); reason = "interrompido pelo usuário"
    except BlueStacksNotRunning as e:
        log.error("BlueStacks não está aberto (ou o jogo não carregou): %s Abra-o e tente de novo.", e); code, reason = 2, "BlueStacks fechado"
    except GameNotRunning as e:
        log.error("%s", e); code, reason = 2, str(e)
    except ForbiddenClick as e:
        log.error("%s", e); code, reason = 3, str(e)
    except GameFrozen as e:
        log.error("%s", e); code, reason = 2, str(e)
    except PremiumBlocked as e:
        log.error("%s", e); code, reason = 3, str(e)
    except Exception as e:
        from .recovery import Unrecoverable
        from .results import TooManyLosses
        if isinstance(e, (Unrecoverable, TooManyLosses)):
            log.error("Parei: %s", e); code, reason = 2, str(e)
        else:
            log.exception("Falha fatal: %s", e); code, reason = 1, f"falha: {e}"
    finally:
        if ctx:
            ctx.ptr.release()   # não deixar um toque pressionado no jogo
            ctx.stats["seconds"] = round(time.time() - t0, 1)
            with open(ROOT / "logs" / "stats.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "flow": flow.name, **ctx.stats}) + "\n")
            log.info("Estatísticas: %s", dict(ctx.stats))
            ctx.cap.close()
        state.finish(code, reason, ctx.stats if ctx else {})
        rs.release_lock()
        if code != 0:
            rs.notify(f"O script parou por algo que exige ação sua: {reason}", urgent=config.get("aviso", "bipe_ao_parar"))
    return code
