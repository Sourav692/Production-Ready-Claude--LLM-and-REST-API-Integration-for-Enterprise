"""batch.py: hand in, collect, sort the four ends, and never pay twice."""
import json
from types import SimpleNamespace

import anthropic
import pytest

import batch
import first_call
import gateway
import mock_batches
import spend
from prompts import PROMPTS

V1 = PROMPTS[("triage", "v1")]
TICKET = "Order ord_0001 was charged twice."


def errored(kind):
    return SimpleNamespace(type="errored", error=SimpleNamespace(error=SimpleNamespace(type=kind)))


def usage(**more):
    return anthropic.types.Usage(input_tokens=1000, output_tokens=100, **more)


# --- lab step 2: the price and the four ends ---

def test_a_batch_costs_half():
    normal, half = (first_call.cost("claude-sonnet-5-6", usage(service_tier=tier)) for tier in ("standard", "batch"))
    assert half == pytest.approx(normal / 2) and half == pytest.approx(0.0015)


def test_a_model_without_a_price_stays_unknown_in_a_batch():
    assert first_call.cost("claude-unknown", usage(service_tier="batch")) is None


@pytest.mark.parametrize("kind", ["api_error", "overloaded_error", "rate_limit_error", "timeout_error"])
def test_a_server_error_may_go_again(kind):
    assert batch.sort(errored(kind), V1, TICKET) == ("again", None, kind)


@pytest.mark.parametrize("kind", ["invalid_request_error", "authentication_error", "never_seen_before"])
def test_a_wrong_request_waits_for_a_person(kind):
    assert batch.sort(errored(kind), V1, TICKET) == ("broken", None, kind)


def test_expired_may_go_again():
    assert batch.sort(SimpleNamespace(type="expired"), V1, TICKET) == ("again", None, "expired")


def test_canceled_does_not_go_again():
    assert batch.sort(SimpleNamespace(type="canceled"), V1, TICKET)[0] == "canceled"


@pytest.mark.parametrize("event, state", [("refusal", "person"), ("cut", "person"), ("schema_enforcement_failed", "again")])
def test_succeeded_can_still_be_useless(night, mock, event, state):
    if event == "cut":  # there is no event for it: the answer simply does not fit
        night.add(TICKET)
        body = batch.params(V1, TICKET, "global") | {"max_tokens": 20}
        msg = night(lambda gate: gate.client.messages.create(**body))
    else:
        mock.next = [event]
        msg = night(lambda gate: gate.client.messages.create(**batch.params(V1, TICKET, "global")))
    found = batch.read(msg, V1, TICKET)
    assert found[0] == state and found[1] is None and found[2]


def test_labels_that_break_a_rule_go_to_a_person(monkeypatch):
    monkeypatch.setattr(batch, "finished", lambda msg: msg)
    monkeypatch.setattr(batch, "text_of", lambda msg: "{}")
    state, labels, why = batch.read(SimpleNamespace(), V1, TICKET)
    assert (state, labels) == ("person", None) and "category" in why


# --- lab step 3: hand in ---

def test_the_way_of_a_ticket(night):
    night.add(TICKET, "I forgot my password.")
    assert night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",))) == 2
    assert set(night.states().values()) == {"sent"}
    assert night(lambda gate: batch.collect(gate, night.db)) == 0
    assert set(night.states().values()) == {"done"}
    labels = json.loads(night.db.execute("SELECT result FROM tickets WHERE id = 't1'").fetchone()[0])
    assert labels["category"] == "billing"


def test_nothing_to_hand_in_makes_no_batch(night):
    assert night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",))) == 0
    assert not night.batches


def test_the_plan_is_written_before_the_call(night, monkeypatch):
    night.add(TICKET)
    seen = []

    async def spy(self, **body):
        seen.append(night.db.execute("SELECT batch_id, tickets FROM batches").fetchall()[0][:])
        raise KeyboardInterrupt  # as if the program ends here

    monkeypatch.setattr(anthropic.resources.messages.batches.AsyncBatches, "create", spy)
    with pytest.raises(KeyboardInterrupt):
        night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    assert seen == [(None, 1)] and night.states() == {"t1": "sent"}


def test_a_lost_answer_never_makes_a_second_batch(night):
    night.add(TICKET)
    night.plan[:] = ["lost"]

    async def patient(gate):
        gate.client = gate.client.with_options(max_retries=3)  # as in most programs
        await batch.hand_in(gate, night.db, V1, ("new",))

    with pytest.raises(anthropic.APIError):
        night(patient)
    assert len(night.batches) == 1 and night.states() == {"t1": "sent"}
    night(lambda gate: batch.find_lost(gate, night.db))
    night(lambda gate: batch.collect(gate, night.db))
    assert night.states() == {"t1": "done"} and len(night.batches) == 1


def test_a_clear_no_gives_tickets_and_money_back(night, monkeypatch):
    night.add(TICKET)
    monkeypatch.setattr(mock_batches, "MOST", 0)
    with pytest.raises(anthropic.BadRequestError):
        night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    assert night.states() == {"t1": "new"}
    assert night.db.execute("SELECT count(*) FROM batches").fetchone()[0] == 0
    assert night.db.execute("SELECT tries FROM tickets").fetchone()[0] == 0
    assert money(night) == 0


