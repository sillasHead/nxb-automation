"""Configuração editável pelo usuário (config.toml na raiz). Padrões no código; o arquivo só sobrescreve o que definir."""
import logging, tomllib
from .engine_paths import ROOT

log = logging.getLogger("nxb")

DEFAULTS = {
    "derrotas": {"max_derrotas_seguidas": 3, "janela_rodadas": 10, "max_taxa_derrota": 0.6},
    "erros": {"max_erros_por_estado": 3, "max_mesmo_erro_seguido": 3, "max_reinicios_por_hora": 3, "permitir_reiniciar_jogo": True, "nunca_parar": False},
    "limpeza": {"ligada": True, "dias": 7, "max_mb": 1500},
    "manutencao": {"checar_a_cada_min": [4, 6], "esperar_no_max_horas": 3},
    "uso_humano": {"pausar_se_eu_mexer": True, "segundos_sem_mexer_para_retomar": 10},
    "humanizacao": {"pausa_entre_acoes_s": [0.2, 0.7], "variacao_clique_px": 2},
    "aviso": {"bipe_ao_parar": True},
    "farm": {"rodadas": 3, "esperar_coracoes": True, "aceitar_lp_armazenado": True,
             "auto_parado_segundos": 20, "usar_ultimate": False, "usar_dash_final": True, "usar_skill_inicio": True, "skill_inicio_espera_s": 0.5, "skill_inicio_botao": [1355, 535], "dash_botao": [1220, 815], "dash_antecedencia_s": 2.5, "dash_atraso_padrao_s": 11.0, "sem_progresso_segundos": 30, "destravar_modo": "circulo", "destravar_segundos": 1.5, "destravar_max_por_batalha": 3, "travado_segundos": 60, "erro_servidor_tentativas": 5, "erro_servidor_espera_s": [5, 15]},
}


def _load():
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    # config.toml (no GitHub, padrões de todos) e depois config.local.toml (SÓ desta máquina, fora do GitHub: personagem,
    # posição das skills, preferências pessoais). O local sobrescreve o geral, inclusive dentro de [fluxo.<nome>].
    for name in ("config.toml", "config.local.toml"):
        p = ROOT / name
        if not p.exists():
            continue
        try:
            user = tomllib.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            log.error("%s inválido (%s): ignorado.", name, e); continue
        for sec, vals in user.items():
            if sec in ("fluxo", "perfil"):
                for fl, fv in vals.items():
                    cfg.setdefault(sec, {}).setdefault(fl, {}).update(fv)
            else:
                cfg.setdefault(sec, {}).update(vals)
    return cfg


CFG = _load()
_mtime = None


def reload_if_changed() -> bool:
    """Relê config.toml/config.local.toml se algum foi salvo desde a última leitura (chamado a cada rodada)."""
    global _mtime
    stamp = tuple((ROOT / n).stat().st_mtime if (ROOT / n).exists() else 0 for n in ("config.toml", "config.local.toml"))
    if _mtime is None:
        _mtime = stamp; return False
    if stamp == _mtime:
        return False
    _mtime = stamp
    new = _load()
    CFG.clear(); CFG.update(new)
    log.info("config.toml alterado: configurações recarregadas.")
    return True


reload_if_changed()


# Botões de skill na batalha (tela 1600x900). Podem ser sobrescritos em [botoes] do config.toml.
BOTOES_PADRAO = {"alta": [1355, 535], "meio": [1230, 650], "baixa": [1220, 815], "ultimate": [1520, 540]}

PERFIL_KEYS = ("usar_skill_inicio", "skill_inicio_espera_s", "skill_inicio_botao", "usar_dash_final", "dash_botao",
               "dash_antecedencia_s", "usar_ultimate")


def get(section: str, key: str):
    """Valor de [section]. Para chaves de skill em [farm], o PERFIL do personagem ativo ([perfil.<nome>], escolhido em
    [farm] perfil = "<nome>") tem prioridade."""
    v = None
    if section == "farm" and key in PERFIL_KEYS:
        nome = CFG.get("farm", {}).get("perfil")
        v = CFG.get("perfil", {}).get(nome, {}).get(key) if nome else None
    if v is None:
        v = CFG[section][key]
    if key.endswith("_botao") and isinstance(v, str):   # nome de botão ("alta", "baixa"...) -> coordenadas de [botoes]
        v = CFG.get("botoes", {}).get(v, BOTOES_PADRAO.get(v))
        if v is None:
            raise KeyError(f"Botão '{v}' não existe em [botoes] do config.toml")
    return v


def flow_get(flow: str, key: str, default=None):
    """Valor de um fluxo: [fluxo.<nome>] no config.toml; senão [farm]; senão `default`."""
    v = CFG.get("fluxo", {}).get(flow, {}).get(key)
    if v is None:
        v = CFG.get("farm", {}).get(key, default)
    return v
