"""Menu interativo de fluxos (setas ↑/↓, Enter executa, Esc sai). Cada módulo em flows/ pode definir
TITLE, DESCRIPTION, STEPS (lista do caminho de telas) e STATUS (ex.: "pronto", "em construção")."""
import importlib, msvcrt, os, sys
from .engine_paths import ROOT


def discover():
    sys.path.insert(0, str(ROOT))
    out = []
    for p in sorted((ROOT / "flows").glob("*.py")):
        if p.stem.startswith("_"):
            continue
        try:
            m = importlib.import_module(f"flows.{p.stem}")
        except Exception as e:
            out.append({"id": p.stem, "title": p.stem, "desc": f"(erro ao carregar: {e})", "steps": [], "status": "erro"}); continue
        out.append({"id": p.stem, "title": getattr(m, "TITLE", p.stem), "desc": getattr(m, "DESCRIPTION", ""),
                    "steps": getattr(m, "STEPS", []), "status": getattr(m, "STATUS", "")})
    return out


def render(flows, sel) -> str:
    lines = ["NxB Automation — escolha um fluxo  (↑/↓ navega · Enter executa · Esc sai)", ""]
    for i, f in enumerate(flows):
        mark = "▶" if i == sel else " "
        st = f" [{f['status']}]" if f["status"] else ""
        lines.append(f" {mark} {f['title']}{st}")
    f = flows[sel]
    lines += ["", "─" * 70, f"Fluxo: {f['id']}", f"Descrição: {f['desc']}", "Caminho:"]
    lines.append("   " + "  →  ".join(f["steps"]) if f["steps"] else "   (não definido)")
    lines += ["", "Durante a execução: Ctrl+Alt+P pausa/retoma · Ctrl+Alt+S para"]
    return "\n".join(lines)


def read_key(getch=msvcrt.getwch):
    k = getch()
    if k in ("\x00", "\xe0"):
        return {"H": "up", "P": "down"}.get(getch(), "")
    return {"\r": "enter", "\x1b": "esc", "w": "up", "s": "down"}.get(k, "")


def choose(read=read_key, out=sys.stdout) -> str | None:
    flows = discover()
    if not flows:
        print("Nenhum fluxo em flows/."); return None
    sel = 0
    while True:
        os.system("cls") if out is sys.stdout else None
        out.write(render(flows, sel) + "\n"); out.flush()
        k = read()
        if k == "up": sel = (sel - 1) % len(flows)
        elif k == "down": sel = (sel + 1) % len(flows)
        elif k == "enter": return flows[sel]["id"]
        elif k == "esc": return None
