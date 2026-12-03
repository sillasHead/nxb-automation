"""Auditoria de templates: protege contra imagens/textos parecidos em telas diferentes.
Corpus: assets/frames/<esperado>__<descricao>.png (frame inteiro; <esperado> = nome da tela ou 'none' = nenhuma tela conhecida).
Verifica (1) identify() devolve o esperado; (2) nenhuma OUTRA tela casa o frame; (3) âncoras de uma tela quase casando em frames de outras
(score >= limiar - 0.08), que é o risco de falso positivo. Rode após criar/alterar qualquer template: `python -m nxb audit`."""
from pathlib import Path
import cv2
from .engine_paths import ROOT
from . import CANON_W, CANON_H
from .screens import SCREENS, SYSTEM_SCREENS, identify, _hits, find, _POPUPS, SUBSCREENS

FRAMES = ROOT / "assets" / "frames"


def load_corpus():
    out = []
    for p in sorted(FRAMES.glob("*.png")):
        exp = p.stem.split("__")[0]
        im = cv2.imread(str(p))
        if im is None: continue
        if im.shape[:2] != (CANON_H, CANON_W):
            im = cv2.resize(im, (CANON_W, CANON_H), interpolation=cv2.INTER_AREA)
        out.append((p.name, exp, im))
    return out


def main() -> int:
    corpus = load_corpus()
    if not corpus:
        print(f"Corpus vazio em {FRAMES}. Salve frames com: python -m nxb frame <tela>__<descricao>"); return 1
    allscr = {**SCREENS, **SYSTEM_SCREENS}
    problems = 0
    for name, exp, im in corpus:
        got = identify(im)
        matching = [s.name for s in allscr.values() if _hits(s, im) >= (s.min_match or len(s.anchors))]
        exp_n = None if exp == "none" else exp
        ok = (got == exp_n) and all(m == exp for m in matching) if exp_n else not matching
        if exp in SYSTEM_SCREENS: ok = matching == [exp]
        if exp in _POPUPS and got == exp: ok = True
        if exp in SUBSCREENS and got == exp and set(matching) <= {exp, SUBSCREENS[exp]}: ok = True   # tela específica + genérica     # popup por cima: a tela de fundo também casa, mas o popup tem prioridade
        print(("[ OK ] " if ok else "[FAIL] ") + f"{name}: esperado={exp} identify={got} casam={matching}")
        problems += not ok
    print("\n-- telas que QUASE casam em frames de OUTRAS telas (risco de falso positivo) --")
    risky = 0
    for s_ in allscr.values():
        need = s_.min_match or len(s_.anchors)
        for name, exp, im in corpus:
            if exp == s_.name or exp in _POPUPS or SUBSCREENS.get(exp) == s_.name: continue
            scores = [(t, (find(im, t, th - 0.08, roi) or type("m", (), {"score": 0})).score, th) for t, roi, th in s_.anchors]
            near = [(t, sc) for t, sc, th in scores if sc >= th - 0.08]
            if len(near) >= need:   # a tela inteira quase casa (se casar de fato, já aparece como FAIL acima)
                print(f"[RISCO] '{s_.name}' quase casa em {name}: " + ", ".join(f"{t}={sc:.2f}" for t, sc in near)); risky += 1
    if not risky: print("nenhuma")
    print(f"\nResumo: {len(corpus)} frames, {problems} divergências, {risky} âncoras de risco.")
    return 1 if problems or risky else 0
