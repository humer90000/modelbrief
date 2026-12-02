import { useEffect, useState } from "react"
import { api, errText } from "./api"

type Connector = {
  id: string
  title: string
  name: string
  blurb: string
  note: string
  tool_id: number | null
  url: string
  last_note?: string
  last_at?: string
}

export function Connectors({
  linked = "",
  toolOn = false,
  canUse = false,
  onAttach,
  onUse,
}: {
  linked?: string
  toolOn?: boolean
  canUse?: boolean
  onAttach?: (name: string) => void
  onUse?: (name: string, on: boolean) => void
}) {
  const [rows, setRows] = useState<Connector[]>([])
  const [urls, setUrls] = useState<Record<string, string>>({})
  const [err, setErr] = useState("")
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState("")

  function load() {
    api<Connector[]>("/api/connectors")
      .then((items) => {
        setRows(items)
        setUrls((prev) => {
          const next = { ...prev }
          for (const item of items) {
            if (next[item.id] == null) next[item.id] = item.url
          }
          return next
        })
      })
      .catch((e) => setErr(errText(e)))
  }
  useEffect(load, [])

  async function save(item: Connector) {
    setBusy(item.id)
    setErr("")
    setNote("")
    try {
      await api(`/api/connectors/${item.id}`, {
        method: "POST",
        body: JSON.stringify({ url: urls[item.id] || "" }),
      })
      setNote(`${item.title} is saved. The model calls it by the name ${item.name}.`)
      load()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function ping(item: Connector) {
    setBusy(`try:${item.id}`)
    setErr("")
    setNote("")
    try {
      const res = await api<{ detail: string }>(`/api/connectors/${item.id}/try`, { method: "POST" })
      setNote(`${item.title} answered. ${res.detail}`)
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  return (
    <div className="catalog">
      {err && <p className="banner bad">{err}</p>}
      {note && <p className="banner ok">{note}</p>}
      {rows.map((item) => (
        <article className="tile" key={item.id}>
          <strong>{item.title}</strong>
          <p>{item.blurb}</p>
          <p className="muted">{item.note}</p>
          <p className="muted">{item.last_at ? `Last answer: ${item.last_note || item.last_at}` : "Nothing has come back from here yet."}</p>
          <label className="field">
            <span>Webhook URL</span>
            <input
              value={urls[item.id] || ""}
              onChange={(e) => setUrls({ ...urls, [item.id]: e.target.value })}
              placeholder="https://…"
            />
          </label>
          <span className="row">
            <button className="btn" type="button" disabled={busy === item.id || !(urls[item.id] || "").trim()} onClick={() => save(item)}>
              {busy === item.id ? "Saving" : item.tool_id ? "Update" : "Save"}
            </button>
            {item.tool_id && (
              <button className="btn ghost" type="button" disabled={busy === `try:${item.id}`} onClick={() => ping(item)}>
                {busy === `try:${item.id}` ? "Calling" : "Try it"}
              </button>
            )}
            {item.tool_id && onAttach && (
              <button className="btn ghost" type="button" disabled={linked === item.name} onClick={() => onAttach(item.name)}>
                {linked === item.name ? "Attached" : "Attach to this"}
              </button>
            )}
            {item.tool_id && linked === item.name && canUse && onUse && (
              <button className="btn ghost" type="button" onClick={() => onUse(item.name, !toolOn)}>
                {toolOn ? "On for the next release" : "Use on the next release"}
              </button>
            )}
            {item.tool_id && linked === item.name && !canUse && (
              <span className="muted">Attached. Customers hear it on the next release.</span>
            )}
          </span>
        </article>
      ))}
    </div>
  )
}
