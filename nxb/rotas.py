"""ROTAS até uma missão/estágio, guardadas como TEXTO lido na tela (não posições nem imagens), para resistir a mudanças:
    Mission -> aba (texto da aba) -> card (frase do card, ex. "Use NJ Synth Cards to Enhance Your Jutsu Levels!")
            -> título da missão na lista ("Ninjutsu Missão de reforço") -> estágio (nº do "Stage N" + POW alvo).

A rota é APRENDIDA sozinha: o fluxo conhece o título da missão (lido na lista de estágios aberta pelo usuário) e procura, aba por
aba, o card que leva a esse título (entrar num card não gasta nada; confere o título e volta). Guardada em rotas.local.json.
Se algo não for achado (evento acabou, estágio esgotou), quem chamou deve PARAR — nunca escolher um estágio "parecido"."""
import difflib, json, logging, re, time
from .engine_paths import ROOT
from . import ocr
from .nav import go_home
from .vision import find

log = logging.getLogger("nxb")
FILE = ROOT / "rotas.local.json"
TAB_ROI = (0, 140, 1600, 80)
CARD_TEXT_ROI = (30, 600, 1540, 250)    # nome em arte + frase em texto comum, embaixo de cada card
TITLE_ROI = (130, 100, 700, 75)          # título da missão na lista de estágios
LIST_ROI = (80, 190, 680, 560)           # linhas de estágios
SKIP_CARDS = ("fortress", "players", "fortaleza")   # Attack Mission (ataque a bases de outros jogadores): fora do escopo
HOME_MISSION = (1245, 350)
NO_ATTEMPTS = "(sem tentativas hoje)"


def pow_digits(norm):
    """POW alvo de uma palavra do OCR: "9500", ou com a letra do rank grudada ("d9500", medido). None se não for POW."""
    m = re.fullmatch(r"[a-z]?(\d{3,6})", norm)
    return m.group(1) if m else None


class RotaError(RuntimeError):
    pass


def _sim(a, b) -> float:
    return difflib.SequenceMatcher(None, ocr.norm(a), ocr.norm(b)).ratio()


def load() -> dict:
    try: return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {"rotas": {}, "ultima": None}


def save(d):
    FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def mission_title(frame) -> str:
    return " ".join(w.text for w in sorted(ocr.read(frame, TITLE_ROI), key=lambda w: w.x)).strip()


def get(title):
    d = load()
    best = max(d["rotas"].values(), key=lambda r: _sim(r["titulo"], title), default=None)
    return best if best and _sim(best["titulo"], title) >= 0.8 else None


def put(route):
    d = load(); d["rotas"][ocr.norm(route["titulo"])] = route; d["ultima"] = ocr.norm(route["titulo"]); save(d)


def last():
    d = load(); return d["rotas"].get(d.get("ultima") or "")


# ---------------------------------------------------------------- hub de missões
def open_hub(ctx):
    go_home(ctx)
    if not ctx.click_and_confirm(*HOME_MISSION, lambda c: c.screen() == "mission_hub", timeout=6) and ctx.screen() != "mission_hub":
        raise RotaError("Não cheguei ao hub de missões.")


def tabs(frame) -> dict:
    """{texto da aba: centro} — as abas são lidas, não fixas."""
    return {w.text.strip(" ."): w.center for w in ocr.read(frame, TAB_ROI) if len(w.norm) >= 4}


def click_tab(ctx, name) -> bool:
    t = tabs(ctx.snap())
    k = max(t, key=lambda n: _sim(n, name), default=None)
    if not k or _sim(k, name) < 0.7:
        return False
    ctx.click(*t[k]); ctx.control.sleep(1.5)
    return True


