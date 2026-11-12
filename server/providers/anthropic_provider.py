"""Fournisseur Anthropic (Claude). Clé : ANTHROPIC_API_KEY. Modèle : LLM_MODEL (défaut claude-opus-5-5)."""
from __future__ import annotations

import os

from server.providers.base import Completion, LLMProvider, ProviderError


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self):
        self.model = os.environ.get("LLM_MODEL", "claude-opus-5-5").strip() or "claude-opus-5-5"
        self.effort = os.environ.get("LLM_EFFORT", "medium").strip() or "medium"
        self._client = None

    def available(self):
        if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
            return False, "ANTHROPIC_API_KEY absente de .env : le professeur ne peut pas répondre."
        return True, f"{self.name} · {self.model}"

    @property
    def client(self):
        if self._client is None:
            import anthropic
            # base_url explicite : ignore un ANTHROPIC_BASE_URL hérité d'un autre outil
            self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"].strip(),
                                               base_url=os.environ.get("DESK_ANTHROPIC_BASE_URL", "https://api.anthropic.com"))
        return self._client

    def _to_api(self, messages):
        out = []
        for m in messages:
            if m["role"] == "assistant" and m.get("raw_provider") == self.name and m.get("raw") is not None:
                out.append({"role": "assistant", "content": m["raw"]})  # rejoué tel quel (blocs de réflexion inclus)
                continue
            blocks = []
            for b in m["content"]:
                if b["type"] == "text":
                    blocks.append({"type": "text", "text": b["text"]})
                elif b["type"] == "tool_use":
                    blocks.append({"type": "tool_use", "id": b["id"], "name": b["name"], "input": b["input"]})
                elif b["type"] == "tool_result":
                    blocks.append({"type": "tool_result", "tool_use_id": b["tool_use_id"], "content": b["content"],
                                   "is_error": bool(b.get("is_error"))})
            out.append({"role": m["role"], "content": blocks})
        return out

    def _params(self, system, messages, tools, max_tokens):
        return dict(
            model=self.model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=self._to_api(messages),
            tools=[{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]} for t in tools],
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )

    def _wrap(self, resp):
        blocks = []
        for b in resp.content:
            if b.type == "text":
                blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": dict(b.input)})
        raw = [b.model_dump(exclude_none=True) for b in resp.content]
        return Completion(stop_reason=resp.stop_reason or "", blocks=blocks, raw=raw, provider=self.name, model=resp.model,
                          usage=resp.usage.model_dump() if resp.usage else {})

    def _errors(self):
        import anthropic
        return anthropic

    def complete(self, system, messages, tools, max_tokens=16000):
        ok, why = self.available()
        if not ok:
            raise ProviderError(why)
        anthropic = self._errors()
        try:
            resp = self.client.beta.messages.create(**self._params(system, messages, tools, max_tokens))
        except anthropic.AuthenticationError as e:
            raise ProviderError(f"Clé API refusée : {e}") from e
        except anthropic.RateLimitError as e:
            raise ProviderError(f"Limite de débit atteinte, réessayer : {e}") from e
        except anthropic.APIStatusError as e:
            raise ProviderError(f"Erreur de l'API ({e.status_code}) : {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise ProviderError(f"Connexion à l'API impossible : {e}") from e
        return self._wrap(resp)

    def stream(self, system, messages, tools, max_tokens=16000):
        ok, why = self.available()
        if not ok:
            raise ProviderError(why)
        anthropic = self._errors()
        try:
            with self.client.beta.messages.stream(**self._params(system, messages, tools, max_tokens)) as s:
                for ev in s:
                    if ev.type == "content_block_delta" and getattr(ev.delta, "type", "") == "text_delta":
                        yield "text", ev.delta.text
                final = s.get_final_message()
        except anthropic.AuthenticationError as e:
            raise ProviderError(f"Clé API refusée : {e}") from e
        except anthropic.RateLimitError as e:
            raise ProviderError(f"Limite de débit atteinte, réessayer : {e}") from e
        except anthropic.APIStatusError as e:
            raise ProviderError(f"Erreur de l'API ({e.status_code}) : {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise ProviderError(f"Connexion à l'API impossible : {e}") from e
        yield "final", self._wrap(final)
