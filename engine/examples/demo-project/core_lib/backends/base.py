from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Result:
    source: str          # de onde veio (arquivo, símbolo, nota)
    score: float         # relevância (maior = melhor)
    snippet: str         # trecho de contexto


class Backend:
    name: str = ""

    def available(self) -> bool:
        """True se a ferramenta real está disponível; senão usa fallback."""
        return False

    def search(self, query: str, k: int = 5) -> list[Result]:
        raise NotImplementedError


def tokens(text: str) -> set[str]:
    import re
    return {t for t in re.split(r"[^a-z0-9_]+", text.lower()) if len(t) > 1}
