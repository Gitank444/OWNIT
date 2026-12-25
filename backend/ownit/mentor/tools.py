"""Read-only tools over the graph. No shell, no file access, no network: only what was already analysed.

Everything a tool says becomes a numbered fact, so a claim can point to it and code can check it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ownit.analyzer.model import Edge, Node
from ownit.flows import build_flow
from ownit.impact import SCENARIOS
from ownit.project import Project

MAX_FACTS = 40
MAX_LINES = 160


@dataclass(frozen=True)
class Fact:
    text: str
    file: str
    line: int
    end_line: int


@dataclass
class FactBook:
    facts: dict[str, Fact] = field(default_factory=dict)

    def add(self, text: str, file: str, line: int, end_line: int = 0) -> str:
        fact = Fact(text, file, line, max(line, end_line))
        for ident, known in self.facts.items():
            if known == fact:
                return ident
        ident = f"F{len(self.facts) + 1}"
        self.facts[ident] = fact
        return ident

    def line(self, text: str, file: str, line: int, end_line: int = 0) -> str:
        return f"[{self.add(text, file, line, end_line)}] {text} ({file}:{line})"


def _tool(tool: str, description: str, /, **parameters: dict[str, Any]) -> dict[str, Any]:
    return {"name": tool, "description": description, "input_schema": {
        "type": "object", "properties": parameters, "required": list(parameters), "additionalProperties": False}}


_ID = {"type": "string", "description": "The id from find_symbol, for example app/db.py::connect or GET /items"}
TOOLS = [
    _tool("find_symbol", "Find functions, classes, files, endpoints or packages by a part of their name.",
          name={"type": "string"}),
    _tool("read_code", "Read the code of one function, class or file.", id=_ID),
    _tool("connections", "What uses this code, and what it uses, with the exact lines.", id=_ID),
    _tool("follow_request", "The steps of one endpoint or script, in order.", id=_ID),
    _tool("what_breaks", "What can fail if this function raises an error, is deleted, or gets a new required "
          "parameter. Computed from the code.", id=_ID, change={"type": "string", "enum": list(SCENARIOS)}),
]


class Toolbox:
    def __init__(self, project: Project) -> None:
        self.project, self.graph = project, project.graph
        self.book = FactBook()

    def run(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        """(text, is_error). An unknown tool or bad input is an answer to the model, never an action."""
        tools: dict[str, Callable[..., str]] = {
            "find_symbol": self._find, "read_code": self._read, "connections": self._connections,
            "follow_request": self._follow, "what_breaks": self._breaks}
        expected = next((t["input_schema"]["required"] for t in TOOLS if t["name"] == name), None)
        if expected is None:
            return f"There is no tool called {name}.", True
        if set(arguments) != set(expected) or not all(isinstance(v, str) for v in arguments.values()):
            return f"{name} needs exactly: {', '.join(expected)}.", True
        if name != "find_symbol" and arguments["id"] not in self.graph.nodes:
            return "Nothing has this id. Use find_symbol first.", True
        return f"<repo_data>\n{tools[name](**arguments)}\n</repo_data>", False

    def _where(self, node: Node) -> str:
        return self.book.line(f"{node.kind} {node.name}, id {node.id}", node.file, node.line, node.end_line)

    def _find(self, name: str) -> str:
        words = name.lower().strip()
        hits = [n for n in self.graph.nodes.values() if words and words in n.name.lower() and n.file]
        hits.sort(key=lambda n: (n.name.lower() != words, bool(n.attrs.get("test")), len(n.name), n.id))
        return "\n".join(self._where(n) for n in hits[:15]) or "Nothing found."

    def _read(self, id: str) -> str:
        node = self.graph.nodes[id]
        lines = self.project.sources.get(node.file, "").split("\n")
        end = min(node.end_line or len(lines), node.line + MAX_LINES, len(lines))
        body = "\n".join(f"{n}: {lines[n - 1]}" for n in range(max(1, node.line), end + 1))
        return f"{self._where(node)}\n{body}"

    def _connections(self, id: str) -> str:
        def show(edge: Edge, other: str, verb: str) -> str:
            source, sure = self.graph.nodes[edge.src], "" if edge.certain else " (possible, not certain)"
            text = f"{source.name} {verb} {self.graph.nodes[edge.dst].name}{sure}"
            return self.book.line(text, edge.file, edge.line)

        used_by = [show(e, e.src, e.kind) for e in self.graph.into.get(id, []) if e.kind != "defines" and e.file]
        uses = [show(e, e.dst, e.kind) for e in self.graph.out.get(id, []) if e.kind != "defines" and e.file]
        return "Used by:\n" + ("\n".join(used_by[:MAX_FACTS]) or "nothing we can see") + (
            "\nUses:\n" + ("\n".join(uses[:MAX_FACTS]) or "nothing in this project"))

    def _follow(self, id: str) -> str:
        steps = build_flow(self.graph, id).steps[:MAX_FACTS]
        return "\n".join(self.book.line(
            f"step {s.index + 1}: {s.name} {'may run' if s.branch or not s.certain else 'runs'}", s.call_file,
            s.call_line) for s in steps)

    def _breaks(self, id: str, change: str) -> str:
        node = self.graph.nodes[id]
        if change not in SCENARIOS or not self.project.engine.supports(change, node):
            return "This change cannot be computed for this code."
        impact = self.project.engine.run(change, id)
        lines = []
        for affected in list(impact.affected.values())[:MAX_FACTS]:
            last = affected.chain[-1]
            word = "fails" if affected.level == "will" else "can fail"
            lines.append(self.book.line(f"{self.graph.nodes[affected.id].name} {word}: {last['text']}", last["file"],
                                        last["line"]))
        lines += [f"The list may be incomplete: {reason}" for reason in impact.open_reasons]
        return "\n".join(lines) or "Nothing else fails, as far as the code shows."
