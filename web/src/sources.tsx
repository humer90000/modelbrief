import { useEffect, useState } from "react"
import { api, errText, Source } from "./api"

export function Sources({ filterId, onChange }: { filterId: number | null; onChange: () => void }) {
  const [rows, setRows] = useState<Source[]>([])
  const [over, setOver] = useState(false)
  const [err, setErr] = useState("")
  const [name, setName] = useState("")
  const [text, setText] = useState("")
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState<number | null>(null)
  const [preview, setPreview] = useState("")
  const [mine, setMine] = useState("")
  const [note, setNote] = useState("")

  function load() {
    api<Source[]>("/api/sources").then(setRows).catch((e) => setErr(errText(e)))
  }
  useEffect(load, [])

  async function send(picked: File[]) {
    const ok = picked.filter((file) => file.size <= 15 * 1024 * 1024)
    const tooBig = picked.filter((file) => file.size > 15 * 1024 * 1024)
    if (!ok.length) {
      setErr("file is too big (15mb)")
      return
    }
    setErr("")
    setBusy(true)
    const body = new FormData()
    for (const file of ok) body.append("file", file)
    try {
      const res = await api<{ saved: { name: string }[]; skipped: { name: string; reason: string }[]; cases?: number }>(
        "/api/sources/files",
        { method: "POST", body },
      )
      const missed = [
        ...res.skipped,
        ...tooBig.map((file) => ({ name: file.name, reason: "file is too big (15mb)" })),
      ].filter((row) => row.reason)
      const n = res.saved.length
      const kept = res.cases || 0
      setNote(
        n
          ? `Read ${n} ${n === 1 ? "file" : "files"}.${kept ? ` ${kept} ${kept === 1 ? "question" : "questions"} kept.` : ""}`
          : "",
      )
      if (missed.length) setErr(missed.map((row) => (row.name ? `${row.name}: ${row.reason}` : row.reason)).join(" "))
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy(false)
    }
  }

  async function paste(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr("")
    try {
      await api("/api/sources/paste", {
        method: "POST",
        body: JSON.stringify({ name: name || "Pasted", text }),
      })
      setText("")
      setName("")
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
      <h1>Sources</h1>
      <p className="lede">
        Drop what the business already has. Several files at once is fine: a pdf, a spreadsheet, a page, saved mail, a price list, a note. Or paste a thread.
      </p>
      <div
        className={over ? "drop over" : "drop"}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setOver(false)
          const picked = [...e.dataTransfer.files]
          if (picked.length) send(picked)
        }}
      >
          <p>{busy ? "Reading…" : "Drop files here"}</p>
        <label className="btn ghost">
          Choose files
          <input
            type="file"
            multiple
            hidden
            onChange={(e) => {
              const picked = e.target.files ? [...e.target.files] : []
              if (picked.length) send(picked)
              e.target.value = ""
            }}
          />
        </label>
      </div>
      {err && <p className="bad">{err}</p>}
      {note && <p className="ok">{note}</p>}
      <form className="sheet" onSubmit={paste}>
        <h2>Paste</h2>
        <label className="field">
          <span>Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Tuesday inbox" />
        </label>
        <label className="field">
          <span>Text</span>
          <textarea value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <button className="btn" disabled={busy || !text.trim()}>Save</button>
      </form>
      <section className="sheet">
        <div className="spread">
          <h2>On file</h2>
          <button
            className="btn ghost"
            onClick={() => api("/api/index", { method: "POST" }).then(load).catch((e) => setErr(errText(e)))}
          >
            Reindex
          </button>
        </div>
        <label className="field">
          <span>Your name in a chat export</span>
          <input value={mine} onChange={(e) => setMine(e.target.value)} placeholder="Leave blank and the second name is you" />
        </label>
        {rows.length === 0 && <p className="muted">Nothing yet.</p>}
        {rows.map((row) => (
          <div className="item" key={row.id}>
            <div className="spread">
              <button
                className="casebtn"
                style={{ border: 0, width: "auto", padding: 0 }}
                onClick={() => {
                  if (open === row.id) {
                    setOpen(null)
                    return
                  }
                  api<{ text: string; clipped: boolean }>(`/api/sources/${row.id}`)
                    .then((data) => {
                      setOpen(row.id)
                      setPreview(data.clipped ? data.text + "\n\n[...]" : data.text)
                    })
                    .catch((e) => setErr(errText(e)))
                }}
              >
                <strong>{row.name}</strong>
              </button>
              <button
                className="btn danger"
                onClick={() => api(`/api/sources/${row.id}`, { method: "DELETE" }).then(() => { load(); onChange() })}
              >
                Remove
              </button>
            </div>
            <p className="muted">{row.kind} · {row.chars.toLocaleString()} chars · {row.chunks} chunks</p>
            <div className="row">
              <button
                className="btn ghost"
                type="button"
                disabled={busy}
                onClick={() => {
                  setBusy(true)
                  setErr("")
                  setNote("")
                  api<{ added_cases: number; added_rules: number; mine: string }>(`/api/sources/${row.id}/chat`, {
                    method: "POST",
                    body: JSON.stringify({ mine, filter_id: filterId }),
                  })
                    .then((res) => {
                      setNote(
                        res.added_cases || res.added_rules
                          ? `${res.added_cases} cases and ${res.added_rules} draft rules, as ${res.mine}. Nothing was connected.`
                          : `Already read, as ${res.mine}.`,
                      )
                      onChange()
                    })
                    .catch((e) => setErr(errText(e)))
                    .finally(() => setBusy(false))
                }}
              >
                Read as a chat
              </button>
            </div>
            {open === row.id && <pre className="preview">{preview}</pre>}
          </div>
        ))}
      </section>
    </>
  )
}
