"""Docs Hub storage. One shared SQLite store for every Hermes profile (the default root), used by both
the agent tools (__init__.py) and the REST API the desktop page calls (dashboard/plugin_api.py).

A "doc" is a link to something a bot made or uses for Yuri: Google Sheets/Docs/Slides/Drive folders,
Notion pages, GitHub repos, any URL. Links are unique by normalized URL, so re-adding updates in place.
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

_lock = threading.RLock()
FIELDS = ("title", "url", "category", "description", "owner", "mode", "pinned")
MODES = ("", "personal", "business", "client", "internal")


class DocsHubError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db_path() -> Path:
    override = os.environ.get("DOCS_HUB_DB")  # tests only
    if override:
        return Path(override)
    from hermes_constants import get_default_hermes_root

    d = Path(get_default_hermes_root()) / "docs-hub"
    d.mkdir(parents=True, exist_ok=True)
    return d / "docs.db"


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(_db_path(), timeout=10)
    c.row_factory = sqlite3.Row
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS docs (
          id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, url_key TEXT NOT NULL UNIQUE,
          kind TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'General', description TEXT NOT NULL DEFAULT '',
          owner TEXT NOT NULL DEFAULT '', mode TEXT NOT NULL DEFAULT '', pinned INTEGER NOT NULL DEFAULT 0,
          added_by TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_docs_cat ON docs(category);
        """
    )
    return c


def current_profile() -> str:
    """Name of the profile (bot) running this code: 'hooky', 'somed', ... or 'hermes' for the default."""
    try:
        from hermes_constants import get_hermes_home, profile_name_for_home

        name = profile_name_for_home(get_hermes_home())
        return name if name and name != "default" else "hermes"
    except Exception:
        return ""


def kind_of(url: str) -> str:
    u = url.lower()
    if re.search(r"drive\.google\.com/drive/(?:u/\d+/)?folders/", u):
        return "folder"
    for needle, kind in (("docs.google.com/spreadsheets", "sheet"), ("docs.google.com/document", "doc"),
                         ("docs.google.com/presentation", "slides"), ("docs.google.com/forms", "form"),
                         ("drive.google.com", "file"),
                         ("notion.so", "notion"), ("notion.site", "notion"), ("github.com", "github"),
                         ("figma.com", "figma"), ("airtable.com", "airtable"), ("instagram.com", "instagram"),
                         ("linkedin.com", "linkedin")):
        if needle in u:
            return kind
    if u.endswith(".pdf"):
        return "pdf"
    return "link"


def url_key(url: str) -> str:
    """Normalize so the same doc isn't listed twice: Google file URLs collapse to their file id."""
    url = url.strip()
    m = re.search(r"(docs\.google\.com/(?:spreadsheets|document|presentation|forms)/d/|drive\.google\.com/(?:file/d/|drive/(?:u/\d+/)?folders/))([A-Za-z0-9_-]+)", url)
    if m:
        return "google:" + m.group(2)
    p = urlsplit(url)
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/"), p.query, "")).lower()


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["pinned"] = bool(d["pinned"])
    d.pop("url_key", None)
    return d


def _clean(p: dict) -> dict:
    out = {}
    for k in FIELDS:
        if k in p and p[k] is not None:
            v = p[k]
            out[k] = bool(v) if k == "pinned" else str(v).strip()
    if "url" in out:
        if not re.match(r"^https?://", out["url"]):
            raise DocsHubError("url must start with http:// or https://")
    if "title" in out and not out["title"]:
        raise DocsHubError("title can't be empty")
    if "mode" in out and out["mode"] not in MODES:
        raise DocsHubError(f"mode must be one of {', '.join(m for m in MODES if m)} (or empty)")
    if "category" in out and not out["category"]:
        out["category"] = "General"
    return out


def list_docs(q: str = "", category: str = "", owner: str = "") -> list[dict]:
    sql, args = "SELECT * FROM docs WHERE 1=1", []
    if q:
        sql += " AND (title LIKE ? OR description LIKE ? OR url LIKE ? OR category LIKE ?)"
        args += [f"%{q}%"] * 4
    if category:
        sql += " AND category = ?"
        args.append(category)
    if owner:
        sql += " AND owner = ?"
        args.append(owner)
    sql += " ORDER BY pinned DESC, category COLLATE NOCASE, updated_at DESC"
    with _lock, _conn() as c:
        return [_row(r) for r in c.execute(sql, args)]


def get_doc(doc_id: str) -> dict:
    with _lock, _conn() as c:
        r = c.execute("SELECT * FROM docs WHERE id = ?", (doc_id,)).fetchone()
    if not r:
        raise DocsHubError(f"no doc with id {doc_id}")
    return _row(r)


def find_by_url(url: str) -> dict | None:
    with _lock, _conn() as c:
        r = c.execute("SELECT * FROM docs WHERE url_key = ?", (url_key(url),)).fetchone()
    return _row(r) if r else None


def save_doc(p: dict, actor: str = "") -> dict:
    """Add a link, or update the existing entry for the same URL (upsert). Returns the saved doc + 'created'."""
    p = _clean(p)
    if not p.get("url"):
        raise DocsHubError("url is required")
    now = _now()
    with _lock, _conn() as c:
        existing = c.execute("SELECT * FROM docs WHERE url_key = ?", (url_key(p["url"]),)).fetchone()
        if existing:
            upd = {k: v for k, v in p.items() if v != "" or k in ("description",)}
            upd.pop("url", None)
            if upd:
                sets = ", ".join(f"{k} = ?" for k in upd)
                c.execute(f"UPDATE docs SET {sets}, updated_at = ? WHERE id = ?", [*(int(v) if k == "pinned" else v for k, v in upd.items()), now, existing["id"]])
            doc_id, created = existing["id"], False
        else:
            if not p.get("title"):
                raise DocsHubError("title is required for a new link")
            doc_id, created = uuid.uuid4().hex[:10], True
            c.execute(
                "INSERT INTO docs (id, title, url, url_key, kind, category, description, owner, mode, pinned, added_by, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (doc_id, p["title"], p["url"], url_key(p["url"]), kind_of(p["url"]), p.get("category") or "General",
                 p.get("description", ""), p.get("owner") or actor, p.get("mode", ""), int(p.get("pinned", False)), actor, now, now))
    d = get_doc(doc_id)
    d["created"] = created
    return d


def update_doc(doc_id: str, p: dict) -> dict:
    p = _clean(p)
    get_doc(doc_id)
    if "url" in p:
        other = find_by_url(p["url"])
        if other and other["id"] != doc_id:
            raise DocsHubError(f"that URL is already saved as '{other['title']}' ({other['id']})")
    if not p:
        return get_doc(doc_id)
    cols = dict(p)
    if "url" in cols:
        cols["url_key"] = url_key(cols["url"])
        cols["kind"] = kind_of(cols["url"])
    if "pinned" in cols:
        cols["pinned"] = int(cols["pinned"])
    with _lock, _conn() as c:
        c.execute(f"UPDATE docs SET {', '.join(f'{k} = ?' for k in cols)}, updated_at = ? WHERE id = ?", [*cols.values(), _now(), doc_id])
    return get_doc(doc_id)


def remove_doc(doc_id: str) -> dict:
    d = get_doc(doc_id)
    with _lock, _conn() as c:
        c.execute("DELETE FROM docs WHERE id = ?", (doc_id,))
    return d


def categories() -> list[dict]:
    with _lock, _conn() as c:
        return [dict(r) for r in c.execute("SELECT category, COUNT(*) AS count FROM docs GROUP BY category ORDER BY category COLLATE NOCASE")]
