"""One analysed project, ready to answer questions about itself. Used by the API."""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from functools import cached_property, lru_cache
from typing import Any

from ownit.analyzer import Graph, Node, analyze
from ownit.config import Settings
from ownit.flows import Flow, build_flow
from ownit.impact import Impact, ImpactEngine, Scenario
from ownit.importance import core_nodes
from ownit.ingest import Snapshot, load_github, load_local, parse_github_url, read_folder
from ownit.mastery import Answer, State, just_shown, node_hash, ownership, pick, states
from ownit.questions import Question, QuestionBank, grade
from ownit.stop import checkpoint, limit
from ownit.store import Store


def project_id(kind: str, source: str, owner: str = "") -> str:
    if owner:
        return hashlib.sha256(f"{owner}|{kind}|{source}".encode()).hexdigest()[:24]
    return hashlib.sha256(f"{kind}|{source}".encode()).hexdigest()[:12]


class Project:
    def __init__(self, ident: str, kind: str, source: str, graph: Graph, sources: dict[str, str], store: Store,
                 owner: str = "") -> None:
        self.owner = owner  # a visitor of the public website, else empty
        self.id, self.kind, self.source = ident, kind, source
        self.graph, self.sources, self.store = graph, sources, store
        self.engine = ImpactEngine(graph)

    @lru_cache(maxsize=4)  # noqa: B019 - projects live in a small cache that drops them together
    def bank(self, seed: int) -> QuestionBank:
        return QuestionBank(self.graph, seed)

    @cached_property
    def core(self) -> list[str]:
        bank = self.bank(0)
        return core_nodes(bank.ranked, bank.provable)

    # --- progress --------------------------------------------------------------------------

    def answers(self) -> list[Answer]:
        return self.store.answers(self.id)

    def states(self) -> dict[str, State]:
        return states(self.bank(0), self.answers(), self.store.seen(self.id))

    def ownership(self) -> dict[str, Any]:
        return ownership(self.core, self.bank(0).ranked, self.states())

    def see(self, ident: str) -> None:
        if ident in self.graph.nodes:
            self.store.mark_seen(self.id, ident, node_hash(self.bank(0), ident))

    def session(self, size: int, only: str | None) -> tuple[int, list[Question]]:
        answers = self.answers()
        seed = len(answers) // 20  # later rounds get other wrong options
        return seed, pick(self.bank(seed), self.core, answers, self.store.seen(self.id), size, only)

    def answer(self, question: Question, given: list[str], origin: str) -> dict[str, Any]:
        """Grade, save, and say what changed."""
        before = self.states()
        result = grade(question, given)
        repeat = bool(result["correct"] and question.covers and just_shown(self.answers(), question))
        hashes = {} if repeat else {ident: node_hash(self.bank(0), ident) for ident in question.covers}
        self.store.add_answer(
            self.id, question=question.id, kind=question.kind, prompt=question.prompt, given=given,
            expected=question.answer, correct=result["correct"], hashes=hashes, origin=origin,
        )
        after = self.states()
        return {
            **result, "repeat": repeat, "answer": question.answer, "explanation": question.explanation,
            "notes": {k: v for k, v in question.notes.items() if k in {o["id"] for o in question.options}},
            "changes": [{"id": i, "name": self.graph.nodes[i].name, "before": before.get(i, "unknown"),
                         "after": after.get(i, "unknown")} for i in question.covers],
            "ownership": self.ownership(),
        }

    # --- break it --------------------------------------------------------------------------

    @cached_property
    def starts(self) -> list[Node]:
        """What a user of the project can notice: endpoints, or scripts when there are none."""
        entries = [n for n in self.graph.entry_points() if not n.attrs.get("test")]
        return [n for n in entries if n.kind == "endpoint"] or entries

    def flow(self, entry: str) -> Flow:
        return build_flow(self.graph, entry)

    def break_question(self, scenario: Scenario, target: str) -> tuple[Question, Impact, bool]:
        """(question, full result, whether the answer is sure enough to count)."""
        node = self.graph.nodes[target]
        impact = self.engine.run(scenario, target)
        kinds = {n.kind for n in self.starts}
        offered = [n.id for n in self.starts]
        settled = self.engine.settled(impact, *kinds) if kinds else None
        failing = [i for i in offered if i in impact.affected]
        counts = settled is not None and all(n.confidence == "certain" for n in self.starts)
        handler = any(e.kind == "handles" for e in self.graph.into.get(target, []))
        what = {"crash": f"`{node.name}` raises an error every time it runs",
                "delete": f"`{node.name}` is deleted and nothing else changes",
                "signature": f"`{node.name}` gets a new required parameter and no call is updated"}[scenario]
        options = [{"id": n.id, "label": n.name} for n in self.starts]
        question = Question(
            f"break:{scenario}:{target}", scenario, target, f"{what}. What can fail?", "multi",
            [*options, {"id": "none", "label": "Nothing here fails"}], failing or ["none"], [], 2,
            [target] if counts and not handler and not node.attrs.get("test") else [],
        )
        return question, impact, bool(counts and not handler)


