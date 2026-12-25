"""The real mutation check as a test, and answer keys against reality. Run with: pytest -m slow"""

import pytest

from ownit.questions import NONE, QuestionBank
from tests.helpers import fixture_graph
from tests.mutation import check


@pytest.mark.slow
@pytest.mark.parametrize("names", [["crud_app", "tricky"], ["demo_rag"], ["holdout"]])
def test_predictions_and_answer_keys_match_reality(names: list[str]) -> None:
    report, seen = check(names)
    assert report.mutations > 50
    assert report.false_will == []
    assert report.silent == []  # every miss came with "this list may be incomplete"
    checked = 0
    for name in names:
        base = seen[(name, None, None)]
        normal = [status for _, status, _ in base["endpoints"]]
        for question in QuestionBank(fixture_graph(name)).all.values():
            offered = {o["id"] for o in question.options}
            if question.kind == "crash":
                real = seen[(name, question.target, "crash")]
                failed = {e[0] for e, ok in zip(real["endpoints"], normal, strict=True) if e[1] != ok}
                # Our requests do not cover every branch, so a right option may not have failed here.
                # An option that is called wrong must never fail.
                assert not failed & (offered - set(question.answer)), question.id
            elif question.kind == "delete":
                files = seen[(name, question.target, "delete")]["files"]
                failed = {f for f, ok in files.items() if not ok} & offered
                assert (failed or {NONE}) == set(question.answer), question.id
            elif question.kind == "signature":
                broken = seen[(name, question.target, "signature")]["unwound"]
                assert not set(broken) & {i for i in offered - set(question.answer)
                                          if not _reaches(name, i, question.answer)
                                          and not fixture_graph(name).nodes[i].attrs["generator"]}, question.id
            elif question.kind == "trace":
                orders = [order for entry, order in base["orders"] if f"trace:{entry}" == question.id]
                for order in orders:
                    assert [i for i in order if i in question.answer] == question.answer, question.id
            else:
                continue
            checked += 1
    assert checked > 25


def _reaches(name: str, start: str, goals: list[str]) -> bool:
    """A function further up also stops with the error, but it is not the one that must change."""
    from ownit.importance import reachable

    return bool(reachable(fixture_graph(name), start) & set(goals))
