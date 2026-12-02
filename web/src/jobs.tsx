import { useEffect, useState } from "react"
import { api, errText } from "./api"

type Method = { id: string; title: string; body: string }
type JobRule = { kind: string; body: string }
type JobCase = { situation: string; outcome: string; tag: string; holdout: boolean }
type Instrument = {
  id: string
  title: string
  have: string
  pack: string
  teach: string
  later: string
}

type Job = {
  id: string
  title: string
  crowd: string
  who: string
  teach: string
  skip: string
  files: string
  arrives: string
  rules: JobRule[]
  cases: JobCase[]
}

export function Jobs({ filterId, onChange }: { filterId: number | null; onChange: () => void }) {
  const [methods, setMethods] = useState<Method[]>([])
  const [owned, setOwned] = useState<Instrument[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [crowd, setCrowd] = useState("All")
  const [open, setOpen] = useState("")
  const [err, setErr] = useState("")
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState("")

  useEffect(() => {
    api<{ methods: Method[]; jobs: Job[] }>("/api/jobs")
      .then((data) => {
        setMethods(data.methods)
        setJobs(data.jobs)
      })
      .catch((e) => setErr(errText(e)))
    api<Instrument[]>("/api/instruments").then(setOwned).catch((e) => setErr(errText(e)))
  }, [])

  const crowds = ["All", ...Array.from(new Set(jobs.map((job) => job.crowd)))]
  const shown = crowd === "All" ? jobs : jobs.filter((job) => job.crowd === crowd)

  async function teachOne(item: Instrument) {
    setBusy(`own:${item.id}`)
    setErr("")
    setNote("")
    try {
      const res = await api<{
        added_rules: number
        added_cases: number
        title: string
        instrument: string
        later: string
      }>(`/api/instruments/${item.id}/teach${filterId ? `?filter_id=${filterId}` : ""}`, { method: "POST" })
      if (res.added_rules === 0 && res.added_cases === 0) {
        setNote(`${res.instrument} is already taught (${res.title}).`)
      } else {
        setNote(
          `${res.instrument}: ${res.added_rules} draft rules and ${res.added_cases} cases from ${res.title}. Nothing was connected. ${res.later}`,
        )
      }
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function load(job: Job) {
    setBusy(`job:${job.id}`)
    setErr("")
    setNote("")
    try {
      const res = await api<{
        added_rules: number
        added_cases: number
        title: string
      }>(`/api/jobs/${job.id}/load${filterId ? `?filter_id=${filterId}` : ""}`, { method: "POST" })
      if (res.added_rules === 0 && res.added_cases === 0) {
        setNote(`${res.title} is already on the desk.`)
      } else {
        setNote(
          `${res.title}: ${res.added_rules} draft rules and ${res.added_cases} cases. Drafts stay off the published version until you make them live. Nothing was connected.`,
        )
      }
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  return (
    <>
      <h1>Jobs</h1>
      <p className="lede">
        The tool is already yours. Teach writes the drafts: what to answer, and how. Nothing is connected, and nothing is published, until you say so.
      </p>
      {err && <p className="bad">{err}</p>}
      {note && <p className="ok">{note}</p>}
      <h2>Already yours</h2>
      <div className="cards">
        {owned.map((item) => (
          <article className="job" key={item.id}>
            <h2>{item.title}</h2>
            <p>{item.have}</p>
            <p className="muted">Teach the {item.pack} lines. {item.teach}</p>
            <p className="muted">{item.later}</p>
            <button className="btn" disabled={busy === `own:${item.id}`} onClick={() => teachOne(item)}>
              {busy === `own:${item.id}` ? "Teaching" : "Teach"}
            </button>
          </article>
        ))}
      </div>
      <div className="methods">
        {methods.map((method, i) => (
          <article key={method.id}>
            <small>{String(i + 1).padStart(2, "0")}</small>
            <h2>{method.title}</h2>
            <p>{method.body}</p>
          </article>
        ))}
      </div>
      <div className="row" style={{ margin: "6px 0 16px" }}>
        {crowds.map((name) => (
          <button
            key={name}
            type="button"
            className={name === crowd ? "chip on" : "chip"}
            onClick={() => setCrowd(name)}
          >
            {name}
          </button>
        ))}
      </div>
      <div className="cards">
        {shown.map((job) => (
          <article className="job" key={job.id}>
            <div className="spread">
              <h2>{job.title}</h2>
              <span className="pill">{job.crowd}</span>
            </div>
            <p>{job.who}</p>
            <p><strong>Teach. </strong>{job.teach}</p>
            <p><strong>Leave with a person. </strong>{job.skip}</p>
            <p className="muted">Bring {job.files.replace(/\.\s*$/, "")}. It usually arrives through {job.arrives.replace(/\.\s*$/, "")}.</p>
            <div className="row">
              <button className="btn" disabled={busy === `job:${job.id}`} onClick={() => load(job)}>
                {busy === `job:${job.id}` ? "Teaching" : "Teach"}
              </button>
              <button className="btn ghost" type="button" onClick={() => setOpen(open === job.id ? "" : job.id)}>
                {open === job.id ? "Hide the lines" : "See the lines"}
              </button>
            </div>
            {open === job.id && (
              <div className="lines">
                {job.rules.map((rule) => (
                  <p key={rule.body}><span className="pill">{rule.kind}</span> {rule.body}</p>
                ))}
                {job.cases.map((row) => (
                  <p key={row.situation} className="muted">
                    {row.holdout ? "Check" : "Example"} · {row.situation}
                  </p>
                ))}
              </div>
            )}
          </article>
        ))}
      </div>
    </>
  )
}
