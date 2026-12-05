"""Itens da tela de RECOMPENSA do Result (grade de 4 colunas, com barra de rolagem quando há mais itens).

Opcional: config [resultado] reconhecer_itens (desligado por padrão — rolar a grade leva alguns segundos por rodada).
Cada tipo de item é aprendido pelo ÍCONE + cor da MOLDURA (cartas iguais com moldura verde/laranja/azul são itens diferentes) e
guardado em assets/drop_items/ (items.json + PNG). Ícone nunca visto vira item novo com nome PROVISÓRIO ("Item 7 (azul)"); o nome
pode ser trocado à mão em items.json. A quantidade VARIA por rodada: é lida por OCR em cada quadro (duas leituras que concordam).

Geometria (medida 5/12 em 1.050 prints de logs/resultados): colunas em x 762/965/1167/1370; cada quadro tem no topo e na base
duas linhas escuras a 6 px uma da outra, ~130 px entre topo e base; linhas a cada ~197 px; janela visível y ~250-690; barra de
rolagem (polegar ciano) em x ~1497."""
import json, logging, re, time
import cv2
import numpy as np
from .engine_paths import ROOT

log = logging.getLogger("nxb")

DIR = ROOT / "assets" / "drop_items"
DB = DIR / "items.json"
COLS = (762, 965, 1167, 1370)
WIN_Y = (200, 720)
VIS = (245, 700)          # janela visível da grade (quadro inteiro tem de caber)
BAR_X = (1491, 1503)
SHAPE_TH = 0.97
COLOR_TH = 7.0


def _pairs(frame, cx) -> list:
    """y das LINHAS DUPLAS da moldura (escura, clara, escura a ~6 px) nesta coluna."""
    s = frame[WIN_Y[0]:WIN_Y[1], cx - 55:cx + 55].astype(int)
    v = ((s.mean(axis=2) < 80) & (s.std(axis=2) < 18)).mean(axis=1)
    n = len(v)
    sc = np.zeros(n)
    for y in range(n - 8):
        sc[y] = min(v[y], max(v[y + 5:y + 8])) - max(v[y + 2:y + 5])
    out = []
    for y in np.argsort(-sc):
        if sc[y] < 0.5:
            break
        if all(abs(y - o) > 4 for o in out):
            out.append(int(y))
    return sorted(out)


def tile_tops(frame) -> list:
    """[(cx, top)] dos quadros INTEIROS visíveis (topo = 1ª linha escura do topo)."""
    # topo OU base bastam (a fumaça da animação cobre a base; o número "×300000" corta a linha de baixo), desde que o quadro
    # caiba INTEIRO na janela visível (quadros cortados pela rolagem ficam para a próxima tela)
    out = []
    for cx in COLS:
        ps = [p + WIN_Y[0] for p in _pairs(frame, cx)]
        cand = {}
        for y in ps:
            for t in (y, y - 129):
                if VIS[0] <= t and t + 136 <= VIS[1]:
                    both = any(abs(t - q) <= 3 for q in ps) and any(abs(t + 129 - q) <= 4 for q in ps)
                    cand[t] = max(cand.get(t, 0), 2 if both else 1)
        ts = []        # na mesma coluna, quadros ficam a ~197 px: fica o de mais evidência (topo E base), depois o mais alto
        for t in sorted(cand, key=lambda t: (-cand[t], t)):
            if all(abs(t - o) > 180 for o in ts) and _is_tile(frame, cx, t):
                ts.append(t)
        out += [(cx, t) for t in ts]
    return out


def _is_tile(frame, cx, t) -> bool:
    """Confirma o quadro: linha dupla no topo OU na base E bordas verticais escuras dos dois lados."""
    s = frame[t + 15:t + 120].astype(int)
    def dark_col(x):
        c = s[:, x - 2:x + 3].mean(axis=2)
        return (c < 90).mean() > 0.6
    return any(dark_col(x) for x in range(cx - 69, cx - 60)) and any(dark_col(x) for x in range(cx + 60, cx + 70))


def rows(frame) -> list:
    """Quadros agrupados por linha (de cima para baixo): [[(cx, top), ...], ...]."""
    out = []
    for cx, t in sorted(tile_tops(frame), key=lambda p: (p[1], p[0])):
        if out and abs(out[-1][0][1] - t) <= 14:     # cartas de personagem: moldura 8 px maior
            out[-1].append((cx, t))
        else:
            out.append([(cx, t)])
    return [sorted(r) for r in out]


