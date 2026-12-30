import os
from anthropic import Anthropic

client = Anthropic()  # reads ANTHROPIC_API_KEY from the environment
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-6")


def ask(question: str) -> str:
    msg = client.messages.create(
        model=MODEL,
        max_tokens=4096,  # thinking tokens count toward this too
        system="You are a support analyst. Answer in two sentences.",
        messages=[{"role": "user", "content": question}],
    )
    if msg.stop_reason != "end_turn":
        raise RuntimeError(f"Unexpected stop: {msg.stop_reason}")
    print(msg._request_id, msg.usage.input_tokens, msg.usage.output_tokens)
    # don't assume content[0]: the first block may be thinking
    return "".join(b.text for b in msg.content if b.type == "text")


if __name__ == "__main__":
    print(ask("Customer was charged twice. What should we check first?"))