def cards(frame) -> list:
    """[(texto, x do centro)] dos cards visíveis: palavras agrupadas por coluna."""
    ws = sorted(ocr.read(frame, CARD_TEXT_ROI), key=lambda w: w.center[0])
    groups = []
    for w in ws:
        cx = w.center[0]
        if groups and abs(cx - groups[-1][1] / groups[-1][2]) < 190:
            g = groups[-1]; g[0].append(w); groups[-1] = (g[0], g[1] + cx, g[2] + 1)
        else:
            groups.append(([w], cx, 1))
    out = []
    for g, sx, n in groups:
        txt = " ".join(x.text for x in sorted(g, key=lambda x: (x.y // 25, x.x)))
        if len(ocr.norm(txt)) >= 8:
            out.append((txt, sx // n))
    return out


def _enter_card(ctx, x) -> str | None:
    """Entra num card e devolve o título da missão (lista de estágios) ou None (outra tela). Não toca em nada lá dentro."""
    if not ctx.click_and_confirm(x, 480, lambda c: c.screen() != "mission_hub", timeout=6):
        return None
    end = time.monotonic() + 8
    while time.monotonic() < end and ctx.screen() not in ("stage_list", "mission_no_attempts"):
        ctx.control.sleep(0.8)
    if ctx.screen() == "mission_no_attempts":   # missão sem tentativas hoje: o aviso abre por cima do hub
        m = find(ctx.frame, "no_attempts_ok", 0.85, (620, 660, 360, 100))
        if m: ctx.click_and_confirm(*m.center, lambda c: c.screen() != "mission_no_attempts", timeout=4)
        return NO_ATTEMPTS
    return mission_title(ctx.frame) if ctx.screen() == "stage_list" else None


def _back_to_hub(ctx):
    for _ in range(3):
        if ctx.screen() == "mission_hub":
            return
        b = find(ctx.frame, "hud_back", 0.85, (0, 0, 180, 110))
        if not b:
            break
        ctx.click(*b.center); ctx.control.sleep(1.5)
    if ctx.screen() != "mission_hub":
        open_hub(ctx)


def learn(ctx, title, stage) -> dict:
    """Procura, em todas as abas, o card cuja missão tem este título. Termina NA lista de estágios dessa missão."""
    log.info("Aprendendo a rota até '%s'...", title)
    open_hub(ctx)
    all_tabs = list(tabs(ctx.snap()))
    # 1ª passada (rápida): lê os cards de todas as abas e tenta primeiro os 3 de texto mais parecido com o título (o nome do card
    # em arte costuma ser lido: "Ninja Card Evolution Mission" ~ "Missão Ninja Card Evolution")
    cand = []
    for tab in all_tabs:
        if click_tab(ctx, tab):
            cand += [(_sim(txt, title), tab, txt) for txt, _ in cards(ctx.snap())
                     if not any(k in ocr.norm(txt) for k in SKIP_CARDS)]
    for sc, tab, txt in sorted(cand, reverse=True)[:3]:
        if not click_tab(ctx, tab):
            continue
        hit = next(((t, x) for t, x in cards(ctx.snap()) if _sim(t, txt) >= 0.9), None)
        got = _enter_card(ctx, hit[1]) if hit else None
        log.info("  aba '%s', card '%s' (%.2f) -> %s", tab, txt[:50], sc, got or "(não é lista de estágios)")
        if got and _sim(got, title) >= 0.8:
            route = {"titulo": got, "aba": tab, "card": txt, "estagio": list(stage) if stage else None,
                     "aprendida": time.strftime("%Y-%m-%dT%H:%M:%S")}
            put(route); log.info("Rota aprendida: Mission > %s > '%s' > %s", tab, txt[:50], got)
            return route
        _back_to_hub(ctx)
    # 2ª passada: entra em todos os cards de todas as abas
    for tab in all_tabs:
        if not click_tab(ctx, tab):
            continue
        seen = set()
        for page in range(3):
            for txt, x in cards(ctx.snap()):
                key = ocr.norm(txt)
                if key in seen or any(s in key for s in SKIP_CARDS):
                    continue
                seen.add(key)
                got = _enter_card(ctx, x)
                log.info("  aba '%s', card '%s' -> %s", tab, txt[:50], got or "(não é lista de estágios)")
                if got and _sim(got, title) >= 0.8:
                    route = {"titulo": got, "aba": tab, "card": txt, "estagio": list(stage) if stage else None,
                             "aprendida": time.strftime("%Y-%m-%dT%H:%M:%S")}
                    put(route); log.info("Rota aprendida: Mission > %s > '%s' > %s", tab, txt[:50], got)
                    return route
                _back_to_hub(ctx); click_tab(ctx, tab)
                for _ in range(page): ctx.ptr.drag(1300, 600, 300, 600, duration=0.5); ctx.control.sleep(1.0)
            ctx.ptr.drag(1300, 600, 300, 600, duration=0.5); ctx.control.sleep(1.2)   # mais cards à direita?
    raise RotaError(f"Não achei a missão '{title}' em nenhuma aba do hub (evento acabou?).")


def go(ctx, route) -> None:
    """Segue a rota até a lista de estágios da missão (conferindo o título)."""
    open_hub(ctx)
    if not click_tab(ctx, route["aba"]):
        raise RotaError(f"Aba '{route['aba']}' não encontrada no hub.")
    for page in range(3):
        best = max(cards(ctx.snap()), key=lambda c: _sim(c[0], route["card"]), default=None)
        if best and _sim(best[0], route["card"]) >= 0.75:
            got = _enter_card(ctx, best[1])
            if got == NO_ATTEMPTS:
                raise RotaError(f"A missão '{route['titulo']}' não tem mais tentativas hoje (limite diário).")
            if got and _sim(got, route["titulo"]) >= 0.8:
                return
            raise RotaError(f"O card '{route['card'][:40]}' levou a '{got}', não a '{route['titulo']}'.")
        ctx.ptr.drag(1300, 600, 300, 600, duration=0.5); ctx.control.sleep(1.2)
    raise RotaError(f"Card da missão '{route['titulo']}' não encontrado na aba '{route['aba']}' (evento acabou?).")


def select_stage(ctx, stage, selected_fn) -> bool:
    """Marca a linha do estágio (nº + POW) na lista e confere a borda verde. False = não está na lista (esgotado?)."""
    num, pow_ = stage
    for i in range(6):
        f = ctx.snap()
        for w in ocr.read(f, LIST_ROI):
            if pow_digits(w.norm) != pow_:
                continue
            y = w.center[1]
            row = " ".join(x.text for x in ocr.read(f, (80, max(180, y - 80), 680, 100)))
            if num and not re.search(rf"(?:stage|est[aá]gio)\s*{num}\b", row, re.I):
                continue
            ctx.click(300, y - 45); ctx.control.sleep(1.0)
            if selected_fn(ctx.snap()) == tuple(stage):
                return True
        ctx.ptr.drag(400, 250 if i < 2 else 650, 400, 700 if i < 2 else 500, duration=0.4); ctx.control.sleep(1.2)
    return False
