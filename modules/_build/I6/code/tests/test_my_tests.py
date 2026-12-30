"""Step 2: your tests in test_agent.py pass on good code, and each bug makes at least one of them fail."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from break_it import BUGS, failing_tests


@pytest.fixture(scope="module")
def found():
    """The failing tests for each bug. Four at a time, because each run starts a Python of its own."""
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(BUGS, pool.map(lambda bug: failing_tests(*bug), BUGS.values())))


def test_good_code_passes():
    assert failing_tests() == []


@pytest.mark.parametrize("bug", BUGS)
def test_bug_is_caught(found, bug):
    assert found[bug], f"all your tests pass although: {bug}"
