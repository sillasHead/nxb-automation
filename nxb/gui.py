"""Interface gráfica (Tkinter, sem dependências novas). Abra por NxB.bat (ou `python -m nxb gui`).

A janela só OBSERVA e COMANDA: o farm roda num processo separado (`python -m nxb run <fluxo>`), então fechar/travar a janela
não afeta o farm, e um farm iniciado pelo terminal também aparece aqui.
- Status ao vivo: logs/run_state.json (o farm grava a cada 2 s).  - Log: logs/nxb.log (lido incrementalmente).
- Pausar/Parar: grava "pause" / "resume" / "stop" em logs/control_cmd.txt (lido pelo farm; ver nxb/control.py).
- Configurações: gravadas em config.local.toml (desta máquina, fora do GitHub). O farm relê a cada rodada."""
import json, os, re, subprocess, sys, time, tomllib
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox
import psutil
from .engine_paths import ROOT

LOGS = ROOT / "logs"
STATE = LOGS / "run_state.json"
CMD_FILE = LOGS / "control_cmd.txt"
LOG_FILE = LOGS / "nxb.log"
LOCAL = ROOT / "config.local.toml"
GUI_PREFS = LOGS / "gui.json"

STATE_PT = {"identify": "reconhecendo a tela", "boot": "abrindo o jogo",
            "lista": "escolhendo equipe", "caution": "confirmando (Caution)", "aguarda_entrada": "entrando na equipe",
            "nao_entrou": "equipe cheia: tentando outra", "sala": "na sala (esperando jogadores)", "sem_squad": "sem equipes",
            "sem_shuriken": "esperando shurikens recarregarem", "recusa": "recusando popup de compra",
            "lider_saiu": "líder saiu: fechando o aviso", "sair_sala": "saindo da sala",
            "erro_missao": "erro do jogo: voltando pelo título", "titulo": "tela de título",
            "missions": "menu Mission", "aba": "aba Team Battle", "team": "abrindo a lista", "home": "tela inicial", "to_roundup": "indo à Roundup Mission",
            "stage": "escolhendo o estágio", "squad": "seleção de squad", "squad_back": "voltando à lista",
            "wait_battle_start": "carregando a batalha", "battle": "em batalha", "after_battle": "fim da batalha",
            "result": "tela de resultado", "no_hearts": "sem corações (esperando)", "restore_lp": "coletando LP armazenado",
            "server_error": "erro do servidor (503)", "close_verification": "verificação pendente", "level_up": "subiu de nível",
            "fame": "tela de fama", "wait_transition": "transição de tela", "home_settle": "tela inicial", "title": "tela de título",
            "to_summon": "indo ao Summon", "to_ryo": "abrindo o Ryo Summon", "summon": "Ryo Summon (10x)",
            "confirm": "confirmando (Ryo)", "wait_result": "invocando", "again": "invocar novamente", "ok": "fechando o resultado",
            "finish": "resumo", "no_attempts": "missão sem tentativas hoje", "close_confirm": "fechando confirmação", "go_home": "voltando à tela inicial"}

# Modos do fluxo repetir_fase: (rótulo, valor gravado em [fluxo.repetir_fase] alvo)
ALVO_MODOS_REPETIR = [
    ("Varrer todas as abas: só o que falta (Acquired)", "varrer"),
    ("Só a fase aberta no detalhe", "selecionada"),
    ("Lista fixa antiga (ALVOS)", ""),
]

# Configurações principais: (rótulo, seção, chave, tipo, extra). Seção "perfil" = perfil do personagem ativo.
SETTINGS = [
    ("Corações", None, None, "header", None),
    ("Quando os corações acabarem, esperar recuperar (senão, encerra)", "farm", "esperar_coracoes", bool, None),
    ("Aceitar o LP armazenado da Coleta de recursos (grátis)", "farm", "aceitar_lp_armazenado", bool, None),
    ("Batalha", None, None, "header", None),
    ("Usar a skill de velocidade no início da batalha", "perfil", "usar_skill_inicio", bool, None),
    ("Botão dessa skill", "perfil", "skill_inicio_botao", "choice", ("alta", "meio", "baixa")),
    ("Destravar se o personagem ficar parado por (s)", "farm", "auto_parado_segundos", int, (3, 60)),
    ("Destravar se nada progredir na batalha por (s)", "farm", "sem_progresso_segundos", int, (10, 120)),
    ("Soltar sozinho quando o personagem ficar preso numa trap (barra de espaço = melee)", "batalha", "soltar_trap", bool, None),
    ("Toques seguidos para soltar da trap antes de conferir de novo", "batalha", "trap_toques_por_conferencia", int, (1, 6)),
    ("Dash (experimental)", None, None, "header", None),
    ("Usar o dash antes do andar final", "perfil", "usar_dash_final", bool, None),
    ("Botão do dash", "perfil", "dash_botao", "choice", ("alta", "meio", "baixa")),
    ("Antecedência do dash (s antes do chefe)", "perfil", "dash_antecedencia_s", float, (0.5, 10.0)),
    ("Resultado", None, None, "header", None),
    ("Reconhecer os itens ganhos em cada rodada (rola a grade de recompensas; mostra o total no painel)", "farm", "reconhecer_itens", bool, None),
    ("Segurança", None, None, "header", None),
    ("Parar depois de N derrotas seguidas (0 = nunca parar)", "derrotas", "max_derrotas_seguidas", int, (0, 50)),
    ("Parar se a taxa de derrota nas últimas rodadas passar de (0 = nunca; 0.6 = 60%)", "derrotas", "max_taxa_derrota", float, (0.0, 1.0)),
    ("Pausar sozinho quando eu mexer no BlueStacks", "uso_humano", "pausar_se_eu_mexer", bool, None),
    ("Pode fechar e reabrir o jogo para se recuperar de erros", "erros", "permitir_reiniciar_jogo", bool, None),
    ("Nunca parar por erros: fecha e reabre o jogo e continua (recomendado de madrugada)", "erros", "nunca_parar", bool, None),
    ("Apagar prints antigos de logs/ (limpeza automática)", "limpeza", "ligada", bool, None),
    ("Apagar imagens com mais de N dias (0 = não apagar por data)", "limpeza", "dias", int, (0, 365)),
    ("Tamanho máximo das imagens em logs/, em MB (0 = sem limite)", "limpeza", "max_mb", int, (0, 100000)),
    ("Bipe quando parar por algo que precisa de mim", "aviso", "bipe_ao_parar", bool, None),
    ("Attack Mission (Team Battle)", None, None, "header", None),
    ("Usar a skill de velocidade sempre que estiver pronta", "fluxo.attack_mission", "usar_skill_velocidade", bool, None),
    ("Botão da skill de velocidade", "fluxo.attack_mission", "skill_botao", "choice", ("alta", "meio", "baixa")),
    ("Esperar N s depois que a skill fica pronta (poupa chakra)", "fluxo.attack_mission", "skill_atraso_s", int, (0, 10)),
    ("Não usar a skill com chakra (CP) abaixo de N% do máximo", "fluxo.attack_mission", "skill_chakra_minimo_pct", int, (0, 100)),
    ("Fugir em círculos quando selado com inimigo (em teste)", "fluxo.attack_mission", "fugir_quando_selado", bool, None),
    ("Sair da sala se faltar gente a N segundos do fim", "fluxo.attack_mission", "sair_com_segundos", int, (0, 30)),
    ("Jogadores na sala para ficar", "fluxo.attack_mission", "jogadores_minimos", int, (2, 4)),
    ("Parar quando derrotas > vitórias, a partir de N derrotas", "fluxo.attack_mission", "derrotas_minimas_para_parar", int, (1, 20)),
    ("Parar com N derrotas seguidas (0 = desligado)", "fluxo.attack_mission", "derrotas_seguidas_para_parar", int, (0, 20)),
    ("Farm alternado (Shura EX + Estágio 4)", None, None, "header", None),
    ("Ryo Summon 10x", None, None, "header", None),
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
# Tema escuro (suave: nada de preto puro nem branco puro, para não cansar a vista)
BG, CARD, BORDER, TEXT, MUTED = "#16181d", "#1f2229", "#2e333d", "#e3e6ec", "#8e96a6"
FIELD, NEUTRAL, DISABLED_BG, DISABLED_FG = "#181b21", "#2d323c", "#262a32", "#5d6472"
GREEN, GREEN_SOFT, AMBER, AMBER_SOFT = "#6fcf97", "#1d3529", "#e5b567", "#3a301c"     # cores de TEXTO/realce
RED, BLUE, SEL_BG, INFO_BG = "#f08a8a", "#82b1ff", "#203128", "#212c3d"
# fundos de botões e da faixa de status (texto branco por cima)
GO, WAIT, DANGER, ACCENT, IDLE = "#2f7d57", "#9a6a1f", "#a94447", "#3567a8", "#3a404c"
F = "Segoe UI"

FILES = [   # aba Arquivos: (título, caminho, descrição)
    ("Log completo", LOG_FILE, "Tudo o que o script fez, com horário. É o primeiro lugar para entender uma parada."),
    ("Prints de falhas", LOGS / "failures", "A tela no momento de cada erro."),
    ("Prints de derrotas", LOGS / "derrotas", "A tela de cada derrota."),
    ("Telas a ensinar", LOGS / "unknown", "Telas que o script não reconheceu, com o texto lido nelas. Mostre-as para ensinar o script."),
    ("Telas de resultado", LOGS / "resultados", "Telas de recompensa de cada rodada (itens ganhos), subida de nível e fama."),
    ("Mudanças de tela", LOGS / "drift", "Telas que mudaram um pouco (atualização do jogo?). Se crescer muito, avise."),
    ("Drops", LOGS / "drops.jsonl", "Quantidade do item obtida em cada vitória."),
    ("Itens por rodada", LOGS / "itens.jsonl", "Itens reconhecidos na tela de recompensa de cada rodada (se a opção estiver ligada)."),
    ("Summons (itens por lote)", LOGS / "summon.jsonl", "Itens recebidos em cada lote de Ryo Summon 10x."),
    ("Itens de missão aprendidos", ROOT / "assets" / "drop_items", "Ícones dos itens da tela de recompensa que o script já "
     "reconhece (nomes provisórios em items.json: pode renomear)."),
    ("Itens do summon aprendidos", ROOT / "assets" / "summon_items", "Ícones que o script já reconhece no resultado do summon "
     "(nomes em items.json; os novos ganham nome provisório pela quantidade e cor)."),
    ("Caminhos aprendidos", ROOT / "rotas.local.json", "Caminhos até as missões que o script aprendeu sozinho (usados pelo "
     "\"Repetir o estágio selecionado\" para buscar LP na Coleta e voltar). \"Esquecer\" apaga um caminho (ele é reaprendido quando precisar)."),
    ("Execuções", LOGS / "stats.jsonl", "Resumo de cada execução: rodadas, vitórias, tempo, destravamentos..."),
]
FEED_WORDS = ("VITÓRIA (", "DERROTA (", "Coleta:", "Iniciado '", "Interrompido", "concluído", "Pausado pela", "Retomado pela", "Parar pedido", "Parei:", "Lote ", "Resumo do summon", "Summon encerrado", "Item NOVO")
REPETIR_LABELS = {"mode": "Fase atual", "stock": "Estoque LP aceito", "drop": "Fases 'Acquired'", "rate": "Faltam no card"}
SUMMON_LABELS = {"rounds": "Lotes 10x", "wl": "Ryo gasto", "hearts": "Ryo (saldo)", "mode": "Chakra (saldo)",
                 "stock": "Tipos de item", "drop": "Chakra ganho", "rate": "—", "unstick": "Destravamentos"}
FEED_SKIP = ("Possível mudança de UI",)   # aviso técnico frequente: fica só no Log


def _shade(c, f=1.15):
    """Cor um pouco mais clara (realce ao passar o mouse no tema escuro)."""
    return "#%02x%02x%02x" % tuple(min(255, int(int(c[i:i + 2], 16) * f)) for i in (1, 3, 5))


def dark_titlebar(win):
    """Barra de título escura (Windows 10 2004+ / 11); em versões antigas não faz nada."""
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        on = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))
    except Exception:
        pass


