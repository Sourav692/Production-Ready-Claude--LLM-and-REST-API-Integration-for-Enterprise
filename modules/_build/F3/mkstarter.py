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
        s = s[:i] + new + s[s.index(end, i + 1) if end else i + len(start):]
    (OUT / name).write_text(s)


OUT.mkdir(exist_ok=True)
shutil.copy(SOL / "mock_claude.py", OUT)
edit("first_call.py",
     ("client = Anthropic(timeout=120, max_retries=2)", None,
      "client = Anthropic()  # TODO step 6: a timeout of 120 seconds, two retries"),
     ("    if model not in PRICES:", "\n\ndef cost(", '''    # TODO step 4: None for a model that is not in PRICES. Otherwise tokens times price,
    # divided by a million. Haiku has a higher price when the prompt is over 100,000 tokens.
    return None
'''),
     ('    reason = msg.stop_reason\n    if reason in', "# [/stops]", '''    # TODO step 3: raise Truncated, Refused or ClaudeStopped unless stop_reason is end_turn.
    # An end_turn without any text is an error too.
    return msg
'''),
     ("        if not isinstance(msg, Message)", "    except anthropic.APIError", '''        # TODO step 6: a proxy can answer 200 with a web page, and then msg is a str.
        # Raise anthropic.APIConnectionError(message=..., request=None).
'''),
     ("        log.error(", "        raise\n    record", '''        # TODO step 4: log the error's type, its status_code, its request_id and the seconds.
        # A timeout has neither of the two, so read them with getattr(e, ..., None).
'''),
     ("    usage, dollars = msg.usage", "\n\ndef ask", '''    # TODO step 4: one log.info line with request_id, model, stop, in, out, thinking, cost, seconds.
    # Never log the question or the answer.
    pass
'''),
     ("    match error:\n", "# [/explain]", '''    # TODO step 6: a clear sentence for Truncated, for Refused, and for failures that may pass
    # (RateLimitError, InternalServerError, APIConnectionError).
    return "Something is wrong on our side. A person will look at it."
'''))
edit("chat.py",
     ("        msg = call_claude([*self.messages", "        return text_of(msg)", '''        # TODO step 5: send the whole history plus the new question.
        # After a finished answer, add the question and msg.content to self.messages.
        msg = call_claude([question], system=self.system, **options)
'''))
