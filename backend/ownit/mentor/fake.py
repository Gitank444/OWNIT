"""A stand-in for tests. It follows simple rules, costs nothing, and is only used when OWNIT_LLM=fake."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from ownit.mentor.provider import Reply, ToolCall

Script = Callable[[int, str], Reply]  # (number of the request, last content) -> reply


class FakeProvider:
    name = "Test provider (not a real model)"
    model = "fake-1"

    def __init__(self, script: Script | None = None) -> None:
        self.script = script
        self.sent: list[str] = []  # everything that would have left this computer

    def start(self, system: str, tools: list[dict[str, Any]], schema: dict[str, Any]) -> FakeChat:
        self.sent += [system, json.dumps(tools)]
        return FakeChat(self)


class FakeChat:
    def __init__(self, provider: FakeProvider) -> None:
        self.provider = provider
        self.turn = 0
        self.first = ""

    def send(self, text: str) -> Reply:
        return self._reply(text)

    def give_results(self, results: list[tuple[str, str, bool]]) -> Reply:
        return self._reply("\n".join(content for _, content, _ in results))

    def _reply(self, content: str) -> Reply:
        self.provider.sent.append(content)
        self.turn += 1
        self.first = self.first or content
        reply = self.provider.script(self.turn, content) if self.provider.script else self._by_rules(content)
        reply.input_tokens = reply.input_tokens or len(content) // 4
        reply.output_tokens = reply.output_tokens or len(reply.text) // 4 + 10
        return reply

    def _by_rules(self, content: str) -> Reply:
        if "<answer>" in self.first:
            return Reply(self._grade())
        if self.turn == 1:
            wanted = re.search(r"About: (\S+)", content)
            return Reply(calls=[ToolCall("call-1", "read_code", {"id": wanted.group(1) if wanted else ""})])
        fact = re.search(r"\[(F\d+)\] (.+)", content)
        if not fact:
            return Reply(json.dumps({"claims": [{"text": "I could not find this code.", "about": "general",
                                                 "cites": []}]}))
        return Reply(json.dumps({"claims": [{"text": f"Test answer: {fact.group(2)}", "about": "repo",
                                             "cites": [fact.group(1)]}]}))

    def _grade(self) -> str:
        """A point is met when the answer shares an unusual word with it."""
        answer = self.first.split("<answer>")[1].split("</answer>")[0].strip()
        marks = []
        for number, text in re.findall(r"^(\d+)\. (.+)$", self.first.split("<points>")[1].split("</points>")[0], re.M):
            words = {w for w in re.findall(r"\w{5,}", text.lower())}
            hit = next((w for w in re.findall(r"\w{5,}", answer) if w.lower() in words), "")
            marks.append({"point": int(number), "met": "yes" if hit else "no", "quote": hit})
        missing = [m for m in marks if m["met"] == "no"]
        return json.dumps({
            "marks": marks, "strong": "Test feedback: some points are there." if len(missing) < len(marks) else "",
            "missing": "Test feedback: some points are missing." if missing else "",
            "better": [{"text": "Test answer: name the parts and say why.", "about": "general", "cites": []}],
            "follow_up": "Can you say more about the missing part?" if missing else "",
        })
