import { useEffect, useState } from "react"
import { api, errText, Rule, Source } from "./api"

const KINDS = ["fact", "limit", "step", "handoff", "tone", "price", "hours"]

export function Rules({ filterId, onChange }: { filterId: number | null; onChange: () => void }) {
  const [rows, setRows] = useState<Rule[]>([])
  const [sources, setSources] = useState<Source[]>([])
  const [body, setBody] = useState("")
  const [kind, setKind] = useState("fact")
  const [gate, setGate] = useState(false)
  const [words, setWords] = useState("")
  const [sourceId, setSourceId] = useState("")
  const [err, setErr] = useState("")
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState(false)

  function load() {
    const q = filterId ? `?filter_id=${filterId}` : "?main=1"
    api<Rule[]>(`/api/rules${q}`).then(setRows).catch((e) => setErr(errText(e)))
    api<Source[]>("/api/sources").then(setSources).catch(() => {})
  }
  useEffect(load, [filterId])

  async function add(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr("")
    try {
      await api("/api/rules", {
        method: "POST",
        body: JSON.stringify({ body, kind, gate, words, filter_id: filterId }),
      })
      setBody("")
      setGate(false)
      setWords("")
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy(false)
    }
  }

  async function draft() {
    if (!sourceId) return
    setBusy(true)
    setErr("")
    setNote("")
    try {
      const res = await api<{ added: number; parsed?: boolean }>("/api/rules/suggest", {
        method: "POST",
        body: JSON.stringify({ source_id: Number(sourceId), filter_id: filterId }),
      })
      setNote(
        res.added
          ? `${res.added} drafts. Read them before they go live.`
          : res.parsed === false
            ? "The model didn't hand back rules. Write them yourself, or try again."
            : "Nothing new in that file.",
      )
      load()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy(false)
    }
  }

  async function patch(id: number, data: Partial<Rule>) {
    setErr("")
    try {
      await api(`/api/rules/${id}`, { method: "PATCH", body: JSON.stringify(data) })
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <>
      <h1>Rules</h1>
      <p className="lede">A rule is one sentence you would stand behind. A gate stops the model when those words show up. Drafts stay out of the published version until you make them live.</p>
      {err && <p className="bad">{err}</p>}
      {note && <p className="ok">{note}</p>}
      <form className="sheet" onSubmit={add}>
        <label className="field">
          <span>Write one</span>
          <textarea value={body} onChange={(e) => setBody(e.target.value)} placeholder="Refunds over 50 need a person." />
        </label>
        <div className="row">
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map((k) => <option key={k}>{k}</option>)}
          </select>
          <label className="check">
            <input type="checkbox" checked={gate} onChange={(e) => setGate(e.target.checked)} />
            Stop before the model
          </label>
          <button className="btn" disabled={busy || body.trim().length < 4}>Add live</button>
        </div>
        {gate && (
          <label className="field">
            <span>Words that trip it</span>
            <input value={words} onChange={(e) => setWords(e.target.value)} placeholder="tooth, refund, money back" />
          </label>
        )}
        {gate && !words.trim() && <p className="muted">Without words this never trips.</p>}
      </form>
      <div className="sheet">
        <h2>Draft from a file</h2>
        <div className="row">
          <select value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
            <option value="">Pick a source</option>
            {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <button className="btn ghost" disabled={busy || !sourceId} onClick={draft}>Draft rules</button>
        </div>
      </div>
      <section className="sheet">
        {rows.length === 0 && <p className="muted">No rules yet.</p>}
        {rows.map((rule) => (
          <article className="item" key={rule.id}>
            <div className="spread">
              <span className={rule.status === "live" ? "pill live" : rule.status === "draft" ? "pill draft" : "pill"}>
                {rule.kind} · {rule.status}
              </span>
              <span className="row">
                {rule.status !== "live" && (
                  <button className="btn ghost" onClick={() => patch(rule.id, { status: "live" })}>Make live</button>
                )}
                {rule.status === "live" && (
                  <button className="btn ghost" onClick={() => patch(rule.id, { status: "shelved" })}>Shelve</button>
                )}
                <button className="btn danger" onClick={() => api(`/api/rules/${rule.id}`, { method: "DELETE" }).then(() => { load(); onChange() })}>
                  Delete
                </button>
              </span>
            </div>
            <p>{rule.body}</p>
            <label className="check">
              <input type="checkbox" checked={rule.gate} onChange={(e) => patch(rule.id, { gate: e.target.checked })} />
              Stop before the model
            </label>
            {rule.gate && (
              <label className="field">
                <span>Words</span>
                <input
                  defaultValue={rule.words}
                  key={`${rule.id}-${rule.words}`}
                  placeholder="tooth, refund, money back"
                  onBlur={(e) => {
                    if (e.target.value !== rule.words) patch(rule.id, { words: e.target.value })
                  }}
                />
              </label>
            )}
          </article>
        ))}
      </section>
    </>
  )
}
