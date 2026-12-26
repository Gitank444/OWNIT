"""Questions about the user's own code. Every answer key is computed from the graph.

Rule number one: abstain. When a link we are unsure about could change the answer, there is no question.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from functools import cached_property
from typing import Any, Literal

from ownit.analyzer.model import Edge, Graph, Node
from ownit.flows import build_flow
from ownit.impact import Impact, ImpactEngine, Scenario, graph_paths
from ownit.importance import is_trivial, rank
from ownit.stop import checkpoint

Kind = Literal["locate", "next", "trace", "crash", "delete", "signature", "value", "dependency", "route"]
KINDS: tuple[Kind, ...] = ("locate", "next", "trace", "crash", "delete", "signature", "value", "dependency", "route")
NONE = "none"  # the option "none of these"
MAX_OPTIONS = 6
MAX_RIGHT = 4
MAX_FUNCTIONS = 150  # in a big repo, ask about the most important ones


@dataclass
class Question:
    id: str
    kind: Kind
    target: str
    prompt: str
    mode: Literal["single", "multi", "order"]
    options: list[dict[str, str]]
    answer: list[str]
    explanation: list[dict[str, Any]]
    difficulty: int
    covers: list[str]
    show: dict[str, Any] | None = None  # code that is safe to show before answering
    notes: dict[str, str] = field(default_factory=dict)  # option id -> why it is wrong

    def public(self) -> dict[str, Any]:
        """What the browser may see before the user answers."""
        data = asdict(self)
        for secret in ("answer", "explanation", "notes"):
            del data[secret]
        return data


def grade(question: Question, answer: list[str]) -> dict[str, Any]:
    """Only a fully correct answer counts. Partial feedback says which picks were right."""
    if question.mode == "order":
        places = [i for i, item in enumerate(answer) if i < len(question.answer) and question.answer[i] == item]
        return {"correct": answer == question.answer, "right": [answer[i] for i in places],
                "wrong": [item for i, item in enumerate(answer) if i not in places], "missed": []}
    chosen, expected = set(answer), set(question.answer)
    return {
        "correct": chosen == expected,
        "right": sorted(chosen & expected),
        "wrong": sorted(chosen - expected),
        "missed": sorted(expected - chosen),
    }


class QuestionBank:
    def __init__(self, graph: Graph, seed: int = 0) -> None:
        self.graph = graph
        self.seed = seed
        self.impact = ImpactEngine(graph)
        self.ranked = rank(graph)
        useful = [graph.nodes[i] for i in self.ranked if not is_trivial(graph, graph.nodes[i])]
        self.functions = useful[:MAX_FUNCTIONS]
        self._names = Counter(n.name for n in graph.of_kind("function", "class") if not n.attrs.get("test"))

    # --- the bank --------------------------------------------------------------------------

    @cached_property
    def all(self) -> dict[str, Question]:
        makers: list[Callable[[], Iterator[Question]]] = [
            self._locate, self._next, self._trace, self._crash, self._delete, self._signature, self._value,
            self._dependency, self._route,
        ]
        found = {}
        for make in makers:
            for question in make():
                checkpoint()
                found[question.id] = question
        return found

    @cached_property
    def provable(self) -> dict[str, set[str]]:
        """Which kinds of question exist for each function."""
        found: dict[str, set[str]] = {}
        for question in self.all.values():
            for ident in question.covers:
                found.setdefault(ident, set()).add(question.kind)
        return found

    def _random(self, name: str) -> random.Random:
        return random.Random(f"{self.graph.name}|{self.seed}|{name}")

    def _label(self, node: Node) -> str:
        if node.kind in {"function", "class"} and self._names[node.name] > 1:
            return f"{node.name} in {node.file}"
        return node.name if node.kind != "file" else node.id

    def _option(self, ident: str, detail: bool = True) -> dict[str, str]:
        node = self.graph.nodes[ident]
        shown = {"id": ident, "label": self._label(node)}
        if detail and node.kind in {"function", "class"} and " in " not in shown["label"]:
            shown["detail"] = node.file
        if node.kind == "file" and node.id.endswith("__init__.py"):
            shown["detail"] = "runs when the package is imported"
        return shown

    def _choices(self, name: str, right: list[str], tempting: list[str], least_wrong: int = 2,
                 detail: bool = True) -> tuple[list[dict[str, str]], list[str]] | None:
        """Mix right answers with the most tempting wrong ones. None if there are not enough."""
        rng = self._random(name)
        kept = sorted(right)
        rng.shuffle(kept)
        kept = kept[:MAX_RIGHT]
        wrong = [w for w in dict.fromkeys(tempting) if w not in right and self._fair(w)][:MAX_OPTIONS - len(kept)]
        if len(wrong) < least_wrong:
            return None
        options = kept + wrong
        rng.shuffle(options)
        return [self._option(o, detail) for o in options], kept

    def _fair(self, ident: str) -> bool:
        """A name the student can look up: not a test, not one of two definitions with the same name."""
        attrs = self.graph.nodes[ident].attrs
        return not attrs.get("test") and not attrs.get("redefined")

    @staticmethod
    def _step(text: str, file: str, line: int, ident: str = "") -> dict[str, Any]:
        return {"text": text, "file": file, "line": line, "id": ident}

    def _chain(self, impact: Impact, ident: str) -> list[dict[str, Any]]:
        """Why `ident` fails, from the change to the result."""
        return [{**self._step(s["text"], s["file"], s["line"], s["id"]), "for": ident}
                for s in impact.affected[ident].chain]

    def _calls(self, ident: str) -> list[Edge]:
        return [e for e in self.graph.out.get(ident, [])
                if e.kind == "calls" and self.graph.nodes[e.dst].kind in {"function", "class", "graph"}]

    def _neighbours(self, node: Node) -> list[str]:
        """Functions that are easy to confuse with this one: same file first, then linked ones, then the rest."""
        linked = [e.src for e in self.graph.into.get(node.id, [])] + [e.dst for e in self.graph.out.get(node.id, [])]
        order = [n.id for n in self.functions if n.file == node.file and n.id != node.id]
        order += [i for i in linked if self.graph.nodes[i].kind == "function"]
        rest = [n.id for n in self.functions if n.id != node.id]
        self._random(f"rest:{node.id}").shuffle(rest)
        order += rest
        return [i for i in dict.fromkeys(order) if not is_trivial(self.graph, self.graph.nodes[i])]

    # --- locate ----------------------------------------------------------------------------

    def _locate(self) -> Iterator[Question]:
        endpoints = [e for e in self.graph.of_kind("endpoint") if e.confidence == "certain"]
        handlers = [e.attrs["handler"] for e in endpoints]
        for endpoint in endpoints:
            handler = self.graph.nodes[endpoint.attrs["handler"]]
            words = [w for w in endpoint.attrs["path"].split("/") if w and "{" not in w]
            if words and handler.name.lower() == words[-1].lower().replace("-", "_"):
                continue  # GET /search -> search gives itself away
            tempting = [h for h in handlers if self.graph.nodes[h].file == handler.file]
            tempting += handlers + [i for i in self._neighbours(handler)]
            built = self._choices(f"locate:{endpoint.id}", [handler.id], tempting, 3, detail=False)
            if not built:
                continue
            options, answer = built[0][:4], built[1]
            if answer[0] not in {o["id"] for o in options}:
                options[-1] = self._option(answer[0], False)
                self._random(f"locate2:{endpoint.id}").shuffle(options)
            yield Question(
                f"locate:{endpoint.id}", "locate", handler.id, f"Which function handles `{endpoint.name}`?", "single",
                options, answer,
                [self._step(f"The route `{endpoint.name}` is declared on this function", endpoint.file, endpoint.line,
                            endpoint.id),
                 self._step(f"{handler.name} starts here", handler.file, handler.line, handler.id)],
                1, [handler.id],
            )

    # --- next step -------------------------------------------------------------------------

    def _next(self) -> Iterator[Question]:
        for node in self.functions:
            edges = self._calls(node.id)
            if any(u.src == node.id for u in self.graph.unresolved):
                continue
            if any(not e.certain or e.attrs.get("deferred") or e.how == "property" for e in edges):
                continue
            direct = {e.dst: e for e in edges if self.graph.nodes[e.dst].kind == "function"
                      and not self.graph.nodes[e.dst].name.split(".")[-1].startswith("__")}
            if not direct or len(direct) > MAX_RIGHT:
                continue
            deeper = [e.dst for i in direct for e in self._calls(i) if self.graph.nodes[e.dst].kind == "function"]
            created = {e.dst for e in edges if e.attrs.get("creates")}
            tempting = [i for i in deeper + self._neighbours(node)
                        if i != node.id and "__" not in self.graph.nodes[i].name
                        and i.rpartition(".")[0] not in created]
            built = self._choices(f"next:{node.id}", list(direct), tempting)
            if not built:
                continue
            yield Question(
                f"next:{node.id}", "next", node.id,
                f"Which of these functions does `{node.name}` call directly?", "multi", built[0], built[1],
                [self._step(f"{node.name} calls {self.graph.nodes[i].name} here", direct[i].file, direct[i].line, i)
                 for i in direct],
                2 if len(direct) > 1 else 1, [node.id],
                notes={i: f"{node.name} only reaches it through another function" for i in deeper if i not in direct},
            )

    # --- trace -----------------------------------------------------------------------------

    def _trace(self) -> Iterator[Question]:
        for entry in self.graph.entry_points():
            if entry.confidence != "certain" or entry.attrs.get("test"):
                continue
            flow = build_flow(self.graph, entry.id)
            seen = Counter(s.node for s in flow.steps)
            steady: dict[int, bool] = {}
            picked = []
            for step in flow.steps:
                parent = steady.get(step.parent, True)
                always = parent and step.certain and not step.branch and not step.repeat
                if step.kind == "graph_node":
                    always = parent and step.node in graph_paths(self.graph, step.node.split("#")[0])[0]
                if step.kind == "function" and self.graph.nodes[step.node].attrs["generator"]:
                    steady[step.index] = False  # its body runs bit by bit, so what is inside has no clear place
                else:
                    steady[step.index] = always
                node = self.graph.nodes[step.node]
                if always and step.kind == "function" and seen[step.node] == 1 and not is_trivial(self.graph, node):
                    picked.append(step)
            if len(picked) < 3:
                continue
            if len(picked) > 5:  # keep the first and last, and spread the rest
                rng = self._random(f"trace:{entry.id}")
                middle = sorted(rng.sample(range(1, len(picked) - 1), 3))
                picked = [picked[0], *(picked[i] for i in middle), picked[-1]]
            answer = [s.node for s in picked]
            options = list(answer)
            rng = self._random(f"trace-order:{entry.id}")
            while options == answer:
                rng.shuffle(options)
            subject = answer[0] if entry.kind != "endpoint" else entry.attrs["handler"]
            what = f"a request to `{entry.name}`" if entry.kind == "endpoint" else f"a run of `{entry.name}`"
            yield Question(
                f"trace:{entry.id}", "trace", subject,
                f"Follow {what} that works normally. In which order do these functions start for the first time?",
                "order", [self._option(i) for i in options], answer,
                [self._step(f"{n}. {s.name} starts ({s.text})", s.call_file, s.call_line, s.node)
                 for n, s in enumerate(picked, 1)],
                3 if len(answer) > 3 else 2, [subject],
            )

    # --- impact ----------------------------------------------------------------------------

    def _runs(self, scenario: Scenario) -> Iterator[tuple[Node, Impact]]:
        for node in self.functions:
            if self.impact.supports(scenario, node):
                yield node, self.impact.run(scenario, node.id)

    def _crash(self) -> Iterator[Question]:
        endpoints = [e.id for e in self.graph.of_kind("endpoint") if e.confidence == "certain"]
        if any(e.confidence != "certain" for e in self.graph.of_kind("endpoint")):
            return
        handlers = {e.attrs["handler"] for e in self.graph.of_kind("endpoint")}
        for node, impact in self._runs("crash"):
            if node.id in handlers:
                continue  # an endpoint fails when its own function fails: too easy
            broken = self.impact.settled(impact, "endpoint")
            if not broken or len(broken) >= len(endpoints) - 1:
                continue
            files = {node.file} | {self.graph.nodes[self.graph.nodes[e].attrs["handler"]].file for e in broken}
            tempting = [e for e in endpoints if self.graph.nodes[e].file in files] + endpoints
            built = self._choices(f"crash:{node.id}", list(broken), tempting)
            if not built:
                continue
            yield Question(
                f"crash:{node.id}", "crash", node.id,
                f"`{node.name}` starts to raise an error every time it runs. Which of these endpoints can fail?",
                "multi", built[0], built[1],
                [step for ident in built[1] for step in self._chain(impact, ident)],
                2 if len(broken) == 1 else 3, [node.id],
                notes={e: "nothing this endpoint runs reaches the function" for e in endpoints if e not in broken},
            )

    def _delete(self) -> Iterator[Question]:
        for node, impact in self._runs("delete"):
            if node.attrs.get("framework") and any(e.kind == "handles" for e in self.graph.into.get(node.id, [])):
                continue  # deleting a route is a different story than losing a name
            failing = self.impact.settled(impact, "file")
            if failing is None or any(self.graph.nodes[i].kind == "file" and a.level == "may"
                                      for i, a in impact.affected.items()):
                continue
            users = {self.graph.nodes[e.src].file for e in self.graph.into.get(node.id, [])
                     if e.kind in {"calls", "references", "imports"} and e.file}
            users = {f for f in users if f and not self.graph.nodes[f].attrs.get("test")}
            if not users:
                continue
            others = [n.id for n in self.graph.of_kind("file")
                      if not n.attrs["test"] and not n.id.endswith("__init__.py") and n.id not in failing]
            self._random(f"near:{node.id}").shuffle(others)
            near = sorted(others, key=lambda f: f not in users | {node.file})
            right = [f for f in failing if not f.endswith("__init__.py")] or list(failing)
            built = self._choices(f"delete:{node.id}", right, near)
            if not built:
                continue
            options, answer = built
            options = [*options, {"id": NONE, "label": "None. The error only comes later, when a line runs"}]
            if not failing:
                answer = [NONE]
            chain = [step for ident in answer if ident != NONE for step in self._chain(impact, ident)]
            if not failing:
                chain = [self._step(f"{self.graph.nodes[e.src].name} looks the name up only when this line runs",
                                    e.file, e.line, e.src)
                         for e in self.graph.into.get(node.id, [])
                         if e.kind in {"calls", "references"} and not self.graph.nodes[e.src].attrs.get("test")][:4]
                chain += [self._step(f"{node.name} is defined here", node.file, node.line, node.id)]
            yield Question(
                f"delete:{node.id}", "delete", node.id,
                f"Someone deletes `{node.name}` from {node.file} and changes nothing else. "
                "Which of these files fail as soon as Python loads them?", "multi", options, answer, chain,
                3, [node.id],
                notes={f: "it uses the name only inside a function, so it still loads" for f in users
                       if f not in failing},
            )

    def _signature(self) -> Iterator[Question]:
        for node in self.functions:
            edges = [e for e in self.graph.into.get(node.id, []) if e.kind in {"calls", "handles", "depends"}]
            if not edges or self.impact.hidden_callers(node.id) or node.attrs.get("star_params"):
                continue
            sources = [self.graph.nodes[e.src] for e in edges]
            if any(e.kind != "calls" or not e.certain or e.attrs.get("star_args") for e in edges) or any(
                s.kind not in {"function", "file", "entry"} for s in sources
            ):
                continue
            callers = {e.src: e for e, s in zip(edges, sources, strict=True)
                       if s.kind == "function" and not s.attrs.get("test")}
            top_level = [s for s in sources if s.kind != "function"]
            if not callers or top_level or len(callers) > MAX_RIGHT or node.id in callers:
                continue
            if any(self.graph.nodes[c].attrs.get("nested") for c in callers):
                continue
            above = [e.src for c in callers for e in self.graph.into.get(c, [])
                     if self.graph.nodes[e.src].kind == "function"]
            built = self._choices(f"signature:{node.id}", list(callers), above + self._neighbours(node))
            if not built:
                continue
            yield Question(
                f"signature:{node.id}", "signature", node.id,
                f"`{node.name}` gets a new required parameter. "
                "Which of these functions contain a call that must change?", "multi", built[0], built[1],
                [self._step(f"{self.graph.nodes[i].name} calls {node.name} here", e.file, e.line, i)
                 for i, e in callers.items()],
                1 if len(callers) == 1 else 2, [node.id],
                notes={i: f"it reaches {node.name} only through another function" for i in above if i not in callers},
            )

    # --- values ----------------------------------------------------------------------------

    def _value(self) -> Iterator[Question]:
        settings = {n.id: n.attrs["value"] for n in self.graph.of_kind("config")
                    if "value" in n.attrs and not n.attrs["test"]}
        for node in self.functions:
            defaults = {p["name"]: p.get("default") for p in node.attrs["params"]}
            for edge in self.graph.into.get(node.id, []):
                source = self.graph.nodes[edge.src]
                if edge.kind != "calls" or not edge.certain or source.kind != "function" or source.attrs.get("test"):
                    continue
                for name, known in (edge.attrs.get("args") or {}).items():
                    value = known.get("value")
                    if isinstance(value, bool) or not isinstance(value, int | float) or "config" not in known:
                        continue
                    if self.graph.nodes[known["config"]].attrs.get("env"):
                        continue
                    wrong = [defaults[name]] if defaults.get(name) else []
                    wrong += [str(v) for v in settings.values() if type(v) is type(value)]
                    wrong = [w for w in dict.fromkeys(wrong) if w != str(value)][:3]
                    if len(wrong) < 3:
                        continue
                    options = [{"id": v, "label": v} for v in [str(value), *wrong]]
                    ident = f"value:{edge.src}:{node.id}:{name}"
                    self._random(ident).shuffle(options)
                    config = self.graph.nodes[known["config"]]
                    steps = [self._step(f"The call passes {name}={known['text']}", edge.file, edge.line, edge.src),
                             self._step(f"{config.name} is {value}", config.file, config.line, config.id)]
                    if defaults.get(name):
                        steps.append(self._step(f"The default {name}={defaults[name]} is not used by this call",
                                                node.file, node.line, node.id))
                    yield Question(
                        ident, "value", node.id,
                        f"When `{source.name}` calls `{node.name}`, what is the value of `{name}`?", "single",
                        options, [str(value)], steps, 2, [node.id],
                    )

    # --- dependencies ----------------------------------------------------------------------

    def _dependency(self) -> Iterator[Question]:
        files = [n.id for n in self.graph.of_kind("file")
                 if not n.attrs["test"] and not n.id.endswith("__init__.py") and "error" not in n.attrs]
        for package in self.graph.of_kind("package"):
            edges = [e for e in self.graph.into.get(package.id, []) if e.kind == "imports"]
            users = {e.file: e for e in reversed(edges) if not self.graph.nodes[e.file].attrs["test"]}
            if package.attrs["stdlib"] or not users or len(users) > MAX_RIGHT:
                continue
            if self.impact._wildcard or self.graph.errors:  # a file we cannot read may import it too
                continue
            linked = [e.dst for f in users for e in self.graph.out.get(f, []) if e.kind == "imports"]
            linked += [e.src for f in users for e in self.graph.into.get(f, []) if e.kind == "imports"]
            near = [f for f in linked if f in files] + self._random(f"files:{package.id}").sample(files, len(files))
            built = self._choices(f"dependency:{package.id}", list(users), near)
            if not built:
                continue
            yield Question(
                f"dependency:{package.id}", "dependency", package.id,
                f"You want to replace the package `{package.name}`. Which of these files import it directly?", "multi",
                built[0], built[1],
                [self._step(f"{f} imports {package.name}", f, e.line, f) for f, e in users.items()],
                2, [package.id],
            )

    # --- LangGraph -------------------------------------------------------------------------

    def _route(self) -> Iterator[Question]:
        for graph in self.graph.of_kind("graph"):
            if not graph.attrs["complete"] or graph.attrs["prebuilt"]:
                continue
            steps = [e.dst for e in self.graph.out[graph.id] if e.kind == "defines"]
            for step in steps:
                info = self.graph.nodes[step]
                edges = {e.dst: e for e in self.graph.out.get(step, []) if e.kind == "next"}
                if info.name in {"START", "END"} or not edges:
                    continue
                others = [s for s in steps if s != step and self.graph.nodes[s].name != "START"]
                built = self._choices(f"route:{step}", list(edges), others)
                if not built:
                    continue
                for option in built[0]:
                    if option["label"] == "END":
                        option["label"] = "The graph ends"
                functions = [e.dst for e in self.graph.out[step] if e.kind == "handles"]
                explanation = [self._step(f"{info.name} can go to {self.graph.nodes[i].name} ({e.how})", e.file,
                                          e.line, i) for i, e in edges.items()]
                explanation += [self._step(f"{self.graph.nodes[e.dst].name} chooses the next step",
                                           self.graph.nodes[e.dst].file, self.graph.nodes[e.dst].line, e.dst)
                                for e in self.graph.out[step] if e.kind == "calls"]
                yield Question(
                    f"route:{step}", "route", functions[0] if functions else step,
                    f"In the graph `{graph.name}`, the step “{info.name}” has just finished. "
                    "What can come directly next?", "multi", built[0], built[1], explanation,
                    1 if len(edges) == 1 else 2, functions or [step],
                )
