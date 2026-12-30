"""Make code/starter from code/solution. Run it after every change to the solution."""
import shutil
from pathlib import Path

CODE = Path(__file__).resolve().parent / "code"
SOL, OUT = CODE / "solution", CODE / "starter"


def edit(name, *changes):
    """Each change is (start, end, new): replace from start up to, not including, end."""
    s = (SOL / name).read_text()
    for start, end, new in changes:
        assert s.count(start) == 1, (name, start, s.count(start))
        i = s.index(start)
        s = s[:i] + new + s[s.index(end, i + 1):]
    (OUT / name).write_text(s)


OUT.mkdir(exist_ok=True)
EDITED = {"first_call.py", "policy.py", "agent.py", "context_budget.py", "why_miss.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix in (".py", ".md", ".txt") and path.name not in EDITED:
        shutil.copy(path, OUT)
edit("first_call.py",
     ("    if model not in PRICES:", "\n\n\ndef cost(", '''    # TODO step 2: read costs the share in PRICES, written WRITE_5M and written_1h WRITE_1H times the input price.
    # For Haiku, all four kinds of input together decide whether the prompt is long.
    if model not in PRICES:
        return None
    per_input, per_output, share = PRICES[model]
    if model == "claude-haiku-5-5" and input_tokens > 100_000:
        per_input, per_output, share = LONG_HAIKU
    return (input_tokens * per_input + output_tokens * per_output) / 1_000_000'''),
     ("    one_hour = usage.cache_creation", "\n\n\ndef all_input(", '''    # TODO step 2: give price() the cached tokens too. usage.cache_creation_input_tokens holds both kinds of writes,
    # and usage.cache_creation.ephemeral_1h_input_tokens says how many are for 1 hour. Every field can be None.
    if usage.cache_creation_input_tokens or usage.cache_read_input_tokens:
        return None
    return price(model, usage.input_tokens, usage.output_tokens)'''),
     ("    return usage.input_tokens + (", "\n# [/cost]", '''    # TODO step 2: add the tokens that were read from the cache and the ones that were written to it.
    return usage.input_tokens'''),
     ('    if cache not in (None, "system"', "    return body\n# [/request]", '''    # TODO step 2: refuse a value that is not in the list above.
    # "system" and "conversation": send system as a list with one text block that has cache_control.
    # "conversation": also put cache_control at the top level of the body.
'''))
edit("policy.py",
     ('    return [{"role": "user", "content": f"Today', "\n# [/prompt]", '''    # TODO step 3: put today's date into this message, before the question.
    return [{"role": "user", "content": f"<question>\\n{text}\\n</question>"}]'''),
     ("    return await call_claude_async(client, question(", "\n# [/advise]", '''    # TODO step 3: send SYSTEM without any change, and ask for the cache.
    system = f"Today is {today.isoformat()}.\\n\\n{SYSTEM}"
    return await call_claude_async(client, question(text, today), system=system, **options)'''),
     ("    first = await asyncio.gather(", "\n# [/first_alone]", '''    # TODO step 3: the first call alone, then the others.
    return await asyncio.gather(*map(one, calls), return_exceptions=True)'''))
edit("agent.py",
     ("            msg = await call_claude_async(client, messages, system=system", "        except ClaudeStopped as e:", '''            # TODO step 4: every turn sends all of this again. Ask for the cache.
            msg = await call_claude_async(client, messages, system=system, tools=definitions, **options)
'''))
edit("context_budget.py",
     ("    texts = [message", "\n# [/size]", '''    # TODO step 5: collect the text of the user messages. content is a string or a list of blocks, and only blocks of
    # the type "text" count. Return each ID once, in the order in which it appears.
    return []'''),
     ("    *history, latest = messages", "\n# [/fit]", '''    # TODO step 5:
    # 1. Raise ValueError if the latest message holds a tool_result.
    # 2. Return messages if size() is not over the limit.
    # 3. Raise TooLong if the latest message alone, with system and tools, is over the limit. Nothing is paid yet.
    # 4. Ask for the summary: the history plus SUMMARISE, with the same system, tools and options, and the cache for a
    #    conversation. Raise ClaudeStopped if the stop reason is not "end_turn".
    # 5. Build one user message: the summary with the order_ids() of the history, then the blocks of the latest message.
    # 6. Log the sizes, and raise TooLong if the result is still over the limit.
    return messages'''))
(OUT / "why_miss.py").write_text('''"""Why did the cache miss? Compares fingerprints of two requests. They hold no text, so you may log them."""


# TODO challenge: one (name, hash) for each part of the request, in the order of the cache.
def fingerprint(body: dict) -> list[tuple[str, str]]:
    """Names: model, tools.0, tools.1, ..., system, settings, messages.0, messages.1, ..."""
    return []


def first_change(before: list[tuple[str, str]], after: list[tuple[str, str]]) -> str | None:
    """The name of the first part that is different, or None. New messages at the end are not a change."""
    return None
''')
