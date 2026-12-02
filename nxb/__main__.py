"""CLI: python -m nxb <gui|menu|doctor|snap|click|template|run> ..."""
import argparse, importlib, sys, time
from datetime import datetime
import cv2, psutil
from . import CANON_W, CANON_H
from .capture import Capture
from .engine import ROOT, Ctx, run_flow, setup_logging
from .control import Control
from .inputs import Pointer
from .vision import TEMPLATE_DIR, crop
from .window import find_window


def cmd_doctor(_):
    ok = True
    def line(good, msg):
        nonlocal ok; ok &= good; print(("[ OK ] " if good else "[FAIL] ") + msg)
    conf = open(r"C:\ProgramData\BlueStacks_nxt\bluestacks.conf", encoding="utf-8", errors="ignore").read()
    line('bst.enable_adb_access="0"' in conf, "ADB desativado no BlueStacks")
    w = find_window(); line(True, f"Janela: top={w.top:#x} input={w.input:#x} render={w.render:#x}")
    cw, ch = w.client_size()
    cap = Capture(w); f = cap.grab()
    line(True, f"Área de render {cw}x{ch}; Android em {w.content} (faixas pretas descontadas)")
    line(f.shape == (CANON_H, CANON_W, 3) and f.std() > 5, f"Captura normalizada {f.shape[1]}x{f.shape[0]}, desvio={f.std():.1f} (não-preto)")
    p = psutil.Process(); p.cpu_percent(None); t = time.perf_counter(); n = 40
    for _ in range(n): cap.grab()
    dt = (time.perf_counter() - t) / n
    line(dt < 0.1, f"Captura: {dt*1000:.0f} ms/frame; CPU do processo durante a medição: {p.cpu_percent(None):.0f}% de 1 núcleo")
    cap.close(); print("\nTudo certo." if ok else "\nHá problemas acima."); return 0 if ok else 1


def cmd_snap(a):
    w = find_window(); cap = Capture(w); f = cap.grab(); cap.close()
    if a.roi: f = crop(f, a.roi)
    out = a.out or str(ROOT / "logs" / f"snap_{datetime.now():%H%M%S}.png")
    cv2.imwrite(out, f); print(out)


def cmd_template(a):
    """Recorta uma região do frame atual e salva como template: python -m nxb template nome x y w h"""
    w = find_window(); cap = Capture(w); f = cap.grab(); cap.close()
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    out = TEMPLATE_DIR / f"{a.name}.png"; cv2.imwrite(str(out), crop(f, a.roi)); print(out)


def cmd_click(a):
    Pointer(find_window()).click(a.x, a.y); print("clique enviado")


def cmd_record(a):
    """Grava frames reduzidos a cada --every s (sem custo de tokens) e gera uma folha de contato para eu revisar depois."""
    import numpy as np
    w = find_window(); cap = Capture(w); ctl = Control(True)
    out = ROOT / "logs" / f"rec_{datetime.now():%H%M%S}"; out.mkdir(parents=True)
    t0 = time.time(); frames = []; prev = None
    print(f"Gravando em {out} a cada {a.every}s por até {a.max}s. Ctrl+Alt+S para encerrar.")
    while time.time() - t0 < a.max and not ctl.stop_ev.is_set():
        f = cap.grab(); small = cv2.resize(f, (480, 270)); el = int(time.time() - t0)
        diff = 0.0 if prev is None else float(cv2.absdiff(small, prev).mean()); prev = small
        cv2.putText(small, f"{el}s d={diff:.1f}", (6, 262), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        cv2.imwrite(str(out / f"{el:05d}.jpg"), small); frames.append(small)
        ctl.stop_ev.wait(a.every)
    cols = 4; pad = (-len(frames)) % cols
    frames += [np.zeros_like(frames[0])] * pad
    rows = [cv2.hconcat(frames[i:i + cols]) for i in range(0, len(frames), cols)]
    sheets = [cv2.vconcat(rows[i:i + 4]) for i in range(0, len(rows), 4)]  # 16 frames por folha
    for i, sh in enumerate(sheets): cv2.imwrite(str(out / f"sheet_{i}.jpg"), sh)
    print(f"{len(frames) - pad} frames; folhas: {len(sheets)} em {out}"); cap.close()


def cmd_frame(a):
    """Salva o frame atual como referência do corpus de auditoria: python -m nxb frame <tela>__<descricao>"""
    from .audit import FRAMES
    w = find_window(); cap = Capture(w); f = cap.grab(); cap.close()
    FRAMES.mkdir(parents=True, exist_ok=True); out = FRAMES / f"{a.name}.png"; cv2.imwrite(str(out), f); print(out)


def cmd_audit(_):
    from .audit import main as audit_main
    return audit_main()


def cmd_menu(_):
    from .menu import choose
    fid = choose()
    if not fid:
        return 0
    class A: pass
    a = A(); a.flow = fid; a.allow_premium = False
    return cmd_run(a)


def cmd_gui(_):
    from .gui import main as gui_main
    return gui_main()


def cmd_run(a):
    sys.path.insert(0, str(ROOT))
    mod = importlib.import_module(f"flows.{a.flow}")
    return run_flow(mod.Flow(), premium=a.allow_premium)


def main():
    if sys.stdout: sys.stdout.reconfigure(encoding="utf-8")   # sem console (pythonw/NxB.bat) não há stdout
    ap = argparse.ArgumentParser(prog="nxb"); sub = ap.add_subparsers()
    sub.add_parser("menu").set_defaults(fn=cmd_menu)
    sub.add_parser("gui").set_defaults(fn=cmd_gui)
    sub.add_parser("doctor").set_defaults(fn=cmd_doctor)
    s = sub.add_parser("snap"); s.add_argument("--out"); s.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "W", "H")); s.set_defaults(fn=cmd_snap)
    s = sub.add_parser("template"); s.add_argument("name"); s.add_argument("roi", type=int, nargs=4, metavar=("X", "Y", "W", "H")); s.set_defaults(fn=cmd_template)
    s = sub.add_parser("click"); s.add_argument("x", type=float); s.add_argument("y", type=float); s.set_defaults(fn=cmd_click)
    s = sub.add_parser("record"); s.add_argument("--every", type=float, default=5); s.add_argument("--max", type=float, default=300); s.set_defaults(fn=cmd_record)
    s = sub.add_parser("frame"); s.add_argument("name"); s.set_defaults(fn=cmd_frame)
    sub.add_parser("audit").set_defaults(fn=cmd_audit)
    s = sub.add_parser("run"); s.add_argument("flow"); s.add_argument("--allow-premium", action="store_true"); s.set_defaults(fn=cmd_run)
    a = ap.parse_args()
    sys.exit((a.fn if hasattr(a, "fn") else cmd_menu)(a) or 0)   # sem argumentos: menu


main()