class Library:
    """Loads, analyses and caches projects."""

    def __init__(self, settings: Settings, store: Store) -> None:
        self.settings, self.store = settings, store
        self._cache: OrderedDict[str, Project] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, ident: str) -> Project | None:
        with self._lock:
            if ident in self._cache:
                self._cache.move_to_end(ident)
                return self._cache[ident]
        row = self.store.project(ident)
        if row is None:
            return None
        return self._remember(Project(ident, row["kind"], row["source"], row["graph"], row["sources"], self.store,
                                      row["owner"]))

    def _remember(self, project: Project) -> Project:
        with self._lock:
            self._cache[project.id] = project
            self._cache.move_to_end(project.id)
            while len(self._cache) > 1 and self._too_much():
                self._cache.popitem(last=False)
        return project

    def _too_much(self) -> bool:
        limits = self.settings.limits
        parts = sum(len(p.graph.nodes) + len(p.graph.edges) for p in self._cache.values())
        too_heavy = limits.cached_parts is not None and parts > limits.cached_parts
        return too_heavy or len(self._cache) > limits.cached_projects

    def forget(self, ident: str) -> None:
        with self._lock:
            self._cache.pop(ident, None)
        self.store.delete_project(ident)

    def tidy(self) -> None:
        limits = self.settings.limits
        for ident in self.store.outdated(limits.projects_in_all, limits.days_kept):
            self.forget(ident)

    def _snapshot(self, kind: str, source: str) -> Snapshot:
        limits = self.settings.limits
        if kind == "demo":
            return read_folder(self.settings.demo_dir, "Campus Q&A (demo)", limits)
        if kind == "github":
            return load_github(source, self.settings.data_dir / "tmp", limits)
        return load_local(source, limits)

    @staticmethod
    def normal_source(kind: str, source: str) -> str:
        """Two ways to write the same link are the same project."""
        if kind == "github":
            ref = parse_github_url(source)
            return f"https://github.com/{ref.owner}/{ref.repo}" + (f"/tree/{ref.branch}" if ref.branch else "")
        return "demo" if kind == "demo" else source.strip().strip('"').rstrip("\\/")

    def add(self, kind: str, source: str, progress: Any = lambda *_: None, owner: str = "") -> Project:
        source = self.normal_source(kind, source)
        progress("Downloading from GitHub" if kind == "github" else "Opening the folder", 0, 0)
        snapshot = self._snapshot(kind, source)
        limit(self.settings.limits.analysis_timeout_s)
        graph = analyze(snapshot, progress)
        sources = {f.path: f.text for f in snapshot.files}
        project = Project(project_id(kind, source, owner), kind, source, graph, sources, self.store, owner)
        progress("Preparing questions", 0, 0)
        _ = project.core
        checkpoint()  # the last chance to stop: saving is all or nothing
        progress("Saving", 0, 0)
        self.store.save_project(project.id, kind, source, graph, sources, owner)
        return self._remember(project)
