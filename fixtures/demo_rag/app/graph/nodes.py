from app.config import MAX_REWRITES, TOP_K
from app.graph.state import QAState
from app.llm import ask_model
from app.rag.prompts import build_prompt
from app.rag.retriever import retrieve

SYNONYMS = {"curfew": "gate closes", "penalty": "fine", "marks": "paper rechecked", "dorm": "hostel"}


def retrieve_node(state: QAState) -> dict:
    return {"chunks": retrieve(state["question"], k=TOP_K)}


def grade_node(state: QAState) -> dict:
    good = [chunk for chunk in state["chunks"] if chunk["score"] >= 0.2]
    return {"chunks": good}


def rewrite_node(state: QAState) -> dict:
    question = expand_words(state["question"])
    return {"question": question, "rewrites": state.get("rewrites", 0) + 1}


def expand_words(question: str) -> str:
    words = [SYNONYMS.get(word.strip("?.,").lower(), word) for word in question.split()]
    return " ".join(words)


def generate_node(state: QAState) -> dict:
    prompt = build_prompt(state["question"], state["chunks"])
    return {"answer": ask_model(prompt)}


def give_up_node(state: QAState) -> dict:
    return {"answer": "I could not find this in the campus notes."}


def route_after_grade(state: QAState) -> str:
    if state["chunks"]:
        return "generate"
    if state.get("rewrites", 0) < MAX_REWRITES:
        return "rewrite"
    return "give_up"
