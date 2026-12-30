"""One small request to Claude, and what the answer says about your limits. Against the real API this is billed."""
from anthropic import Anthropic

from first_call import MODEL

with Anthropic() as client:
    answer = client.messages.with_raw_response.create(
        model=MODEL, max_tokens=100, messages=[{"role": "user", "content": "Say hello."}])
print("asked", client.base_url)
found = {name: value for name, value in sorted(answer.headers.items()) if name.startswith("anthropic-ratelimit-")}
print("\n".join(f"{name}: {value}" for name, value in found.items()) or "no headers about limits")
