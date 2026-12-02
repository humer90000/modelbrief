import { useEffect, useState } from "react"
import { api, errText } from "./api"

type KeyRow = { id: number; label: string; prefix: string; created: string }

export function Access() {
  const [rows, setRows] = useState<KeyRow[]>([])
  const [label, setLabel] = useState("shop backend")
  const [fresh, setFresh] = useState("")
  const [err, setErr] = useState("")

  function load() {
    api<KeyRow[]>("/api/keys").then(setRows).catch((e) => setErr(errText(e)))
  }
  useEffect(load, [])

  async function add(e: React.FormEvent) {
    e.preventDefault()
    setErr("")
    try {
      const res = await api<KeyRow & { token: string }>("/api/keys", {
        method: "POST",
        body: JSON.stringify({ label }),
      })
      setFresh(res.token)
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <>
      <h1>Access</h1>
      <p className="lede">
        Your backend sends the situation and gets an action back. The page on the site never has to know this exists. Publish first, or the call comes back as a handoff.
      </p>
      {err && <p className="bad">{err}</p>}
      <form className="sheet" onSubmit={add}>
        <label className="field">
          <span>What is this key for</span>
          <input value={label} onChange={(e) => setLabel(e.target.value)} />
        </label>
        <button className="btn">Make a key</button>
        {fresh && (
          <p>
            Copy it now. It will not be shown again.
            <br />
            <strong>{fresh}</strong>
          </p>
        )}
      </form>
      <section className="sheet">
        {rows.map((row) => (
          <div className="item" key={row.id}>
            <div className="spread">
              <span>{row.label} <span className="muted">{row.prefix}…</span></span>
              <button className="btn danger" onClick={() => api(`/api/keys/${row.id}`, { method: "DELETE" }).then(load)}>
                Revoke
              </button>
            </div>
          </div>
        ))}
        {rows.length === 0 && <p className="muted">No keys yet.</p>}
      </section>
      <h2>What your code sends</h2>
      <pre className="sample">{`POST /v1/handle
Authorization: Bearer tnr_...
Content-Type: application/json

{"text": "can I return this coat?", "meta": {"from": "shop"}}

{
  "ok": true,
  "action": "reply",
  "text": "...",
  "version": 3,
  "reason": ""
}`}</pre>
      <p className="muted">action is reply, ask, or handoff. version is the published rules. A new publish does not require a code change.</p>
    </>
  )
}
