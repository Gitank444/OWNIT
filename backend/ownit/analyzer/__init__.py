"""Turn a snapshot of source text into a graph of facts. Nothing is imported or executed."""

from ownit.analyzer.build import analyze
from ownit.analyzer.model import Edge, Graph, Node, Unresolved

__all__ = ["Edge", "Graph", "Node", "Unresolved", "analyze"]
