import { useEffect, useState } from "react"
import { api, CaseRow, errText } from "./api"

const empty = { situation: "", outcome: "", tag: "", must_have: "", holdout: true }

export function Cases({
  focusId,
  filterId,
  onChange,
}: {
  focusId?: number | null
  filterId: number | null
  onChange: () => void
}) {
  const [rows, setRows] = useState<CaseRow[]>([])
  const [form, setForm] = useState(empty)
  const [open, setOpen] = useState<number | null>(null)
  const [err, setErr] = useState("")
  const [busy, setBusy] = useState(false)

  function load() {
    const q = filterId ? `?filter_id=${filterId}` : "?main=1"
    api<CaseRow[]>(`/api/cases${q}`).then(setRows).catch((e) => setErr(errText(e)))
  }
  useEffect(load, [filterId])
  useEffect(() => {
    if (focusId && rows.some((row) => row.id === focusId)) setOpen(focusId)
  }, [focusId, rows])

  const current = rows.find((r) => r.id === open) || null

  async function add(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr("")
    try {
      const created = await api<CaseRow>("/api/cases", {
        method: "POST",
        body: JSON.stringify({ ...form, filter_id: filterId }),
      })
      setForm(empty)
      setOpen(created.id)
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy(false)
    }
  }

  async function save(patch: Partial<CaseRow> & { verdict?: string }) {
    if (!current) return
    setErr("")
    try {
      await api(`/api/cases/${current.id}`, { method: "PATCH", body: JSON.stringify(patch) })
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function runOne() {
    if (!current) return
    setBusy(true)
    setErr("")
    try {
      await api(`/api/cases/${current.id}/try`, { method: "POST" })
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <h1>Cases</h1>
      <p className="lede">
        A case is something that really came in, and the outcome you wanted. Checked cases are the score. Unchecked ones are examples the model is allowed to see.
      </p>
      {err && <p className="bad">{err}</p>}
      <div className="split">
        <section className="sheet">
          <h2>List</h2>
          {rows.length === 0 && <p className="muted">None yet.</p>}
          {rows.map((row) => (
            <button key={row.id} className={row.id === open ? "casebtn on" : "casebtn"} onClick={() => setOpen(row.id)}>
              <strong>{row.tag || "untagged"}</strong>
              <div className="muted">{(row.situation || "empty").slice(0, 80)}</div>
            </button>
          ))}
          <form onSubmit={add} style={{ marginTop: 12 }}>
            <label className="field">
              <span>New situation</span>
              <textarea value={form.situation} onChange={(e) => setForm({ ...form, situation: e.target.value })} />
            </label>
            <label className="field">
              <span>Right outcome</span>
              <textarea value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value })} />
            </label>
            <label className="field">
              <span>Tag</span>
              <input value={form.tag} onChange={(e) => setForm({ ...form, tag: e.target.value })} placeholder="refunds" />
            </label>
            <button className="btn" disabled={busy || !form.situation.trim() || !form.outcome.trim()}>Add case</button>
            {form.situation.trim() && !form.outcome.trim() && (
              <p className="muted">Write the outcome too. Without it the case never enters the score.</p>
            )}
          </form>
        </section>
        <section className="sheet">
          {!current && <p className="muted">Pick a case.</p>}
          {current && (
            <CaseDetail
              key={current.id}
              row={current}
              busy={busy}
              onSave={save}
              onTry={runOne}
              onDelete={() => api(`/api/cases/${current.id}`, { method: "DELETE" }).then(() => { setOpen(null); load(); onChange() })}
            />
          )}
        </section>
      </div>
    </>
  )
}

function CaseDetail({
  row,
  busy,
  onSave,
  onTry,
  onDelete,
}: {
  row: CaseRow
  busy: boolean
  onSave: (patch: Partial<CaseRow> & { verdict?: string }) => void
  onTry: () => void
  onDelete: () => void
}) {
  const [situation, setSituation] = useState(row.situation)
  const [outcome, setOutcome] = useState(row.outcome)
  const [must, setMust] = useState(row.must_have)

  return (
    <>
      <label className="field">
        <span>Situation</span>
        <textarea value={situation} onChange={(e) => setSituation(e.target.value)} onBlur={() => onSave({ situation })} />
      </label>
      <label className="field">
        <span>Right outcome</span>
        <textarea value={outcome} onChange={(e) => setOutcome(e.target.value)} onBlur={() => onSave({ outcome })} />
      </label>
      {!outcome.trim() && <p className="warn">Without an outcome this case is not in the score.</p>}
      <label className="field">
        <span>Must contain</span>
        <input value={must} onChange={(e) => setMust(e.target.value)} onBlur={() => onSave({ must_have: must })} placeholder="optional phrase" />
      </label>
      <label className="check">
        <input type="checkbox" checked={row.holdout} onChange={(e) => onSave({ holdout: e.target.checked })} />
        Count this in the check
      </label>
      <div className="row">
        <button className="btn" type="button" disabled={busy || !outcome.trim()} onClick={onTry}>{busy ? "Asking" : "Try it"}</button>
        <button className="btn ghost" type="button" onClick={() => onSave({ verdict: "ok" })}>This is right</button>
        <button className="btn ghost" type="button" onClick={() => onSave({ verdict: "bad" })}>This is wrong</button>
        <button className="btn danger" type="button" onClick={onDelete}>Delete</button>
      </div>
      {row.last_reply && (
        <div className="item">
          <span className={row.verdict === "bad" || row.auto_ok === false ? "pill bad" : "pill live"}>
            {row.verdict || (row.auto_ok ? "matched" : "missed")}
          </span>
          <p>{row.last_reply}</p>
        </div>
      )}
    </>
  )
}
