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


CARD_Y = (300, 800)          # faixa onde só há cards ou o fundo laranja do hub
FULL_W = 340                 # card inteiro tem ~384 px de largura; menos que isso = cortado na borda


class RotaEsgotada(RotaError):
    """A missão procurada está sem tentativas hoje (o card mais provável abriu o aviso "sem tentativas")."""


def card_boxes(frame) -> list:
    """[(x0, x1)] dos cards visíveis, por IMAGEM: o fundo laranja liso só aparece ENTRE os cards (≥90% da coluna). Medido
    4/12 em todas as abas (inclusive arte vermelho-alaranjada, onde um limite menor perdia o card)."""
    import cv2
    y0, y1 = CARD_Y
    hsv = cv2.cvtColor(frame[y0:y1], cv2.COLOR_BGR2HSV)
    bg = ((hsv[..., 0] <= 22) & (hsv[..., 1] > 110) & (hsv[..., 2] > 90)).mean(axis=0)
    card = bg < 0.9
    out, x = [], 0
    while x < len(card):
        if card[x]:
            x0 = x
            while x < len(card) and card[x]: x += 1
            if x - x0 > 150: out.append((x0, x))
        else:
            x += 1
    return out


def _fp(frame, x0, x1):
    """Impressão da ARTE do card (cinza 16x24): identifica o mesmo card entre abas/rolagens sem depender do OCR."""
    import cv2
    g = cv2.cvtColor(frame[260:600, x0 + 12:x1 - 12], cv2.COLOR_BGR2GRAY)
    return cv2.resize(g, (16, 24), interpolation=cv2.INTER_AREA).astype(float).ravel()


def same_card(a, b) -> bool:
    import numpy as np
    if a is None or b is None or len(a) != len(b):
        return False
    return float(np.corrcoef(a, b)[0, 1]) >= 0.9


