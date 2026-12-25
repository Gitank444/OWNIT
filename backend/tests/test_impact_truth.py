"""Impact and flows against facts written by hand (tests/truth)."""

import pytest

from ownit.flows import build_flow
from ownit.impact import ImpactEngine
from tests.helpers import TRUTH, fixture_graph

CASES = [(name, *key) for name, truth in TRUTH.items() for key in truth.IMPACT]
FLOWS = [(name, entry) for name, truth in TRUTH.items() for entry in truth.FLOWS]


@pytest.mark.parametrize(("name", "scenario", "target"), CASES)
def test_impact(name: str, scenario: str, target: str) -> None:
    graph = fixture_graph(name)
    result = ImpactEngine(graph).run(scenario, target)  # type: ignore[arg-type]
    will_e, may_e, will_f, may_f = TRUTH[name].IMPACT[(scenario, target)]
    found = (result.ids("will", graph, "endpoint"), result.ids("may", graph, "endpoint"),
             result.ids("will", graph, "file"), result.ids("may", graph, "file"))
    assert found == (will_e, may_e, will_f, may_f)


@pytest.mark.parametrize(("name", "entry"), FLOWS)
def test_flow(name: str, entry: str) -> None:
    flow = build_flow(fixture_graph(name), entry)
    names = [s.node for s in flow.steps if s.kind in {"function", "graph"} and not s.repeat]
    assert names == TRUTH[name].FLOWS[entry]
