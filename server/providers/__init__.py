"""Sélection du fournisseur par LLM_PROVIDER (défaut : anthropic). Ajouter un fournisseur = une classe LLMProvider."""
from __future__ import annotations

import os

from server.providers.base import LLMProvider


def get_provider() -> LLMProvider:
    name = os.environ.get("LLM_PROVIDER", "anthropic").strip() or "anthropic"
    if name == "anthropic":
        from server.providers.anthropic_provider import AnthropicProvider
        return AnthropicProvider()
    if name == "replay":
        from server.providers.replay import ReplayProvider
        return ReplayProvider()
    raise SystemExit(f"LLM_PROVIDER inconnu : {name}")
