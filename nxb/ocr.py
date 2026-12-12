"""OCR local (RapidOCR/ONNX). Pesado de carregar (~2 s): instanciado sob demanda e reaproveitado.
Usar só onde template matching não serve (mensagens livres, textos desconhecidos); ~1 s por frame completo."""
from dataclasses import dataclass
import re

_engine = None


@dataclass
class Word:
    text: str
    norm: str      # minúsculo, sem espaços/pontuação: o OCR costuma perder espaços
    x: int; y: int; w: int; h: int
    score: float

    @property
    def center(self):
        return self.x + self.w // 2, self.y + self.h // 2


def norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", t.lower())


def read(frame, roi=None, scale: float = 1.0) -> list[Word]:
    """`scale` > 1 amplia a região antes de ler (números pequenos do HUD ficam muito mais confiáveis com 2.5)."""
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    ox = oy = 0
    if roi:
        ox, oy, w, h = roi
        frame = frame[oy:oy + h, ox:ox + w]
    if scale != 1.0:
        import cv2
        frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    # SEM o classificador de rotação: o texto do jogo nunca está de cabeça para baixo, e ele às vezes "girava" números do HUD
    # (12/12: "19990000" lido como "00006661" -> o Ryo Summon recusou a confirmação certa e parou).
    res, _ = _engine(frame, use_cls=False)
    out = []
    for box, text, score in res or []:
        xs = [p[0] / scale for p in box]; ys = [p[1] / scale for p in box]
        out.append(Word(text, norm(text), int(min(xs)) + ox, int(min(ys)) + oy,
                        int(max(xs) - min(xs)), int(max(ys) - min(ys)), float(score)))
    return out
