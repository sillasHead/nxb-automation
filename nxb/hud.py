"""Leitura do cabeçalho do jogo (corações)."""
import re
import cv2
from . import ocr

HEARTS_ROI = (465, 20, 135, 48)


def _hearts_binarized(frame):
    """Texto branco do HUD isolado (binarizado, ampliado, com margem): o OCR separava "26/33" em "26/" + "6/33"."""
    x, y, w, h = HEARTS_ROI
    g = cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
    _, b = cv2.threshold(g, 170, 255, cv2.THRESH_BINARY_INV)
    b = cv2.resize(b, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
    b = cv2.copyMakeBorder(b, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    t = "".join(w.text for w in ocr.read(cv2.cvtColor(b, cv2.COLOR_GRAY2BGR)))
    m = re.search(r"(\d+)\s*/\s*(\d+)", t)
    return (int(m.group(1)), int(m.group(2))) if m else None


def read_hearts(ctx):
    r = _read_hearts(ctx)
    if r[0] is not None:
        ctx.stats["coracoes"] = f"{r[0]}/{r[1]}"   # painel da interface
    return r


def _read_hearts(ctx):
    r = _hearts_binarized(ctx.snap())
    if r and r[0] <= r[1]:
        return r
    words = ocr.read(ctx.frame, HEARTS_ROI, scale=2.5)
    # usa o trecho COM a barra (o OCR às vezes devolve fragmentos repetidos, ex.: "15/33" + "15")
    cands = [w for w in words if "/" in w.text] or words
    t = max(cands, key=lambda w: w.score).text if cands else ""
    if "/" not in t:
        t = "".join(w.text for w in words)
    m = re.search(r"(\d+)\s*/\s*(\d+)", t)
    # valida: corações não passam do máximo (ex.: 30/32 lido como 330 não pode virar saldo)
    if m and int(m.group(1)) <= int(m.group(2)) <= 60:
        return int(m.group(1)), int(m.group(2))
    return (None, None)
