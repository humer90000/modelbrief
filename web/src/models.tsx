import { useEffect, useState } from "react"
import { api, errText, Provider } from "./api"

const PRESETS = [
  { label: "OpenAI", kind: "openai", base: "https://api.openai.com/v1" },
  { label: "Groq", kind: "openai", base: "https://api.groq.com/openai/v1" },
  { label: "OpenRouter", kind: "openai", base: "https://openrouter.ai/api/v1" },
  { label: "Anthropic", kind: "anthropic", base: "https://api.anthropic.com" },
  { label: "Ollama on this machine", kind: "openai", base: "http://127.0.0.1:11434/v1" },
  { label: "Other", kind: "openai", base: "" },
]

export function Models({ onChange }: { onChange: () => void }) {
  const [rows, setRows] = useState<Provider[]>([])
  const [form, setForm] = useState({
    label: "OpenAI",
    kind: "openai",
    base_url: "https://api.openai.com/v1",
    model: "",
    embed_model: "",
    api_key: "",
  })
  const [err, setErr] = useState("")
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState(false)

  function load() {
    api<Provider[]>("/api/providers").then(setRows).catch((e) => setErr(errText(e)))
  }
  useEffect(load, [])

  async function add(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr("")
    try {
      await api("/api/providers", { method: "POST", body: JSON.stringify(form) })
      setForm({ ...form, api_key: "", model: "" })
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy(false)
    }
  }

  async function ping(id: number) {
    setNote("")
    setErr("")
    try {
      const res = await api<{ ok: boolean; detail: string }>(`/api/providers/${id}/ping`, { method: "POST" })
      setNote(res.ok ? `Reached it. ${res.detail}` : res.detail)
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <>
      <h1>Models</h1>
      <p className="lede">
        Any shop that speaks the OpenAI chat shape works: OpenAI, Groq, OpenRouter, Ollama, and the rest. Anthropic has its own switch. The key stays on this server.
      </p>
      {err && <p className="bad">{err}</p>}
      {note && <p className="ok">{note}</p>}
      <form className="sheet" onSubmit={add}>
        <div className="row" style={{ marginBottom: 12 }}>
          {PRESETS.map((p) => (
            <button
              type="button"
              key={p.label}
              className="btn ghost"
              onClick={() => setForm({ ...form, label: p.label, kind: p.kind, base_url: p.base })}
            >
              {p.label}
            </button>
          ))}
        </div>
        <label className="field">
          <span>Name</span>
          <input value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
        </label>
        <label className="field">
          <span>Base URL</span>
          <input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} />
        </label>
        <label className="field">
          <span>Model id</span>
          <input value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="whatever you pay for" />
        </label>
        <label className="field">
          <span>Embedding model, optional</span>
          <input value={form.embed_model} onChange={(e) => setForm({ ...form, embed_model: e.target.value })} placeholder="text-embedding-3-small" />
        </label>
        <label className="field">
          <span>Key</span>
          <input type="password" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} />
        </label>
        <button className="btn" disabled={busy || !form.model.trim()}>Save model</button>
      </form>
      <section className="sheet">
        {rows.length === 0 && <p className="muted">No model yet. The check and the callers both need one.</p>}
        {rows.map((row) => (
          <article className="item" key={row.id}>
            <div className="spread">
              <strong>{row.label} {row.in_use && <span className="pill live">in use</span>}</strong>
              <span className="muted">{row.key_hint}</span>
            </div>
            <p className="muted">{row.model}<br />{row.base_url}</p>
            <div className="row">
              {!row.in_use && (
                <button className="btn" onClick={() => api(`/api/providers/${row.id}/use`, { method: "POST" }).then(() => { load(); onChange() })}>
                  Use this
                </button>
              )}
              <button className="btn ghost" onClick={() => ping(row.id)}>Try the connection</button>
              <button className="btn danger" onClick={() => api(`/api/providers/${row.id}`, { method: "DELETE" }).then(() => { load(); onChange() })}>
                Remove
              </button>
            </div>
          </article>
        ))}
      </section>
    </>
  )
}
