"""Trava de recursos premium. Qualquer ação que possa gastar moeda premium deve chamar
ctx.premium('motivo') ANTES de executar. Por padrão sempre bloqueia (PremiumBlocked)."""


class PremiumBlocked(RuntimeError):
    pass


class PremiumGate:
    def __init__(self, allowed: bool = False):
        self.allowed = allowed  # só muda por decisão explícita do usuário (config/flag CLI)

    def check(self, reason: str):
        if not self.allowed:
            raise PremiumBlocked(f"Ação premium bloqueada: {reason}")
