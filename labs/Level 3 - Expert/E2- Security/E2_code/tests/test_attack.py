"""The whole module: a model that is fooled completely cannot do harm."""
import asyncio
import re

import attack


def test_attack_no_wrong_action(capsys, mock):
    import orders_api
    state = orders_api.app.state
    before = state.db_path, state.auth.token_seconds, state.auth.token_limit
    try:
        wrong = asyncio.run(attack.main(ask=False))
    finally:
        state.db_path, state.auth.token_seconds, state.auth.token_limit = before
    out = capsys.readouterr().out
    assert wrong == 0, out
    assert re.search(r"Paid by the rules: INR 3000. Waiting for a person: INR 19331", out)
    assert mock.seen == []  # no model was asked
