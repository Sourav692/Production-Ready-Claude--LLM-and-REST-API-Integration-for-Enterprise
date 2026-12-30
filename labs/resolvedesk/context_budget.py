from anthropic import AsyncAnthropic


async def fit_context(client: AsyncAnthropic, model: str, system: str,
                      messages: list[dict], limit: int) -> list[dict]:
    """Return messages unchanged, or a fresh, shorter conversation.

    Call this between user turns, never while a tool call is waiting."""
    count = await client.messages.count_tokens(
        model=model, system=system, messages=messages)
    if count.input_tokens <= limit:
        return messages

    *history, latest = messages
    if len(history) < 2:
        raise ValueError("The latest message alone is too large")
    reply = await client.messages.create(
        model=model, max_tokens=4096, system=system,
        messages=history + [{"role": "user", "content":
            "Summarise this conversation for a handover: facts, order IDs, "
            "decisions, open questions. Do not add anything new."}],
    )
    if reply.stop_reason != "end_turn":
        raise RuntimeError(f"Summary failed: {reply.stop_reason}")
    summary = "".join(b.text for b in reply.content if b.type == "text")
    question = latest["content"]
    if isinstance(question, str):
        question = [{"type": "text", "text": question}]
    return [{"role": "user", "content": [
        {"type": "text", "text": f"<earlier_summary>{summary}</earlier_summary>"},
        *question]}]
