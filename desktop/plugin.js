// Docs Hub — every doc, sheet, folder and link the bots made for Yuri, in one place.
// Plain ESM (no JSX). Backend: dashboard/plugin_api.py. Agent tools: docs_hub_* (see __init__.py).
import {
  host, useValue, useQuery, useQueryClient, Button, Input, Textarea, SegmentedControl, EmptyState, ErrorState,
  Skeleton, ConfirmDialog, Badge, CopyButton, cn,
  ROUTES_AREA, SIDEBAR_NAV_AREA, PALETTE_AREA
} from '@hermes/plugin-sdk'
import { useState, useMemo, useEffect } from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

const ID = 'docs-hub'
const PATH = '/docs-hub'

const KIND = {
  sheet: { glyph: '▦', label: 'Sheet' }, doc: { glyph: '¶', label: 'Doc' }, slides: { glyph: '▭', label: 'Slides' },
  form: { glyph: '☑', label: 'Form' }, folder: { glyph: '▤', label: 'Folder' }, file: { glyph: '◫', label: 'File' },
  notion: { glyph: 'N', label: 'Notion' }, github: { glyph: '⌥', label: 'GitHub' }, figma: { glyph: '◈', label: 'Figma' },
  airtable: { glyph: '▥', label: 'Airtable' }, instagram: { glyph: '◎', label: 'Instagram' }, linkedin: { glyph: 'in', label: 'LinkedIn' },
  pdf: { glyph: '⎙', label: 'PDF' }, link: { glyph: '↗', label: 'Link' }
}
const MODES = [
  { value: 'all', label: 'All' }, { value: 'personal', label: 'Personal' }, { value: 'business', label: 'Business' },
  { value: 'client', label: 'Client' }, { value: 'internal', label: 'Internal' }
]

const ago = iso => {
  if (!iso) return ''
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  if (s < 86400 * 30) return `${Math.round(s / 86400)}d ago`
  return new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })
}

function open(ctx, url) {
  Promise.resolve(ctx.os?.openExternal ? ctx.os.openExternal(url) : false)
    .then(ok => { if (!ok) window.open(url, '_blank', 'noopener') })
    .catch(() => window.open(url, '_blank', 'noopener'))
}

// ---------- add / edit form ----------
const EMPTY = { title: '', url: '', category: '', description: '', mode: '', pinned: false }

