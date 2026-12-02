"""Configuração editável pelo usuário (config.toml na raiz). Padrões no código; o arquivo só sobrescreve o que definir."""
import logging, tomllib
from .engine_paths import ROOT

log = logging.getLogger("nxb")

DEFAULTS = {
    "derrotas": {"max_derrotas_seguidas": 3, "janela_rodadas": 10, "max_taxa_derrota": 0.6},
    "erros": {"max_erros_por_estado": 3, "max_mesmo_erro_seguido": 3, "max_reinicios_por_hora": 3, "permitir_reiniciar_jogo": True},
    "manutencao": {"checar_a_cada_min": [4, 6], "esperar_no_max_horas": 3},
    "uso_humano": {"pausar_se_eu_mexer": True, "segundos_sem_mexer_para_retomar": 10},
    "humanizacao": {"pausa_entre_acoes_s": [0.2, 0.7], "variacao_clique_px": 2},
    "aviso": {"bipe_ao_parar": True},
    "farm": {"rodadas": 3, "esperar_coracoes": True, "aceitar_lp_armazenado": True,
             "auto_parado_segundos": 20, "usar_ultimate": False, "usar_dash_final": True, "dash_botao": [1220, 815], "dash_antecedencia_s": 2.5, "dash_atraso_padrao_s": 11.0, "sem_progresso_segundos": 30, "destravar_modo": "circulo", "destravar_segundos": 1.5, "destravar_max_por_batalha": 3, "travado_segundos": 60, "erro_servidor_tentativas": 5, "erro_servidor_espera_s": [5, 15]},
}


def _load():
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    p = ROOT / "config.toml"
    if p.exists():
        try:
            user = tomllib.loads(p.read_text(encoding="utf-8"))
            for sec, vals in user.items():
                cfg.setdefault(sec, {}).update(vals)
        except Exception as e:
            log.error("config.toml inválido (%s): usando padrões.", e)
    return cfg


CFG = _load()


def get(section: str, key: str):
    return CFG[section][key]


def flow_get(flow: str, key: str, default=None):
    """Valor de um fluxo: [fluxo.<nome>] no config.toml; senão [farm]; senão `default`."""
    v = CFG.get("fluxo", {}).get(flow, {}).get(key)
    if v is None:
        v = CFG.get("farm", {}).get(key, default)
    return v
