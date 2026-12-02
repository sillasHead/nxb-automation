"""Reconhecimento por template matching (OpenCV). Templates em assets/templates/<nome>.png, capturados em 1600x900.
Todas as buscas aceitam ROI (x, y, w, h) em coordenadas canônicas, o que é mais rápido e mais seguro."""
from dataclasses import dataclass
from pathlib import Path
import cv2, numpy as np

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "assets" / "templates"
_cache: dict[str, np.ndarray] = {}


@dataclass
class Match:
    x: int; y: int; w: int; h: int; score: float

    @property
    def center(self):
        return self.x + self.w // 2, self.y + self.h // 2


def load_template(name: str) -> np.ndarray:
    if name not in _cache:
        img = cv2.imread(str(TEMPLATE_DIR / f"{name}.png"), cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(f"Template '{name}' não existe em {TEMPLATE_DIR}")
        _cache[name] = img
    return _cache[name]


def find(frame: np.ndarray, template: str | np.ndarray, threshold: float = 0.9, roi=None) -> Match | None:
    tpl = load_template(template) if isinstance(template, str) else template
    ox, oy = 0, 0
    if roi:
        ox, oy, rw, rh = roi
        frame = frame[oy:oy + rh, ox:ox + rw]
    if frame.shape[0] < tpl.shape[0] or frame.shape[1] < tpl.shape[1]:
        return None
    res = cv2.matchTemplate(frame, tpl, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(res)
    if score < threshold:
        return None
    return Match(loc[0] + ox, loc[1] + oy, tpl.shape[1], tpl.shape[0], float(score))


def crop(frame: np.ndarray, roi) -> np.ndarray:
    x, y, w, h = roi
    return frame[y:y + h, x:x + w]


def changed(a: np.ndarray, b: np.ndarray, roi=None, thresh: float = 3.0) -> bool:
    """True se a diferença média absoluta entre dois frames (ou ROI) supera `thresh`."""
    if roi:
        a, b = crop(a, roi), crop(b, roi)
    return float(cv2.absdiff(a, b).mean()) > thresh


def find_any(frame, name: str, threshold: float = 0.9, roi=None) -> Match | None:
    """Procura o template em qualquer idioma: `assets/templates/<name>.png` (inglês/sem texto) e `assets/templates/pt/<name>.png`."""
    best = None
    for n in (name, f"pt/{name}"):
        if not (TEMPLATE_DIR / f"{n}.png").exists():
            continue
        m = find(frame, n, threshold, roi)
        if m and (best is None or m.score > best.score):
            best = m
    return best