function Editor({ ctx, doc, categories, onDone }) {
  const [f, setF] = useState(() => (doc ? { ...EMPTY, ...doc } : { ...EMPTY }))
  const [busy, setBusy] = useState(false)
  const set = k => v => setF(o => ({ ...o, [k]: v }))
  const listId = 'docs-hub-cats'

  async function save() {
    setBusy(true)
    try {
      const body = { title: f.title, url: f.url, category: f.category || 'General', description: f.description, mode: f.mode, pinned: !!f.pinned }
      if (doc) await ctx.rest(`/docs/${doc.id}`, { method: 'PATCH', body })
      else await ctx.rest('/docs', { method: 'POST', body })
      host.notify({ kind: 'success', message: doc ? 'Link updated' : 'Link saved' })
      onDone(true)
    } catch (e) {
      host.notify({ kind: 'error', message: String(e?.message || e) })
    } finally { setBusy(false) }
  }

  const field = (label, el) => jsxs('label', { className: 'flex flex-col gap-1 text-xs text-(--ui-text-secondary)', children: [label, el] })
  return jsxs('div', { className: 'mx-6 mb-4 flex flex-col gap-3 rounded-lg border border-(--ui-stroke-secondary) p-4', children: [
    jsx('div', { className: 'text-sm font-medium', children: doc ? 'Edit link' : 'Add a link' }),
    jsxs('div', { className: 'grid grid-cols-2 gap-3', children: [
      field('Title', jsx(Input, { value: f.title, placeholder: 'Hook Lab – Outlier Swipe File', onChange: e => set('title')(e.target.value) })),
      field('URL', jsx(Input, { value: f.url, placeholder: 'https://docs.google.com/…', onChange: e => set('url')(e.target.value) })),
      field('Category', jsxs('div', { children: [
        jsx(Input, { value: f.category, placeholder: 'Content, Prospects & Sales, Clients…', list: listId, onChange: e => set('category')(e.target.value) }),
        jsx('datalist', { id: listId, children: categories.map(c => jsx('option', { value: c.category }, c.category)) })
      ] })),
      field('Mode', jsx(SegmentedControl, {
        value: f.mode || 'all', onValueChange: v => set('mode')(v === 'all' ? '' : v),
        options: MODES.map(m => (m.value === 'all' ? { value: 'all', label: 'None' } : m))
      }))
    ] }),
    field('Description', jsx(Textarea, { rows: 2, value: f.description, placeholder: 'What it is and what it is for', onChange: e => set('description')(e.target.value) })),
    jsxs('div', { className: 'flex items-center gap-2', children: [
      jsx(Button, { type: 'button', size: 'sm', disabled: busy || !f.title.trim() || !/^https?:\/\//.test(f.url.trim()), onClick: save, children: doc ? 'Save' : 'Add link' }),
      jsx(Button, { type: 'button', size: 'sm', variant: 'ghost', onClick: () => onDone(false), children: 'Cancel' }),
      jsxs('label', { className: 'ml-auto flex items-center gap-2 text-xs text-(--ui-text-secondary)', children: [
        jsx('input', { type: 'checkbox', checked: !!f.pinned, onChange: e => set('pinned')(e.target.checked) }), 'Pin to top'] })
    ] })
  ] })
}

// ---------- one row ----------
function Row({ ctx, doc, onEdit, onChanged }) {
  const [del, setDel] = useState(false)
  const k = KIND[doc.kind] || KIND.link
  const togglePin = async () => { await ctx.rest(`/docs/${doc.id}`, { method: 'PATCH', body: { pinned: !doc.pinned } }); onChanged() }
  return jsxs('div', { className: 'group flex items-start gap-3 rounded-md px-3 py-2.5 hover:bg-(--ui-fill-secondary)', children: [
    jsx('div', { title: k.label, className: 'mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md border border-(--ui-stroke-secondary) text-xs font-semibold text-(--ui-text-secondary)', children: k.glyph }),
    jsxs('div', { className: 'min-w-0 flex-1', children: [
      jsxs('div', { className: 'flex flex-wrap items-center gap-2', children: [
        jsx('button', { type: 'button', title: doc.url, onClick: () => open(ctx, doc.url), className: 'truncate text-left text-sm font-medium text-(--ui-text-primary) hover:text-(--ui-accent) hover:underline', children: doc.title }),
        doc.pinned && jsx('span', { title: 'Pinned', className: 'text-xs text-(--ui-accent)', children: '★' }),
        doc.mode && jsx(Badge, { children: doc.mode }),
        jsx('span', { className: 'text-xs text-(--ui-text-quaternary)', children: [k.label, doc.owner && `@${doc.owner}`, `updated ${ago(doc.updated_at)}`].filter(Boolean).join(' · ') })
      ] }),
      doc.description && jsx('div', { className: 'mt-0.5 text-xs text-(--ui-text-secondary)', children: doc.description })
    ] }),
    jsxs('div', { className: 'flex shrink-0 items-center gap-1 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100', children: [
      jsx(CopyButton, { text: doc.url, label: 'Copy link' }),
      jsx(Button, { type: 'button', size: 'sm', variant: 'ghost', title: doc.pinned ? 'Unpin' : 'Pin', onClick: togglePin, children: doc.pinned ? '★' : '☆' }),
      jsx(Button, { type: 'button', size: 'sm', variant: 'ghost', onClick: () => onEdit(doc), children: 'Edit' }),
      jsx(Button, { type: 'button', size: 'sm', variant: 'ghost', onClick: () => setDel(true), children: 'Remove' })
    ] }),
    jsx(ConfirmDialog, {
      open: del, onClose: () => setDel(false), destructive: true, title: `Remove "${doc.title}"?`,
      description: 'Only removes the link from Docs Hub. The doc itself is not touched.', confirmLabel: 'Remove',
      onConfirm: async () => { await ctx.rest(`/docs/${doc.id}`, { method: 'DELETE' }); onChanged() }
    })
  ] })
}

// ---------- page ----------
function Page({ ctx }) {
  const qc = useQueryClient()
  const connection = useValue(host.state.connectionId) || 'local'
  const key = [ID, connection]
  const [q, setQ] = useState('')
  const [mode, setMode] = useState('all')
  const [cat, setCat] = useState('')
  const [editing, setEditing] = useState(null) // null | 'new' | doc

  const list = useQuery({ queryKey: [...key, 'docs'], queryFn: () => ctx.rest('/docs'), refetchInterval: 20000, retry: false })
  const refresh = () => qc.invalidateQueries({ queryKey: key })
  useEffect(() => ctx.onEvent?.('plugin.docs-hub.changed', refresh) ?? host.onEvent('plugin.docs-hub.changed', refresh), [])

  const docs = list.data?.docs || []
  const categories = list.data?.categories || []
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return docs.filter(d =>
      (mode === 'all' || d.mode === mode) && (!cat || d.category === cat) &&
      (!needle || [d.title, d.description, d.category, d.owner, d.url].join(' ').toLowerCase().includes(needle)))
  }, [docs, q, mode, cat])
  const groups = useMemo(() => {
    const g = new Map()
    const pinned = shown.filter(d => d.pinned)
    if (pinned.length) g.set('Pinned', pinned)
    for (const d of shown.filter(d => !d.pinned)) {
      if (!g.has(d.category)) g.set(d.category, [])
      g.get(d.category).push(d)
    }
    return [...g.entries()]
  }, [shown])

  let body
  if (list.isPending) body = jsx(Skeleton, { className: 'mx-6 h-64' })
  else if (list.isError) body = jsx('div', { className: 'p-6', children: jsx(ErrorState, {
    title: 'Docs Hub backend unavailable',
    description: 'Enable the plugin on the connected server (hermes plugins enable docs-hub), then restart the gateway.',
    children: jsx(Button, { type: 'button', variant: 'outline', onClick: () => list.refetch(), children: 'Retry' }) }) })
  else if (!docs.length) body = jsx(EmptyState, { title: 'No links yet', description: 'Bots add links here with the docs_hub_add tool, or add one yourself.' })
  else if (!shown.length) body = jsx(EmptyState, { title: 'Nothing matches', description: 'Try a different search or filter.' })
  else body = jsx('div', { className: 'flex flex-col gap-5 px-3 pb-8', children: groups.map(([name, items]) =>
    jsxs('section', { children: [
      jsxs('div', { className: 'px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-(--ui-text-quaternary)', children: [name, ` · ${items.length}`] }),
      items.map(d => jsx(Row, { key: d.id, ctx, doc: d, onEdit: setEditing, onChanged: refresh }))
    ] }, name)) })

  const chip = (label, value, count) => jsx(Button, {
    key: label, type: 'button', size: 'sm', variant: cat === value ? 'default' : 'outline', onClick: () => setCat(value),
    children: count == null ? label : `${label} ${count}` })

  return jsxs('div', { className: 'flex h-full flex-col overflow-hidden', children: [
    jsxs('header', { className: 'flex flex-wrap items-center gap-3 px-6 pt-6 pb-3', children: [
      jsxs('div', { className: 'mr-auto', children: [
        jsx('h1', { className: 'text-lg font-semibold', children: 'Docs' }),
        jsx('div', { className: 'text-xs text-(--ui-text-secondary)', children: `${docs.length} links from every bot` })
      ] }),
      jsx('div', { className: 'w-64', children: jsx(Input, { value: q, placeholder: 'Search docs…', onChange: e => setQ(e.target.value) }) }),
      jsx(Button, { type: 'button', size: 'sm', onClick: () => setEditing('new'), children: '+ Add link' })
    ] }),
    jsxs('div', { className: 'flex flex-wrap items-center gap-2 px-6 pb-4', children: [
      jsx(SegmentedControl, { value: mode, onValueChange: setMode, options: MODES }),
      jsx('div', { className: 'mx-1 h-5 w-px bg-(--ui-stroke-secondary)' }),
      chip('All categories', ''),
      ...categories.map(c => chip(c.category, c.category, c.count))
    ] }),
    editing && jsx(Editor, { key: editing === 'new' ? 'new' : editing.id, ctx, categories, doc: editing === 'new' ? null : editing,
      onDone: changed => { setEditing(null); if (changed) refresh() } }),
    jsx('div', { className: cn('min-h-0 flex-1 overflow-y-auto'), children: body })
  ] })
}

export default {
  id: ID,
  name: 'Docs Hub',
  register(ctx) {
    ctx.registerMany([
      { id: 'page', area: ROUTES_AREA, data: { path: PATH }, render: () => jsx(Page, { ctx }) },
      { id: 'nav', area: SIDEBAR_NAV_AREA, data: { path: PATH, label: 'Docs', codicon: 'book' } },
      { id: 'open', area: PALETTE_AREA, data: { id: 'docs-hub.open', label: 'Open Docs Hub', keywords: ['docs', 'sheets', 'links', 'drive', 'files'], run: () => host.navigate(PATH) } }
    ])
  }
}
