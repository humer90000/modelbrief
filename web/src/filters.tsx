import { useEffect, useState } from "react"
import { api, errText } from "./api"

export type DeskFilter = { id: number; name: string }

export function FilterBar({
  id,
  onChange,
}: {
  id: number | null
  onChange: (id: number | null) => void
}) {
  const [rows, setRows] = useState<DeskFilter[]>([])
  const [name, setName] = useState("")
  const [err, setErr] = useState("")

  function load() {
    api<DeskFilter[]>("/api/filters").then(setRows).catch((e) => setErr(errText(e)))
  }
  useEffect(load, [])
  useEffect(() => {
    if (id && rows.length && !rows.some((row) => row.id === id)) onChange(null)
  }, [id, rows, onChange])

  async function add(e: React.FormEvent) {
    e.preventDefault()
    setErr("")
    try {
      const res = await api<DeskFilter>("/api/filters", {
        method: "POST",
        body: JSON.stringify({ name }),
      })
      setName("")
      load()
      onChange(res.id)
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function remove() {
    if (!id) return
    setErr("")
    try {
      await api(`/api/filters/${id}`, { method: "DELETE" })
      onChange(null)
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <div className="filterbar">
      <div className="row">
        <span className="muted">Filter</span>
        <select value={id ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
          <option value="">Main</option>
          {rows.map((row) => (
            <option key={row.id} value={row.id}>{row.name}</option>
          ))}
        </select>
        <form onSubmit={add} className="row">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Clinic, shop…" />
          <button className="btn ghost" disabled={name.trim().length < 2}>Add</button>
        </form>
        {id && (
          <button className="btn ghost" type="button" onClick={remove}>Remove</button>
        )}
        {err && <span className="bad">{err}</span>}
      </div>
      <p className="muted">
        Main is what a caller gets when they do not name a filter. A named one is a separate pile: its own rules, its own check, its own published version.
      </p>
    </div>
  )
}
