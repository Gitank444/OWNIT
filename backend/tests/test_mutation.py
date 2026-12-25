"""The real mutation check as a test. Run with: pytest -m slow"""

import pytest

from tests.mutation import check


@pytest.mark.slow
@pytest.mark.parametrize("names", [["crud_app", "tricky"], ["demo_rag"], ["holdout"]])
def test_no_false_will_and_no_silent_miss(names: list[str]) -> None:
    report, _ = check(names)
    assert report.mutations > 50
    assert report.false_will == []
    assert report.silent == []  # every miss came with "this list may be incomplete"