def apply_theme(root):
    """Estilos dos controles ttk (o tema nativo do Windows não aceita cores: usa o "clam")."""
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD, bordercolor=BORDER, lightcolor=BORDER,
                 darkcolor=BORDER, troughcolor=BG, focuscolor=BORDER, selectbackground=ACCENT, selectforeground="white",
                 insertcolor=TEXT)
    st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 6))
    st.configure("TNotebook.Tab", padding=(18, 7), font=(F, 10), background=BG, foreground=MUTED, borderwidth=0)
    st.map("TNotebook.Tab", background=[("selected", CARD), ("active", NEUTRAL)], foreground=[("selected", TEXT), ("active", TEXT)],
           lightcolor=[("selected", CARD)], expand=[("selected", (0, 0, 0, 0))])
    st.configure("TNotebook", bordercolor=BORDER, lightcolor=BG, darkcolor=BG)
    st.configure("TNotebook.Tab", bordercolor=BG, lightcolor=BG)
    _check_images(root, st)   # caixa de marcar com "✓" (a do "clam" desenha um X, que parece desligado)
    for name, bg in (("Card.TCheckbutton", CARD), ("Bg.TCheckbutton", BG)):
        st.layout(name, [("Checkbutton.padding", {"sticky": "nswe", "children": [
            ("Dark.indicator", {"side": "left", "sticky": ""}), ("Checkbutton.label", {"side": "left", "sticky": "nswe"})]})])
        st.configure(name, background=bg, foreground=TEXT, font=(F, 10), wraplength=440)
        st.map(name, background=[("active", bg)])
    for name in ("TSpinbox", "TCombobox"):
        st.configure(name, fieldbackground=FIELD, background=NEUTRAL, foreground=TEXT, arrowcolor=TEXT, padding=3)
        st.map(name, fieldbackground=[("disabled", DISABLED_BG), ("readonly", FIELD)], foreground=[("disabled", DISABLED_FG)],
               background=[("active", _shade(NEUTRAL))], selectbackground=[("readonly", FIELD)],
               selectforeground=[("readonly", TEXT)], bordercolor=[("focus", ACCENT)])
    st.configure("Vertical.TScrollbar", background=NEUTRAL, troughcolor=BG, bordercolor=BG, arrowcolor=MUTED,
                 lightcolor=NEUTRAL, darkcolor=NEUTRAL, gripcount=0)
    st.map("Vertical.TScrollbar", background=[("active", _shade(NEUTRAL, 1.3))])
    for opt, val in (("background", FIELD), ("foreground", TEXT), ("selectBackground", ACCENT), ("selectForeground", "white")):
        root.option_add(f"*TCombobox*Listbox.{opt}", val)   # lista que abre no Combobox (widget clássico)


