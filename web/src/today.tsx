import { useEffect, useState } from "react"
import { api, errText, Learn } from "./api"

type Gap = {
  id: string
  title: string
  missing: string
  button: string
  kind: "create" | "choose" | "goto" | "enable"
  goto: string
  channel_id: number | null
  choices?: { id: string; label: string }[]
}

type Gaps = { blockers: Gap[]; offers: Gap[]; hidden: string[]; notes: Gap[] }

type Put = {
  title: string
  added_rules: number
  added_cases: number
  channel_created: boolean
  needs_tool: boolean
  needs_file: boolean
  needs_lines: boolean
}

type Side = { text: string; action: string; ok: boolean; rule: { kind: string; body: string } | null }
type Compared = {
  published: number
  note: string
  rows: { id: number; situation: string; outcome: string; published: Side; live: Side }[]
}

export function Today({
  learn,
  filterId,
  onChange,
  onJobs,
  onGoto,
  onOpenCase,
}: {
  learn: Learn | null
  filterId: number | null
  onChange: () => void
  onJobs: () => void
  onGoto: (tab: string) => void
  onOpenCase: (id: number) => void
}) {
  const [busy, setBusy] = useState("")
  const [err, setErr] = useState("")
  const [line, setLine] = useState("")
  const [gaps, setGaps] = useState<Gaps | null>(null)
  const [note, setNote] = useState("")
  const [compared, setCompared] = useState<Compared | null>(null)

  const total = learn?.total ?? 0
  const passed = learn?.passed ?? 0
  const pct = total ? Math.round((passed / total) * 100) : 0
  const targetPct = Math.round((learn?.target ?? 0.9) * 100)

  useEffect(() => {
    if (!learn) return
    api<Gaps>("/api/gaps").then(setGaps).catch((e) => setErr(errText(e)))
  }, [learn])

  async function run(path: string, body?: string) {
    setBusy(path)
    setErr("")
    try {
      await api(path, { method: "POST", body })
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function put(id: string, choice = "") {
    setBusy(choice ? `${id}:${choice}` : id)
    setErr("")
    setNote("")
    try {
      const res = await api<Put>(`/api/gaps/${id}`, { method: "POST", body: JSON.stringify({ choice }) })
      setNote(putNote(res))
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function hide(id: string) {
    setErr("")
    try {
      await api(`/api/gaps/${id}/hide`, { method: "POST" })
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function showHidden() {
    setErr("")
    try {
      await api("/api/gaps/all/show", { method: "POST" })
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function enable(gap: Gap) {
    if (!gap.channel_id) return
    setBusy(gap.id)
    setErr("")
    try {
      await api(`/api/channels/${gap.channel_id}`, { method: "PATCH", body: JSON.stringify({ enabled: true }) })
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function compare() {
    setBusy("/api/compare")
    setErr("")
    setCompared(null)
    try {
      const res = await api<Compared>("/api/compare", {
        method: "POST",
        body: JSON.stringify({ filter_id: filterId }),
      })
      setCompared(res)
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function saveLine() {
    const n = Number(line)
    if (!n) return
    setErr("")
    try {
      await api("/api/settings", { method: "PATCH", body: JSON.stringify({ target: n / 100 }) })
      setLine("")
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <>
      <h1>Today</h1>
      <p className="lede">
        The number is checked cases, the ones you hid from the examples. Callers still get the published version.
      </p>
      <section className="hero">
        <div className="big">
          {total ? passed : 0}
          <span>/{total}</span>
        </div>
        <div className="meter" aria-hidden="true">
          <i style={{ width: `${pct}%` }} />
        </div>
        <p className={learn?.stalled ? "verdict warn" : "verdict"}>{learn?.verdict || "Nothing to score yet."}</p>
        {note && <p className="ok">{note}</p>}
        {learn?.since_publish && (
          <p className="warn">Live rules differ from the published version. Callers have not picked that up yet.</p>
        )}
        <div className="row">
          <button className="btn" disabled={!!busy} onClick={() => run(filterId ? `/api/drill?filter_id=${filterId}` : "/api/drill")}>
            {busy.startsWith("/api/drill") ? "Running" : "Run the check"}
          </button>
          <button className="btn ghost" disabled={!!busy} onClick={() => run("/api/publish", JSON.stringify({ note: "", filter_id: filterId }))}>
            {busy === "/api/publish" ? "Publishing" : "Publish"}
          </button>
          <button className="btn ghost" disabled={!!busy} onClick={compare}>
            {busy === "/api/compare" ? "Comparing" : "Compare"}
          </button>
          <label className="inline muted">
            Line at
            <input
              type="number"
              min={10}
              max={100}
              placeholder={String(targetPct)}
              value={line}
              onChange={(e) => setLine(e.target.value)}
              onBlur={saveLine}
            />
            %
          </label>
        </div>
        {err && <p className="bad">{err}</p>}
        {compared && (
          <div className="compare">
            <p className="muted">
              Published v{compared.published || "none"} beside the live rules, on the same hidden cases.
              {compared.note ? ` ${compared.note}.` : ""} Publish stays your call.
            </p>
            {compared.rows.length === 0 && <p className="muted">No hidden cases with an outcome yet.</p>}
            {compared.rows.map((row) => (
              <article className="item" key={row.id}>
                <p>{row.situation}</p>
                <p><span className={row.published.ok ? "pill live" : "pill"}>published</span> {row.published.text || "—"}</p>
                <p><span className={row.live.ok ? "pill live" : "pill"}>live</span> {row.live.text || "—"}</p>
              </article>
            ))}
          </div>
        )}
      </section>

      {gaps && gaps.notes.length > 0 && (
        <section className="sheet">
          {gaps.notes.map((gap) => (
            <GapRow key={gap.id} gap={gap} busy={busy} onGoto={onGoto} onEnable={enable} onPut={put} />
          ))}
        </section>
      )}

      {gaps && (gaps.offers.length > 0 || gaps.hidden.length > 0) && (
        <section className="sheet">
          <h2>An address for later</h2>
          <p className="muted">
            Optional. Teaching does not need this. Use it only when live messages should pass through.
          </p>
          {gaps.offers.map((gap) => (
            <GapRow
              key={gap.id}
              gap={gap}
              busy={busy}
              offer
              onGoto={onGoto}
              onEnable={enable}
              onPut={put}
              onHide={hide}
            />
          ))}
          <div className="row">
            {gaps.hidden.length > 0 && (
              <button className="btn ghost" type="button" onClick={showHidden}>
                Show the ones you hid ({gaps.hidden.length})
              </button>
            )}
            <button className="btn ghost" type="button" onClick={onJobs}>Browse every job</button>
          </div>
        </section>
      )}

      <div className="grid2">
        <section className="sheet">
          <h2>Weak spots</h2>
          {(learn?.weak.length ?? 0) === 0 && <p className="muted">None yet. Tags show up after a check.</p>}
          {learn?.weak.map((w) => (
            <div className="item" key={w.tag}>
              <strong>{w.tag}</strong>
              <span className="muted"> {w.passed}/{w.total}</span>
            </div>
          ))}
          {(learn?.drafts ?? 0) > 0 && (
            <p>{learn?.drafts} draft rules are still sitting in Rules.</p>
          )}
        </section>
        <section className="sheet">
          <h2>Recent checks</h2>
          {(learn?.runs.length ?? 0) === 0 && <p className="muted">No runs yet.</p>}
          {learn?.runs.map((r) => (
            <div className="item" key={r.id}>
              <div className="spread">
                <strong>{r.passed}/{r.total}</strong>
                <span className="muted">{r.created.slice(0, 16).replace("T", " ")}</span>
              </div>
              {r.note && <p className="muted">{r.note}</p>}
            </div>
          ))}
        </section>
      </div>

      <section className="sheet">
        <h2>What came in</h2>
        {(learn?.calls.length ?? 0) === 0 && <p className="muted">Calls from your backend, mail, and messengers land here.</p>}
        {learn?.calls.map((c) => (
          <CallRow key={c.id} call={c} filterId={filterId} onChange={onChange} onOpen={onOpenCase} />
        ))}
      </section>
    </>
  )
}

function putNote(res: Put): string {
  const bits: string[] = []
  if (res.added_rules || res.added_cases) {
    bits.push(
      `${res.title}: ${res.added_rules} draft rules and ${res.added_cases} cases. They stay off the published version until you make them live.`,
    )
  } else if (res.channel_created) {
    bits.push(`${res.title} is in.`)
  } else {
    bits.push(`${res.title} is already on the desk.`)
  }
  if (res.channel_created) bits.push("The hook is under Channels.")
  if (res.needs_tool) bits.push("Add the API or n8n URL under Tools.")
  if (res.needs_file) bits.push("Drop the file under Sources.")
  if (res.needs_lines) bits.push("Pick what it should know under Jobs, or it has nothing true to say.")
  return bits.join(" ")
}

function GapRow({
  gap,
  busy,
  offer,
  onGoto,
  onEnable,
  onPut,
  onHide,
}: {
  gap: Gap
  busy: string
  offer?: boolean
  onGoto: (tab: string) => void
  onEnable: (gap: Gap) => void
  onPut: (id: string, choice?: string) => void
  onHide?: (id: string) => void
}) {
  const mine = busy === gap.id || busy.startsWith(`${gap.id}:`)
  return (
    <div className="gap">
      <div>
        <h3>{gap.title}</h3>
        <p className="muted">{gap.missing}</p>
      </div>
      <div className="row">
        {gap.kind === "choose" && gap.choices?.map((choice) => (
          <button
            key={choice.id}
            className="btn"
            type="button"
            disabled={!!busy}
            onClick={() => onPut(gap.id, choice.id)}
          >
            {mine && busy.endsWith(choice.id) ? "Setting up" : choice.label}
          </button>
        ))}
        {gap.kind === "create" && (
          <button className="btn" type="button" disabled={!!busy} onClick={() => onPut(gap.id)}>
            {mine ? "Setting up" : gap.button}
          </button>
        )}
        {gap.kind === "goto" && (
          <button className="btn" type="button" onClick={() => onGoto(gap.goto)}>{gap.button}</button>
        )}
        {gap.kind === "enable" && (
          <button className="btn" type="button" disabled={!!busy} onClick={() => onEnable(gap)}>
            {mine ? "Turning on" : gap.button}
          </button>
        )}
        {offer && onHide && (
          <button className="btn ghost" type="button" disabled={!!busy} onClick={() => onHide(gap.id)}>Not now</button>
        )}
      </div>
    </div>
  )
}

function CallRow({
  call,
  filterId,
  onChange,
  onOpen,
}: {
  call: Learn["calls"][number]
  filterId: number | null
  onChange: () => void
  onOpen: (id: number) => void
}) {
  const [open, setOpen] = useState(false)
  const [err, setErr] = useState("")
  const [made, setMade] = useState<{ id: number; created: boolean } | null>(null)
  const blank = !(call.body || "").trim()

  async function makeCase() {
    setErr("")
    try {
      const q = filterId ? `?filter_id=${filterId}` : ""
      const res = await api<{ id: number; created: boolean }>(`/api/cases/from-call/${call.id}${q}`, { method: "POST" })
      setMade(res)
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <div className="item">
      <div className="spread">
        <span>
          <span className={call.ok ? "pill live" : "pill bad"}>{call.action || "—"}</span>{" "}
          <span className="muted">{call.source}</span>
        </span>
        <span className="muted">v{call.version}</span>
      </div>
      <p>{call.preview || "(empty)"}</p>
      {call.mark && <p className="muted">{call.mark}</p>}
      {open && call.reply && <p className="muted">{call.reply}</p>}
      <div className="row">
        <button className="btn ghost" type="button" onClick={() => setOpen((v) => !v)}>
          {open ? "Hide reply" : "Reply"}
        </button>
        <button className="btn ghost" type="button" disabled={blank} onClick={makeCase}>Make a case</button>
      </div>
      {made && (
        <p className="ok">
          {made.created
            ? "Saved as a case. Write the outcome, or it will not count."
            : "That call is already a case."}{" "}
          <button className="btn ghost" type="button" onClick={() => onOpen(made.id)}>Open it</button>
        </p>
      )}
      {err && <p className="bad">{err}</p>}
    </div>
  )
}
