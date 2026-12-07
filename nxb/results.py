"""Vitórias/derrotas por rodada e a regra de parada (config.toml [derrotas]). Usado pelos fluxos de batalha."""
from collections import deque
from . import config


class TooManyLosses(RuntimeError):
    pass


class Results:
    def __init__(self):
        self.window = deque(maxlen=config.get("derrotas", "janela_rodadas"))
        self.streak = 0
        self.wins = self.losses = 0

    def record(self, won: bool):
        self.window.append(won)
        if won:
            self.wins += 1; self.streak = 0
        else:
            self.losses += 1; self.streak += 1
        self.check()

    def check(self):
        mx = config.get("derrotas", "max_derrotas_seguidas")
        if mx > 0 and self.streak >= mx:      # 0 = nunca parar por derrotas seguidas (ex.: deixar rodando de madrugada)
            raise TooManyLosses(f"{self.streak} derrotas seguidas (limite {mx}): parei para não gastar corações à toa.")
        n = len(self.window)
        if n == self.window.maxlen:
            rate = self.window.count(False) / n
            lim = config.get("derrotas", "max_taxa_derrota")
            if 0 < lim < 1 and rate > lim:        # 0 (ou 1) = nunca parar pela taxa de derrota
                raise TooManyLosses(f"Taxa de derrota {rate:.0%} nas últimas {n} rodadas (limite {lim:.0%}).")
