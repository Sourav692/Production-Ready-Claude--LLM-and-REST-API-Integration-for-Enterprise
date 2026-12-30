"""Challenge: rerun a cut-off answer with more room, but never plan to spend more than the budget."""
from first_call import MODEL, SYSTEM, Truncated, call_claude, client, cost, price, text_of


class OverBudget(RuntimeError):
    """The next call could cost more than what is left. It was not sent."""


def ask_within(question: str, budget: float, max_tokens: int = 1024, ceiling: int = 16_000) -> str:
    messages = [{"role": "user", "content": question}]
    prompt = client.messages.count_tokens(model=MODEL, system=SYSTEM, messages=messages).input_tokens
    spent = 0.0
    while True:
        worst = price(MODEL, prompt, max_tokens)
        if worst is None:
            raise ValueError(f"no price for {MODEL}, so no budget can be kept")
        if spent + worst > budget:
            raise OverBudget(f"spent ${spent:.6f}, next call up to ${worst:.6f}, budget ${budget:.6f}")
        try:
            return text_of(call_claude(messages, max_tokens=max_tokens))
        except Truncated as e:
            # A full context window does not get better with a higher limit.
            if e.reason != "max_tokens" or max_tokens >= ceiling:
                raise
            spent += cost(MODEL, e.message.usage) or worst
            max_tokens = min(max_tokens * 2, ceiling)
