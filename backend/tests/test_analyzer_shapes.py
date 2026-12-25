"""Code shapes the fixtures do not cover."""

from pathlib import Path

from ownit.analyzer import Graph
from ownit.analyzer.model import Graph as GraphModel
from ownit.config import Limits
from ownit.ingest import read_folder
from tests.helpers import folder, graph_of


def pairs(graph: Graph, kind: str, confidence: str | None = None) -> set[tuple[str, str]]:
    return {(e.src, e.dst) for e in graph.edges
            if e.kind == kind and (confidence is None or e.confidence == confidence) and not e.dst.startswith("pkg:")}


def endpoints(graph: Graph) -> dict[str, str]:
    return {n.id: n.confidence for n in graph.of_kind("endpoint")}


def test_src_layout_and_nested_backend_folder() -> None:
    graph = graph_of({
        "src/app/__init__.py": "", "src/app/a.py": "from app.b import f\ndef g():\n    f()\n",
        "src/app/b.py": "def f(): pass\n",
        "backend/x/__init__.py": "", "backend/x/m.py": "from x.n import h\nh()\n", "backend/x/n.py": "def h(): pass\n",
    })
    assert ("src/app/a.py::g", "src/app/b.py::f") in pairs(graph, "calls", "certain")
    assert ("backend/x/m.py", "backend/x/n.py::h") in pairs(graph, "calls", "certain")


def test_two_modules_with_the_same_name_are_not_certain() -> None:
    graph = graph_of({"a/utils.py": "def f(): pass", "a/main.py": "from utils import f\nf()",
                      "utils.py": "def f(): pass"})
    assert ("a/main.py", "a/utils.py::f") in pairs(graph, "calls", "possible")


def test_app_factory_and_constant_prefix() -> None:
    graph = graph_of({
        "main.py": "from factory import create_app\napp = create_app()\n",
        "factory.py": (
            "from fastapi import FastAPI\nfrom routes import router\nfrom settings import API\n"
            "def create_app():\n    app = FastAPI()\n    app.include_router(router, prefix=API)\n    return app\n"
        ),
        "settings.py": 'API = "/v1"\n',
        "routes.py": "from fastapi import APIRouter\nrouter = APIRouter(prefix='/r')\n@router.get('/x')\ndef x(): pass\n",
    })
    assert endpoints(graph) == {"GET /v1/r/x": "certain"}
    assert graph.nodes["GET /v1/r/x"].attrs["app_file"] == "main.py"


def test_unmounted_router_and_unknown_prefix_are_possible() -> None:
    graph = graph_of({"m.py": (
        "import os\nfrom fastapi import FastAPI, APIRouter\napp = FastAPI()\na = APIRouter()\nb = APIRouter()\n"
        "app.include_router(a, prefix=os.environ['P'])\n@a.get('/a')\ndef fa(): pass\n@b.get('/b')\ndef fb(): pass\n"
    )})
    assert endpoints(graph) == {"GET {?}/a": "possible", "GET /b": "possible"}


def test_annotated_dependencies() -> None:
    graph = graph_of({
        "deps.py": (
            "from typing import Annotated\nfrom fastapi import Depends\nclass Repo:\n    def all(self): return []\n"
            "def get_repo() -> Repo:\n    return Repo()\nRepoDep = Annotated[Repo, Depends(get_repo)]\n"
        ),
        "main.py": (
            "from typing import Annotated\nfrom fastapi import Depends, FastAPI\nfrom deps import Repo, RepoDep, get_repo\n"
            "app = FastAPI()\n@app.get('/a')\ndef a(repo: Annotated[Repo, Depends(get_repo)]):\n    return repo.all()\n"
            "@app.get('/b')\ndef b(repo: RepoDep):\n    return repo.all()\n"
        ),
    })
    assert pairs(graph, "depends") == {("main.py::a", "deps.py::get_repo"), ("main.py::b", "deps.py::get_repo")}
    assert {("main.py::a", "deps.py::Repo.all"), ("main.py::b", "deps.py::Repo.all")} <= pairs(graph, "calls", "certain")


def test_middleware_and_startup() -> None:
    graph = graph_of({"m.py": (
        "from fastapi import FastAPI\napp = FastAPI()\n@app.middleware('http')\nasync def log(request, call_next):\n"
        "    return await call_next(request)\n@app.on_event('startup')\ndef boot(): pass\n@app.get('/')\ndef home(): pass\n"
    )})
    assert ("GET /", "m.py::log") in pairs(graph, "calls")
    assert ("startup:m.py::app", "m.py::boot") in pairs(graph, "calls")


LG = "from langgraph.graph import StateGraph, START, END\n"


def nexts(graph: Graph) -> set[tuple[str, str]]:
    return {(a.split("#")[1], b.split("#")[1]) for a, b in pairs(graph, "next")}


