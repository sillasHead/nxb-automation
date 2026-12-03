"""Reconhecimento dos itens do resultado do Ryo Summon 10x (grade 2x5).

Cada tipo de item é aprendido pelo ÍCONE (formato + cor) e guardado em assets/summon_items/ (items.json + PNG). A quantidade de
cada tipo é FIXA (ex.: Material ×10, Chakra ×5000), então o total = nº de vezes que o ícone saiu × quantidade.
Ícone nunca visto: vira um item novo com nome PROVISÓRIO (quantidade lida por OCR + cor) e o ícone é salvo para revisão; o nome
pode ser trocado à mão em items.json. O OCR da quantidade é só para o nome provisório (sozinho ele é instável: "×1"+"0", "LX")."""
import json, logging, re, time
from pathlib import Path
import cv2
import numpy as np
from .engine_paths import ROOT

log = logging.getLogger("nxb")

DIR = ROOT / "assets" / "summon_items"
DB = DIR / "items.json"
SLOTS_X = (250, 525, 800, 1075, 1350)
SLOTS_Y = (268, 543)
SLOTS = [(x, y) for y in SLOTS_Y for x in SLOTS_X]
# Quantidades possíveis (Taxas de obtenção do Ryo Summon): Gema 1★ ×20, Material nv.2 ×15, nv.3 ×10, nv.4 ×5, nv.5 ×3,
# Chakra ×5000, Ability Points ×500.
QTYS = (5000, 500, 20, 15, 10, 5, 3)
# Formato = NÍVEL (frasco nv.1, pepitas nv.2, pedra nv.3, cristais com base nv.4, cristal nv.5; nv.6 = cristal grande, fora do
# Ryo Summon); COR = família (5 cores: amarelo, azul, verde, vermelho, roxo — confirmado pelo usuário na tela Materials).
KIND = {20: "nv.1", 15: "nv.2", 10: "nv.3", 5: "nv.4", 3: "nv.5",
        5000: "Chakra", 500: "Pontos de habilidade"}
MATCH_TH = 0.90
SHAPE_TH = 0.80   # mesmo formato em outra cor (medido: gemas 0,96; formatos diferentes < 0,5)


def icon(frame, x, y):
    """Ícone sem o rótulo de quantidade (canto inferior direito)."""
    return frame[y - 50:y + 24, x - 50:x + 50]


def tile(frame, x, y):
    """Quadro inteiro do item (moldura + número), igual ao jogo: só para EXIBIR na interface."""
    return frame[y - 60:y + 60, x - 60:x + 60]


