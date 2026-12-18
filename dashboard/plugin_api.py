"""Docs Hub REST API at /api/plugins/docs-hub/. Used by the desktop Docs page."""

import importlib.util
import sys
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()
_NAME = "hermes_docs_hub_store"


def _s():
    mod = sys.modules.get(_NAME)
    if mod is None:
        path = Path(__file__).resolve().parent.parent / "store.py"
        spec = importlib.util.spec_from_file_location(_NAME, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[_NAME] = mod
        spec.loader.exec_module(mod)
    return mod


def _changed():
    try:
        from hermes_cli.plugin_events import broadcast_plugin_event

        broadcast_plugin_event("docs-hub", "changed", {})
    except Exception:
        pass


def _run(fn, *a, write=False):
    s = _s()
    try:
        out = fn(*a)
    except s.DocsHubError as e:
        raise HTTPException(400, str(e))
    if write:
        _changed()
    return out


class DocIn(BaseModel):
    title: str
    url: str
    category: str = "General"
    description: str = ""
    owner: str = ""
    mode: str = ""
    pinned: bool = False


class DocPatch(BaseModel):
    title: Optional[str] = None
    url: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    owner: Optional[str] = None
    mode: Optional[str] = None
    pinned: Optional[bool] = None


@router.get("/docs")
def list_docs(q: str = "", category: str = "", owner: str = ""):
    s = _s()
    return {"docs": _run(s.list_docs, q, category, owner), "categories": _run(s.categories)}


@router.post("/docs")
def add_doc(body: DocIn):
    s = _s()
    return {"doc": _run(s.save_doc, body.model_dump(), "yuri", write=True)}


@router.patch("/docs/{doc_id}")
def patch_doc(doc_id: str, body: DocPatch):
    s = _s()
    return {"doc": _run(s.update_doc, doc_id, body.model_dump(exclude_none=True), write=True)}


@router.delete("/docs/{doc_id}")
def delete_doc(doc_id: str):
    s = _s()
    return {"doc": _run(s.remove_doc, doc_id, write=True)}
