"""Registro de providers por tipo de recurso."""
from __future__ import annotations

from .agent import AgentProvider
from .base import Ctx, Provider, Resource
from .client_binding import ClientBindingProvider
from .external import ExternalProvider
from .guardrails import GuardrailsProvider
from .instruction_file import InstructionFileProvider
from .library import LibraryProvider
from .mcp_server import McpServerProvider
from .sandbox import SandboxProvider
from .service import ServiceProvider

REGISTRY: dict[str, Provider] = {
    p.kind: p
    for p in (
        InstructionFileProvider(),
        McpServerProvider(),
        ClientBindingProvider(),
        ServiceProvider(),
        ExternalProvider(),
        LibraryProvider(),
        GuardrailsProvider(),
        SandboxProvider(),
        AgentProvider(),
    )
}


def get(kind: str) -> Provider:
    if kind not in REGISTRY:
        raise KeyError(f"tipo de recurso desconhecido: '{kind}'")
    return REGISTRY[kind]


__all__ = ["REGISTRY", "get", "Ctx", "Resource", "Provider"]
