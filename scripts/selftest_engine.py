"""Autoteste do motor (descartável): alterna as abas da tela Notice e confirma por mudança de imagem."""
import sys, threading, time, psutil
sys.path.insert(0, ".")
from nxb.engine import Flow, run_flow, Ctx
from nxb.vision import changed
TABS = (800, 104), (479, 104)   # Bugs, Updates (coordenadas canônicas 1600x900)
ROI = (0, 150, 1600, 750)

class SelfTest(Flow):
    name = "selftest"; start = "bugs"
    def state_bugs(self, ctx):
        before = ctx.snap().copy()
        assert ctx.click_and_confirm(*TABS[0], lambda c: changed(before, c.snap(), ROI)), "sem mudança"
        ctx.stats.inc("ok"); return "updates"
    def state_updates(self, ctx):
        before = ctx.snap().copy()
        assert ctx.click_and_confirm(*TABS[1], lambda c: changed(before, c.snap(), ROI)), "sem mudança"
        ctx.stats.inc("ok"); ctx.stats.inc("cycles")
        ctx.control.sleep(1.0)
        return "bugs" if ctx.stats["cycles"] < 10 else None

if __name__ == "__main__":
    p = psutil.Process(); p.cpu_percent(None)
    import nxb.engine as e
    rc = run_flow(SelfTest(), hotkeys=False)
    print("exit", rc, "cpu%", p.cpu_percent(None), "rss MB", p.memory_info().rss // 2**20)
