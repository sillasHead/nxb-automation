"""Limpeza automática de prints/gravações em logs/ (crescem sem parar: chegaram a vários GB).
Apaga imagens/vídeos mais velhos que `dias` e, se ainda passar de `max_mb`, os mais antigos até caber. Só mexe em logs/ e só em
imagens (png/jpg/jpeg/webp/mp4); nunca em .log/.jsonl/.json (histórico e estatísticas) nem em assets/."""
import logging, time
from . import config
from .engine_paths import ROOT

log = logging.getLogger("nxb")
EXTS = {".png", ".jpg", ".jpeg", ".webp", ".mp4"}


def limpar(dias=None, max_mb=None, simular=False) -> tuple[int, int]:
    """Retorna (arquivos apagados, MB liberados). `simular=True` só conta, não apaga."""
    if not config.get("limpeza", "ligada"):
        return 0, 0
    dias = config.get("limpeza", "dias") if dias is None else dias
    max_mb = config.get("limpeza", "max_mb") if max_mb is None else max_mb
    base = ROOT / "logs"
    files = []
    for p in base.rglob("*"):
        try:
            if p.is_file() and p.suffix.lower() in EXTS:
                st = p.stat(); files.append((st.st_mtime, st.st_size, p))
        except OSError:
            pass
    files.sort(key=lambda t: t[0])                      # mais antigos primeiro
    now = time.time(); total = sum(s for _, s, _ in files)
    n = freed = 0
    def rm(s, p):
        nonlocal n, freed, total
        try:
            if not simular: p.unlink()
            n += 1; freed += s; total -= s
        except OSError:
            pass
    keep = []
    for m, s, p in files:
        if dias > 0 and now - m > dias * 86400: rm(s, p)
        else: keep.append((m, s, p))
    for m, s, p in keep:
        if max_mb <= 0 or total <= max_mb * 1048576: break
        rm(s, p)
    if not simular:
        for d in sorted((x for x in base.rglob("*") if x.is_dir()), key=lambda x: -len(x.parts)):   # pastas vazias
            try: d.rmdir()
            except OSError: pass
    if n:
        log.info("Limpeza de logs%s: %d arquivos (%.0f MB). Restam %.0f MB em imagens.", " (simulação)" if simular else "", n, freed / 1048576, total / 1048576)
    return n, round(freed / 1048576)
