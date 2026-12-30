import time
from dataclasses import dataclass, field

import anthropic

# USD per million tokens (input, output, cache read multiplier)
# Checked December 2026. Keep these in config in production.
PRICES = {
    "claude-opus-5-6": (4.0, 20.0, 0.05),
    "claude-sonnet-5-6": (2.0, 10.0, 0.05),
}


def cost_usd(model: str, usage) -> float:
    inp, out, read = PRICES[model]
    return (
        usage.input_tokens * inp
        + (usage.cache_creation_input_tokens or 0) * inp * 1.25  # 5-minute cache
        + (usage.cache_read_input_tokens or 0) * inp * read
        + usage.output_tokens * out
    ) / 1_000_000


@dataclass
class Breaker:
    threshold: int = 5
    cooldown: float = 30.0
    failures: int = 0
    opened_at: float | None = None

    def allow(self, now: float) -> bool:
        # lets requests through again after the cooldown (half-open)
        return self.opened_at is None or now - self.opened_at >= self.cooldown

    def record(self, ok: bool, now: float) -> None:
        if ok:
            self.failures, self.opened_at = 0, None
            return
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = now


def is_transient(e: anthropic.APIError) -> bool:
    if isinstance(e, anthropic.APIConnectionError):
        return True
    return isinstance(e, anthropic.APIStatusError) and (
        e.status_code == 429 or e.status_code >= 500)


@dataclass
class Gateway:
    client: anthropic.AsyncAnthropic
    route: list[str]
    clock: object = time.monotonic
    breakers: dict[str, Breaker] = field(default_factory=dict)

    async def create(self, **kwargs):
        last: Exception | None = None
        for model in self.route:
            breaker = self.breakers.setdefault(model, Breaker())
            if not breaker.allow(self.clock()):
                continue
            try:
                msg = await self.client.messages.create(model=model, **kwargs)
            except anthropic.APIError as e:
                if not is_transient(e):
                    raise  # another model won't fix a 400 or 401
                breaker.record(False, self.clock())
                last = e
                continue
            breaker.record(True, self.clock())
            return msg, cost_usd(model, msg.usage)
        raise RuntimeError("All models unavailable") from last
