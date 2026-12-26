"""The sample map on the start page is the real map of the demo project, not an invented picture.

Draw it again after a change of the demo, from the backend folder: python -m tests.test_start_picture
"""

import json
import tempfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from ownit.api.app import create_app
from ownit.config import ROOT, Settings

PICTURE = ROOT / "frontend" / "src" / "lib" / "demo.json"


def demo_map(folder: Path) -> dict[str, Any]:
    with TestClient(create_app(Settings(data_dir=folder, llm_provider="off")), base_url="http://127.0.0.1") as client:
        job = client.post("/api/projects", json={"kind": "demo"}).json()
        while job["state"] == "running":
            job = client.get(f"/api/jobs/{job['id']}").json()
        data = client.get(f"/api/projects/{job['project']}/map").json()
    return {"nodes": [n for n in data["nodes"] if n["file"] and not n["test"]], "edges": []}


def test_the_sample_map_is_the_real_demo(tmp_path: Path) -> None:
    assert json.loads(PICTURE.read_text(encoding="utf-8")) == demo_map(tmp_path)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        PICTURE.write_text(json.dumps(demo_map(Path(temp)), separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
