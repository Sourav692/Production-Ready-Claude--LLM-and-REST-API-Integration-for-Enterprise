"""Challenge: which work took the time?"""
import pytest

import where_time_went
from show_trace import Span

if not hasattr(where_time_went, "where"):
    pytest.skip("the challenge is not done", allow_module_level=True)
where = where_time_went.where


def span(id, start, end, parent=None, name=None) -> Span:
    return Span("t", id, parent, name or id, "demo", start, end, False)


def times(*spans) -> dict:
    return {name: pytest.approx(seconds) for name, seconds in where(list(spans))}


def test_a_child_takes_its_time_from_the_parent():
    assert times(span("a", 0, 10), span("b", 2, 5, "a")) == {"a": 7, "b": 3, "waiting": 0}


def test_children_at_the_same_time_count_once_for_the_parent():
    assert times(span("a", 0, 10), span("b", 1, 5, "a"), span("c", 3, 7, "a")) == {"a": 4, "b": 4, "c": 4, "waiting": 0}


def test_a_child_inside_another_changes_nothing():
    assert times(span("a", 0, 10), span("b", 1, 9, "a"), span("c", 2, 3, "a"))["a"] == 2


def test_a_child_may_go_on_after_its_parent():
    """The webhook has answered, and the worker begins. That is no negative time."""
    found = times(span("a", 0, 1), span("b", 3, 8, "a"))
    assert found == {"a": 1, "b": 5, "waiting": 2}


def test_only_the_part_inside_the_parent_counts():
    assert times(span("a", 0, 4), span("b", 3, 8, "a"))["a"] == 3


def test_the_same_name_is_added_up_and_the_largest_is_first():
    found = where([span("a", 0, 9), span("b", 0, 2, "a", "call"), span("c", 3, 8, "a", "call")])
    assert found[0] == ("call", 7) and [name for name, _ in found][:2] == ["call", "a"]
