"""Challenge: a closed ticket needs no work, in whatever order the events arrive."""
import inspect
import itertools

import pytest

import jobs
import ticket_state
from ticket_state import is_closed, record

if "TODO" in inspect.getsource(ticket_state):
    pytest.skip("the challenge is not done yet", allow_module_level=True)

CHANGES = [(1, False), (2, True), (3, False), (4, True)]  # created, closed, reopened, closed


def ticket(db):
    jobs.accept_once(db, "evt_1", "ticket", {"ticket_id": "ticket_1", "customer_id": "cust_001",
                                             "text": "The app does not work.", "version": 1})


def test_an_unknown_ticket_is_open(jobs_db):
    assert is_closed(jobs_db, "ticket_1") is False


@pytest.mark.parametrize("last", [2, 3, 4])
def test_every_order_ends_the_same(jobs_db, last):
    for n, order in enumerate(itertools.permutations(CHANGES[:last])):
        for version, closed in order:
            record(jobs_db, f"ticket_{n}", version, closed)
        assert is_closed(jobs_db, f"ticket_{n}") is CHANGES[last - 1][1], order


def test_the_same_event_twice_changes_nothing(jobs_db):
    for version, closed in [(2, True), (3, False), (2, True)]:
        record(jobs_db, "ticket_1", version, closed)
    assert is_closed(jobs_db, "ticket_1") is False


def test_tickets_do_not_mix(jobs_db):
    record(jobs_db, "ticket_1", 2, True)
    assert is_closed(jobs_db, "ticket_2") is False


def test_it_survives_a_restart(jobs_db):
    record(jobs_db, "ticket_1", 2, True)
    with jobs.connect() as other:
        assert is_closed(other, "ticket_1") is True


@pytest.mark.parametrize("closed_first", [True, False])
def test_the_worker_does_not_ask_claude(work, jobs_db, mock, closed_first):
    if closed_first:
        record(jobs_db, "ticket_1", 2, True)
    ticket(jobs_db)
    if not closed_first:
        record(jobs_db, "ticket_1", 2, True)
    assert work() == ["done"] and mock.seen == []
