from langgraph.graph import END, START, StateGraph

from app.graph import nodes
from app.graph.state import QAState


def build_graph():
    graph = StateGraph(QAState)
    graph.add_node("retrieve", nodes.retrieve_node)
    graph.add_node("grade", nodes.grade_node)
    graph.add_node("rewrite", nodes.rewrite_node)
    graph.add_node("generate", nodes.generate_node)
    graph.add_node("give_up", nodes.give_up_node)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "grade")
    graph.add_conditional_edges(
        "grade",
        nodes.route_after_grade,
        {"generate": "generate", "rewrite": "rewrite", "give_up": "give_up"},
    )
    graph.add_edge("rewrite", "retrieve")
    graph.add_edge("generate", END)
    graph.add_edge("give_up", END)
    return graph.compile()


qa_graph = build_graph()