def money(night) -> float:
    return night.spend.db.execute("SELECT coalesce(sum(dollars), 0) FROM spend").fetchone()[0]


def test_the_nightly_limit_is_checked_before(night, monkeypatch):
    night.add(TICKET)
    monkeypatch.setattr(batch, "NIGHT_DOLLARS", 0.0001)
    with pytest.raises(spend.OverBudget):
        night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    assert not night.batches and night.states() == {"t1": "new"}


def test_money_is_reserved_and_then_corrected(night):
    night.add(TICKET)
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    reserved = money(night)
    assert reserved == pytest.approx(gateway.most(V1.model, batch.params(V1, TICKET, "global")) / 2)
    night(lambda gate: batch.collect(gate, night.db))
    assert 0 < money(night) < reserved
    assert night.spend.db.execute("SELECT DISTINCT tenant FROM spend").fetchall()[0][0] == "test_shop:batch"


def test_no_batch_for_a_shop_with_zero_retention(night):
    night.add(TICKET)

    async def work(gate):
        gate.tenant = SimpleNamespace(name="second_shop", zero_retention=True, geo="us", refuses=lambda model: None)
        await batch.hand_in(gate, night.db, V1, ("new",))

    with pytest.raises(batch.NotAllowed):
        night(work)
    assert not night.batches and night.states() == {"t1": "new"}


def test_a_large_night_becomes_several_batches(night, monkeypatch):
    monkeypatch.setattr(batch, "MOST", 2)
    night.add(*[TICKET] * 3)
    assert night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",))) == 2
    assert night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",))) == 1


# --- collect ---

def test_all_ends_at_once(night):
    night.add(*[TICKET] * 9)
    night.plan[:] = ["expired=2", "server=3", "wrong=1"]
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    night(lambda gate: batch.collect(gate, night.db))
    states = list(night.states().values())
    assert [states.count(s) for s in ("done", "again", "broken")] == [3, 5, 1]
    assert night(lambda gate: batch.hand_in(gate, night.db, V1, ("again",))) == 5  # and not the broken one
    night(lambda gate: batch.collect(gate, night.db))
    assert list(night.states().values()).count("done") == 8


def test_each_answer_goes_to_its_own_ticket(night):
    texts = [f"Where is order ord_{i:04}?" if i % 2 else f"Order ord_{i:04} was charged twice." for i in range(1, 21)]
    night.add(*texts)
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    order = list(next(iter(night.batches.values()))["results"])
    assert order != [f"t{i}" for i in range(1, 21)]  # the mock really mixes them
    night(lambda gate: batch.collect(gate, night.db))
    for row in night.db.execute("SELECT text, result FROM tickets"):
        assert json.loads(row["result"])["order_id"] in row["text"]


def test_after_three_tries_a_person_takes_it(night):
    night.add(TICKET)
    for states in (("new",), ("again",), ("again",)):
        night.plan[:] = ["expired=1"]
        assert night(lambda gate: batch.hand_in(gate, night.db, V1, states)) == 1
        night(lambda gate: batch.collect(gate, night.db))
    assert night.states() == {"t1": "person"}


def test_a_running_batch_is_left_alone(night, monkeypatch):
    monkeypatch.setattr(mock_batches, "SECONDS", 100)
    night.add(TICKET)
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    assert night(lambda gate: batch.collect(gate, night.db)) == 1
    assert night.states() == {"t1": "sent"}


def test_collecting_twice_changes_nothing(night):
    night.add(TICKET)
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    night(lambda gate: batch.collect(gate, night.db))
    before = money(night)
    night(lambda gate: batch.collect(gate, night.db))
    assert money(night) == before and night.states() == {"t1": "done"}


def test_a_ticket_without_a_result_goes_again(night, caplog):
    night.add(TICKET, TICKET)
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    results = next(iter(night.batches.values()))["results"]
    results["stranger"] = results.pop("t2")
    night(lambda gate: batch.collect(gate, night.db))
    assert night.states() == {"t1": "done", "t2": "again"}
    assert "1 results that are not ours" in caplog.text


def test_the_old_prompt_reads_its_old_answers(night, monkeypatch):
    night.add(TICKET)
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    assert night.db.execute("SELECT prompt FROM batches").fetchone()[0] == "v1"
    asked = []
    real = batch.sort
    monkeypatch.setattr(batch, "sort", lambda result, prompt, text: asked.append(prompt.version) or real(result, prompt, text))
    night(lambda gate: batch.collect(gate, night.db))
    assert asked == ["v1"]


# --- a batch that nobody heard of ---

def lose(night, created=None):
    """A row without an ID, as after a crash."""
    row = spend.reserve(night.spend.db, "test_shop:batch", V1.model, 1.0, 15)
    with night.db:
        number = night.db.execute("INSERT INTO batches (created, tickets, prompt, spend_row) VALUES (?, 1, 'v1', ?)",
                                  (created if created is not None else batch.time.time(), row)).lastrowid
        night.db.execute("UPDATE tickets SET state = 'sent', batch = ?, tries = 1", (number,))


