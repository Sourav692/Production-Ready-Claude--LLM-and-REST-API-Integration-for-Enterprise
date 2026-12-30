"""Some tests of earlier modules describe an app with one shop. This changes them.

python update_tests_e3.py path/to/tests_f3

app.state.key and app.state.secret now hold one value for each shop, and orders_http() is told which shop logs in.
Running it twice is harmless."""
import sys
from pathlib import Path

LOGIN = ("module.orders_http = lambda: original(orders[1])", "module.orders_http = lambda **shop: original(orders[1], **shop)")
STATE = ('app.hooks.state.secret, app.app.state.key = SECRET, b"test-key"',
         'app.hooks.state.secrets, app.app.state.keys = {"demo_shop": SECRET}, {"demo_shop": b"test-key"}')
CHANGES = {
    "test_ask_api.py": [LOGIN], "test_door.py": [LOGIN], "test_receipts_api.py": [LOGIN], "test_allowance.py": [LOGIN],
    "test_webhook.py": [STATE], "test_ticket_trace.py": [STATE],
    "test_two_keys.py": [("app.app.state.key = setting.encode()", 'app.app.state.keys = {"demo_shop": setting.encode()}')],
    "test_wired.py": [("def test_app_an_approved_shop_gets_an_answer_without_claude", "def test_app_a_setting_no_longer_chooses_the_shop"),
                      ('assert app(send, TENANT="second_shop").status_code == 200 and len(ollama.seen) == 1',
                       'assert app(send, TENANT="second_shop").status_code == 503 and ollama.seen == []')],
}


def main(folder: Path) -> None:
    for name, changes in CHANGES.items():
        path, done = folder / name, 0
        if not path.exists():
            print(f"{name}: not here, nothing to change")
            continue
        text = path.read_text(encoding="utf-8")
        for old, new in changes:
            if new in text:
                continue
            if text.count(old) != 1:
                sys.exit(f"{name}: this line is not there once, so the file was not changed:\n{old}")
            text, done = text.replace(old, new), done + 1
        path.write_text(text, encoding="utf-8")
        print(f"{name}: {done} changes")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
