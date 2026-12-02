"""Interface gráfica (Tkinter, sem dependências novas). Abra por NxB.bat (ou `python -m nxb gui`).

A janela só OBSERVA e COMANDA: o farm roda num processo separado (`python -m nxb run <fluxo>`), então fechar/travar a janela
não afeta o farm, e um farm iniciado pelo terminal também aparece aqui.
- Status ao vivo: logs/run_state.json (o farm grava a cada 2 s).  - Log: logs/nxb.log (lido incrementalmente).
- Pausar/Parar: grava "pause" / "resume" / "stop" em logs/control_cmd.txt (lido pelo farm; ver nxb/control.py).
- Configurações: gravadas em config.local.toml (desta máquina, fora do GitHub). O farm relê a cada rodada."""
import json, os, subprocess, sys, time, tomllib
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText
import psutil
from .engine_paths import ROOT

LOGS = ROOT / "logs"
STATE = LOGS / "run_state.json"
CMD_FILE = LOGS / "control_cmd.txt"
LOG_FILE = LOGS / "nxb.log"
LOCAL = ROOT / "config.local.toml"
GUI_PREFS = LOGS / "gui.json"

STATE_PT = {"identify": "reconhecendo a tela", "boot": "abrindo o jogo", "to_roundup": "indo à Roundup Mission",
            "stage": "escolhendo o estágio", "squad": "seleção de squad", "squad_back": "voltando à lista",
            "wait_battle_start": "carregando a batalha", "battle": "em batalha", "after_battle": "fim da batalha",
            "result": "tela de resultado", "no_hearts": "sem corações (esperando)", "restore_lp": "coletando LP armazenado",
            "server_error": "erro do servidor (503)", "close_verification": "verificação pendente", "level_up": "subiu de nível",
            "fame": "tela de fama", "wait_transition": "transição de tela", "home_settle": "tela inicial", "title": "tela de título"}

# Configurações principais: (rótulo, seção, chave, tipo, extra). Seção "perfil" = perfil do personagem ativo.
SETTINGS = [
    ("Corações", None, None, "header", None),
    ("Quando os corações acabarem, esperar recuperar (senão, encerra)", "farm", "esperar_coracoes", bool, None),
    ("Aceitar o LP armazenado da Coleta de recursos (grátis)", "farm", "aceitar_lp_armazenado", bool, None),
    ("Batalha", None, None, "header", None),
    ("Usar a skill de velocidade no início da batalha", "perfil", "usar_skill_inicio", bool, None),
    ("Botão dessa skill", "perfil", "skill_inicio_botao", "choice", ("alta", "meio", "baixa")),
    ("Segurança", None, None, "header", None),
    ("Parar depois de N derrotas seguidas", "derrotas", "max_derrotas_seguidas", int, (1, 20)),
    ("Pausar sozinho quando eu mexer no BlueStacks", "uso_humano", "pausar_se_eu_mexer", bool, None),
    ("Pode fechar e reabrir o jogo para se recuperar de erros", "erros", "permitir_reiniciar_jogo", bool, None),
    ("Bipe quando parar por algo que precisa de mim", "aviso", "bipe_ao_parar", bool, None),
    ("Farm alternado (Shura EX + Estágio 4)", None, None, "header", None),
    ("Estoque de LP para passar ao Estágio 4 (máx. 130)", "fluxo.farm_alternado", "estoque_alto", int, (20, 130)),
    ("Estoque de LP para voltar ao Shura EX", "fluxo.farm_alternado", "estoque_baixo", int, (0, 125)),
    ("Conferir a Coleta a cada N rodadas", "fluxo.farm_alternado", "checar_coleta_a_cada", int, (1, 50)),
]


# ---------------------------------------------------------------- config.local.toml
def _toml_val(v):
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, (int, float)): return repr(v)
    if isinstance(v, str): return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (list, tuple)): return "[" + ", ".join(_toml_val(x) for x in v) + "]"
    raise TypeError(f"valor não suportado: {v!r}")