def hue(img) -> int | None:
    """Matiz dominante (0-179) dos pixels saturados; None se o ícone é quase sem cor."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    m = (hsv[..., 1] > 90) & (hsv[..., 2] > 90)
    if m.sum() < 120:
        return None
    a = hsv[..., 0][m].astype(float) * (2 * np.pi / 180)      # média CIRCULAR (vermelho fica em 0 e 179)
    return int(round(np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) / 2)) % 180


def color_name(h) -> str:
    if h is None: return "cinza"
    if h < 10 or h >= 165: return "vermelho"
    if h < 40: return "amarelo"
    if h < 85: return "verde"
    if h < 120: return "azul"
    return "roxo"


# Cor -> atributo (ícones do filtro "Atributos" do jogo: 攻 vermelho, 防 amarelo, 技 azul, 支 verde, 万(能) roxo).
FAMILY = {"vermelho": "Ataque", "amarelo": "Defesa", "azul": "Técnica", "verde": "Suporte", "roxo": "Equilíbrio"}


def item_name(kind, h):
    if kind in ("Chakra", "Pontos de habilidade"): return kind
    c = color_name(h)
    return f"{FAMILY.get(c, 'Material ' + c)} {kind}"


def _hue_close(a, b):
    if a is None or b is None: return a is b
    d = abs(a - b); return min(d, 180 - d) <= 7   # gemas têm o MESMO formato (0,96): só a cor as separa


def read_qty(frame, x, y) -> int | None:
    from . import ocr
    for (y0, y1, x0, x1) in ((28, 58, -40, 58), (30, 57, -35, 57)):
        ws = sorted(ocr.read(frame, (x + x0, y + y0, x1 - x0, y1 - y0), scale=3.0), key=lambda w: w.x)
        d = re.sub(r"\D", "", "".join(w.text for w in ws))
        if d and int(d) in QTYS:
            return int(d)
        if len(d) >= 2:                          # "50" de "×500" (zero perdido): o único valor válido que começa assim
            longer = [q for q in QTYS if str(q).startswith(d)]
            if len(longer) == 1:
                return longer[0]
        for k in range(len(d) - 1, 1, -1):       # dígitos repetidos ("×5," "0" "000" -> 50000): maior prefixo válido (>= 2 dígitos)
            if int(d[:k]) in QTYS:
                return int(d[:k])
    return None


def _gray(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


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

    def match(self, ic):
        h = hue(ic); best, bs = None, 0.0
        for it in self.items:
            t = self.img(it)
            if t is None or t.shape != ic.shape: continue
            s = float(cv2.matchTemplate(ic, t, cv2.TM_CCOEFF_NORMED)[0, 0])
            if s > bs and _hue_close(h, it.get("matiz")):
                best, bs = it, s
        return (best, bs) if bs >= MATCH_TH else (None, bs)

    def same_shape(self, ic):
        """Item conhecido com o MESMO FORMATO (cinza, ignora a cor) = mesmo nível em outra família. Mais confiável que o OCR."""
        g = _gray(ic); best, bs = None, 0.0
        for it in self.items:
            t = self.img(it)
            if t is None or t.shape != ic.shape or not it.get("qtd"): continue
            sc = float(cv2.matchTemplate(g, _gray(t), cv2.TM_CCOEFF_NORMED)[0, 0])
            if sc > bs: best, bs = it, sc
        return (best, bs) if bs >= SHAPE_TH else (None, bs)

    def learn(self, frame, x, y):
        ic = icon(frame, x, y); h = hue(ic); q_ocr = read_qty(frame, x, y)
        twin, ts = self.same_shape(ic)
        q = twin["qtd"] if twin else q_ocr
        if twin and q_ocr and q_ocr != q:
            log.warning("Item novo: o formato indica ×%s (igual a '%s', %.2f), o OCR leu ×%s: fico com o formato.", q, twin["nome"], ts, q_ocr)
        kind = KIND.get(q, "nv.?")
        name = item_name(kind, h)
        base, n = name, 2
        while any(it["nome"] == name for it in self.items):
            name = f"{base} ({n})"; n += 1
        iid = f"item{len(self.items) + 1:02d}_{int(time.time())}"
        cv2.imwrite(str(DIR / f"{iid}.png"), ic)
        cv2.imwrite(str(DIR / f"{iid}_tela.png"), tile(frame, x, y))
        it = {"id": iid, "nome": name, "qtd": q or 0, "matiz": h, "arquivo": f"{iid}.png", "exibir": f"{iid}_tela.png",
              "provisorio": True}
        self.items.append(it); self.save()
        log.warning("Item NOVO no summon: '%s' (×%s) — aprendido (aba Arquivos > Itens do summon aprendidos).", name, q or "?")
        log.debug("ícone: %s | nomes: %s", DIR / it["arquivo"], DB)
        return it

    def read_batch(self, frame):
        """[(item, quantidade)] dos 10 espaços. Aprende ícones novos na hora."""
        out = []
        for x, y in SLOTS:
            ic = icon(frame, x, y)
            it, s = self.match(ic)
            if it is None:
                it = self.learn(frame, x, y)
            elif not it.get("exibir"):          # aprendido antes do quadro inteiro existir: guarda agora
                it["exibir"] = f"{it['id']}_tela.png"; cv2.imwrite(str(DIR / it["exibir"]), tile(frame, x, y)); self.save()
            out.append((it, it["qtd"]))
        return out
