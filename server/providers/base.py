"""Interface commune des fournisseurs de modèle. Le reste du Desk ne connaît que ce format neutre.

Message neutre : {"role": "user"|"assistant", "content": [bloc, ...], "raw": <optionnel, propre au fournisseur>}
Blocs neutres :
  {"type": "text", "text": str}
  {"type": "tool_use", "id": str, "name": str, "input": dict}
  {"type": "tool_result", "tool_use_id": str, "content": str, "is_error": bool}
Outil : {"name": str, "description": str, "input_schema": JSON Schema}
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Completion:
    stop_reason: str            # "end_turn" | "tool_use" | "max_tokens" | "refusal" | autre
    blocks: list                # blocs neutres (text, tool_use)
    raw: object = None          # contenu brut à rejouer tel quel au tour suivant (même fournisseur)
    provider: str = ""
    model: str = ""
    usage: dict = field(default_factory=dict)


class ProviderError(RuntimeError):
    pass


class LLMProvider:
    name = "base"

    def available(self) -> tuple[bool, str]:
        raise NotImplementedError

    def complete(self, system: str, messages: list, tools: list, max_tokens: int = 16000) -> Completion:
        raise NotImplementedError

    def stream(self, system: str, messages: list, tools: list, max_tokens: int = 16000):
        """Générateur : ("text", fragment)… puis ("final", Completion). Par défaut, sans streaming réel."""
        c = self.complete(system, messages, tools, max_tokens)
        for b in c.blocks:
            if b["type"] == "text":
                yield "text", b["text"]
        yield "final", c
