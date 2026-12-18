# Docs Hub

A Hermes plugin that keeps one shared list of every doc, sheet, Drive folder and link the bots make for Yuri.

- **Agent tools** (every profile that enables the plugin): `docs_hub_list`, `docs_hub_add` (upsert by URL), `docs_hub_update`, `docs_hub_remove`. The calling bot is recorded as the owner.
- **Desktop page** (sidebar → Docs, or ⌘K "Open Docs Hub"): search, filter by mode/category, pin, edit, copy, remove, add links by hand.
- **Storage:** one SQLite file at `<default hermes root>/docs-hub/docs.db`, shared by all profiles. Google links are de-duplicated by file id.

## Install (server)
```bash
ln -s /root/work/docs-hub ~/.hermes/plugins/docs-hub          # default profile
ln -s /root/work/docs-hub ~/.hermes/profiles/<p>/plugins/docs-hub   # each bot
hermes plugins enable docs-hub; hermes -p <p> plugins enable docs-hub
```
New tools appear in new sessions.

## Install (desktop)
Settings → Capabilities → Plugins → Install from Git → this repo, tick Desktop, then toggle it on.
