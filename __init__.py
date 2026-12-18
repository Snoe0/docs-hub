"""Docs Hub: agent tools so every bot can register the docs/sheets/links it makes for Yuri in one shared list
(shown on the desktop 'Docs' page). Storage and rules live in store.py."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

_NAME = "hermes_docs_hub_store"


def _store():
    mod = sys.modules.get(_NAME)
    if mod is None:
        spec = importlib.util.spec_from_file_location(_NAME, Path(__file__).with_name("store.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[_NAME] = mod
        spec.loader.exec_module(mod)
    return mod


def _notify():
    try:
        from hermes_cli.plugin_events import broadcast_plugin_event

        broadcast_plugin_event("docs-hub", "changed", {})
    except Exception:
        pass


def _wrap(fn, notify=True):
    def handler(params, **kwargs):
        del kwargs
        s = _store()
        try:
            res = fn(s, params or {})
            if notify:
                _notify()
            return json.dumps({"success": True, "result": res}, default=str)
        except s.DocsHubError as e:
            return json.dumps({"success": False, "error": str(e)})
    return handler


_ID = {"type": "string", "description": "Doc id from docs_hub_list / docs_hub_add"}
_FIELDS = {
    "title": {"type": "string", "description": "Short human title, e.g. 'Hook Lab – Outlier Swipe File'"},
    "url": {"type": "string", "description": "Full https URL of the doc, sheet, folder, repo or page"},
    "category": {"type": "string", "description": "Group shown on the Docs page. Reuse an existing one when it fits (see docs_hub_list categories), e.g. Content, Scripts, Prospects & Sales, Clients, Research, Ops"},
    "description": {"type": "string", "description": "One line: what it is and what it's used for"},
    "mode": {"type": "string", "enum": ["", "personal", "business", "client", "internal"], "description": "Whose it is: Yuri's personal brand, Muntin Studio business, a client, or internal tooling"},
    "owner": {"type": "string", "description": "Bot that maintains it (defaults to the calling bot's handle)"},
    "pinned": {"type": "boolean", "description": "Pin to the top of the Docs page"},
}


def register(ctx) -> None:
    sys.modules.pop(_NAME, None)  # reload store.py on plugin reload

    def reg(name, desc, props, required, fn, notify=True):
        ctx.register_tool(
            name=name, toolset="docs_hub",
            schema={"name": name, "description": desc, "parameters": {"type": "object", "properties": props, "required": required}},
            handler=_wrap(fn, notify),
        )

    reg("docs_hub_list",
        "List the links in the shared Docs Hub (every Google Doc/Sheet/Drive folder/page the bots made or use for Yuri). "
        "Check here before creating a new doc in case one already exists. Optional search text, category or owner filter.",
        {"query": {"type": "string"}, "category": {"type": "string"}, "owner": {"type": "string"}}, [],
        lambda s, p: {"docs": s.list_docs(p.get("query", ""), p.get("category", ""), p.get("owner", "")), "categories": s.categories()},
        notify=False)

    reg("docs_hub_add",
        "Save a link to the shared Docs Hub so Yuri can always find it on the Docs page. Call this whenever you create, or start "
        "regularly using, a Google Doc/Sheet/Slides/Drive folder, Notion page, repo or other doc for Yuri. If the URL is already "
        "saved, its entry is updated instead of duplicated.",
        {k: _FIELDS[k] for k in ("title", "url", "category", "description", "mode", "owner", "pinned")}, ["title", "url", "category"],
        lambda s, p: s.save_doc(p, actor=s.current_profile()))

    reg("docs_hub_update", "Edit a saved link's title, URL, category, description, mode, owner or pin.",
        {"doc_id": _ID, **_FIELDS}, ["doc_id"],
        lambda s, p: s.update_doc(p["doc_id"], {k: v for k, v in p.items() if k != "doc_id"}))

    reg("docs_hub_remove", "Remove a link from the Docs Hub (only when the doc was deleted or Yuri asks). Does not touch the doc itself.",
        {"doc_id": _ID}, ["doc_id"], lambda s, p: s.remove_doc(p["doc_id"]))