def is_exp_screen(frame) -> bool:
    """1ª tela do Result (EXP/Objetivo): as linhas dos objetivos parecem moldura de quadro — não é a grade de itens."""
    from . import ocr
    t = " ".join(w.norm for w in ocr.read(frame, (0, 150, 1600, 130)))
    return any(k in t for k in ("objetivo", "objective", "tempolivre", "freetime", "expobtida", "exp"))


def has_grid(frame) -> bool:
    return bool(tile_tops(frame)) and not is_exp_screen(frame)


def scroll_state(frame):
    """(início, fim) do polegar da barra (0-1 do trilho) ou None se não há barra (tudo visível)."""
    s = frame[230:700, BAR_X[0]:BAR_X[1]].astype(int)
    cyan = ((s[..., 0] > 170) & (s[..., 1] > 150) & (s[..., 2] < 140)).mean(axis=1) > 0.5
    ys = np.nonzero(cyan)[0]
    if len(ys) < 10:
        return None
    return ys.min() / len(cyan), (ys.max() + 1) / len(cyan)


def icon(frame, cx, t):
    return frame[t + 10:t + 100, cx - 55:cx + 55]


def tile(frame, cx, t):
    return frame[t - 2:t + 138, cx - 68:cx + 69]


def border(frame, cx, t):
    """Cor da MOLDURA: faixa entre as duas linhas escuras do topo (cinza claro nos itens comuns; verde/laranja/azul nas cartas)."""
    return [int(v) for v in frame[t + 2:t + 5, cx - 40:cx + 40].reshape(-1, 3).mean(axis=0)]


def hue_name(img) -> str:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    m = (hsv[..., 1] > 90) & (hsv[..., 2] > 80)
    if m.sum() < 80:
        return "cinza"
    h = int(np.median(hsv[..., 0][m]))
    for lim, n in ((8, "vermelho"), (22, "laranja"), (35, "amarelo"), (85, "verde"), (130, "azul"), (160, "roxo"), (180, "vermelho")):
        if h <= lim:
            return n
    return "?"


def _qty_text(img, sc) -> str | None:
    from . import ocr
    big = cv2.resize(img, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC)
    big = cv2.copyMakeBorder(big, 24, 24, 24, 24, cv2.BORDER_REPLICATE)
    txt = "".join(w.text for w in sorted(ocr.read(big), key=lambda w: w.x)).replace(",", "").replace(".", "")
    m = re.search(r"[x×X]\s*(\d{1,7})", txt) or re.search(r"(\d{1,7})", txt)
    return m.group(1) if m else None


def read_qty(frame, cx, t) -> int | None:
    """Quantidade ("×70") no canto inferior direito. 3 leituras (escalas 2/3/4): maioria; sem maioria, a mais longa
    (medido: o OCR mais PERDE um dígito — "×10" -> "×1" — do que inventa)."""
    img = frame[t + 100:t + 142, cx - 48:cx + 68]
    got = [g for g in (_qty_text(img, sc) for sc in (2.0, 3.0, 4.0)) if g]
    if not got:
        return None
    best = max(set(got), key=lambda g: (got.count(g), len(g)))
    return int(best)


