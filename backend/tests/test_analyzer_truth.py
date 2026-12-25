"""The analyser against facts written by hand (tests/truth)."""

from collections import defaultdict

import pytest

from tests.helpers import TRUTH, fixture_graph

pytestmark = pytest.mark.parametrize("name", sorted(TRUTH))


def calls(name: str, confidence: str) -> dict[str, set[str]]:
    graph = fixture_graph(name)
    found: dict[str, set[str]] = defaultdict(set)
    for edge in graph.edges:
        source, target = graph.nodes[edge.src], graph.nodes[edge.dst]
        if edge.kind != "calls" or edge.confidence != confidence or target.kind == "package":
            continue
        if source.kind in {"endpoint", "graph_node"} or source.attrs.get("entry_type") == "startup":
            continue  # framework links have their own tests
        found[edge.src].add(edge.dst)
    return dict(found)


def test_endpoints(name: str) -> None:
    graph = fixture_graph(name)
    assert {n.id: n.attrs["handler"] for n in graph.of_kind("endpoint")} == TRUTH[name].ENDPOINTS
    assert all(n.confidence == "certain" for n in graph.of_kind("endpoint"))


def test_certain_calls(name: str) -> None:
    assert calls(name, "certain") == TRUTH[name].CERTAIN_CALLS


def test_possible_calls(name: str) -> None:
    assert calls(name, "possible") == TRUTH[name].POSSIBLE_CALLS


def test_depends(name: str) -> None:
    edges = fixture_graph(name).edges
    assert {(e.src, e.dst) for e in edges if e.kind == "depends"} == TRUTH[name].DEPENDS


def test_inherits(name: str) -> None:
    edges = fixture_graph(name).edges
    found = {(e.src, e.dst) for e in edges if e.kind == "inherits" and not e.dst.startswith("pkg:")}
    assert found == TRUTH[name].INHERITS


def test_file_imports(name: str) -> None:
    graph = fixture_graph(name)
    for file, expected in TRUTH[name].FILE_IMPORTS.items():
        found = {e.dst for e in graph.edges
                 if e.kind == "imports" and e.src == file and graph.nodes[e.dst].kind == "file"}
        assert found == expected, file


def test_langgraph(name: str) -> None:
    truth, graph = TRUTH[name], fixture_graph(name)
    if not hasattr(truth, "GRAPH"):
        assert not graph.of_kind("graph")
        return
    prefix = truth.GRAPH + "#"
    assert graph.nodes[truth.GRAPH].attrs["complete"]
    nexts = {(e.src.removeprefix(prefix), e.dst.removeprefix(prefix)) for e in graph.edges if e.kind == "next"}
    assert nexts == truth.LG_NEXT
    steps = {e.src.removeprefix(prefix): e.dst for e in graph.edges if e.kind == "handles" and e.src.startswith(prefix)}
    assert steps == truth.LG_NODES