def test_langgraph_entry_point_literal_router_and_ainvoke() -> None:
    graph = graph_of({"g.py": LG + (
        "from typing import Literal\ndef a(s): return s\ndef b(s): return s\n"
        "def pick(s) -> Literal['b', '__end__']: return 'b'\n"
        "g = StateGraph(dict)\ng.add_node(a)\ng.add_node('b', b)\ng.set_entry_point('a')\n"
        "g.add_conditional_edges('a', pick)\ng.set_finish_point('b')\napp = g.compile(checkpointer=object())\n"
        "async def run(q):\n    return await app.ainvoke({'q': q})\n"
    )})
    node = graph.nodes["graph:g.py::g"]
    assert node.attrs["complete"] and node.attrs["checkpointer"]
    assert nexts(graph) == {("START", "a"), ("a", "b"), ("a", "END"), ("b", "END")}
    call = next(e for e in graph.edges if e.src == "g.py::run" and e.dst == node.id)
    assert call.certain and not call.attrs.get("lazy")


def test_langgraph_command_and_chained_builder_and_class() -> None:
    graph = graph_of({"g.py": LG + (
        "from langgraph.types import Command\n"
        "def a(s):\n    if s: return Command(goto='b')\n    return Command(goto=END)\ndef b(s): return s\n"
        "class Bot:\n    def __init__(self):\n        self.graph = self.build()\n"
        "    def build(self):\n        g = StateGraph(dict).add_node('a', a).add_node('b', b)\n"
        "        g.add_edge(START, 'a')\n        g.add_edge('b', END)\n        return g.compile()\n"
        "    def ask(self, q):\n        return self.graph.invoke(q)\n"
    )})
    assert nexts(graph) == {("START", "a"), ("a", "b"), ("a", "END"), ("b", "END")}
    assert ("g.py::Bot.ask", "graph:g.py::g") in pairs(graph, "calls", "certain")


def test_langgraph_built_in_a_loop_is_incomplete() -> None:
    graph = graph_of({"g.py": LG + (
        "g = StateGraph(dict)\nfor n in ['a', 'b']:\n    g.add_node(n, print)\ng.add_edge(START, 'a')\napp = g.compile()\n"
    )})
    assert not graph.nodes["graph:g.py::g"].attrs["complete"]


def test_prebuilt_agent_tools_are_possible() -> None:
    graph = graph_of({"g.py": (
        "from langgraph.prebuilt import create_react_agent\nfrom langchain_core.tools import tool\n"
        "@tool\ndef search(q): return q\ntools = [search]\nagent = create_react_agent('m', tools)\n"
        "def ask(q): return agent.invoke(q)\n"
    )})
    assert ("graph:g.py::agent#tools", "g.py::search") in pairs(graph, "handles", "possible")
    assert ("g.py::ask", "graph:g.py::agent") in pairs(graph, "calls", "certain")


def test_other_entry_points() -> None:
    graph = graph_of({
        "ui.py": "import streamlit as st\nfrom core import go\nst.title('x')\ngo()\n", "core.py": "def go(): pass\n",
        "cli.py": "import typer\napp = typer.Typer()\n@app.command()\ndef hello(): pass\n",
        "cli2.py": "import click\n@click.group()\ndef cli(): pass\n@cli.command()\ndef hi(): pass\n",
        "run.py": "from core import go\nif __name__ == '__main__':\n    go()\n",
    })
    names = {n.name for n in graph.entry_points()}
    assert {"streamlit run ui.py", "command hello", "command hi", "python run.py"} <= names


def test_settings_class_and_env_values() -> None:
    graph = graph_of({
        "conf.py": (
            "import os\nfrom pydantic_settings import BaseSettings\nclass Settings(BaseSettings):\n    top_k: int = 5\n"
            "settings = Settings()\nPORT = int(os.getenv('PORT', '80'))\n"
        ),
        "use.py": "from conf import settings\ndef f():\n    return g(k=settings.top_k)\ndef g(k=9): pass\n",
    })
    assert graph.nodes["conf.py::Settings.top_k"].attrs["value"] == 5
    assert graph.nodes["conf.py::PORT"].attrs["env"] == "PORT"
    call = next(e for e in graph.edges if e.dst == "use.py::g" and e.kind == "calls")
    assert call.attrs["args"]["k"] == {"text": "settings.top_k", "value": 5, "config": "conf.py::Settings.top_k"}


def test_broken_file_is_recorded_and_the_rest_continues() -> None:
    graph = graph_of({"bad.py": "def f(:\n", "deep.py": "x = " + "(" * 300 + ")" * 300, "ok.py": "def g(): pass\ng()\n"})
    assert {e["file"] for e in graph.errors} == {"bad.py", "deep.py"}
    assert ("ok.py", "ok.py::g") in pairs(graph, "calls", "certain")


