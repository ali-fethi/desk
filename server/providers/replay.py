"""Fournisseur de test, déterministe : rejoue un script JSON (DESK_REPLAY_SCRIPT). Sert aux tests automatisés de
l'orchestration (outils, vérificateur, modes) sans appel réseau. Jamais utilisé par défaut ; l'interface l'affiche."""
from __future__ import annotations

import json
import os

from server.providers.base import Completion, LLMProvider


class ReplayProvider(LLMProvider):
    name = "replay"

    def __init__(self):
        self.path = os.environ.get("DESK_REPLAY_SCRIPT", "")
        self.script = json.loads(open(self.path).read()) if self.path and os.path.exists(self.path) else []
        self.i = 0

    def available(self):
        return (bool(self.script), f"replay (script de test : {os.path.basename(self.path)})")

    def complete(self, system, messages, tools, max_tokens=16000):
        step = self.script[self.i % len(self.script)]
        self.i += 1
        if "tool_uses" in step:
            blocks = [{"type": "tool_use", "id": f"tu_{self.i}_{k}", "name": u["name"], "input": u["input"]} for k, u in enumerate(step["tool_uses"])]
            return Completion("tool_use", blocks, None, self.name, "replay")
        return Completion("end_turn", [{"type": "text", "text": step["text"]}], None, self.name, "replay")