def _check_images(root, st):
    """Desenha as duas imagens da caixa de marcar (desmarcada / marcada) e cria o elemento "Dark.indicator"."""
    if "Dark.indicator" in st.element_names():
        return
    k = max(1, round(root.winfo_fpixels("1i") / 96))    # telas com escala: caixa maior
    def box(fill, border, tick):
        img = tk.PhotoImage(master=root, width=22 * k, height=16 * k)   # 6 px vazios à direita = espaço até o texto
        img.put(border, to=(0, 0, 16 * k, 16 * k)); img.put(fill, to=(k, k, 15 * k, 15 * k))
        if tick:
            for x, y in ((3, 8), (4, 9), (5, 10), (6, 11), (7, 10), (8, 9), (9, 8), (10, 7), (11, 6), (12, 5)):
                img.put("#ffffff", to=(x * k, (y - 2) * k, (x + 1) * k, y * k + k // 2))
        return img
    root._check_imgs = (box(FIELD, "#59606f", False), box(GO, GO, True))   # referência guardada: senão o Tk apaga
    st.element_create("Dark.indicator", "image", root._check_imgs[0], ("selected", root._check_imgs[1]))


def scrolled_text(parent, **kw):
    """Text com barra de rolagem ttk (a do ScrolledText não aceita cor no Windows). Posicione o frame devolvido em `.box`."""
    box = tk.Frame(parent, bg=kw.get("bg", CARD))
    t = tk.Text(box, insertbackground=TEXT, selectbackground=ACCENT, selectforeground="white", **kw)
    sb = ttk.Scrollbar(box, orient="vertical", command=t.yview); t.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y"); t.pack(side="left", fill="both", expand=True)
    t.box = box
    return t


def flat_button(parent, text, cmd, bg, fg="white", big=False):
    b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=_shade(bg), activeforeground=fg, relief="flat",
                  bd=0, cursor="hand2", font=(F, 11 if big else 10, "bold"), padx=20 if big else 14, pady=9 if big else 6,
                  disabledforeground=DISABLED_FG, highlightthickness=0)
    b._bg, b._fg = bg, fg
    b.bind("<Enter>", lambda e: b["state"] != "disabled" and b.config(bg=_shade(b._bg)))
    b.bind("<Leave>", lambda e: b["state"] != "disabled" and b.config(bg=b._bg))
    return b


def set_enabled(b, on):
    if on and b["state"] == "disabled": b.config(state="normal", bg=b._bg)
    elif not on and b["state"] != "disabled": b.config(state="disabled", bg=DISABLED_BG)


def card(parent, **kw):
    return tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightcolor=BORDER, highlightthickness=1, **kw)


