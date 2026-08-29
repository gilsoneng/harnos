"""Backends de memória: estrutural (Graphify), semântico (vector+rerank), wiki (Obsidian).

Cada backend tem um caminho REAL (ferramenta externa) e um FALLBACK offline, para que o
router funcione mesmo sem as ferramentas instaladas. Ver ../../../STATUS_REPORT.md.
"""
from .base import Backend, Result

__all__ = ["Backend", "Result"]
