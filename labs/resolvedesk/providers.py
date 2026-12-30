from dataclasses import dataclass
from typing import Protocol

import anthropic
import httpx

from gateway import is_transient


class ProviderDown(Exception):
    """A temporary failure. Trying another provider makes sense."""


@dataclass
class Reply:
    text: str
    provider: str
    model: str


class Provider(Protocol):
    name: str
    async def complete(self, system: str, text: str) -> Reply: ...


class ClaudeProvider:
    name = "claude"

    def __init__(self, client: anthropic.AsyncAnthropic, model: str):
        self.client, self.model = client, model

    async def complete(self, system: str, text: str) -> Reply:
        try:
            msg = await self.client.messages.create(
                model=self.model, max_tokens=4096, system=system,
                messages=[{"role": "user", "content": text}])
        except anthropic.APIError as e:
            if is_transient(e):
                raise ProviderDown(self.name) from e
            raise
        if msg.stop_reason != "end_turn":
            raise ValueError(f"Unusable answer: {msg.stop_reason}")
        out = "".join(b.text for b in msg.content if b.type == "text")
        return Reply(out, self.name, msg.model)


class OllamaProvider:
    """A small model on your own laptop, through Ollama's local API."""
    name = "ollama"

    def __init__(self, http: httpx.AsyncClient, model: str):
        self.http, self.model = http, model

    async def complete(self, system: str, text: str) -> Reply:
        try:
            r = await self.http.post("http://localhost:11434/api/chat", json={
                "model": self.model, "stream": False,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": text}]})
        except httpx.TransportError as e:
            raise ProviderDown(self.name) from e
        if r.status_code == 429 or r.status_code >= 500:
            raise ProviderDown(self.name)
        r.raise_for_status()
        return Reply(r.json()["message"]["content"], self.name, self.model)


async def complete_with_fallback(providers: list[Provider], allowed: set[str],
                                 system: str, text: str) -> Reply:
    """`allowed` is the tenant's approved list: where may its data go?"""
    last: Exception | None = None
    for p in providers:
        if p.name not in allowed:
            continue
        try:
            return await p.complete(system, text)
        except ProviderDown as e:
            last = e
    raise ProviderDown("no approved provider available") from last
