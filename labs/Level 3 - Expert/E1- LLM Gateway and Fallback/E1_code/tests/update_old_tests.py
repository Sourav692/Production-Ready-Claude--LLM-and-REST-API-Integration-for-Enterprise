"""Some old tests describe the time before the gateway. This changes them.

python update_old_tests.py path/to/tests_f3

Every change is one of these: the app has a gateway instead of the client of the SDK, a failure has to last for two
models with two attempts each, or the price now comes from the model in the answer. Running it twice is harmless."""
import sys
from pathlib import Path

CHANGES = {
    "test_app.py": [
        ("isinstance(first, anthropic.AsyncAnthropic) and first.max_retries == 2 and first.timeout == 60",
         "isinstance(first.client, anthropic.AsyncAnthropic) and first.client.max_retries == 1 and first.client.timeout == 40"),
        ('(["429"] * 3, 503', '(["429"] * 4, 503'), ('(["529"] * 3, 503, "busy"', '(["529"] * 4, 503, "busy"'),
        ('(["500"] * 3, 503', '(["500"] * 4, 503'), ('(["html"], 503, "busy"', '(["html"] * 2, 503, "busy"'),
        ('(["504"] * 3, 504', '(["504"] * 4, 504'),
        ('[(["529"] * 3, 503), (["400"], 500), (["html"], 503)]', '[(["529"] * 4, 503), (["400"], 500), (["html"], 503)]'),
        ('app.state.claude, "timeout", 0.3', 'app.state.claude.client, "timeout", 0.3')],
    "test_ask_api.py": [('(["529"] * 3, 503', '(["529"] * 4, 503')],
    "test_receipts_api.py": [('(["529"] * 3, 503', '(["529"] * 4, 503')],
    "test_door.py": [("    assert app.app.state.gate.inside == 0\n\n\ndef test_door_a_refused",
                      "    time.sleep(0.2)  # the app settles the cost after the last word\n"
                      "    assert app.app.state.gate.inside == 0\n\n\ndef test_door_a_refused")],
    "test_repair.py": [('repair, "MODEL", "some-new-model"', 'repair, "cost", lambda model, usage: None')],
    "test_run_agent.py": [('agent, "MODEL", "new-model"', 'agent, "cost", lambda model, usage: None')],
}


def main(folder: Path) -> None:
    for name, changes in CHANGES.items():
        path = folder / name
        if not path.exists():
            print(f"{name}: not here, skipped")
            continue
        text = path.read_text(encoding="utf-8")
        done = 0
        for old, new in changes:
            if new in text:
                continue
            if text.count(old) != 1:
                sys.exit(f"{name}: this line is not there once, so nothing was changed in this file:\n{old}")
            text, done = text.replace(old, new), done + 1
        path.write_text(text, encoding="utf-8")
        print(f"{name}: {done} changes")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
