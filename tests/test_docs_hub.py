"""Tests run with a throwaway HERMES_HOME: python3 -m pytest tests/ (or python3 tests/test_docs_hub.py)."""
import importlib.util, json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def setup():
    tmp = tempfile.mkdtemp()
    os.environ["DOCS_HUB_DB"] = os.path.join(tmp, "docs.db")
    sys.modules.pop("hermes_docs_hub_store", None)
    return load("hermes_docs_hub_store", ROOT / "store.py"), tmp


def test_store():
    s, tmp = setup()
    assert str(s._db_path()).startswith(tmp), s._db_path()
    a = s.save_doc({"title": "Hook sheet", "url": "https://docs.google.com/spreadsheets/d/ABC123/edit?usp=drivesdk", "category": "Content", "mode": "personal"}, actor="hooky")
    assert a["created"] and a["kind"] == "sheet" and a["owner"] == "hooky"
    b = s.save_doc({"title": "Hook sheet v2", "url": "https://docs.google.com/spreadsheets/d/ABC123/edit#gid=0", "category": "Content"}, actor="somed")
    assert not b["created"] and b["id"] == a["id"] and b["title"] == "Hook sheet v2" and b["owner"] == "hooky"
    assert len(s.list_docs()) == 1
    s.save_doc({"title": "Folder", "url": "https://drive.google.com/drive/u/0/folders/XYZ", "category": "Research"})
    assert s.find_by_url("https://drive.google.com/drive/folders/XYZ")["kind"] == "folder"
    assert [c["category"] for c in s.categories()] == ["Content", "Research"]
    assert len(s.list_docs(q="folder")) == 1
    u = s.update_doc(a["id"], {"pinned": True, "description": "x"})
    assert u["pinned"] and s.list_docs()[0]["id"] == a["id"]
    for bad in ({"title": "t", "url": "ftp://x", "category": "c"}, {"title": "t", "url": "https://x.com", "mode": "nope"}):
        try:
            s.save_doc(bad)
            raise AssertionError("expected error")
        except s.DocsHubError:
            pass
    s.remove_doc(a["id"])
    assert len(s.list_docs()) == 1


def test_tools_and_api():
    s, _ = setup()
    plugin = load("docs_hub_plugin", ROOT / "__init__.py")
    tools = {}

    class Ctx:
        def register_tool(self, name, toolset, schema, handler):
            tools[name] = handler

    plugin.register(Ctx())
    assert set(tools) == {"docs_hub_list", "docs_hub_add", "docs_hub_update", "docs_hub_remove"}
    r = json.loads(tools["docs_hub_add"]({"title": "Scripts", "url": "https://docs.google.com/document/d/D1/edit", "category": "Scripts"}))
    assert r["success"] and r["result"]["kind"] == "doc", r
    r = json.loads(tools["docs_hub_add"]({"title": "bad", "url": "nope", "category": "x"}))
    assert not r["success"]

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    api = load("docs_hub_api", ROOT / "dashboard" / "plugin_api.py")
    app = FastAPI()
    app.include_router(api.router, prefix="/api/plugins/docs-hub")
    c = TestClient(app)
    j = c.get("/api/plugins/docs-hub/docs").json()
    assert len(j["docs"]) == 1 and j["categories"][0]["category"] == "Scripts"
    new = c.post("/api/plugins/docs-hub/docs", json={"title": "CRM", "url": "https://docs.google.com/spreadsheets/d/S9/edit", "category": "Prospects & Sales", "mode": "business"}).json()["doc"]
    assert new["owner"] == "yuri"
    assert c.patch(f"/api/plugins/docs-hub/docs/{new['id']}", json={"pinned": True}).json()["doc"]["pinned"]
    assert c.post("/api/plugins/docs-hub/docs", json={"title": "x", "url": "bad"}).status_code == 400
    assert c.delete(f"/api/plugins/docs-hub/docs/{new['id']}").status_code == 200
    assert len(c.get("/api/plugins/docs-hub/docs").json()["docs"]) == 1


if __name__ == "__main__":
    test_store()
    test_tools_and_api()
    print("all tests passed")