def test_only_an_unknown_batch_of_the_same_size_is_ours(night):
    night.add(TICKET, TICKET, TICKET)
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))  # a batch with 3 tickets that we know
    night(lambda gate: gate.client.messages.batches.create(  # somebody else in the same workspace
        requests=[{"custom_id": name, "params": batch.params(V1, TICKET, "global")} for name in ("x", "y")]))
    with night.db:
        night.db.execute("INSERT INTO batches (created, tickets, prompt, spend_row) VALUES (?, 3, 'v1', 0)", (batch.time.time(),))
    with pytest.raises(LookupError, match="missing"):
        night(lambda gate: batch.find_lost(gate, night.db))


def test_a_batch_that_never_arrived_is_undone_after_a_while(night):
    night.add(TICKET)
    lose(night, created=batch.time.time() - 300)
    night(lambda gate: batch.find_lost(gate, night.db))
    assert night.states() == {"t1": "new"} and money(night) == 0


def test_a_fresh_loss_waits(night):
    night.add(TICKET)
    lose(night)
    with pytest.raises(LookupError):
        night(lambda gate: batch.find_lost(gate, night.db))
    assert night.states() == {"t1": "sent"}


def test_two_candidates_need_a_person(night):
    night.add(TICKET)
    for _ in range(2):
        night(lambda gate: gate.client.messages.batches.create(
            requests=[{"custom_id": "x", "params": batch.params(V1, TICKET, "global")}]))
    lose(night)
    with pytest.raises(LookupError, match="which one"):
        night(lambda gate: batch.find_lost(gate, night.db))


# --- send ---

def write(path, *cases):
    path.write_text("".join(json.dumps(case) + "\n" for case in cases), encoding="utf-8")
    return path


def test_personal_data_stays_here(night, mock, tmp_path):
    path = write(tmp_path / "t.jsonl", *({"id": f"p{i}", "text": f"{TICKET} Mail user{i}@example.com"} for i in range(3)))
    night(lambda gate: batch.send(gate, night.db, V1, path))
    assert "example.com" not in json.dumps(mock.seen)
    assert "example.com" not in "".join(row["text"] for row in night.db.execute("SELECT text FROM tickets"))


def test_the_first_ticket_is_a_test_and_not_in_the_batch(night, tmp_path):
    path = write(tmp_path / "t.jsonl", *({"id": f"p{i}", "text": TICKET} for i in range(3)))
    night(lambda gate: batch.send(gate, night.db, V1, path))
    assert night.states() == {"p0": "done", "p1": "sent", "p2": "sent"}
    assert set(next(iter(night.batches.values()))["results"]) == {"p1", "p2"}
    night(lambda gate: batch.send(gate, night.db, V1, path))  # the same file once more
    assert len(night.batches) == 1


def test_wrong_params_stop_before_the_batch(night, tmp_path, monkeypatch):
    real = batch.params
    monkeypatch.setattr(batch, "params", lambda *args: real(*args) | {"thinking": {"type": "disabled"}})
    path = write(tmp_path / "t.jsonl", {"id": "a", "text": TICKET}, {"id": "b", "text": TICKET})
    with pytest.raises(anthropic.BadRequestError):
        night(lambda gate: batch.send(gate, night.db, V1, path))
    assert not night.batches and set(night.states().values()) == {"new"}


@pytest.mark.parametrize("cases", [[{"id": "user@example.com", "text": "x"}], [{"id": "a", "text": "x"}] * 2])
def test_bad_ids_are_refused(night, tmp_path, cases):
    with pytest.raises(ValueError) as e:
        batch.load(night.db, write(tmp_path / "t.jsonl", *cases))
    assert "example.com" not in str(e.value)
    assert night.states() == {}


# --- the mock keeps the rules of the documentation ---

@pytest.mark.parametrize("ids", [["a", "a"], ["a b"], []])
def test_the_mock_refuses_bad_batches(night, ids):
    with pytest.raises(anthropic.BadRequestError):
        night(lambda gate: gate.client.messages.batches.create(
            requests=[{"custom_id": name, "params": batch.params(V1, TICKET, "global")} for name in ids]))


def test_the_mock_finds_wrong_params_only_afterwards(night):
    async def work(gate):
        made = await gate.client.messages.batches.create(requests=[
            {"custom_id": "a", "params": batch.params(V1, TICKET, "global") | {"max_tokens": 0}}])
        return [one async for one in await gate.client.messages.batches.results(made.id)]

    [one] = night(work)
    assert one.result.error.error.type == "invalid_request_error"


def test_the_mock_cancels(night, monkeypatch):
    monkeypatch.setattr(mock_batches, "SECONDS", 1000)
    night.add(TICKET)
    night(lambda gate: batch.hand_in(gate, night.db, V1, ("new",)))
    night(lambda gate: gate.client.messages.batches.cancel(next(iter(night.batches))))
    night(lambda gate: batch.collect(gate, night.db))
    assert night.states() == {"t1": "canceled"} and money(night) == 0
