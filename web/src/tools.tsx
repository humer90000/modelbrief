import { useEffect, useState } from "react"
import { api, errText } from "./api"
import { Connectors } from "./connectors"

type Tool = {
  id: number
  name: string
  blurb: string
  url: string
  method: string
  enabled: boolean
}

export function Tools({ onChange }: { onChange: () => void }) {
  const [rows, setRows] = useState<Tool[]>([])
  const [name, setName] = useState("")
  const [blurb, setBlurb] = useState("")
  const [url, setUrl] = useState("")
  const [method, setMethod] = useState("post")
  const [err, setErr] = useState("")
  const [note, setNote] = useState("")

  function load() {
    api<Tool[]>("/api/tools").then(setRows).catch((e) => setErr(errText(e)))
  }
  useEffect(load, [])

  async function add(e: React.FormEvent) {
    e.preventDefault()
    setErr("")
    setNote("")
    try {
      await api("/api/tools", {
        method: "POST",
        body: JSON.stringify({ name, blurb, url, method }),
      })
      setName("")
      setBlurb("")
      setUrl("")
      setNote("Saved. The model can call this by name. It cannot pick a different host.")
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <>
      <h1>Connect</h1>
      <p className="lede">Google Calendar, Sheets, n8n, Zapier, or Make. Paste the webhook you already have.</p>
      <Connectors />
      <h1>Tools</h1>
      <p className="lede">
        An agent calls an address you saved: your API, or an n8n webhook. Three calls, then a person. A redirect is refused. Do not put a password in the URL.
      </p>
      {err && <p className="bad">{err}</p>}
      {note && <p className="ok">{note}</p>}
      <form className="sheet" onSubmit={add}>
        <label className="field">
          <span>Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="slots" />
        </label>
        <label className="field">
          <span>What it is for</span>
          <input value={blurb} onChange={(e) => setBlurb(e.target.value)} placeholder="Free appointment times for a day" />
        </label>
        <label className="field">
          <span>URL</span>
          <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://n8n.example/webhook/slots" />
        </label>
        <div className="row">
          <select value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="post">POST</option>
            <option value="get">GET</option>
          </select>
          <button className="btn" disabled={name.trim().length < 2 || !url.trim()}>Save tool</button>
        </div>
      </form>
      <section className="sheet">
        {rows.length === 0 && <p className="muted">No tools yet. Without one, the agent can only talk.</p>}
        {rows.map((row) => (
          <article className="item" key={row.id}>
            <div className="spread">
              <strong>{row.name}</strong>
              <span className="pill">{row.method}</span>
            </div>
            {row.blurb && <p>{row.blurb}</p>}
            <p className="muted" style={{ wordBreak: "break-all" }}>{row.url}</p>
            <button
              className="btn danger"
              onClick={() => api(`/api/tools/${row.id}`, { method: "DELETE" }).then(() => { load(); onChange() })}
            >
              Remove
            </button>
          </article>
        ))}
      </section>
    </>
  )
}
