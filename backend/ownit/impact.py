"""What breaks if one function changes?

The model has *units* that can fail: a function runs, a file loads, an endpoint answers, a graph step runs.
A *link* says "if A fails, B fails too". A link is strong ("will") only when the analyser is certain about it
and nothing can skip it or catch the error. Everything else is weak ("may").

Three scenarios start the failure in different places:
  crash      the function itself raises an error
  delete     every line that needs the name fails: imports while loading, other uses when they run
  signature  every line that calls the function without the new argument fails
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Literal

from ownit.analyzer.model import Edge, Graph, Node
from ownit.stop import checkpoint

Scenario = Literal["crash", "delete", "signature"]
Level = Literal["will", "may"]
SCENARIOS: tuple[Scenario, ...] = ("crash", "delete", "signature")

# Bases that never call project methods behind our back.
QUIET_BASES = ("pydantic.", "typing.", "enum.", "sqlalchemy.", "sqlmodel.", "Exception", "ValueError", "abc.")


@dataclass(frozen=True)
class Link:
    """If `cause` fails, `effect` fails."""

    cause: str
    effect: str
    level: Level
    file: str
    line: int
    text: str
    weak: str = ""  # why it is only "may"
    doubt: bool = False  # "may" because we are unsure, not because of a branch we can see


@dataclass
class Affected:
    id: str
    level: Level
    when: Literal["startup", "request", "run"]
    why_may: str
    chain: list[dict[str, Any]]


@dataclass
class Impact:
    scenario: Scenario
    target: str
    affected: dict[str, Affected] = field(default_factory=dict)
    open_reasons: list[str] = field(default_factory=list)  # why the list may be incomplete

    def ids(self, level: Level, graph: Graph, *kinds: str, tests: bool = True) -> set[str]:
        return {
            a.id for a in self.affected.values()
            if a.level == level and graph.nodes[a.id].kind in kinds
            and (tests or not graph.nodes[a.id].attrs.get("test"))
        }


def _only_a_branch(edge: Edge) -> bool:
    """True if a branch or loop is the one thing that weakens this edge."""
    others = ("guarded", "deferred", "lazy", "star_args")
    return edge.certain and bool(edge.attrs.get("conditional")) and not any(edge.attrs.get(k) for k in others)


def _weakness(edge: Edge, *ignore: str) -> str:
    """Why this edge is not a sure thing. Empty when it is."""
    attrs = edge.attrs
    if not edge.certain:
        return f"we are not sure this link exists ({edge.how})"
    if attrs.get("conditional") and "conditional" not in ignore:
        return f"this line does not always run ({attrs.get('why', 'a branch')})"
    if attrs.get("guarded"):
        return "a try/except around this line may handle the error"
    if attrs.get("deferred"):
        return "this code runs later, or never"
    if attrs.get("lazy") and "lazy" not in ignore:
        return "the function is started here but its body runs later"
    return ""


def _seed(edge: Edge, text: str, weak: str, certain_target: bool) -> Link:
    """A line that fails first. `certain_target`: nothing about the changed function itself is unclear."""
    doubt = bool(weak) and not (certain_target and _only_a_branch(edge))
    return Link("", edge.src, "may" if weak else "will", edge.file, edge.line, text, weak, doubt)


class ImpactEngine:
    def __init__(self, graph: Graph) -> None:
        self.graph = graph

    # --- links -----------------------------------------------------------------------------

    @cached_property
    def links(self) -> dict[str, list[Link]]:
        index: dict[str, list[Link]] = defaultdict(list)
        for link in self._all_links():
            effect = self.graph.nodes[link.effect]
            if effect.kind == "endpoint" and effect.confidence != "certain" and link.level == "will":
                link = Link(link.cause, link.effect, "may", link.file, link.line, link.text,
                            "we are not sure this endpoint is part of the app", True)
            index[link.cause].append(link)
        return index

    def _all_links(self) -> list[Link]:
        found: list[Link] = []
        nodes = self.graph.nodes

        def add(cause: str, effect: str, edge: Edge, text: str, weak: str) -> None:
            doubt = bool(weak) and (not _only_a_branch(edge) or bool(nodes[edge.dst].attrs.get("opaque")))
            found.append(Link(cause, effect, "may" if weak else "will", edge.file, edge.line, text, weak, doubt))

        for edge in self.graph.edges:
            source, target = nodes[edge.src], nodes[edge.dst]
            if edge.attrs.get("type_only"):
                continue
            weak = _weakness(edge)
            opaque = target.attrs.get("opaque")
            if opaque and not weak:
                weak = f"the decorator @{opaque[0]} may handle the error"
            if edge.kind in {"calls", "handles"} and target.kind in {"function", "graph"}:
                verb = "handles the request with" if source.kind == "endpoint" and edge.kind == "handles" else (
                    "runs" if source.kind in {"entry", "graph_node", "endpoint"} else "calls")
                who = f"the step “{source.name}”" if source.kind == "graph_node" else source.name
                add(edge.dst, edge.src, edge, f"{who} {verb} {target.name}", weak)
            elif edge.kind == "handles" and target.kind == "file":
                add(edge.dst, edge.src, edge, f"{source.name} runs {target.id}", weak)
            elif edge.kind == "depends" and target.kind == "function":
                if source.kind == "function" and any(e.kind == "calls" for e in self.graph.into.get(edge.src, [])):
                    weak = weak or f"{source.name} is also called directly, without FastAPI"
                add(edge.dst, edge.src, edge, f"{source.name} depends on {target.name}", weak)
            elif edge.kind == "imports" and target.kind == "file":
                add(edge.dst, edge.src, edge, f"{source.name} imports {target.id}", weak)
        for node in self.graph.of_kind("entry"):
            if node.id.startswith("main:"):
                found.append(Link(node.file, node.id, "will", node.file, 1, f"{node.name} loads this file first"))
        found += self._package_links()
        found += self._app_links()
        for node in self.graph.of_kind("graph"):
            found += self._graph_links(node)
        return found

    def _package_links(self) -> list[Link]:
        """A module inside a package only loads after the package's __init__.py."""
        found = []
        files = {n.id for n in self.graph.of_kind("file")}
        for path in files:
            parts = path.split("/")[:-1]
            used_as_module = any(e.kind == "imports" and e.certain and e.src != path
                                 for e in self.graph.into.get(path, []))
            for depth in range(len(parts), 0, -1):
                init = "/".join(parts[:depth]) + "/__init__.py"
                if init not in files:
                    break
                if init != path:
                    weak = "" if used_as_module else "it may be run directly as a script"
                    found.append(Link(init, path, "may" if weak else "will", init, 1,
                                      f"{path} is inside this package, so __init__.py runs first", weak, bool(weak)))
        return found

    def _app_links(self) -> list[Link]:
        found = []
        for node in self.graph.of_kind("endpoint"):
            app_file = node.attrs.get("app_file")
            if app_file:
                weak = "" if node.attrs["app_sure"] else "we are not sure which file starts the app"
                found.append(Link(app_file, node.id, "may" if weak else "will", app_file, 1,
                                  f"the server cannot start without {app_file}", weak, bool(weak)))
            startup = node.attrs.get("startup")
            if startup:
                entry = self.graph.nodes[startup]
                found.append(Link(startup, node.id, "will", entry.file, entry.line,
                                  "the app cannot start when its startup code fails"))
        return found

    def _graph_links(self, node: Node) -> list[Link]:
        """An error in a step stops the graph run. Steps that every run passes give a strong link."""
        always, reachable = graph_paths(self.graph, node.id)
        complete = node.attrs["complete"]
        found = []
        for step in reachable:
            weak = ""
            if not complete:
                weak = "we could not read the whole graph"
            elif step not in always:
                weak = "only some paths through the graph reach this step"
            info = self.graph.nodes[step]
            found.append(Link(step, node.id, "may" if weak else "will", info.file, info.line,
                              f"the graph runs the step “{info.name}”", weak, not complete))
        return found

    # --- where the failure starts ------------------------------------------------------------

    def _seeds(self, scenario: Scenario, target: Node) -> list[Link]:
        if scenario == "crash":
            return [Link("", target.id, "will", target.file, target.line, f"{target.name} raises an error")]
        found = []
        inside = target.id + "."
        for edge in self.graph.into.get(target.id, []):
            if edge.src == target.id or edge.src.startswith(inside) or edge.attrs.get("type_only"):
                continue
            source = self.graph.nodes[edge.src]
            if scenario == "signature":
                seed = self._signature_seed(edge, source, target)
            else:
                seed = self._delete_seed(edge, source, target)
            if seed:
                found.append(seed)
        if scenario == "delete" and (target.attrs.get("parent_defines") or self._outside_parent(target)):
            found += self._abstract_seeds(target)
        return found

    def _signature_seed(self, edge: Edge, source: Node, target: Node) -> Link | None:
        if edge.kind not in {"calls", "handles", "depends"}:
            return None
        weak = _weakness(edge, "lazy")
        if not weak and edge.attrs.get("star_args"):
            weak = "it passes * arguments, which might include the new one"
        if not weak and target.attrs.get("opaque"):
            weak = f"the decorator @{target.attrs['opaque'][0]} may supply the argument"
        certain_target = not target.attrs.get("opaque")
        if edge.kind == "depends" or source.kind == "endpoint" and edge.kind == "handles":
            text = "FastAPI now expects the new parameter in the request, so today's requests are rejected"
        elif source.kind == "graph_node":
            text = f"the step “{source.name}” calls {target.name} with only the state"
        else:
            text = f"{source.name} calls {target.name} without the new argument"
        return _seed(edge, text, weak, certain_target)

    def _delete_seed(self, edge: Edge, source: Node, target: Node) -> Link | None:
        name = target.name.split(".")[-1]
        weak = _weakness(edge, "lazy")
        if edge.kind == "handles":
            if source.kind not in {"endpoint", "entry"}:
                return None  # graph steps fail where add_node mentions the name, which is its own edge
            text = f"{source.name} has no function any more"
            return _seed(edge, text, weak, False)
        if edge.kind == "imports":
            if not (edge.attrs.get("symbol") and edge.attrs.get("direct")):
                return None
            text = f"{source.name} imports the name {name}, which is gone"
        elif edge.kind in {"calls", "references"}:
            if source.kind in {"endpoint", "graph_node"} or source.attrs.get("entry_type") == "startup":
                return None  # the framework only knows the function, not its name
            via = edge.attrs.get("via")
            if via == "imported":
                guarded = any(e.kind == "imports" and e.attrs.get("symbol") and e.file == edge.file
                              and (e.attrs.get("guarded") or e.attrs.get("conditional"))
                              for e in self.graph.into.get(target.id, []))
                if not guarded:
                    return None  # the import line already failed
                weak = weak or "the import is optional in this file"
            text = f"{source.name} uses the name {name}, which is gone"
            if via in {"wrapper", "callback"}:
                return None  # the name is only used at its own reference or decorator line
            if via == "argument":  # called through a parameter or a registry, not by name
                text = f"{source.name} calls whatever was registered, and {name} is gone"
        else:
            return None
        if not weak and target.attrs.get("redefined"):
            weak = "another definition with the same name still exists"
        if not weak and target.attrs.get("parent_defines"):
            weak = "Python falls back to the parent class's version"
        if not weak and target.attrs.get("method") and target.attrs.get("outside_base"):
            weak = "a parent class from an outside package may define it too"
        fallback = any(target.attrs.get(k) for k in ("redefined", "parent_defines"))
        fallback = fallback or bool(target.attrs.get("method") and target.attrs.get("outside_base"))
        return _seed(edge, text, weak, not fallback)

    def _abstract_seeds(self, target: Node) -> list[Link]:
        """Deleting the implementation of an abstract method makes the class impossible to create."""
        owner = target.id.rpartition(".")[0]
        return [
            Link("", edge.src, "may", edge.file, edge.line, f"creates {self.graph.nodes[owner].name}",
                 "the class may be incomplete without this method", True)
            for edge in self.graph.into.get(owner, []) if edge.attrs.get("creates")
        ]

    # --- spreading ---------------------------------------------------------------------------

    def supports(self, scenario: Scenario, node: Node) -> bool:
        if node.attrs.get("test"):
            return False
        name = node.name.split(".")[-1]
        dunder = name.startswith("__") and name.endswith("__")
        if node.kind == "class":
            return scenario == "delete"
        if node.kind != "function":
            return False
        return not dunder or scenario == "crash" or (scenario == "signature" and name == "__init__")

    def run(self, scenario: Scenario, target_id: str) -> Impact:
        checkpoint()
        target = self.graph.nodes[target_id]
        if not self.supports(scenario, target):
            raise ValueError(f"{scenario} is not supported for {target_id}")
        seeds = self._seeds(scenario, target)
        came_from: dict[str, Link] = {}
        level: dict[str, Level] = {}
        self._spread([s for s in seeds if s.level == "will"], "will", came_from, level)
        self._spread([s for s in seeds if s.effect not in level], "may", came_from, level)
        self._prefer_startup(came_from, level)

        impact = Impact(scenario, target_id)
        for ident in level:
            if ident == target_id:
                continue
            links = self._links_to(ident, came_from)
            weak = next((link.weak for link in links if link.weak), "")
            impact.affected[ident] = Affected(
                ident, level[ident], self._when(ident, links), weak if level[ident] == "may" else "",
                [{"id": link.effect, "file": link.file, "line": link.line, "text": link.text, "weak": link.weak}
                 for link in links],
            )
        impact.open_reasons = self._open_reasons(scenario, target, set(level))
        return impact

    def reach(self, scenario: Scenario, target_id: str, doubtful: bool) -> set[str]:
        """Everything that can fail. With doubtful=False, only through links we are sure exist."""
        seeds = [s for s in self._seeds(scenario, self.graph.nodes[target_id]) if doubtful or not s.doubt]
        found = {s.effect for s in seeds}
        pending = list(found)
        while pending:
            for link in self.links.get(pending.pop(), []):
                if link.effect not in found and (doubtful or not link.doubt):
                    found.add(link.effect)
                    pending.append(link.effect)
        return found - {target_id}

    def settled(self, impact: Impact, *kinds: str) -> set[str] | None:
        """The nodes of these kinds that can fail, or None when doubt could change the answer."""
        if impact.open_reasons:
            return None
        sure, everything = (
            {i for i in self.reach(impact.scenario, impact.target, doubtful)
             if self.graph.nodes[i].kind in kinds and not self.graph.nodes[i].attrs.get("test")}
            for doubtful in (False, True)
        )
        return sure if sure == everything else None

    def _spread(self, seeds: list[Link], wanted: Level, came_from: dict[str, Link], level: dict[str, Level]) -> None:
        queue: deque[str] = deque()
        if wanted == "may":
            queue.extend(level)  # "may" links leave from everything that will break
        for seed in seeds:
            if seed.effect not in level:
                level[seed.effect] = wanted
                came_from[seed.effect] = seed
                queue.append(seed.effect)
        while queue:
            current = queue.popleft()
            for link in self.links.get(current, []):
                if link.effect in level or (wanted == "will" and link.level != "will"):
                    continue
                level[link.effect] = wanted
                came_from[link.effect] = link
                queue.append(link.effect)

    def _prefer_startup(self, came_from: dict[str, Link], level: dict[str, Level]) -> None:
        """If the app cannot even start, say that, not that one request fails."""
        for node in self.graph.of_kind("endpoint"):
            if level.get(node.id) != "will":
                continue
            for cause in (node.attrs.get("app_file"), node.attrs.get("startup")):
                if cause and level.get(cause) == "will":
                    for link in self.links.get(cause, []):
                        if link.effect == node.id and link.level == "will":
                            came_from[node.id] = link

    @staticmethod
    def _links_to(ident: str, came_from: dict[str, Link]) -> list[Link]:
        links: list[Link] = []
        current = ident
        while current:
            link = came_from[current]
            links.append(link)
            current = link.cause
            if len(links) > 200:
                break
        return links[::-1]

    def _when(self, ident: str, links: list[Link]) -> Literal["startup", "request", "run"]:
        kind = self.graph.nodes[ident].kind
        if kind == "file":
            return "startup"
        if kind == "endpoint":
            cause = self.graph.nodes.get(links[-1].cause)
            return "startup" if cause and (cause.kind == "file" or cause.kind == "entry") else "request"
        return "run"

    # --- saying "I can't tell" ---------------------------------------------------------------

    def _open_reasons(self, scenario: Scenario, target: Node, touched: set[str]) -> list[str]:
        """Could a call we did not see add more results?"""
        functions = {target.id} if scenario != "crash" else set()
        functions |= {i for i in touched if self.graph.nodes[i].kind == "function"}
        reasons = []
        for ident in sorted(functions):
            reason = self.hidden_callers(ident)
            if reason:
                reasons.append(f"{self.graph.nodes[ident].name}: {reason}")
        return reasons

    def hidden_callers(self, ident: str) -> str:
        """Why some callers of this function may be invisible to us. Empty if we see them all."""
        node = self.graph.nodes[ident]
        if node.attrs.get("test"):
            return ""
        name = node.name.split(".")[-1]
        if self._wildcard:
            return "the project runs code by computed names"
        for error in self.graph.errors:
            if not error["test"] and name in error["words"]:
                return f"{error['file']} mentions it but could not be read"
        if name in self._unresolved_names:
            return f"some calls to .{name}() are on objects of unknown type"
        for edge in self.graph.into.get(ident, []):
            if edge.kind == "references" and not (edge.attrs.get("linked") or edge.attrs.get("annotation")):
                return "it is passed around as a value"
        if node.attrs.get("opaque"):
            return f"the decorator @{node.attrs['opaque'][0]} may register it somewhere"
        if name.startswith("__") and name.endswith("__") and name not in {"__init__", "__call__"}:
            return "Python calls it in ways that are not visible as a call"
        if self._outside_parent(node):
            return "a library may call it through the parent class"
        return ""

    def _outside_parent(self, node: Node) -> bool:
        """A method of a class whose parent comes from a library that may call or require it."""
        if not (node.kind == "function" and node.attrs.get("method") and node.attrs.get("outside_base")):
            return False
        bases: list[str] = []
        pending, seen = [node.id.rpartition(".")[0]], set()
        while pending:
            owner = pending.pop()
            if owner in seen:
                continue
            seen.add(owner)
            for edge in self.graph.out.get(owner, []):
                if edge.kind == "inherits" and edge.dst.startswith("pkg:"):
                    bases.append(str(edge.attrs.get("api", "")))
                elif edge.kind == "inherits":
                    pending.append(edge.dst)
        return not bases or not all(b.startswith(QUIET_BASES) for b in bases)

    @cached_property
    def _unresolved_names(self) -> set[str]:
        return {u.name for u in self.graph.unresolved if u.name and not self._in_test(u.src)}

    @cached_property
    def _wildcard(self) -> bool:
        return any(u.wildcard and not self._in_test(u.src) for u in self.graph.unresolved)

    def _in_test(self, ident: str) -> bool:
        node = self.graph.nodes.get(ident)
        return bool(node and node.attrs.get("test"))


def graph_paths(graph: Graph, graph_id: str) -> tuple[set[str], list[str]]:
    """(steps on every path from START to the end, all steps that can be reached)."""
    start, end = f"{graph_id}#START", f"{graph_id}#END"

    def reach(without: str | None) -> list[str]:
        seen, order, pending = {start}, [start], [start]
        while pending:
            for edge in graph.out.get(pending.pop(), []):
                if edge.kind == "next" and edge.dst not in seen and edge.dst != without:
                    seen.add(edge.dst)
                    order.append(edge.dst)
                    pending.append(edge.dst)
        return order

    reachable = reach(None)

    def finishes(steps: list[str], without: str | None) -> bool:
        for step in steps:
            targets = [e.dst for e in graph.out.get(step, []) if e.kind == "next"]
            if step == end or (not targets and step != without):
                return True
        return False

    always = {s for s in reachable if s not in {start, end} and not finishes(reach(s), s)}
    if any(e.src == start and e.attrs.get("router") for e in graph.out.get(start, [])):
        always.add(start)  # the function that chooses the first step always runs
    return always, reachable