def cards(frame) -> list:
    """Cards INTEIROS visíveis: [{x, text, top, fp, ok}]. text = nome/frase embaixo; top = selo do topo (COMPLETE!/CLEAR/
    "Atualmente não está disponível"); ok = False se indisponível (cinza). Cards cortados na borda ficam de fora (rolar)."""
    out = []
    for x0, x1 in card_boxes(frame):
        if x1 - x0 < FULL_W:
            continue
        top = " ".join(w.norm for w in ocr.read(frame, (max(0, x0 - 15), 220, min(1600, x1 + 15) - max(0, x0 - 15), 75)))
        ws = ocr.read(frame, (x0, CARD_TEXT_ROI[1], x1 - x0, CARD_TEXT_ROI[3]))
        text = " ".join(w.text for w in sorted(ws, key=lambda w: (w.y // 25, w.x)))
        out.append({"x": (x0 + x1) // 2, "text": text, "top": top, "fp": _fp(frame, x0, x1),
                    "ok": not any(k in top for k in ("dispon", "available"))})
    return out


def more_right(frame) -> bool:
    """Há cards além da borda direita? (o último card está cortado)."""
    b = card_boxes(frame)
    return bool(b) and b[-1][1] >= 1500 and b[-1][1] - b[-1][0] < FULL_W


def _scroll(ctx, pages):
    for _ in range(pages):
        ctx.ptr.drag(1300, 600, 300, 600, duration=0.5); ctx.control.sleep(1.2)


def title_score(title, card_text) -> float:
    """Quanto as palavras do TÍTULO (PT) aparecem no texto do card (arte/frase em inglês): 'Ninjutsu Missão de reforço' ~
    'Ninjutsu Enhancement Mission'. Por palavra, o melhor trecho do texto do card; ignora palavras genéricas."""
    stop = {"missao", "mission", "missoes", "estagio", "stage"}
    toks = [t for t in re.findall(r"[a-z0-9]+", _ascii(title).lower()) if len(t) >= 4 and t not in stop]
    c = ocr.norm(card_text)
    if not toks or not c:
        return 0.0
    best = []
    for t in toks:
        n = len(t)
        best.append(max(difflib.SequenceMatcher(None, t, c[i:i + n]).ratio() for i in range(max(1, len(c) - n + 1))))
    return sum(best) / len(best)


def _ascii(s):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))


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


def scan(ctx) -> list:
    """Lê TODAS as abas sem entrar em nada: [{tab, page, x, text, top, fp, ok}], um por card (o mesmo card em 2 abas fica 1x).
    Aba vazia ("não há missões") não tem cards: nada é tocado. Só rola se o último card estiver cortado."""
    found = []
    for tab in list(tabs(ctx.snap())):
        if not click_tab(ctx, tab):
            continue
        for page in range(4):
            f = ctx.snap()
            for c in cards(f):
                if not any(same_card(c["fp"], o["fp"]) for o in found):
                    found.append({**c, "tab": tab, "page": page})
            if not more_right(f):
                break
            _scroll(ctx, 1)
    return found


def _open(ctx, card) -> str | None:
    """Vai até o card (aba + rolagem) e entra; localiza pela impressão da arte (a posição muda com a rolagem)."""
    if ctx.screen() != "mission_hub":
        _back_to_hub(ctx)
    if not click_tab(ctx, card["tab"]):
        return None
    _scroll(ctx, card["page"])
    hit = next((c for c in cards(ctx.snap()) if same_card(c["fp"], card["fp"])), None)
    return _enter_card(ctx, hit["x"]) if hit else None


def _route(got, card, stage):
    r = {"titulo": got, "aba": card["tab"], "card": card["text"], "fp": [round(v) for v in card["fp"]],
         "estagio": list(stage) if stage else None, "aprendida": time.strftime("%Y-%m-%dT%H:%M:%S")}
    put(r); log.info("Rota aprendida: Mission > %s > '%s' > %s", card["tab"], card["text"][:50], got)
    return r


def learn(ctx, title, stage) -> dict:
    """Procura o card cuja missão tem este título e termina NA lista de estágios dela. 1) lê todas as abas (sem entrar);
    2) entra nos cards DISPONÍVEIS do mais parecido com o título para o menos, cada card uma vez só. Se o card mais parecido
    abrir "sem tentativas hoje", a missão esgotou: RotaEsgotada (não vasculha o resto)."""
    log.info("Aprendendo a rota até '%s'...", title)
    open_hub(ctx)
    all_cards = scan(ctx)
    cand = [c for c in all_cards if c["ok"] and not any(k in ocr.norm(c["text"]) for k in SKIP_CARDS)]
    cand.sort(key=lambda c: title_score(title, c["text"]), reverse=True)
    log.info("  %d cards no hub (%d disponíveis): %s", len(all_cards), len(cand),
             "; ".join(f"{c['text'][:28]} {title_score(title, c['text']):.2f}" for c in cand))
    scores = [title_score(title, c["text"]) for c in cand]
    exhausted = []
    for i, c in enumerate(cand):
        sc = scores[i]
        got = _open(ctx, c)
        log.info("  aba '%s', card '%s' (%.2f) -> %s", c["tab"], c["text"][:50], sc, got or "(não é lista de estágios)")
        if got == NO_ATTEMPTS:
            exhausted.append(c)
            # o MAIS parecido, com folga clara sobre o 2º, está sem tentativas: é ele (não vasculha o resto)
            if i == 0 and sc >= 0.6 and sc - (scores[1] if len(scores) > 1 else 0) >= 0.15:
                raise RotaEsgotada(f"A missão '{title}' está sem tentativas hoje (o card '{c['text'][:40]}' avisou).")
        elif got and _sim(got, title) >= 0.8:
            return _route(got, c, stage)
        _back_to_hub(ctx)
    if exhausted:      # nenhum card disponível levou à missão e algum estava sem tentativas: é (quase certamente) um deles
        raise RotaEsgotada(f"A missão '{title}' não abriu em nenhum card e {len(exhausted)} card(s) estão sem tentativas "
                           f"hoje (o mais parecido: '{exhausted[0]['text'][:40]}'): considero esgotada.")
    raise RotaError(f"Não achei a missão '{title}' em nenhuma aba do hub (evento acabou?).")


def go(ctx, route) -> None:
    """Segue a rota até a lista de estágios da missão (conferindo o título). Acha o card pela impressão da arte (se houver)
    ou pelo texto; rola só enquanto houver card cortado à direita."""
    open_hub(ctx)
    if not click_tab(ctx, route["aba"]):
        raise RotaError(f"Aba '{route['aba']}' não encontrada no hub.")
    fp = route.get("fp")
    for page in range(4):
        f = ctx.snap(); cs = cards(f)
        best = next((c for c in cs if fp and same_card(c["fp"], fp)), None) or \
            max(cs, key=lambda c: _sim(c["text"], route["card"]), default=None)
        if best and (fp and same_card(best["fp"], fp) or _sim(best["text"], route["card"]) >= 0.75):
            got = _enter_card(ctx, best["x"])
            if got == NO_ATTEMPTS:
                raise RotaEsgotada(f"A missão '{route['titulo']}' não tem mais tentativas hoje (limite diário).")
            if got and _sim(got, route["titulo"]) >= 0.8:
                if not fp:                     # rota antiga: guarda a impressão da arte para as próximas vezes
                    route["fp"] = [round(v) for v in best["fp"]]; put(route)
                return
            raise RotaError(f"O card '{route['card'][:40]}' levou a '{got}', não a '{route['titulo']}'.")
        if not more_right(f):
            break
        _scroll(ctx, 1)
    raise RotaError(f"Card da missão '{route['titulo']}' não encontrado na aba '{route['aba']}' (evento acabou?).")


# ---------------------------------------------------------------- lista de estágios
# 5/12 (todas as missões percorridas): o nº do estágio NÃO identifica a linha — "Estágio 1" aparece 2x na Roundup (POW 1300 e
# 1400), há linhas sem número ("SP Stage", "Bonus Stage", "Super dificuldade 1]") e o OCR do número sozinho erra ("1" -> "7",
# recorte cortado). A linha é ancorada no número do Alvo POW (coluna fixa, sempre legível) e identificada por
# (rótulo inteiro, POW). POW tem de bater; o rótulo desempata. (O custo ♥ da pílula sai ilegível em ~metade das linhas.)
LIST_Y = (185, 725)          # área visível da lista (linhas fora disso estão cortadas)
BANNER = ("complete", "clear", "foram", "embora", "hoje", "left", "today", "onceaday")


def _row_green(frame, y) -> int:
    import cv2
    y0, y1 = max(0, y - 100), min(900, y + 35)
    hsv = cv2.cvtColor(frame[y0:y1, 70:760], cv2.COLOR_BGR2HSV)
    return int(((hsv[..., 0] > 35) & (hsv[..., 0] < 80) & (hsv[..., 1] > 150) & (hsv[..., 2] > 150)).sum())


def stage_rows(frame) -> list:
    """Linhas visíveis: [{y (do POW), label, pow, full, sel}]. full = a linha inteira está na área visível."""
    ws = ocr.read(frame, LIST_ROI)
    rows = []
    for w in ws:
        p = pow_digits(w.norm)
        if not p or not (250 <= w.center[0] <= 470):
            continue
        y = w.center[1]
        band = [x for x in ws if y - 70 <= x.center[1] <= y - 25]
        lab = [x for x in band if x.center[0] < 560 and not any(b in x.norm for b in BANNER)]
        rows.append({"y": y, "label": " ".join(x.text for x in sorted(lab, key=lambda x: x.x)).strip(), "pow": p,
                     "full": y - 95 >= LIST_Y[0] and y + 30 <= LIST_Y[1], "sel": _row_green(frame, y) > 1500})
    return rows


def stage_key(row):
    return (row["label"], row["pow"]) if row else None


def stage_name(st) -> str:
    """Texto do estágio para log/interface. Aceita o formato antigo [nº, POW]."""
    if not st:
        return "?"
    lab = st[0] or ""
    if lab.isdigit():
        lab = f"Estágio {lab}"
    return f"{lab} (POW {st[1]})".strip() if len(st) > 1 and st[1] else lab or "?"


def _stage_score(row, st) -> float:
    """0 = não é; >0 = quanto parece. POW obrigatório; o rótulo (similaridade) desempata. Formato antigo [nº, POW]."""
    if not st or row["pow"] != st[1]:
        return 0.0
    lab = st[0] or ""
    if lab.isdigit():
        lab = f"estagio{lab}"
    return 1.0 + (_sim(row["label"], lab) if lab and row["label"] else 0.5)


def same_stage(a, b) -> bool:
    """Mesmo estágio? POW igual e rótulo parecido (o OCR pode trocar "1" por "7": o POW decide; "Bonus Stage" != "Estágio 2")."""
    if a is None and b is None:
        return True                    # nenhuma linha marcada nos dois (como o "==" de antes)
    if not a or not b or len(a) < 2 or len(b) < 2 or a[1] != b[1]:
        return False
    la, lb = (f"estagio{x}" if (x or "").isdigit() else (x or "") for x in (a[0], b[0]))
    return not la or not lb or _sim(la, lb) >= 0.75


def selected_row(frame):
    rs = [r for r in stage_rows(frame) if r["sel"]]
    return max(rs, key=lambda r: _row_green(frame, r["y"]), default=None)


def _scrollable(frame) -> bool:
    """Há linha cortada na borda de cima/baixo da lista (painel branco encostado na borda)?"""
    import cv2
    hsv = cv2.cvtColor(frame[LIST_Y[0]:LIST_Y[1], 300:560], cv2.COLOR_BGR2HSV)
    white = ((hsv[..., 1] < 50) & (hsv[..., 2] > 200)).mean(axis=1) > 0.6
    return bool(white[:12].any() or white[-25:].any())


def select_stage(ctx, stage, selected_fn=None) -> bool:
    """Marca a linha do estágio na lista e confere a borda verde. Rola SÓ se a lista tiver linha cortada; desce até o fim
    (as linhas param de mudar) e depois sobe até o topo. False = não está na lista (esgotou?)."""
    if selected_fn is None:
        selected_fn = lambda f: stage_key(selected_row(f))
    first = True
    for direction in ("down", "up"):
        last = None                            # assinatura das linhas da tela anterior NESTA direção
        for _ in range(8):
            f = ctx.snap()
            cur = selected_fn(f)
            if cur and same_stage(cur, stage):
                return True
            rows = stage_rows(f)
            rs = [r for r in rows if r["full"]]
            hit = max(rs, key=lambda r: _stage_score(r, stage), default=None)
            if hit and _stage_score(hit, stage) > 0:
                for _ in range(2):
                    ctx.click(300, hit["y"] - 45); ctx.control.sleep(1.0)
                    if same_stage(selected_fn(ctx.snap()), stage):
                        return True
            if first and not _scrollable(f):
                return False                   # 1ª olhada: lista inteira visível e o estágio não está nela
            first = False
            # (depois de rolar, a ponta da lista pode ficar sem linha cortada: aí só para quando as linhas param de mudar)
            sig = tuple((r["pow"], r["label"]) for r in rows)
            if sig == last:
                break                          # chegou ao fim nesta direção
            last = sig
            if direction == "down":
                ctx.ptr.drag(400, 650, 400, 380, duration=0.5)
            else:
                ctx.ptr.drag(400, 330, 400, 600, duration=0.5)
            ctx.control.sleep(1.2)
    return False