def _frame_class(bgr) -> str:
    """Moldura cinza (itens comuns) ou colorida (cartas: verde/laranja/azul = itens diferentes). A cor média medida varia ~60
    entre prints do mesmo item (fundo semitransparente): compara só a CLASSE."""
    h, sat, v = cv2.cvtColor(np.uint8([[bgr]]), cv2.COLOR_BGR2HSV)[0, 0]
    if sat < 70 or v < 60:
        return "cinza"
    return ("vermelho", "laranja", "verde-claro", "verde", "verde", "azul", "azul", "azul", "roxo", "roxo", "rosa", "vermelho")[int(h) // 15]


def _thumb(ic):
    """Miniatura desfocada (sem o canto do número): ignora brilhos e fumaça pequenos."""
    return cv2.resize(cv2.GaussianBlur(ic[5:80, 5:105], (7, 7), 0), (20, 16), interpolation=cv2.INTER_AREA).astype(float)


class Library:
    def __init__(self):
        DIR.mkdir(parents=True, exist_ok=True)
        self.items = json.loads(DB.read_text(encoding="utf-8")) if DB.exists() else []
        self._img = {}

    def img(self, it):
        if it["id"] not in self._img:
            self._img[it["id"]] = cv2.imread(str(DIR / it["arquivo"]))
        return self._img[it["id"]]

    def save(self):
        DB.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")

    def match(self, ic, bd):
        """Mesmo item = mesma FORMA (miniatura cinza desfocada, corr >= 0,97) e mesma COR (diferença média < 7) e mesma
        moldura. Tolerante ao brilho animado (✦) e à fumaça (medido 5/12: duplicatas >= 0,99 / <= 1,4; itens diferentes mais
        parecidos — frascos verde x vermelho — 0,996 / 14,4)."""
        ta = _thumb(ic); ga = ta.mean(axis=2).ravel(); ca = ta.reshape(-1, 3).mean(axis=0)
        best, bs = None, 0.0
        for it in self.items:
            t = self.img(it)
            if t is None or t.shape != ic.shape:
                continue
            if _frame_class(bd) != _frame_class(it.get("moldura", bd)):
                continue
            tb = _thumb(t)
            if np.abs(ca - tb.reshape(-1, 3).mean(axis=0)).sum() >= COLOR_TH:
                continue
            s = float(np.corrcoef(ga, tb.mean(axis=2).ravel())[0, 1])
            if s > bs:
                best, bs = it, s
        return (best, bs) if bs >= SHAPE_TH else (None, bs)

    def learn(self, frame, cx, t):
        ic = icon(frame, cx, t)
        n = len(self.items) + 1
        fc = _frame_class(border(frame, cx, t))
        name = f"Item {n} ({hue_name(ic)})" if fc == "cinza" else f"Carta {n} (moldura {fc})"
        iid = f"drop{n:02d}_{int(time.time())}"
        cv2.imwrite(str(DIR / f"{iid}.png"), ic)
        cv2.imwrite(str(DIR / f"{iid}_tela.png"), tile(frame, cx, t))
        it = {"id": iid, "nome": name, "moldura": border(frame, cx, t), "arquivo": f"{iid}.png", "exibir": f"{iid}_tela.png",
              "provisorio": True}
        self.items.append(it); self.save()
        log.warning("Item NOVO no resultado: '%s' — aprendido (aba Arquivos > Itens de missão aprendidos; nome editável).", name)
        return it

    def read_row(self, frame, row):
        """[(item, qtd)] de uma linha de quadros. Aprende ícones novos."""
        out = []
        for cx, t in row:
            ic = icon(frame, cx, t)
            it, _ = self.match(ic, border(frame, cx, t))
            if it is None:
                it = self.learn(frame, cx, t)
            out.append((it, read_qty(frame, cx, t)))
        return out


def scan(ctx, lib=None, max_drags=6) -> list:
    """Lê a grade inteira: [(item, qtd)]. Rola a grade (arrasto lento DENTRO dela, ~1 linha por vez) enquanto a barra indicar
    mais itens; cada linha nova é encaixada pelo conteúdo (a última linha já lida reaparece no topo). Se a tela sair do Result
    durante a rolagem (arrasto virou toque), para e devolve o que leu."""
    lib = lib or Library()
    f = ctx.snap()
    got_rows = [lib.read_row(f, r) for r in rows(f)]
    sig = lambda r: tuple((it["id"], q) for it, q in r)
    for _ in range(max_drags):
        st = scroll_state(f)
        if not st or st[1] >= 0.98:
            break
        ctx.ptr.drag(1065, 640, 1065, 445, duration=0.9, steps=18); ctx.control.sleep(1.0)
        f = ctx.snap()
        if ctx.screen() != "result" or not has_grid(f):
            log.warning("Itens do resultado: a tela mudou durante a rolagem; fico com %d linhas lidas.", len(got_rows))
            break
        new = [lib.read_row(f, r) for r in rows(f)]
        if not new:
            break
        # encaixe: maior k em que as k últimas linhas lidas == as k primeiras novas
        k = next((k for k in range(min(len(got_rows), len(new)), 0, -1)
                  if [sig(r) for r in got_rows[-k:]] == [sig(r) for r in new[:k]]), 0)
        if k == 0:
            log.warning("Itens do resultado: a rolagem não encaixou com a tela anterior (pulou linhas?): somo as linhas novas; pode faltar alguma.")
        added = new[k:]
        if not added:
            break
        got_rows += added
    return [x for r in got_rows for x in r]