def test_patched_names_and_dynamic_code_lower_confidence() -> None:
    graph = graph_of({
        "lib.py": "def f(): pass\n", "main.py": "import lib\nlib.f = print\nlib.f()\n",
        "dyn.py": "import importlib\ndef load(n):\n    importlib.import_module(n)\n    eval(n)\n",
    })
    assert ("main.py", "lib.py::f") not in pairs(graph, "calls", "certain")
    assert sum(u.wildcard for u in graph.unresolved) == 2


def test_type_checking_imports_are_marked() -> None:
    graph = graph_of({"a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from b import B\n",
                      "b.py": "class B: pass\n"})
    assert all(e.attrs.get("type_only") for e in graph.edges if e.kind == "imports" and e.dst.startswith("b.py"))


def test_every_edge_points_to_known_nodes_and_survives_saving() -> None:
    graph = graph_of({"a.py": "import requests\ndef f():\n    requests.get('x')\nif __name__ == '__main__':\n    f()\n"})
    assert all(e.src in graph.nodes and e.dst in graph.nodes for e in graph.edges)
    assert GraphModel.from_dict(graph.to_dict()).to_dict() == graph.to_dict()


def test_analysing_never_runs_the_code(tmp_path: Path) -> None:
    marker = tmp_path / "ran.txt"
    root = folder(tmp_path / "repo", {
        "app.py": f"open({str(marker)!r}, 'w').write('x')\nfrom fastapi import FastAPI\napp = FastAPI()\n",
        "setup.py": f"open({str(marker)!r}, 'w').write('x')\n", "conftest.py": "import app\n",
    })
    from ownit.analyzer import analyze

    analyze(read_folder(root, "x", Limits()))
    assert not marker.exists()


def test_app_and_graph_passed_to_helpers() -> None:
    graph = graph_of({
        "main.py": "from fastapi import FastAPI\nfrom setup import add_routes\napp = FastAPI()\nadd_routes(app)\n",
        "setup.py": "from fastapi import FastAPI\ndef add_routes(app: FastAPI):\n    @app.get('/x')\n    def x(): pass\n",
        "g.py": LG + (
            "def a(s): return s\ndef build():\n    g = StateGraph(dict)\n    fill(g)\n    return g.compile()\n"
            "def fill(g: StateGraph):\n    g.add_node('a', a)\n    g.add_edge(START, 'a')\n    g.add_edge('a', END)\n"
        ),
    })
    assert endpoints(graph) == {"GET /x": "certain"}
    assert graph.nodes["graph:g.py::g"].attrs["complete"]
    assert nexts(graph) == {("START", "a"), ("a", "END")}


def test_annotated_alias_from_another_file() -> None:
    """The inner function is only known in the file that defines the alias."""
    graph = graph_of({
        "deps.py": (
            "from typing import Annotated\nfrom fastapi import Depends\nclass Repo:\n    def all(self): return []\n"
            "def get_repo():\n    return Repo()\nRepoDep = Annotated[Repo, Depends(get_repo)]\n"
        ),
        "main.py": (
            "import deps\nfrom deps import RepoDep\nfrom fastapi import FastAPI\napp = FastAPI()\n"
            "@app.get('/a')\ndef a(repo: RepoDep):\n    return repo.all()\n"
            "@app.get('/b')\ndef b(repo: deps.RepoDep):\n    return repo.all()\n"
        ),
    })
    assert pairs(graph, "depends", "certain") == {("main.py::a", "deps.py::get_repo"), ("main.py::b", "deps.py::get_repo")}
    assert {("main.py::a", "deps.py::Repo.all"), ("main.py::b", "deps.py::Repo.all")} <= pairs(graph, "calls", "certain")


def test_newer_except_syntax_is_read() -> None:
    graph = graph_of({"a.py": "def f():\n    try:\n        g()\n    except KeyError, ValueError:\n        pass\ndef g(): pass\n"})
    assert not graph.errors and ("a.py::f", "a.py::g") in pairs(graph, "calls")


def test_local_folder_does_not_hide_an_installed_package() -> None:
    graph = graph_of({"app/__init__.py": "", "app/alembic/versions/one.py": "from alembic import op\nop.create_table('x')\n"})
    assert "pkg:alembic" in graph.nodes and graph.call_counts["external"] == 1


def test_wrappers_and_callbacks_are_possible_calls() -> None:
    graph = graph_of({"a.py": (
        "def deco(f):\n    def wrap(*a):\n        return f(*a)\n    return wrap\n@deco\ndef g(): pass\n"
        "def key(x): return x\ndef main():\n    g()\n    print(sorted([1], key=key))\n    callable(key)\n"
    )})
    assert {("a.py::main", "a.py::deco.wrap"), ("a.py::main", "a.py::key")} <= pairs(graph, "calls", "possible")