def lbl(parent, text="", size=10, bold=False, fg=TEXT, bg=CARD, **kw):
    return tk.Label(parent, text=text, font=(F, size, "bold" if bold else "normal"), fg=fg, bg=bg, justify="left", anchor="w", **kw)


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.proc = None          # farm iniciado por esta janela
        self.stop_asked = None    # quando pedimos para parar (para oferecer o "forçar")
        self.started_at = 0.0
        self.log_pos = None
        self.flows = self._discover()
        self.prefs = self._load_prefs()
        self.sel = 0
        root.title("NxB Automation"); root.configure(bg=BG)
        root.geometry("1200x780"); root.minsize(1000, 640)
        apply_theme(root); dark_titlebar(root)
        nb = ttk.Notebook(root); nb.pack(fill="both", expand=True, padx=10, pady=10); self.nb = nb
        self.tab_farm, self.tab_log, self.tab_files, self.tab_cfg = (tk.Frame(nb, bg=BG) for _ in range(4))
        for fr, name in ((self.tab_farm, "Farm"), (self.tab_log, "Log"), (self.tab_files, "Arquivos"), (self.tab_cfg, "Configurações")):
            nb.add(fr, text=f"  {name}  ")
        nb.bind("<<NotebookTabChanged>>", lambda e: self.nb.select() == str(self.tab_files) and self._refresh_files())
        self._build_farm(); self._build_log(); self._build_files(); self._build_cfg()
        self._load_log_tail()
        self.tick()

    # ------------------------------------------------------------ dados
    def _discover(self):
        from .menu import discover
        order = {"farm_alternado": 0, "roundup_shura_ex": 1, "roundup_estagio4": 2, "repetir_selecionado": 3, "start": 9}
        return sorted(discover(), key=lambda f: order.get(f["id"], 5))

    def _load_prefs(self):
        try: return json.loads(GUI_PREFS.read_text(encoding="utf-8"))
        except Exception: return {}

    def _save_prefs(self):
        try: LOGS.mkdir(exist_ok=True); GUI_PREFS.write_text(json.dumps(self.prefs), encoding="utf-8")
        except OSError: pass

    def selected(self):
        return self.flows[self.sel] if self.flows else None

    # ------------------------------------------------------------ aba Farm
    def _build_farm(self):
        t = self.tab_farm
        t.columnconfigure(1, weight=1); t.rowconfigure(0, weight=1)
        # coluna da esquerda ROLÁVEL (fluxos + Iniciar + descrição não cabem em janelas baixas): canvas + barra + roda do mouse
        outer = tk.Frame(t, bg=BG, width=426); outer.grid(row=0, column=0, sticky="nsw", padx=(4, 10), pady=6)
        outer.grid_propagate(False); outer.rowconfigure(0, weight=1); outer.columnconfigure(0, weight=1)
        lc = tk.Canvas(outer, bg=BG, highlightthickness=0, width=410)
        lsb = ttk.Scrollbar(outer, orient="vertical", command=lc.yview); lc.configure(yscrollcommand=lsb.set)
        lc.grid(row=0, column=0, sticky="nsew"); lsb.grid(row=0, column=1, sticky="ns")
        left = tk.Frame(lc, bg=BG, width=405); left.columnconfigure(0, weight=1)
        lwin = lc.create_window((0, 0), window=left, anchor="nw", width=405)
        def _fit(e=None):
            lc.configure(scrollregion=lc.bbox("all"))
            need = left.winfo_reqheight() > lc.winfo_height()
            lsb.grid() if need else (lsb.grid_remove(), lc.yview_moveto(0))
        left.bind("<Configure>", _fit); lc.bind("<Configure>", _fit)
        self._scrollers = getattr(self, "_scrollers", []) + [(outer, lc, lsb)]
        self.root.bind_all("<MouseWheel>", self._wheel)

        lbl(left, "Escolha o fluxo", 12, True, bg=BG).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.flow_cards = []
        box = tk.Frame(left, bg=BG); box.grid(row=1, column=0, sticky="ew")
        box.columnconfigure(0, weight=1)
        for i, f in enumerate(self.flows):
            main, _, sub = f["title"].partition(" — ")
            c = card(box, cursor="hand2"); c.grid(row=i, column=0, sticky="ew", pady=3); c.columnconfigure(0, weight=1)
            a = lbl(c, main, 10, True); a.grid(row=0, column=0, sticky="w", padx=(12, 6), pady=(8, 0))
            b = lbl(c, sub or " ", 9, fg=MUTED); b.grid(row=1, column=0, sticky="w", padx=12, pady=(0, 8))
            chip = None
            if f["status"]:
                ok = f["status"] == "pronto"
                chip = tk.Label(c, text=f["status"], font=(F, 8, "bold"), fg=GREEN if ok else AMBER,
                                bg=GREEN_SOFT if ok else AMBER_SOFT, padx=6, pady=1)
                chip.grid(row=0, column=1, rowspan=2, padx=10)
            for w in (c, a, b) + ((chip,) if chip else ()):
                w.bind("<Button-1>", lambda e, i=i: self._select(i))
            self.flow_cards.append((c, (a, b)))

        d = card(left); d.grid(row=3, column=0, sticky="ew", pady=(12, 0)); d.columnconfigure(0, weight=1)
        self.desc = lbl(d, "", 10, wraplength=370); self.desc.grid(row=0, column=0, sticky="w", padx=14, pady=(12, 4))
        self.steps_btn = tk.Label(d, text="▸ Ver o caminho de telas", font=(F, 9, "underline"), fg=BLUE, bg=CARD, cursor="hand2")
        self.steps_btn.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        self.steps_btn.bind("<Button-1>", lambda e: self._toggle_steps())
        self.steps = lbl(d, "", 9, fg=MUTED, wraplength=370); self.steps_open = False
        # "Repetir": para onde ele vai se o jogo NÃO estiver numa lista de estágios (última missão do caminho aprendido)
        self.dest = tk.Label(left, text="", font=(F, 9), fg=TEXT, bg=INFO_BG, justify="left", anchor="w", wraplength=350,
                             padx=8, pady=6)

        r = card(left); r.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        top = tk.Frame(r, bg=CARD); top.pack(fill="x", padx=14, pady=(12, 8)); self.run_top = top
        self.dest.destroy()   # recriado DENTRO do cartão de Iniciar (sempre visível; a descrição pode ficar cortada embaixo)
        self.dest = tk.Label(r, text="", font=(F, 9), fg=TEXT, bg=INFO_BG, justify="left", anchor="w", wraplength=350,
                             padx=8, pady=6)
        lbl(top, "Rodadas", 10, True).pack(side="left")
        self.rounds = tk.StringVar()
        self.spin = ttk.Spinbox(top, from_=0, to=9999, width=6, textvariable=self.rounds, font=(F, 10)); self.spin.pack(side="left", padx=8)
        lbl(top, "0 = sem limite", 9, fg=MUTED).pack(side="left")
        # Repetir fases (repetir_fase): o que repetir. Só vale para esse fluxo.
        self.alvo_var = tk.StringVar()
        self.alvo_combo = ttk.Combobox(r, textvariable=self.alvo_var, state="readonly", font=(F, 9), width=44,
                                       values=[t for t, _ in ALVO_MODOS_REPETIR])
        self.alvo_combo.pack(anchor="w", padx=14, pady=(0, 6))
        btns = tk.Frame(r, bg=CARD); btns.pack(fill="x", padx=14)
        self.btn_start = flat_button(btns, "▶  Iniciar", self.start, GO, big=True); self.btn_start.pack(side="left")
        self.btn_pause = flat_button(btns, "⏸  Pausar", self.pause, WAIT); self.btn_pause.pack(side="left", padx=(8, 0), fill="y")
        self.btn_stop = flat_button(btns, "■  Parar", self.stop, DANGER); self.btn_stop.pack(side="left", padx=(8, 0), fill="y")
        lbl(r, "Atalhos (funcionam mesmo com esta janela fechada):\nCtrl+Alt+P pausa/retoma  ·  Ctrl+Alt+S para", 8, fg=MUTED).pack(
            anchor="w", padx=14, pady=(8, 12))

        right = tk.Frame(t, bg=BG); right.grid(row=0, column=1, sticky="nsew", pady=6, padx=(0, 4))
        right.columnconfigure(0, weight=1); right.rowconfigure(4, weight=1)
        self.banner = tk.Label(right, text="", font=(F, 13, "bold"), anchor="w", padx=16, pady=10, fg="white", bg=IDLE)
        self.banner.grid(row=0, column=0, sticky="ew")
        grid = tk.Frame(right, bg=BG); grid.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self.fields = {}; self.field_names = {}
        names = [("flow", "Fluxo"), ("state", "Etapa"), ("time", "Tempo"), ("rounds", "Rodadas"),
                 ("wl", "Vitórias / derrotas"), ("hearts", "Corações"), ("mode", "Modo"), ("stock", "Estoque de LP"),
                 ("drop", "Item obtido"), ("rate", "Item por hora"), ("unstick", "Destravamentos"), ("errors", "Erros recuperados")]
        for i, (k, name) in enumerate(names):
            r_, c_ = divmod(i, 4)
            cl = card(grid); cl.grid(row=r_, column=c_, sticky="nsew", padx=(0 if c_ == 0 else 8, 0), pady=(0 if r_ == 0 else 8, 0))
            nl = lbl(cl, name, 9, fg=MUTED); nl.pack(anchor="w", padx=12, pady=(8, 0)); self.field_names[k] = (nl, name)
            v = lbl(cl, "—", 13, True); v.pack(anchor="w", padx=12, pady=(0, 8)); self.fields[k] = v
        for c in range(4): grid.columnconfigure(c, weight=1, uniform="stat")
        # Itens ganhos (Ryo Summon): aparece só quando o fluxo grava ctx.stats["itens"]
        self.items_card = card(right)
        lbl(self.items_card, "Itens ganhos nesta execução", 9, fg=MUTED).pack(anchor="w", padx=12, pady=(8, 2))
        # área ROLÁVEL (27+ tipos de item não cabem): canvas + barra + roda do mouse
        box = tk.Frame(self.items_card, bg=CARD); box.pack(fill="both", expand=True, padx=(12, 4), pady=(0, 8))
        self.items_canvas = cv = tk.Canvas(box, bg=CARD, highlightthickness=0, height=150)
        isb = ttk.Scrollbar(box, orient="vertical", command=cv.yview); cv.configure(yscrollcommand=isb.set)
        isb.pack(side="right", fill="y"); cv.pack(side="left", fill="both", expand=True)
        self.items_grid = tk.Frame(cv, bg=CARD)
        win = cv.create_window((0, 0), window=self.items_grid, anchor="nw")
        self.items_grid.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        self._scrollers = getattr(self, "_scrollers", []) + [(self.items_card, cv, isb)]
        self._items_shown = None; self._icons = {}
        lbl(right, "Atividade recente", 11, True, bg=BG).grid(row=3, column=0, sticky="w", pady=(14, 4))
        fc = card(right); fc.grid(row=4, column=0, sticky="nsew")
        self.feed = tk.Text(fc, font=(F, 10), bg=CARD, fg=TEXT, relief="flat", wrap="word", state="disabled", padx=12, pady=8,
                            height=8, highlightthickness=0, cursor="arrow")
        self.feed.pack(fill="both", expand=True)
        self.feed.tag_configure("time", foreground=MUTED); self.feed.tag_configure("warn", foreground=AMBER)
        self.feed.tag_configure("err", foreground=RED); self.feed.tag_configure("good", foreground=GREEN)

        last = self.prefs.get("flow")
        self._select(next((i for i, f in enumerate(self.flows) if f["id"] == last), 0))

    def _select(self, i):
        self.sel = i
        for j, (c, labels) in enumerate(self.flow_cards):
            on = j == i
            bg = SEL_BG if on else CARD
            c.config(bg=bg, highlightbackground=GREEN if on else BORDER, highlightcolor=GREEN if on else BORDER,
                     highlightthickness=2 if on else 1)
            for w in labels: w.config(bg=bg)
        f = self.selected()
        self.desc.config(text=f["desc"])
        self._update_dest()
        self.steps.config(text=" → ".join(f["steps"]))
        self.steps_btn.grid() if f["steps"] else self.steps_btn.grid_remove()
        from . import config
        cfg = config._load()
        if f["id"] == "start":
            self.rounds.set(""); self.spin.state(["disabled"])
        else:
            self.spin.state(["!disabled"])
            self.rounds.set(str(cfg.get("fluxo", {}).get(f["id"], {}).get("rodadas", cfg.get("farm", {}).get("rodadas", 0))))
        if f["id"] == "repetir_fase":
            self.alvo_combo.state(["!disabled"])
            atual = cfg.get("fluxo", {}).get("repetir_fase", {}).get("alvo", "varrer")
            self.alvo_var.set(next((t for t, v in ALVO_MODOS_REPETIR if v == atual), ALVO_MODOS_REPETIR[0][0]))
        else:
            self.alvo_combo.state(["disabled"])
        self.prefs["flow"] = f["id"]; self._save_prefs()

    def _wheel(self, e):
        """Roda do mouse: rola a área rolável que estiver embaixo do cursor (coluna da esquerda, itens ganhos)."""
        w = self.root.winfo_containing(e.x_root, e.y_root)
        while w is not None:
            for area, canvas, bar in getattr(self, "_scrollers", []):
                if w is area and bar.winfo_ismapped():
                    canvas.yview_scroll(-1 * (e.delta // 120), "units"); return
            w = w.master if hasattr(w, "master") else None

    def _update_dest(self):
        f = self.selected()
        if not f or f["id"] != "repetir_selecionado":
            self.dest.pack_forget(); return
        from . import rotas
        r = rotas.last()
        if r and r.get("estagio"):
            stage = rotas.stage_name(r["estagio"])
            txt = "Se o jogo não estiver numa lista de estágios, vai para:\n" + f"{r['titulo']} — {stage.strip()}"
        else:
            txt = "Abra a lista de estágios da missão e marque o estágio antes de iniciar (ainda não há caminho aprendido)."
        self.dest.config(text=txt)
        if not self.dest.winfo_manager(): self.dest.pack(fill="x", padx=14, pady=(12, 0), before=self.run_top)

    def _toggle_steps(self):
        """Caminho de telas numa janelinha própria (expandido no painel, empurrava os botões para fora da tela)."""
        f = self.selected()
        if not f or not f["steps"]: return
        w = tk.Toplevel(self.root); w.title(f"Caminho de telas — {f['title'].partition(' — ')[0]}"); w.configure(bg=CARD)
        w.transient(self.root); w.resizable(False, False)
        for i, st in enumerate(f["steps"], start=1):
            row = tk.Frame(w, bg=CARD); row.pack(fill="x", padx=16, pady=(12 if i == 1 else 2, 2))
            lbl(row, f"{i:>2}.", 10, True, fg=MUTED).pack(side="left")
            lbl(row, st, 10, wraplength=420).pack(side="left", padx=(6, 0))
        flat_button(w, "Fechar", w.destroy, NEUTRAL, fg=TEXT).pack(pady=12)
        w.update_idletasks()
        x = self.root.winfo_rootx() + 60; y = self.root.winfo_rooty() + 80
        dark_titlebar(w); w.geometry(f"+{x}+{y}"); w.focus_set(); w.bind("<Escape>", lambda e: w.destroy())

    # ------------------------------------------------------------ aba Log
    def _build_log(self):
        t = self.tab_log
        bar = tk.Frame(t, bg=BG); bar.pack(fill="x", padx=4, pady=(6, 6))
        lbl(bar, "Log do script", 12, True, bg=BG).pack(side="left")
        flat_button(bar, "Abrir no Bloco de notas", lambda: self._open(LOG_FILE), NEUTRAL, fg=TEXT).pack(side="right")
        self.follow = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="acompanhar o fim", variable=self.follow, style="Bg.TCheckbutton").pack(side="right", padx=12)
        self.only_warn = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="só avisos e erros", variable=self.only_warn, command=self._reload_log,
                        style="Bg.TCheckbutton").pack(side="right")
        c = card(t); c.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.log = scrolled_text(c, font=("Consolas", 10), wrap="none", state="disabled", relief="flat", bg=CARD, fg=TEXT,
                                 padx=10, pady=8, highlightthickness=0)
        self.log.box.pack(fill="both", expand=True, padx=1, pady=1)
        self.log.tag_configure("warn", foreground=AMBER); self.log.tag_configure("err", foreground=RED)
        self.log.tag_configure("good", foreground=GREEN)

    # ------------------------------------------------------------ aba Arquivos
    def _build_files(self):
        t = self.tab_files
        t.columnconfigure(1, weight=1); t.rowconfigure(0, weight=1)
        left = tk.Frame(t, bg=BG, width=300); left.grid(row=0, column=0, sticky="nsw", padx=(4, 14), pady=6); left.grid_propagate(False)
        left.columnconfigure(0, weight=1)
        lbl(left, "Arquivos e prints", 12, True, bg=BG).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.file_cards = []
        for i, (title, path, desc) in enumerate(FILES):
            c = card(left, cursor="hand2"); c.grid(row=i + 1, column=0, sticky="ew", pady=2)   # compacto: 12+ categorias
            a = lbl(c, title, 10, True); a.pack(anchor="w", padx=12, pady=(5, 0))
            b = lbl(c, "", 8, fg=MUTED); b.pack(anchor="w", padx=12, pady=(0, 5))
            for w in (c, a, b): w.bind("<Button-1>", lambda e, i=i: self._select_file_cat(i))
            self.file_cards.append((c, a, b))
        flat_button(left, "Abrir a pasta de logs", lambda: self._open(LOGS), NEUTRAL, fg=TEXT).grid(
            row=len(FILES) + 1, column=0, sticky="ew", pady=(10, 0))

        right = card(t); right.grid(row=0, column=1, sticky="nsew", pady=6, padx=(0, 4))
        right.columnconfigure(0, weight=1); right.rowconfigure(3, weight=1)
        head = tk.Frame(right, bg=CARD); head.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 0)); head.columnconfigure(0, weight=1)
        self.f_title = lbl(head, "", 12, True); self.f_title.grid(row=0, column=0, sticky="w")
        self.f_open = flat_button(head, "Abrir", lambda: None, ACCENT); self.f_open.grid(row=0, column=1, rowspan=2)
        self.f_desc = lbl(head, "", 9, fg=MUTED, wraplength=640); self.f_desc.grid(row=1, column=0, sticky="w")
        self.f_list = tk.Listbox(right, height=8, font=(F, 10), relief="flat", highlightthickness=1, highlightbackground=BORDER,
                                 selectbackground=GO, selectforeground="white", activestyle="none",
                                 exportselection=False, bg=FIELD, fg=TEXT, highlightcolor=BORDER, borderwidth=0)
        self.f_list.grid(row=2, column=0, sticky="ew", padx=(14, 0), pady=10)
        sb = ttk.Scrollbar(right, orient="vertical", command=self.f_list.yview); self.f_list.config(yscrollcommand=sb.set)
        self.f_sb = sb
        self.f_list.bind("<<ListboxSelect>>", lambda e: self._preview_selected())
        self.f_list.bind("<Double-Button-1>", lambda e: self._open_selected())
        self.f_prev_img = tk.Label(right, bg=CARD); self.f_prev_txt = lbl(right, "", 9, fg=MUTED, wraplength=640)
        self.f_text = scrolled_text(right, font=("Consolas", 9), wrap="none", relief="flat", bg=FIELD, fg=TEXT, height=10,
                                    highlightthickness=0)
        self.f_routes = tk.Frame(right, bg=CARD)   # "Caminhos aprendidos": um bloco por caminho, com botão Esquecer
        self.f_cat = 0; self.f_files = []; self._img = None
        self._select_file_cat(0)

    def _cat_info(self, path):
        if path.is_dir():
            files = [p for p in path.iterdir() if p.suffix.lower() in (".png", ".jpg")]
            if not files: return "vazio", []
            files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            last = datetime.fromtimestamp(files[0].stat().st_mtime)
            return f"{len(files)} prints · último {last:%d/%m %H:%M}", files
        if path.exists():
            return f"atualizado {datetime.fromtimestamp(path.stat().st_mtime):%d/%m %H:%M}", []
        return "ainda não existe", []

    def _refresh_files(self):
        for (title, path, _), (c, a, b) in zip(FILES, self.file_cards):
            try: b.config(text=self._cat_info(path)[0])
            except OSError: b.config(text="—")
        self._select_file_cat(self.f_cat, keep=True)

    def _select_file_cat(self, i, keep=False):
        prev_sel = self.f_list.curselection() if keep else ()
        self.f_cat = i
        for j, (c, a, b) in enumerate(self.file_cards):
            on = j == i; bg = SEL_BG if on else CARD
            c.config(bg=bg, highlightbackground=GREEN if on else BORDER, highlightcolor=GREEN if on else BORDER,
                     highlightthickness=2 if on else 1)
            a.config(bg=bg); b.config(bg=bg)
        title, path, desc = FILES[i]
        self.f_title.config(text=title); self.f_desc.config(text=desc)
        self.f_open.config(text="Abrir a pasta" if path.suffix == "" else "Abrir o arquivo", command=lambda: self._open(path))
        for w in (self.f_list, self.f_sb, self.f_prev_img, self.f_prev_txt, self.f_text.box, self.f_routes): w.grid_remove()
        self.f_open.grid()
        if path.name == "rotas.local.json":       # caminhos: mostrados e geridos aqui mesmo (sem abrir o arquivo)
            self.f_open.grid_remove(); self.f_list.master.rowconfigure(3, weight=1); self.f_list.master.rowconfigure(5, weight=0)
            self._show_routes(); return
        r = self.f_list.master; folder = path.suffix == ""
        r.rowconfigure(3, weight=0 if folder else 1); r.rowconfigure(5, weight=1 if folder else 0)
        try: info, files = self._cat_info(path)
        except OSError: info, files = "—", []
        self.f_files = files[:200]
        if path.suffix == "":   # pasta de prints: lista + prévia
            self.f_list.grid(); self.f_sb.grid(row=2, column=1, sticky="ns", padx=(0, 14), pady=10); self.f_list.delete(0, "end")
            for p in self.f_files:
                name = re.sub(r"^\d{8}_\d{6}_?", "", p.stem).replace("_", " ") or "tela"
                self.f_list.insert("end", f"  {datetime.fromtimestamp(p.stat().st_mtime):%d/%m %H:%M:%S}    {name}")
            if not self.f_files:
                self.f_prev_txt.config(text="Nenhum print aqui (ótimo sinal)."); self.f_prev_txt.grid(row=3, column=0, sticky="nw", padx=14)
                return
            self.f_list.selection_set(prev_sel[0] if prev_sel and prev_sel[0] < len(self.f_files) else 0)
            self._preview_selected()
        else:                   # arquivo de texto: últimas linhas
            self.f_text.box.grid(row=3, column=0, sticky="nsew", padx=14, pady=(10, 14))
            self.f_text.config(state="normal", wrap="none"); self.f_text.delete("1.0", "end")
            if path.exists():
                with open(path, "rb") as fh:
                    fh.seek(max(0, path.stat().st_size - 40000)); data = fh.read().decode("utf-8", "replace")
                lines = data.splitlines()[1:][-150:]
                self.f_text.insert("end", "\n".join(self._pretty(path, ln) for ln in lines))
            else:
                self.f_text.insert("end", "Ainda não existe.")
            self.f_text.config(state="disabled"); self.f_text.see("end"); self.f_text.xview_moveto(0)

    def _show_routes(self):
        """Caminhos aprendidos (rotas.local.json): um bloco por caminho, por escrito, com botão Esquecer."""
        from . import rotas
        fr = self.f_routes
        for w in fr.winfo_children(): w.destroy()
        fr.grid(row=3, column=0, sticky="nsew", padx=14, pady=(10, 14)); fr.columnconfigure(0, weight=1)
        d = rotas.load()
        if not d.get("rotas"):
            lbl(fr, "Nenhum caminho aprendido ainda. O \"Repetir o estágio selecionado\" aprende sozinho o caminho da missão "
                    "na primeira vez que precisar buscar LP na Coleta.", 10, fg=MUTED, wraplength=640).grid(sticky="w")
            return
        for i, (key, r) in enumerate(d["rotas"].items()):
            box = tk.Frame(fr, bg=FIELD, highlightthickness=1, highlightbackground=BORDER)
            box.grid(row=i, column=0, sticky="ew", pady=(0, 8)); box.columnconfigure(0, weight=1)
            stage = rotas.stage_name(r.get("estagio")) if r.get("estagio") else "estágio ?"
            card_txt = r.get("card", "")
            card_txt = card_txt[:60] + ("…" if len(card_txt) > 60 else "")
            when = str(r.get("aprendida") or "")[:16].replace("T", " ")
            top = r.get("titulo", "?") + ("   (último usado)" if d.get("ultima") == key else "")
            lbl(box, top, 10, True, bg=FIELD).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 0))
            path_txt = (f"Mission  ›  aba {r.get('aba')}  ›  card \"{card_txt}\"  ›  {stage}" if r.get("aba")
                        else f"{stage}  ·  caminho ainda não aprendido (aprende sozinho quando precisar)")
            lbl(box, path_txt, 9, bg=FIELD,
                wraplength=600).grid(row=1, column=0, sticky="w", padx=12)
            lbl(box, f"aprendido em {when}" if when else "registrado ao iniciar", 8, fg=MUTED, bg=FIELD).grid(row=2, column=0, sticky="w", padx=12, pady=(0, 8))
            flat_button(box, "Esquecer", lambda k=key, t=r.get("titulo", "?"): self._forget_route(k, t), NEUTRAL,
                        fg=RED).grid(row=0, column=1, rowspan=3, padx=12)

    def _forget_route(self, key, title):
        if not messagebox.askyesno("NxB", f"Esquecer o caminho até \"{title}\"?\n\nSe precisar dele de novo, o script aprende "
                                          "sozinho na próxima vez."):
            return
        from . import rotas
        d = rotas.load(); d.get("rotas", {}).pop(key, None)
        if d.get("ultima") == key: d["ultima"] = None
        rotas.save(d); self._show_routes()

    def _pretty(self, path, ln):
        if path.suffix != ".jsonl": return ln
        try: d = json.loads(ln)
        except ValueError: return ln
        when = str(d.get("t") or d.get("ts") or "")[:16].replace("T", " ")
        if path.name == "summon.jsonl":
            return f"{when}   lote {d.get('lote', '?'):>3}   " + ", ".join(f"{n} ×{fmt_int(q)}" for n, q in d.get("itens", {}).items())
        if path.name == "drops.jsonl":
            return f"{when}   rodada {d.get('rodada', '?'):>3}   x{fmt_int(d.get('qtd'))}   ({d.get('custo', '?')}♥, {d.get('fluxo', '')})"
        w, l = d.get("wins", 0), d.get("losses", 0)
        return (f"{when}   {d.get('flow', ''):<20} rodadas {d.get('rounds_started', 0):>3}   V {w} / D {l}   "
                f"item x{fmt_int(d.get('drop_total', 0))}   {fmt_dur(d.get('seconds', 0))}")

    def _preview_selected(self):
        sel = self.f_list.curselection()
        if not sel or sel[0] >= len(self.f_files): return
        p = self.f_files[sel[0]]
        try:
            img = tk.PhotoImage(file=str(p))
            k = max(1, -(-img.width() // 720))
            self._img = img.subsample(k, k) if k > 1 else img
            self.f_prev_img.config(image=self._img); self.f_prev_img.grid(row=3, column=0, sticky="n", padx=14, pady=(0, 6))
        except tk.TclError:
            self.f_prev_img.grid_remove()
        side = p.with_suffix(".json")   # telas a ensinar: texto lido pelo OCR
        if side.exists():
            try: words = json.loads(side.read_text(encoding="utf-8"))
            except ValueError: words = []
            self.f_prev_txt.config(text="Texto lido: " + " | ".join(map(str, words[:25])))
            self.f_prev_txt.grid(row=4, column=0, sticky="w", padx=14, pady=(0, 12))
        else:
            self.f_prev_txt.grid_remove()

    def _open_selected(self):
        sel = self.f_list.curselection()
        if sel and sel[0] < len(self.f_files): os.startfile(self.f_files[sel[0]])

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
        if f["id"] == "repetir_fase":
            valor = dict(ALVO_MODOS_REPETIR).get(self.alvo_var.get(), "varrer")
            try: save_local([("fluxo.repetir_fase", "alvo", valor)])
            except Exception as e:
                messagebox.showerror("NxB", f"Não consegui gravar o modo de repetição ({e})."); return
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
            self.banner.config(text=f"Erro na interface: {e}", bg=DANGER)
        self.root.after(1000, self.tick)

    def _refresh(self):
        st, alive, starting = self.running_state()
        f = self.fields
        if starting:
            self._banner("Iniciando…", ACCENT)
            if self.proc and time.time() - self.started_at > 60:
                self._banner("O farm demorou a iniciar: veja o log", WAIT)
        elif alive:
            if st.get("paused"): self._banner("⏸  PAUSADO", WAIT)
            elif self.stop_asked: self._banner("Parando…", WAIT)
            else: self._banner("▶  RODANDO", GO)
            if self.stop_asked and time.time() - self.stop_asked > 30:
                self._force_stop(st.get("pid"))
        elif self.proc is not None and self.proc.returncode not in (None, 0) and not self._ran_since_start(st):
            self.stop_asked = None
            rc = self.proc.returncode
            self._banner("⚠  Já existe outro farm rodando (no terminal?): feche-o primeiro" if rc == 4 else
                         f"⚠  O farm não iniciou (código {rc}): veja o log abaixo", DANGER)
            if not getattr(self, "_shown_console", False):   # erro antes do log existir (ex.: importação): mostra o console
                self._shown_console = True
                try: self._append((LOGS / "farm_console.log").read_text(encoding="utf-8", errors="replace")[-2000:] + "\n", "err")
                except OSError: pass
        elif st:
            self.stop_asked = None
            if not st.get("clean_exit"):
                self._banner("Parado (a última execução terminou de forma inesperada)", DANGER)
            elif st.get("exit_code", 0) == 0:
                self._banner(f"■  Parado — última execução: {st.get('reason', '')}", IDLE)
            else:
                self._banner(f"⚠  PRECISA DE VOCÊ: {st.get('reason', '')}", DANGER)
        else:
            self._banner("Parado", IDLE)
        set_enabled(self.btn_start, not (alive or starting))
        set_enabled(self.btn_pause, alive)
        set_enabled(self.btn_stop, alive or starting)
        self.btn_pause.config(text="▶  Retomar" if alive and st.get("paused") else "⏸  Pausar")
        self.root.title(("⚠ " if st and st.get("exit_code") not in (None, 0) and not alive else "") + "NxB Automation")
        if not st: return
        s = st.get("stats", {})
        title = next((x["title"] for x in self.flows if x["id"] == st.get("flow")), st.get("flow"))
        f["flow"].config(text=title.partition(" — ")[0])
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
        f["hearts"].config(text=str(s.get("coracoes", "—")) + (f"  ·  bilhetes {s['bilhetes']}" if "bilhetes" in s else ""))
        f["mode"].config(text=s.get("modo", "—"))
        f["stock"].config(text=str(s.get("estoque_ultimo", "—")))
        drop = s.get("drop_total")
        f["drop"].config(text=("x" + fmt_int(drop)) if drop else "—")
        f["rate"].config(text=("x" + fmt_int(int(drop * 3600 / secs))) if drop and secs > 300 else "—")
        f["unstick"].config(text=str(s.get("unstick", 0)))
        f["errors"].config(text=str(s.get("errors", 0)))
        rep = st.get("flow") == "repetir_fase"
        if rep:     # varredura das abas: a fase atual, o progresso (Acquired) e o que falta no card
            f["rounds"].config(text=str(n))
            f["mode"].config(text=s.get("alvo_atual", "—"))
            f["stock"].config(text=str(s.get("estoque_aceitos", 0)))
            f["drop"].config(text=f"{s.get('fases_acquired', 0)} de {s['fases_total']}" if "fases_total" in s else "—")
            f["rate"].config(text=str(s["faltam"]) if "faltam" in s else "—")
        summon = st.get("flow") == "summon_ryo"
        alt = SUMMON_LABELS if summon else REPETIR_LABELS if rep else ({"mode": "Missão"} if st.get("flow") == "repetir_selecionado" else {})
        for k, (nl, name) in self.field_names.items():
            if nl.cget("text") != alt.get(k, name): nl.config(text=alt.get(k, name))
        if summon:
            f["rounds"].config(text=f"{s.get('lotes', 0)} de {mx}" if mx else str(s.get("lotes", 0)))
            f["wl"].config(text=fmt_int(s.get("ryo_gasto", 0)) if s.get("ryo_gasto") else "—")
            f["hearts"].config(text=fmt_int(s["ryo"]) if s.get("ryo") is not None else "—")
            f["mode"].config(text=fmt_int(s["chakra"]) if s.get("chakra") is not None else "—")
            it = s.get("itens") or {}
            f["stock"].config(text=str(len(it)) if it else "—")
            f["drop"].config(text=fmt_int(it["Chakra"]) if it.get("Chakra") else "—")
            f["rate"].config(text="—")
        it = s.get("itens") or {}
        if it:
            if self._items_shown != it:
                self._items_shown = dict(it); self._show_items(it)
            if not self.items_card.grid_info():    # itens ganham 2/3 da altura livre; a Atividade recente fica com 1/3
                self.items_card.grid(row=2, column=0, sticky="nsew", pady=(10, 0)); self.items_card.master.rowconfigure(2, weight=2)
        elif self.items_card.grid_info():
            self.items_card.grid_remove(); self.items_card.master.rowconfigure(2, weight=0)

    def _item_icon(self, name):
        """Ícone aprendido do item (assets/summon_items), reduzido à metade; None se não houver."""
        if self._icons.get(name): return self._icons[name]
        img = None
        for sub in ("summon_items", "drop_items"):          # Ryo Summon e itens de missão (tela de recompensa)
            try:
                base = ROOT / "assets" / sub
                db = json.loads((base / "items.json").read_text(encoding="utf-8"))
                d = next((d for d in db if d["nome"] == name), None)
                arq = d and ((d.get("exibir") if (base / d.get("exibir", "-")).exists() else None) or d["arquivo"])
                if arq: img = tk.PhotoImage(file=str(base / arq)).subsample(2, 2); break
            except (OSError, ValueError, tk.TclError):
                img = None
        if img: self._icons[name] = img   # item novo sem ícone ainda: tenta de novo na próxima
        return img

    def _show_items(self, it):
        """Itens ganhos em blocos (ícone + quantidade + nome), por atributo e nível."""
        for w in self.items_grid.winfo_children(): w.destroy()
        order = ["Ataque", "Defesa", "Técnica", "Suporte", "Equilíbrio"]
        def key(kv):
            n = kv[0]; fam = n.split(" ")[0]
            return (order.index(fam) if fam in order else 9, n)
        cols = 7
        for i, (n, q) in enumerate(sorted(it.items(), key=key)):
            r_, c_ = divmod(i, cols)
            cell = tk.Frame(self.items_grid, bg=CARD); cell.grid(row=r_, column=c_, sticky="n", padx=4, pady=4)
            img = self._item_icon(n)
            if img: tk.Label(cell, image=img, bg=CARD).pack()
            lbl(cell, f"×{fmt_int(q)}", 10, True).pack()
            nl = lbl(cell, n, 8, fg=MUTED, wraplength=90); nl.config(justify="center"); nl.pack()
        for c in range(cols): self.items_grid.columnconfigure(c, weight=1, uniform="it")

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
        if "Drop:" in line or "MODO:" in line or "VITÓRIA (" in line: return "good"
        if "DERROTA (" in line: return "warn"
        return None

    def _append(self, text, tag=None):
        self.log.config(state="normal")
        self.log.insert("end", text, tag)
        n = int(self.log.index("end-1c").split(".")[0])
        if n > 3000: self.log.delete("1.0", f"{n - 3000}.0")
        self.log.config(state="disabled")
        if self.follow.get(): self.log.see("end")

    def _feed(self, ln, tag):
        """Atividade recente (aba Farm): só o que importa para quem usa, em linguagem curta."""
        if not (tag or any(k in ln for k in FEED_WORDS)) or any(k in ln for k in FEED_SKIP): return
        hhmm, msg = ln[:5], ln[17:].strip() if len(ln) > 17 and ln[2] == ":" else ln
        self.feed.config(state="normal")
        self.feed.insert("end", f"{hhmm}  ", "time"); self.feed.insert("end", msg + "\n", tag)
        n = int(self.feed.index("end-1c").split(".")[0])
        if n > 200: self.feed.delete("1.0", f"{n - 200}.0")
        self.feed.config(state="disabled"); self.feed.see("end")

    def _show_lines(self, lines, feed=True):
        for ln in lines:
            tag = self._tag(ln)
            if feed: self._feed(ln, tag)
            if self.only_warn.get() and tag not in ("warn", "err"): continue
            self._append(ln + "\n", tag)

    def _load_log_tail(self, feed=True):
        if not LOG_FILE.exists(): self.log_pos = 0; return
        size = LOG_FILE.stat().st_size
        with open(LOG_FILE, "rb") as fh:
            fh.seek(max(0, size - 60000)); data = fh.read()
        self.log_pos = size
        lines = data.decode("utf-8", "replace").splitlines()[1:][-300:]
        self._show_lines(lines, feed=feed)

    def _reload_log(self):
        self.log.config(state="normal"); self.log.delete("1.0", "end"); self.log.config(state="disabled")
        self._load_log_tail(feed=False)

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
        lbl(t, "Configurações", 12, True, bg=BG).pack(anchor="w", padx=4, pady=(6, 0))
        lbl(t, "Valem a partir da próxima rodada (o farm relê a configuração) e ficam gravadas só neste computador "
               "(config.local.toml).", 9, fg=MUTED, bg=BG).pack(anchor="w", padx=4, pady=(0, 8))
        # rodapé FIXO (Salvar sempre visível) + cartões numa área rolável
        foot = tk.Frame(t, bg=BG); foot.pack(side="bottom", fill="x")
        area = tk.Frame(t, bg=BG); area.pack(fill="both", expand=True)
        cc = tk.Canvas(area, bg=BG, highlightthickness=0)
        csb = ttk.Scrollbar(area, orient="vertical", command=cc.yview); cc.configure(yscrollcommand=csb.set)
        csb.pack(side="right", fill="y"); cc.pack(side="left", fill="both", expand=True)
        cols = tk.Frame(cc, bg=BG)
        cwin = cc.create_window((0, 0), window=cols, anchor="nw")
        def _cfit(e=None):
            cc.configure(scrollregion=cc.bbox("all")); cc.itemconfigure(cwin, width=cc.winfo_width() - 8)
            csb.pack(side="right", fill="y", before=cc) if cols.winfo_reqheight() > cc.winfo_height() else csb.pack_forget()
        cols.bind("<Configure>", _cfit); cc.bind("<Configure>", _cfit)
        self._scrollers = getattr(self, "_scrollers", []) + [(area, cc, csb)]
        self.root.bind_all("<MouseWheel>", self._wheel)
        cols.columnconfigure(0, weight=1, uniform="c"); cols.columnconfigure(1, weight=1, uniform="c")
        self.cfg_vars = []
        groups, cur = [], None
        for item in SETTINGS:
            if item[3] == "header": cur = (item[0], []); groups.append(cur)
            else: cur[1].append(item)
        for gi, (head, items) in enumerate(groups):
            c = card(cols); c.grid(row=gi // 2, column=gi % 2, sticky="nsew", padx=(0, 10) if gi % 2 == 0 else 0, pady=(0, 10))
            c.columnconfigure(0, weight=1)
            lbl(c, head, 11, True).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 4))
            for ri, (label, sec, key, typ, extra) in enumerate(items, start=1):
                if typ is bool:
                    v = tk.BooleanVar()
                    ttk.Checkbutton(c, text=label, variable=v, style="Card.TCheckbutton").grid(
                        row=ri, column=0, columnspan=2, sticky="w", padx=12, pady=3)
                else:
                    lbl(c, label, 10, wraplength=380).grid(row=ri, column=0, sticky="w", padx=14, pady=3)
                    v = tk.StringVar()
                    w = (ttk.Combobox(c, textvariable=v, values=extra, state="readonly", width=13 if typ == "dir" else 8)
                         if typ in ("choice", "dir")
                         else ttk.Spinbox(c, from_=extra[0], to=extra[1], increment=0.5 if typ is float else 1,
                                          textvariable=v, width=7))
                    w.grid(row=ri, column=1, sticky="e", padx=14)
                self.cfg_vars.append((label, sec, key, typ, extra, v))
            tk.Frame(c, bg=CARD, height=8).grid(row=len(items) + 1, column=0)
        b = tk.Frame(foot, bg=BG); b.pack(fill="x", padx=4, pady=(8, 0))
        flat_button(b, "Salvar", self._save_cfg, GO, big=True).pack(side="left")
        flat_button(b, "Desfazer alterações", self._fill_cfg, NEUTRAL, fg=TEXT).pack(side="left", padx=8, fill="y")
        flat_button(b, "Configuração avançada (config.toml)", lambda: os.startfile(ROOT / "config.toml"), NEUTRAL,
                    fg=TEXT).pack(side="left", fill="y")
        self.cfg_msg = lbl(foot, "", 10, bg=BG); self.cfg_msg.pack(anchor="w", padx=4, pady=(4, 6))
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
            elif typ == "dir":   # lista de direções do canto: a interface mostra a 1ª ([] = desligado)
                lst = [val] if isinstance(val, str) else (val or [])
                v.set(lst[0] if lst else "desligado")
            else: v.set("" if val is None else str(val))
            self.cfg_loaded[(sec, key)] = v.get() if typ is not bool else bool(val)
            if typ is float and val is not None: self.cfg_loaded[(sec, key)] = float(val)
            if typ is int and val is not None: self.cfg_loaded[(sec, key)] = val
        self.cfg_msg.config(text="")

    def _save_cfg(self):
        changes, vals = [], {}
        for label, sec, key, typ, extra, v in self.cfg_vars:
            if typ is bool: val = bool(v.get())
            elif typ == "choice":
                val = v.get()
                if val not in extra: continue
            elif typ == "dir":
                if v.get() == self.cfg_loaded.get((sec, key)) or v.get() not in extra: continue
                val = [] if v.get() == "desligado" else [v.get()]
                changes.append((sec, key, val)); vals[key] = val; continue
            else:
                try: val = float(v.get().replace(",", ".")) if typ is float else int(v.get())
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
            self.cfg_msg.config(text="Nada mudou.", fg=MUTED); return
        try:
            save_local(changes)
        except Exception as e:
            messagebox.showerror("NxB", f"Não consegui gravar o config.local.toml: {e}"); return
        self._fill_cfg()
        self.cfg_msg.config(text=f"Salvo às {datetime.now():%H:%M:%S} ({len(changes)} alteração(ões)).", fg=GREEN)


def _show_existing() -> bool:
    """Interface já aberta? Traz a janela dela para frente (restaura se minimizada) e devolve True."""
    import win32con, win32gui
    found = []
    def cb(h, _):
        if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h).endswith("NxB Automation") \
                and win32gui.GetClassName(h) == "TkTopLevel":
            found.append(h)
    win32gui.EnumWindows(cb, None)
    for h in found:
        try:
            if win32gui.IsIconic(h): win32gui.ShowWindow(h, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(h)
        except Exception: pass
        return True
    return False


def main():
    try: __import__("ctypes").windll.shcore.SetProcessDpiAwareness(1)   # texto nítido em telas com escala
    except Exception: pass
    # UMA interface só: duas janelas mostrariam/comandariam o mesmo farm. Mutex do Windows (some sozinho se a janela fechar/travar).
    import win32event, win32api, winerror
    _mutex = win32event.CreateMutex(None, False, "Local\\NxB_Automation_GUI")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        for _ in range(20):            # a outra pode estar abrindo agora (dois cliques seguidos): espera a janela dela aparecer
            if _show_existing(): return 0
            time.sleep(0.25)
        return 0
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
