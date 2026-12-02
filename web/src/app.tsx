import { useCallback, useEffect, useState } from "react"
import { api, errText, Learn } from "./api"
import { FilterBar } from "./filters"
import { Access } from "./access"
import { Cases } from "./cases"
import { Channels } from "./channels"
import { Jobs } from "./jobs"
import { Models } from "./models"
import { Rules } from "./rules"
import { Sources } from "./sources"
import { Teach } from "./teach"
import { Today } from "./today"
import { Tools } from "./tools"

type Tab = "today" | "jobs" | "sources" | "rules" | "cases" | "models" | "channels" | "tools" | "access"

const TABS: { id: Tab; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "jobs", label: "Jobs" },
  { id: "sources", label: "Sources" },
  { id: "rules", label: "Rules" },
  { id: "cases", label: "Cases" },
  { id: "models", label: "Models" },
  { id: "channels", label: "Channels" },
  { id: "tools", label: "Tools" },
  { id: "access", label: "Access" },
]

export function App() {
  const [ready, setReady] = useState(false)
  const [needsSetup, setNeedsSetup] = useState(false)
  const [authed, setAuthed] = useState(false)
  const [tab, setTab] = useState<Tab>("today")
  const [tick, setTick] = useState(0)
  const [learn, setLearn] = useState<Learn | null>(null)
  const [focusCase, setFocusCase] = useState<number | null>(null)
  const [skin, setSkin] = useState<"teach" | "classic">(() =>
    localStorage.getItem("desk.skin") === "classic" ? "classic" : "teach",
  )
  function pickSkin(next: "teach" | "classic") {
    localStorage.setItem("desk.skin", next)
    setSkin(next)
  }
  const [filterId, setFilterId] = useState<number | null>(() => {
    const raw = localStorage.getItem("desk.filter")
    const n = raw ? Number(raw) : 0
    return n || null
  })
  const pickFilter = useCallback((id: number | null) => {
    setFilterId(id)
    if (id) localStorage.setItem("desk.filter", String(id))
    else localStorage.removeItem("desk.filter")
  }, [])

  useEffect(() => {
    let stop = false
    api<{ setup: boolean }>("/api/status")
      .then(async (s) => {
        if (stop) return
        if (!s.setup) {
          setNeedsSetup(true)
          return
        }
        try {
          await api("/api/me")
          setAuthed(true)
        } catch {
          setAuthed(false)
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!stop) setReady(true)
      })
    return () => {
      stop = true
    }
  }, [])

  useEffect(() => {
    if (!authed) return
    const q = filterId ? `?filter_id=${filterId}` : ""
    api<Learn>(`/api/learn${q}`).then(setLearn).catch(() => {})
  }, [authed, tab, tick, filterId])

  function bump() {
    setTick((n) => n + 1)
  }

  if (!ready) return <div className="gate"><p className="muted">Loading</p></div>
  if (needsSetup) return <Gate mode="setup" onDone={() => { setNeedsSetup(false); setAuthed(true) }} />
  if (!authed) return <Gate mode="login" onDone={() => setAuthed(true)} />

  if (skin === "teach" || skin === "classic") {
    return (
      <Teach
        learn={learn}
        filterId={filterId}
        onFilter={pickFilter}
        onChange={bump}
        onSignOut={() => setAuthed(false)}
      />
    )
  }

  return (
    <div className="shell">
      <aside className="side">
        <div className="brand">1<span>Trainer</span></div>
        <nav>
          {TABS.map((item, i) => (
            <button
              key={item.id}
              className={item.id === tab ? "navbtn on" : "navbtn"}
              onClick={() => setTab(item.id)}
            >
              <small>{String(i + 1).padStart(2, "0")}</small>
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidefoot">
          <strong>{learn?.published ? `Published v${learn.published}` : "Not published"}</strong>
          {learn?.model_up ? learn.model : learn?.model ? `${learn.model} (not connected)` : "No model selected"}
          <div style={{ marginTop: 12 }} className="row">
            <button className="btn ghost" type="button" onClick={() => pickSkin("teach")}>
              Product desk
            </button>
            <button
              className="btn ghost"
              onClick={() => api("/api/logout", { method: "POST" }).then(() => setAuthed(false))}
            >
              Sign out
            </button>
          </div>
        </div>
      </aside>
      <main className="main">
        <FilterBar id={filterId} onChange={pickFilter} />
        {tab === "today" && (
          <Today
            learn={learn}
            filterId={filterId}
            onChange={bump}
            onJobs={() => setTab("jobs")}
            onGoto={(id) => setTab(id as Tab)}
            onOpenCase={(id) => { setFocusCase(id); setTab("cases") }}
          />
        )}
        {tab === "jobs" && <Jobs filterId={filterId} onChange={bump} />}
        {tab === "sources" && <Sources filterId={filterId} onChange={bump} />}
        {tab === "rules" && <Rules filterId={filterId} onChange={bump} />}
        {tab === "cases" && <Cases focusId={focusCase} filterId={filterId} onChange={bump} />}
        {tab === "models" && <Models onChange={bump} />}
        {tab === "channels" && <Channels />}
        {tab === "tools" && <Tools onChange={bump} />}
        {tab === "access" && <Access />}
      </main>
    </div>
  )
}

function Gate({ mode, onDone }: { mode: "setup" | "login"; onDone: () => void }) {
  const [password, setPassword] = useState("")
  const [err, setErr] = useState("")
  const [busy, setBusy] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr("")
    try {
      await api(mode === "setup" ? "/api/setup" : "/api/login", {
        method: "POST",
        body: JSON.stringify({ password }),
      })
      onDone()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="gate">
      <form className="card" onSubmit={submit}>
        <h1>Modelbrief</h1>
        <p className="lede">
          {mode === "setup"
            ? "This server keeps your rules. Pick a password you will remember."
            : "Password for this server. A reader has a separate password, if you set one."}
        </p>
        <label className="field">
          <span>Password</span>
          <input
            type="password"
            autoComplete={mode === "setup" ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {err && <p className="bad">{err}</p>}
        <button className="btn" disabled={busy || password.length < 8}>
          {mode === "setup" ? "Create" : "Sign in"}
        </button>
      </form>
    </div>
  )
}