def dump_toml(d: dict) -> str:
    out = ["# Configuração DESTA máquina (fora do GitHub): sobrescreve o config.toml.",
           "# Gravado pela interface (NxB.bat). Pode editar à mão, mas comentários se perdem quando a interface salvar."]
    def table(prefix, t):
        scal = {k: v for k, v in t.items() if not isinstance(v, dict)}
        if scal:
            out.append(f"\n[{prefix}]")
            out.extend(f"{k} = {_toml_val(v)}" for k, v in scal.items())
        for k, v in t.items():
            if isinstance(v, dict): table(f"{prefix}.{k}", v)
    for k, v in d.items():
        if not isinstance(v, dict): out.insert(2, f"{k} = {_toml_val(v)}")
    for k, v in d.items():
        if isinstance(v, dict): table(k, v)
    return "\n".join(out) + "\n"


def read_local() -> dict:
    if not LOCAL.exists(): return {}
    return tomllib.loads(LOCAL.read_text(encoding="utf-8"))   # erro de sintaxe sobe: não sobrescrevemos um arquivo que não entendemos


def _path(sec: str, d: dict, perfil: str, create=False):
    keys = ["perfil", perfil] if sec == "perfil" else sec.split(".")
    for k in keys:
        if k not in d:
            if not create: return None
            d[k] = {}
        d = d[k]
    return d


def effective(cfg: dict, sec: str, key: str):
    perfil = cfg.get("farm", {}).get("perfil")
    if sec == "perfil":
        v = cfg.get("perfil", {}).get(perfil, {}).get(key)
        return v if v is not None else cfg.get("farm", {}).get(key)
    t = _path(sec, cfg, perfil)
    v = t.get(key) if t else None
    if v is None and sec.startswith("fluxo."): v = cfg.get("farm", {}).get(key)
    return v


def save_local(changes: list[tuple[str, str, object]]):
    """changes: (seção, chave, valor). Mantém o resto do config.local.toml."""
    from . import config
    d = read_local()
    perfil = config._load().get("farm", {}).get("perfil")
    for sec, key, val in changes:
        _path(sec, d, perfil, create=True)[key] = val
    LOCAL.write_text(dump_toml(d), encoding="utf-8")


# ---------------------------------------------------------------- processo do farm
def python_exe() -> str:
    p = ROOT / ".venv" / "Scripts" / "python.exe"
    if p.exists(): return str(p)
    exe = sys.executable
    return exe[:-len("pythonw.exe")] + "python.exe" if exe.lower().endswith("pythonw.exe") else exe


def farm_alive(pid) -> bool:
    if not pid or not psutil.pid_exists(pid): return False
    try:
        cmd = " ".join(psutil.Process(pid).cmdline())
    except psutil.Error:
        return False
    return "nxb" in cmd and " gui" not in cmd      # farm pela interface, pelo run.bat ou pelo menu do terminal


def read_state() -> dict | None:
    for _ in range(3):
        try: return json.loads(STATE.read_text(encoding="utf-8"))
        except FileNotFoundError: return None
        except (OSError, ValueError): time.sleep(0.05)
    return None


def send(cmd: str):
    LOGS.mkdir(exist_ok=True)
    CMD_FILE.write_text(cmd, encoding="utf-8")


def fmt_int(n):
    return f"{n:,}".replace(",", ".") if isinstance(n, int) else "—"


def fmt_dur(s):
    s = int(s); h, m = divmod(s // 60, 60)
    return f"{h}h{m:02d}" if h else f"{m} min {s % 60:02d} s"


# ---------------------------------------------------------------- janela
class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.proc = None          # farm iniciado por esta janela
        self.stop_asked = None    # quando pedimos para parar (para oferecer o "forçar")
        self.log_pos = None
        self.flows = self._discover()
        self.prefs = self._load_prefs()
        root.title("NxB Automation")
        root.geometry("1060x720"); root.minsize(900, 600)
        style = ttk.Style()
        style.configure("TButton", padding=(10, 6))
        style.configure("Big.TButton", font=("Segoe UI", 11, "bold"), padding=(14, 8))
        style.configure("H.TLabel", font=("Segoe UI", 11, "bold"))
        style.configure("Small.TLabel", foreground="#666")
        nb = ttk.Notebook(root); nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.tab_farm = ttk.Frame(nb, padding=8); nb.add(self.tab_farm, text="  Farm  ")
        self.tab_cfg = ttk.Frame(nb, padding=12); nb.add(self.tab_cfg, text="  Configurações  ")
        self._build_farm(); self._build_cfg()
        self._load_log_tail()
        self.tick()

    # ------------------------------------------------------------ dados
    def _discover(self):
        from .menu import discover
        fl = discover()
        order = {"farm_alternado": 0, "roundup_shura_ex": 1, "roundup_estagio4": 2, "repetir_selecionado": 3, "start": 9}
        return sorted(fl, key=lambda f: order.get(f["id"], 5))

    def _load_prefs(self):
        try: return json.loads(GUI_PREFS.read_text(encoding="utf-8"))
        except Exception: return {}

    def _save_prefs(self):
        try: LOGS.mkdir(exist_ok=True); GUI_PREFS.write_text(json.dumps(self.prefs), encoding="utf-8")
        except OSError: pass

    def selected(self):
        sel = self.lst.curselection()
        return self.flows[sel[0]] if sel else None

    # ------------------------------------------------------------ aba Farm
    def _build_farm(self):
        t = self.tab_farm
        t.columnconfigure(1, weight=1); t.rowconfigure(0, weight=1)
        left = ttk.Frame(t, width=330); left.grid(row=0, column=0, sticky="nsw", padx=(0, 10))
        ttk.Label(left, text="Fluxo", style="H.TLabel").pack(anchor="w")
        self.lst = tk.Listbox(left, height=len(self.flows), width=52, exportselection=False, font=("Segoe UI", 10), activestyle="none")
        for f in self.flows:
            self.lst.insert("end", f["title"] + (f"  [{f['status']}]" if f["status"] else ""))
        self.lst.pack(fill="x", pady=(2, 6))
        self.lst.bind("<<ListboxSelect>>", lambda e: self._on_flow())
        self.desc = ttk.Label(left, wraplength=380, justify="left"); self.desc.pack(anchor="w")
        self.steps = ttk.Label(left, wraplength=380, justify="left", style="Small.TLabel"); self.steps.pack(anchor="w", pady=(4, 8))
        r = ttk.Frame(left); r.pack(anchor="w", pady=4)
        ttk.Label(r, text="Rodadas:").pack(side="left")
        self.rounds = tk.StringVar()
        self.spin = ttk.Spinbox(r, from_=0, to=9999, width=6, textvariable=self.rounds); self.spin.pack(side="left", padx=6)
        ttk.Label(r, text="(0 = sem limite)", style="Small.TLabel").pack(side="left")
        b = ttk.Frame(left); b.pack(anchor="w", pady=(8, 4))
        self.btn_start = ttk.Button(b, text="▶  Iniciar", style="Big.TButton", command=self.start); self.btn_start.pack(side="left")
        self.btn_pause = ttk.Button(b, text="⏸  Pausar", command=self.pause); self.btn_pause.pack(side="left", padx=6)
        self.btn_stop = ttk.Button(b, text="■  Parar", command=self.stop); self.btn_stop.pack(side="left")
        ttk.Label(left, text="Atalhos (funcionam até com esta janela fechada):\nCtrl+Alt+P pausa/retoma · Ctrl+Alt+S para",
                  style="Small.TLabel", justify="left").pack(anchor="w", pady=(4, 12))
        ttk.Label(left, text="Arquivos", style="H.TLabel").pack(anchor="w")
        for txt, target in (("Pasta de logs", LOGS), ("Prints de falhas", LOGS / "failures"),
                            ("Telas a ensinar", LOGS / "telas_a_ensinar.txt"), ("Prints de derrotas", LOGS / "derrotas")):
            ttk.Button(left, text=txt, command=lambda p=target: self._open(p)).pack(anchor="w", fill="x", pady=1)

        right = ttk.Frame(t); right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1); right.rowconfigure(2, weight=1)
        self.banner = tk.Label(right, text="", font=("Segoe UI", 13, "bold"), anchor="w", padx=12, pady=8, fg="white", bg="#777")
        self.banner.grid(row=0, column=0, sticky="ew")
        grid = ttk.Frame(right, padding=(4, 8)); grid.grid(row=1, column=0, sticky="ew")
        self.fields = {}
        names = [("flow", "Fluxo"), ("state", "Etapa"), ("time", "Tempo"), ("rounds", "Rodadas"), ("wl", "Vitórias / derrotas"),
                 ("hearts", "Corações"), ("mode", "Modo"), ("stock", "Estoque de LP"), ("drop", "Item obtido"),
                 ("rate", "Item por hora"), ("unstick", "Destravamentos"), ("errors", "Erros recuperados")]
        for i, (k, lbl) in enumerate(names):
            r_, c_ = divmod(i, 3)
            cell = ttk.Frame(grid); cell.grid(row=r_, column=c_, sticky="w", padx=(0, 24), pady=3)
            ttk.Label(cell, text=lbl, style="Small.TLabel").pack(anchor="w")
            v = ttk.Label(cell, text="—", font=("Segoe UI", 11, "bold")); v.pack(anchor="w"); self.fields[k] = v
        for c in range(3): grid.columnconfigure(c, weight=1)
        lf = ttk.Frame(right); lf.grid(row=2, column=0, sticky="nsew")
        lf.columnconfigure(0, weight=1); lf.rowconfigure(1, weight=1)
        top = ttk.Frame(lf); top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="Log", style="H.TLabel").pack(side="left")
        self.only_warn = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="só avisos e erros", variable=self.only_warn, command=self._reload_log).pack(side="right")
        self.log = ScrolledText(lf, height=14, font=("Consolas", 9), wrap="none", state="disabled")
        self.log.grid(row=1, column=0, sticky="nsew")
        self.log.tag_configure("warn", foreground="#b26a00"); self.log.tag_configure("err", foreground="#c62828")
        self.log.tag_configure("good", foreground="#2e7d32")

        last = self.prefs.get("flow")
        idx = next((i for i, f in enumerate(self.flows) if f["id"] == last), 0)
        self.lst.selection_set(idx); self._on_flow()

    def _on_flow(self):
        f = self.selected()
        if not f: return
        self.desc.config(text=f["desc"])
        self.steps.config(text=("Caminho: " + " → ".join(f["steps"])) if f["steps"] else "")
        from . import config
        cfg = config._load()
        if f["id"] == "start":
            self.rounds.set(""); self.spin.state(["disabled"])
        else:
            self.spin.state(["!disabled"])
            v = cfg.get("fluxo", {}).get(f["id"], {}).get("rodadas", cfg.get("farm", {}).get("rodadas", 0))
            self.rounds.set(str(v))
        self.prefs["flow"] = f["id"]; self._save_prefs()

    def _open(self, p):
        if not p.exists():
            if p.suffix: messagebox.showinfo("NxB", f"Ainda não existe: {p.name}"); return
            p.mkdir(parents=True, exist_ok=True)
        os.startfile(p)

    # ------------------------------------------------------------ comandos
    def running_state(self):
        st = read_state()
        alive = bool(st) and not st.get("clean_exit") and farm_alive(st.get("pid"))
        starting = self.proc is not None and self.proc.poll() is None and not alive
        return st, alive, starting

    def start(self):
        f = self.selected()
        if not f: return
        st, alive, starting = self.running_state()
        if alive or starting:
            messagebox.showinfo("NxB", "Já existe um farm rodando. Pare-o antes de iniciar outro."); return
        if f["id"] != "start":
            try: n = int(self.rounds.get())
            except ValueError:
                messagebox.showerror("NxB", "Rodadas precisa ser um número (0 = sem limite)."); return
            if n < 0: messagebox.showerror("NxB", "Rodadas não pode ser negativo."); return
            from . import config
            try:
                if n != config._load().get("fluxo", {}).get(f["id"], {}).get("rodadas", config.flow_get(f["id"], "rodadas", 0)):
                    save_local([(f"fluxo.{f['id']}", "rodadas", n)])
            except Exception as e:
                messagebox.showerror("NxB", f"Não consegui gravar o config.local.toml ({e}). Corrija o arquivo ou apague-o."); return
        LOGS.mkdir(exist_ok=True)
        try: CMD_FILE.unlink()
        except OSError: pass
        out = open(LOGS / "farm_console.log", "w", encoding="utf-8")
        # Processo INDEPENDENTE da janela: sem console, em outro grupo e fora do "job" da janela (se a janela for encerrada à força,
        # por exemplo pelo Gerenciador de Tarefas, o farm continua). Se o job não permitir sair dele, inicia sem isso.
        args = dict(cwd=str(ROOT), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        base = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            self.proc = subprocess.Popen([python_exe(), "-m", "nxb", "run", f["id"]], creationflags=base | 0x01000000, **args)  # BREAKAWAY_FROM_JOB
        except OSError:
            self.proc = subprocess.Popen([python_exe(), "-m", "nxb", "run", f["id"]], creationflags=base, **args)
        out.close()
        self.started_at = time.time(); self.stop_asked = None; self._shown_console = False
        self._append(f"--- Iniciando '{f['title']}' ---\n", "good")

    def pause(self):
        st, alive, _ = self.running_state()
        if not alive: return
        send("resume" if st.get("paused") else "pause")

    def stop(self):
        st, alive, starting = self.running_state()
        if not (alive or starting): return
        send("stop"); self.stop_asked = self.stop_asked or time.time()
        self._append("--- Parada pedida: o farm termina a ação atual e para ---\n", "warn")

    def _force_stop(self, pid):
        if not messagebox.askyesno("NxB", "O farm não respondeu ao pedido de parar em 30 s.\nForçar o encerramento do processo?"):
            self.stop_asked = time.time(); return
        try: psutil.Process(pid).kill()
        except psutil.Error: pass
        self.stop_asked = None

    # ------------------------------------------------------------ atualização periódica
    def tick(self):
        try:
            self._refresh()
            self._poll_log()
        except Exception as e:   # a janela nunca pode morrer por um erro de leitura
            self.banner.config(text=f"Erro na interface: {e}", bg="#c62828")
        self.root.after(1000, self.tick)

    def _refresh(self):
        st, alive, starting = self.running_state()
        f = self.fields
        if starting:
            self._banner("Iniciando…", "#1565c0")
            if self.proc and time.time() - self.started_at > 60:
                self._banner("O farm demorou a iniciar: veja o log", "#b26a00")
        elif alive:
            if st.get("paused"): self._banner("⏸  PAUSADO", "#b26a00")
            elif self.stop_asked: self._banner("Parando…", "#b26a00")
            else: self._banner("▶  RODANDO", "#2e7d32")
            if self.stop_asked and time.time() - self.stop_asked > 30:
                self._force_stop(st.get("pid"))
        elif self.proc is not None and self.proc.returncode not in (None, 0) and not self._ran_since_start(st):
            self.stop_asked = None
            rc = self.proc.returncode
            self._banner("⚠  Já existe outro farm rodando (no terminal?): feche-o primeiro" if rc == 4 else
                         f"⚠  O farm não iniciou (código {rc}): veja o log abaixo", "#c62828")
            if not getattr(self, "_shown_console", False):   # erro antes do log existir (ex.: importação): mostra o console
                self._shown_console = True
                try: self._append((LOGS / "farm_console.log").read_text(encoding="utf-8", errors="replace")[-2000:] + "\n", "err")
                except OSError: pass
        elif st:
            self.stop_asked = None
            if not st.get("clean_exit"):
                self._banner("Parado (a última execução terminou de forma inesperada)", "#c62828")
            elif st.get("exit_code", 0) == 0:
                self._banner(f"■  Parado — última execução: {st.get('reason', '')}", "#616161")
            else:
                self._banner(f"⚠  PRECISA DE VOCÊ: {st.get('reason', '')}", "#c62828")
        else:
            self._banner("Parado", "#616161")
        self.btn_start.state(["disabled"] if alive or starting else ["!disabled"])
        self.btn_pause.state(["!disabled"] if alive else ["disabled"])
        self.btn_stop.state(["!disabled"] if alive or starting else ["disabled"])
        self.btn_pause.config(text="▶  Retomar" if alive and st.get("paused") else "⏸  Pausar")
        self.root.title(("⚠ " if st and st.get("exit_code") not in (None, 0) and not alive else "") + "NxB Automation")
        if not st: return
        s = st.get("stats", {})
        title = next((x["title"] for x in self.flows if x["id"] == st.get("flow")), st.get("flow"))
        f["flow"].config(text=title if len(title) < 40 else title[:38] + "…")
        f["state"].config(text=STATE_PT.get(st.get("state"), st.get("state") or "—") if alive else "—")
        try:
            t0 = datetime.fromisoformat(st["started"]); t1 = datetime.now() if alive else datetime.fromisoformat(st["updated"])
            secs = (t1 - t0).total_seconds()
        except Exception:
            secs = 0
        f["time"].config(text=fmt_dur(secs) if secs else "—")
        from . import config
        config.reload_if_changed()
        mx = config.flow_get(st.get("flow"), "rodadas", 0) if alive else 0
        n = s.get("rounds_started", 0)
        f["rounds"].config(text=f"{n} de {mx}" if mx else str(n))
        w, l = s.get("wins", 0), s.get("losses", 0)
        f["wl"].config(text=f"{w} / {l}" + (f"  ({100 * w // (w + l)}%)" if w + l else ""))
        f["hearts"].config(text=s.get("coracoes", "—"))
        f["mode"].config(text=s.get("modo", "—"))
        f["stock"].config(text=str(s.get("estoque_ultimo", "—")))
        drop = s.get("drop_total")
        f["drop"].config(text=("x" + fmt_int(drop)) if drop else "—")
        f["rate"].config(text=("x" + fmt_int(int(drop * 3600 / secs))) if drop and secs > 300 else "—")
        f["unstick"].config(text=str(s.get("unstick", 0)))
        f["errors"].config(text=str(s.get("errors", 0)))

    def _ran_since_start(self, st):
        try: return bool(st) and datetime.fromisoformat(st["started"]).timestamp() >= self.started_at - 2
        except Exception: return False

    def _banner(self, text, color):
        if self.banner.cget("text") != text or self.banner.cget("bg") != color:
            self.banner.config(text=text, bg=color)

    # ------------------------------------------------------------ log
    def _tag(self, line):
        if " ERROR " in line or "CRITICAL" in line: return "err"
        if " WARNING " in line: return "warn"
        if "Drop:" in line or "MODO:" in line or "iniciada (cora" in line: return "good"
        return None

    def _append(self, text, tag=None):
        self.log.config(state="normal")
        self.log.insert("end", text, tag)
        n = int(self.log.index("end-1c").split(".")[0])
        if n > 3000: self.log.delete("1.0", f"{n - 3000}.0")
        self.log.config(state="disabled")
        self.log.see("end")

    def _show_lines(self, lines):
        for ln in lines:
            tag = self._tag(ln)
            if self.only_warn.get() and tag not in ("warn", "err"): continue
            self._append(ln + "\n", tag)

    def _load_log_tail(self):
        if not LOG_FILE.exists(): self.log_pos = 0; return
        size = LOG_FILE.stat().st_size
        with open(LOG_FILE, "rb") as fh:
            fh.seek(max(0, size - 60000)); data = fh.read()
        self.log_pos = size
        lines = data.decode("utf-8", "replace").splitlines()[1:][-200:]
        self._show_lines(lines)

    def _reload_log(self):
        self.log.config(state="normal"); self.log.delete("1.0", "end"); self.log.config(state="disabled")
        self._load_log_tail()

    def _poll_log(self):
        if not LOG_FILE.exists(): return
        size = LOG_FILE.stat().st_size
        if self.log_pos is None or size < self.log_pos: self.log_pos = 0
        if size == self.log_pos: return
        with open(LOG_FILE, "rb") as fh:
            fh.seek(self.log_pos); data = fh.read()
        cut = data.rfind(b"\n")
        if cut < 0: return
        self.log_pos += cut + 1
        self._show_lines(data[:cut].decode("utf-8", "replace").splitlines())

    # ------------------------------------------------------------ aba Configurações
    def _build_cfg(self):
        t = self.tab_cfg
        ttk.Label(t, text="As mudanças valem a partir da próxima rodada (o farm relê a configuração). "
                          "Ficam gravadas só neste computador (config.local.toml).", style="Small.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.cfg_vars = []
        row = 1
        for label, sec, key, typ, extra in SETTINGS:
            if typ == "header":
                ttk.Label(t, text=label, style="H.TLabel").grid(row=row, column=0, sticky="w", pady=(12, 2)); row += 1; continue
            if typ is bool:
                v = tk.BooleanVar(); ttk.Checkbutton(t, text=label, variable=v).grid(row=row, column=0, columnspan=2, sticky="w", pady=2)
            else:
                ttk.Label(t, text=label).grid(row=row, column=0, sticky="w", pady=2, padx=(20, 12))
                v = tk.StringVar()
                w = (ttk.Combobox(t, textvariable=v, values=extra, state="readonly", width=8) if typ == "choice"
                     else ttk.Spinbox(t, from_=extra[0], to=extra[1], textvariable=v, width=8))
                w.grid(row=row, column=1, sticky="w")
            self.cfg_vars.append((label, sec, key, typ, extra, v)); row += 1
        b = ttk.Frame(t); b.grid(row=row, column=0, columnspan=2, sticky="w", pady=(18, 0))
        ttk.Button(b, text="Salvar", style="Big.TButton", command=self._save_cfg).pack(side="left")
        ttk.Button(b, text="Desfazer alterações", command=self._fill_cfg).pack(side="left", padx=8)
        ttk.Button(b, text="Configuração avançada (config.toml)", command=lambda: os.startfile(ROOT / "config.toml")).pack(side="left")
        self.cfg_msg = ttk.Label(t, text=""); self.cfg_msg.grid(row=row + 1, column=0, columnspan=2, sticky="w", pady=8)
        self._fill_cfg()

    def _fill_cfg(self):
        from . import config
        cfg = config._load(); self.cfg_loaded = {}
        for label, sec, key, typ, extra, v in self.cfg_vars:
            val = effective(cfg, sec, key)
            if typ is bool: v.set(bool(val))
            elif typ == "choice":
                inv = {tuple(p): n for n, p in {**config.BOTOES_PADRAO, **cfg.get("botoes", {})}.items()}
                v.set(val if isinstance(val, str) else inv.get(tuple(val or ()), ""))
            else: v.set("" if val is None else str(val))
            self.cfg_loaded[(sec, key)] = v.get() if typ is not bool else bool(val)
            if typ is int and val is not None: self.cfg_loaded[(sec, key)] = val
        self.cfg_msg.config(text="")

    def _save_cfg(self):
        changes, vals = [], {}
        for label, sec, key, typ, extra, v in self.cfg_vars:
            if typ is bool: val = bool(v.get())
            elif typ == "choice":
                val = v.get()
                if val not in extra: continue
            else:
                try: val = int(v.get())
                except ValueError:
                    messagebox.showerror("NxB", f"'{label}' precisa ser um número."); return
                if not extra[0] <= val <= extra[1]:
                    messagebox.showerror("NxB", f"'{label}' precisa estar entre {extra[0]} e {extra[1]}."); return
            vals[key] = val
            if val != self.cfg_loaded.get((sec, key)):   # só o que mudou: o resto continua seguindo o config.toml (GitHub)
                changes.append((sec, key, val))
        if vals.get("estoque_baixo", 0) >= vals.get("estoque_alto", 999):
            messagebox.showerror("NxB", "O estoque para voltar ao Shura EX precisa ser MENOR que o estoque para ir ao Estágio 4."); return
        if not changes:
            self.cfg_msg.config(text="Nada mudou.", foreground="#666"); return
        try:
            save_local(changes)
        except Exception as e:
            messagebox.showerror("NxB", f"Não consegui gravar o config.local.toml: {e}"); return
        self._fill_cfg()
        self.cfg_msg.config(text=f"Salvo às {datetime.now():%H:%M:%S} ({len(changes)} alteração(ões)).", foreground="#2e7d32")


def main():
    try: __import__("ctypes").windll.shcore.SetProcessDpiAwareness(1)   # texto nítido em telas com escala
    except Exception: pass
    root = tk.Tk()
    try:
        App(root)
    except Exception:   # aberta por NxB.bat não há terminal: sem isto, um erro aqui seria invisível
        import traceback
        LOGS.mkdir(exist_ok=True); (LOGS / "gui_error.log").write_text(traceback.format_exc(), encoding="utf-8")
        root.withdraw()
        messagebox.showerror("NxB", "A interface não abriu. Detalhes em logs/gui_error.log.\n\n" + traceback.format_exc()[-800:])
        return 1
    root.mainloop()
    return 0
