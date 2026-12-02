import { FormEvent, useEffect, useState } from "react"
import { api, CaseRow, Channel, errText, Learn, Provider, Rule, Source } from "./api"
import { Bench, Home } from "./bench"
import { Help } from "./help"
import { Connectors } from "./connectors"
import { DeskFilter } from "./filters"

type Instrument = {
  id: string
  title: string
  have: string
  pack: string
  teach: string
  later: string
}

type BoardCard = {
  id: number | null
  name: string
  live: number
  drafts: number
  files: number
  tool: string
  way: string
  passed: number
  total: number
  published: number
  instrument?: string
}

type Tried = {
  action: string
  text: string
  reason: string
  rule: { kind: string; body: string } | null
}

type DeskInfo = {
  ready: boolean
  business: string
  lang: string
  model: string
  notify_email: string
  notify_chat: string
}

function wordsOf(text: string): string {
  const bits = text.toLowerCase().split(/[^a-z0-9]+/).filter((word) => word.length > 3).slice(0, 4)
  return bits.join(", ") || text.trim().slice(0, 80)
}

export function Teach({
  learn,
  filterId,
  onFilter,
  onChange,
  onSignOut,
}: {
  learn: Learn | null
  filterId: number | null
  onFilter: (id: number | null) => void
  onChange: () => void
  onSignOut: () => void
}) {
  const [inside, setInside] = useState(false)
  const [owned, setOwned] = useState<Instrument[]>([])
  const [filters, setFilters] = useState<DeskFilter[]>([])
  const [board, setBoard] = useState<BoardCard[]>([])
  const [freshName, setFreshName] = useState("")
  const [linked, setLinked] = useState("")
  const [toolOn, setToolOn] = useState(false)
  const [sources, setSources] = useState<Source[]>([])
  const [over, setOver] = useState(false)
  const [pasteName, setPasteName] = useState("")
  const [rules, setRules] = useState<Rule[]>([])
  const [cases, setCases] = useState<CaseRow[]>([])
  const [ask, setAsk] = useState("")
  const [chat, setChat] = useState("")
  const [pageUrl, setPageUrl] = useState("")
  const [mine, setMine] = useState("")
  const [note, setNote] = useState("")
  const [err, setErr] = useState("")
  const [busy, setBusy] = useState("")
  const [ready, setReady] = useState(false)
  const [role, setRole] = useState("owner")
  const [info, setInfo] = useState<DeskInfo | null>(null)
  const [showModel, setShowModel] = useState(false)
  const [showHelp, setShowHelp] = useState(false)
  const [fileNote, setFileNote] = useState("")
  const [toolsOpen, setToolsOpen] = useState(false)

  const q = filterId ? `?filter_id=${filterId}` : "?main=1"

  function load(fresh = false) {
    if (fresh) setReady(false)
    const sourcePath = filterId ? `/api/sources?filter_id=${filterId}` : "/api/sources?main=1"
    Promise.all([
      api<Instrument[]>("/api/instruments"),
      api<Rule[]>(`/api/rules${q}`),
      api<CaseRow[]>(`/api/cases${q}`),
      api<Source[]>(sourcePath),
      api<{ things: BoardCard[] }>("/api/board"),
      api<{ name: string; on: boolean; way: string }>(filterId ? `/api/link?filter_id=${filterId}` : "/api/link"),
    ]).then(([items, ruleRows, caseRows, files, desk, link]) => {
      setOwned(items)
      setRules(ruleRows)
      setCases(caseRows)
      setSources(files)
      setBoard(desk.things)
      setLinked(link.name || "")
      setToolOn(!!link.on)
      setFilters(
        desk.things
          .filter((row) => row.id != null)
          .map((row) => ({ id: row.id as number, name: row.name })),
      )
    }).catch((e) => {
      const msg = errText(e)
      if (msg === "no such filter" && filterId) {
        onFilter(null)
        return
      }
      setErr(msg)
    }).finally(() => setReady(true))
  }
  useEffect(() => { load(true) }, [filterId])
  useEffect(() => {
    api<DeskInfo>("/api/desk").then(setInfo).catch(() => {})
    api<{ role: string }>("/api/me").then((row) => setRole(row.role || "owner")).catch(() => {})
  }, [])
  useEffect(() => {
    if (!inside || filterId == null) return
    const on = rules.filter((row) => row.status === "live").length
    const off = rules.filter((row) => row.status === "draft").length
    if (!on && !off) return
    if (on && off) setNote(`${on} on, ${off} still off. Turn on the lines you mean, then run the check.`)
    else if (on) setNote(`${on} lines on. Run the check, then release when ready.`)
    else setNote(`${off} starter lines, still off. Turn on the ones you mean.`)
  }, [inside, filterId, rules])

  const started = board.filter((card) => card.id != null || card.live || card.drafts || card.files || card.published)

  const thingName = filterId
    ? (filters.find((row) => row.id === filterId)?.name || "This one")
    : (board.find((row) => row.id == null)?.name || "General")
  const instrument = filterId
    ? (board.find((row) => row.id === filterId)?.instrument
      || owned.find((row) => row.title === thingName)?.id
      || "")
    : ""

  function openThing(id: number | null) {
    onFilter(id)
    setInside(true)
    setShowHelp(false)
    setFileNote("")
    setNote("")
    setErr("")
  }

  async function startNamed(title?: string) {
    const name = (title ?? freshName).trim()
    if (name.length < 2) return
    setBusy("new")
    setErr("")
    try {
      const found = await api<{ id: number }>("/api/things", {
        method: "POST",
        body: JSON.stringify({ name }),
      })
      if (info && !info.ready) {
        const row = await api<DeskInfo>("/api/desk", {
          method: "POST",
          body: JSON.stringify({ ready: true }),
        })
        setInfo(row)
      }
      setFreshName("")
      openThing(found.id)
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function startKind(item: { id: string; title: string }) {
    setBusy(item.id)
    setErr("")
    setNote("")
    try {
      const found = await api<{ id: number; created: boolean; added_rules: number; added_cases: number }>(
        "/api/things",
        { method: "POST", body: JSON.stringify({ name: item.title, instrument: item.id }) },
      )
      openThing(found.id)
      if (found.created && (found.added_rules || found.added_cases)) {
        setNote(`${item.title} is open. ${found.added_rules} starter lines, still off. Add your own chats and notes here. Nothing was connected.`)
      }
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function removeThing(id: number) {
    setBusy("drop")
    setErr("")
    try {
      await api(`/api/filters/${id}`, { method: "DELETE" })
      if (filterId === id) onFilter(null)
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function attach(name: string) {
    setErr("")
    try {
      const res = await api<{ name: string; on: boolean; way: string }>("/api/link", {
        method: "POST",
        body: JSON.stringify({ filter_id: filterId, name, on: false }),
      })
      setLinked(res.name)
      setToolOn(res.on)
      setNote(`${res.name} is attached. Customers hear it on the next release, if you mark it for that release.`)
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function useTool(name: string, on: boolean) {
    setErr("")
    try {
      const res = await api<{ name: string; on: boolean }>("/api/link", {
        method: "POST",
        body: JSON.stringify({ filter_id: filterId, name, on }),
      })
      setLinked(res.name)
      setToolOn(res.on)
      setNote(on
        ? `${name} goes out on the next release. Customers still hear the last one.`
        : `${name} stays off the next release.`)
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function includeFile(id: number, on: boolean) {
    setErr("")
    try {
      await api(`/api/sources/${id}/include`, { method: "POST", body: JSON.stringify({ on }) })
      setNote(on
        ? "That file is on for the next answer. Customers hear it after you release."
        : "That file stays out of the next answer.")
      load()
    } catch (error) {
      setErr(errText(error))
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

  async function see(): Promise<Tried | null> {
    setBusy("try")
    setErr("")
    try {
      return await api<Tried>("/api/try", {
        method: "POST",
        body: JSON.stringify({ text: ask, filter_id: filterId }),
      })
    } catch (error) {
      const msg = errText(error)
      setErr(msg)
      if (msg.toLowerCase().includes("model")) {
        setShowModel(true)
        setShowHelp(false)
      }
      return null
    } finally {
      setBusy("")
    }
  }

  async function correct(kind: string, text: string) {
    setBusy("fix")
    setErr("")
    try {
      if (kind === "right") {
        const outcome = (text || "").trim()
        if (outcome.length < 2 || ask.trim().length < 2) return
        const row = await api<{ id: number }>("/api/cases", {
          method: "POST",
          body: JSON.stringify({ situation: ask, outcome, holdout: true, filter_id: filterId }),
        })
        await api(`/api/cases/${row.id}`, { method: "PATCH", body: JSON.stringify({ verdict: "ok" }) })
        setNote("Marked right. The check keeps this one.")
      } else if (kind === "wrong") {
        const say = text.trim()
        if (say.length < 4 || ask.trim().length < 2) return
        await api("/api/rules", {
          method: "POST",
          body: JSON.stringify({ body: say, kind: "fact", filter_id: filterId }),
        })
        const row = await api<{ id: number }>("/api/cases", {
          method: "POST",
          body: JSON.stringify({ situation: ask, outcome: say, holdout: true, filter_id: filterId }),
        })
        await api(`/api/cases/${row.id}`, { method: "PATCH", body: JSON.stringify({ verdict: "bad" }) })
        setNote("Saved. The next answer can use that line. Customers hear it after you release.")
      } else if (kind === "stock" || kind === "calendar") {
        const body = kind === "stock"
          ? "If they ask what is left, look up stock before answering."
          : "If they ask for a time, look up the calendar before answering."
        await api("/api/rules", {
          method: "POST",
          body: JSON.stringify({ body, kind: "step", filter_id: filterId }),
        })
        const res = await api<{ name: string; on: boolean }>("/api/link", {
          method: "POST",
          body: JSON.stringify({ filter_id: filterId, name: kind, on: true }),
        })
        setLinked(res.name)
        setToolOn(res.on)
        setToolsOpen(true)
        setNote(kind === "stock"
          ? "Stock is on for the next release. Paste the address your shop already uses."
          : "The calendar is on for the next release. Paste the address your booking program already uses.")
      } else {
        const say = text.trim()
        if (say.length < 4) return
        const gate = kind === "handoff"
        await api("/api/rules", {
          method: "POST",
          body: JSON.stringify({
            body: say,
            kind,
            gate,
            words: gate ? wordsOf(ask) : "",
            filter_id: filterId,
          }),
        })
        setNote("That line is on. Customers hear it after you release.")
      }
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function readSaved(id: number) {
    setBusy("pull")
    setErr("")
    setNote("")
    try {
      try {
        const res = await api<{ added_cases: number; added_rules: number; mine: string }>(
          `/api/sources/${id}/chat`,
          { method: "POST", body: JSON.stringify({ mine, filter_id: filterId }) },
        )
        setFileNote(
          res.added_cases || res.added_rules
            ? `Read as ${res.mine}. ${res.added_cases} ${res.added_cases === 1 ? "example" : "examples"} and ${res.added_rules} ${res.added_rules === 1 ? "line" : "lines"}. Turn on the ones you would say.`
            : `Already read, as ${res.mine}.`,
        )
        return
      } catch (error) {
        const msg = errText(error)
        if (!msg.includes("not a chat")) {
          setErr(msg)
          return
        }
      }
      if (!learn?.model_up) {
        setShowModel(true)
        setShowHelp(false)
        setNote("Saved. The model has to answer before lines can be drafted from it.")
        return
      }
      const res = await api<{ added: number; parsed?: boolean }>("/api/rules/suggest", {
        method: "POST",
        body: JSON.stringify({ source_id: id, filter_id: filterId }),
      })
      setNote(
        res.added
          ? `${res.added} lines from that file. Turn on the ones you would say.`
          : res.parsed === false
            ? "The model didn't hand back lines. Write one yourself, or try again."
            : "Nothing new in that file.",
      )
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
      load()
      onChange()
    }
  }

  async function bringText(e: FormEvent) {
    e.preventDefault()
    setBusy("pull")
    setErr("")
    try {
      const src = await api<{ id: number }>("/api/sources/paste", {
        method: "POST",
        body: JSON.stringify({ name: pasteName || "Pasted", text: chat, filter_id: filterId, included: true }),
      })
      setChat("")
      setPasteName("")
      await readSaved(src.id)
    } catch (error) {
      setErr(errText(error))
      setBusy("")
    }
  }

  async function bringPage(e: FormEvent) {
    e.preventDefault()
    const url = pageUrl.trim()
    if (!url) return
    setBusy("pull")
    setErr("")
    const post = /youtube|youtu\.be|tiktok|comment/i.test(url)
    try {
      const src = await api<{ id: number }>(post ? "/api/sources/post" : "/api/sources/url", {
        method: "POST",
        body: JSON.stringify({ url, filter_id: filterId }),
      })
      setPageUrl("")
      await readSaved(src.id)
    } catch (error) {
      setErr(errText(error))
      setBusy("")
    }
  }

  async function bringFiles(picked: File[]) {
    const files = picked.filter((file) => file.size > 0 || file.name)
    if (!files.length) return
    if (files.length === 1) {
      await bringFile(files[0])
      return
    }
    const tooBig = files.filter((file) => file.size > 15 * 1024 * 1024)
    const ok = files.filter((file) => file.size <= 15 * 1024 * 1024)
    if (!ok.length) {
      setErr("file is too big (15mb)")
      return
    }
    setBusy("pull")
    setErr("")
    setNote("")
    const body = new FormData()
    for (const file of ok) body.append("file", file)
    if (filterId) body.append("filter_id", String(filterId))
    try {
      const res = await api<{ saved: { name: string }[]; skipped: { name: string; reason: string }[]; cases?: number }>(
        "/api/sources/files",
        { method: "POST", body },
      )
      const missed = [
        ...res.skipped.filter((row) => row.name || row.reason),
        ...tooBig.map((file) => ({ name: file.name, reason: "file is too big (15mb)" })),
      ]
      const n = res.saved.length
      const tail = missed.map((row) => (row.name ? `${row.name}: ${row.reason}` : row.reason)).join(" ")
      const kept = res.cases || 0
      setFileNote(
        n
          ? `Read ${n} ${n === 1 ? "file" : "files"}.${kept ? ` ${kept} ${kept === 1 ? "question" : "questions"} kept.` : ""}`
          : "Nothing in that pile could be read.",
      )
      if (tail) setErr(tail)
      else setErr("")
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
      load()
      onChange()
    }
  }

  async function bringFile(file: File) {
    if (file.size > 15 * 1024 * 1024) {
      setErr("file is too big (15mb)")
      return
    }
    setBusy("pull")
    setErr("")
    const body = new FormData()
    body.append("file", file)
    if (filterId) body.append("filter_id", String(filterId))
    const kind = file.type.startsWith("image/") || /\.(png|jpe?g|gif|webp)$/i.test(file.name)
      ? "picture"
      : file.type.startsWith("audio/") || /\.(wav|mp3|m4a|ogg)$/i.test(file.name)
        ? "voice"
        : "file"
    if (kind === "file") body.append("included", "1")
    try {
      const src = await api<{ id: number }>(`/api/sources/${kind === "file" ? "file" : kind}`, { method: "POST", body })
      await readSaved(src.id)
    } catch (error) {
      setErr(errText(error))
      setBusy("")
    }
  }

  async function removeSource(id: number) {
    setErr("")
    try {
      await Promise.all([
        ...rules.filter((row) => row.source_id === id).map((row) => api(`/api/rules/${row.id}`, { method: "DELETE" })),
        ...cases.filter((row) => row.source_id === id).map((row) => api(`/api/cases/${row.id}`, { method: "DELETE" })),
        api(`/api/sources/${id}`, { method: "DELETE" }),
      ])
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function run(path: string, body?: string) {
    setBusy(path)
    setErr("")
    try {
      await api(path, { method: "POST", body })
      if (path === "/api/publish") setNote("Released. Customers hear this version.")
      if (path === "/api/restore") setNote("Restored the previous release. Customers hear that one again.")
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy("")
    }
  }

  async function saveTarget(percent: number) {
    try {
      await api("/api/settings", { method: "PATCH", body: JSON.stringify({ target: percent / 100 }) })
      onChange()
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <div className="desk">
      <aside className="rail">
        <div className="brand">Model<span>brief</span></div>
        <nav>
          <button type="button" className={showHelp ? "nav on" : "nav"} onClick={() => { setShowHelp(true); setShowModel(false); setNote(""); setErr("") }}>
            How to use this
          </button>
          <button type="button" className={!showHelp && !inside ? "nav on" : "nav"} onClick={() => { setShowHelp(false); setInside(false); setNote(""); setErr("") }}>
            What to teach
          </button>
          {started.map((card) => (
            <button
              key={card.id ?? "general"}
              type="button"
              className={inside && filterId === card.id ? "nav on" : "nav"}
              onClick={() => openThing(card.id)}
            >
              {card.name}
              <small>{card.live}</small>
            </button>
          ))}
        </nav>
        <div className="railfoot">
          <button
            type="button"
            className={showModel ? "nav modelbtn on" : learn?.model_up ? "nav modelbtn" : "nav modelbtn off"}
            onClick={() => { setShowHelp(false); setShowModel((open) => !open) }}
          >
            <b>{learn?.model || "No model"}</b>
            <small>{
              learn?.model_up
                ? "Connected"
                : learn?.model
                  ? "Saved, not answering"
                  : "Not connected"
            }</small>
          </button>
          <button className="nav" type="button" onClick={() => api("/api/logout", { method: "POST" }).then(onSignOut)}>
            Sign out
          </button>
        </div>
      </aside>
      <div className={inside && !showHelp ? "canvas wide" : "canvas"}>
        {showHelp && <Help onBack={() => setShowHelp(false)} />}
        {!showHelp && showModel && (
          <section className="ask stage">
            <div className="spread">
              <h2>{learn?.model ? "Model" : "Connect a model"}</h2>
              <button className="btn ghost" type="button" onClick={() => setShowModel(false)}>Close</button>
            </div>
            <p className="muted">The model you already pay for. The key stays on this server.</p>
            <ModelPane onChange={onChange} />
          </section>
        )}
        {err && <p className="banner bad">{err}</p>}
        {note && <p className="banner ok">{note}</p>}
        {!showHelp && !ready && <p className="muted">Loading.</p>}
        {!showHelp && ready && !inside && (
          <Home
            board={started}
            owned={owned}
            freshName={freshName}
            setFreshName={setFreshName}
            busy={busy}
            onStart={startNamed}
            onKind={startKind}
            onOpen={openThing}
            onRemove={removeThing}
            came={<Morning />}
          />
        )}
        {!showHelp && ready && inside && (
          <Bench
            thingName={thingName}
            instrument={instrument}
            learn={learn}
            rules={rules}
            sources={sources}
            ask={ask}
            setAsk={setAsk}
            busy={busy}
            role={role}
            over={over}
            setOver={setOver}
            mine={mine}
            setMine={setMine}
            pasteName={pasteName}
            setPasteName={setPasteName}
            chat={chat}
            setChat={setChat}
            pageUrl={pageUrl}
            setPageUrl={setPageUrl}
            onAsk={see}
            onCorrect={correct}
            onFile={bringFiles}
            fileNote={fileNote}
            onPaste={bringText}
            onPageUrl={bringPage}
            onInclude={includeFile}
            onRemove={removeSource}
            onPatch={patch}
            onRelease={() => run("/api/publish", JSON.stringify({ note: "", filter_id: filterId }))}
            onRestore={() => run("/api/restore", JSON.stringify({ filter_id: filterId }))}
            onDrill={() => run(filterId ? `/api/drill?filter_id=${filterId}` : "/api/drill")}
            onBack={() => { setInside(false); setNote(""); setErr("") }}
            onTarget={saveTarget}
            toolsOpen={toolsOpen}
            place={<Callers thingName={thingName} published={learn?.published || 0} instrument={instrument} />}
            tools={<Connectors linked={linked} toolOn={toolOn} canUse onAttach={attach} onUse={useTool} />}
            keep={<DeskKeep role={role} info={info} onSaved={setInfo} />}
          />
        )}
      </div>
    </div>
  )
}

type Arrival = {
  id: string
  label: string
  kind: string
  path: string
  alt: string
  blurb: string
}

const ARRIVAL: Record<string, string> = {
  site: "site",
  whatsapp: "whatsapp",
  telegram: "telegram",
  instagram: "instagram",
  facebook: "facebook",
  phone: "voice",
  assistant: "voice",
  mail: "email",
  shop: "other",
  delivery: "other",
  classes: "other",
  cafe: "other",
  trade: "other",
  booking: "other",
  reviews: "other",
  papers: "other",
  program: "other",
}

function Callers({ thingName, published, instrument }: { thingName: string; published: number; instrument: string }) {
  const [hooks, setHooks] = useState<Channel[]>([])
  const [arrivals, setArrivals] = useState<Arrival[]>([])
  const [picked, setPicked] = useState<Arrival | null>(null)
  const [keys, setKeys] = useState<{ id: number; label: string; prefix: string }[]>([])
  const [fresh, setFresh] = useState("")
  const [err, setErr] = useState("")
  const [note, setNote] = useState("")
  const [copied, setCopied] = useState("")
  const [token, setToken] = useState("")
  const [sender, setSender] = useState("")
  const [host, setHost] = useState("")
  const [user, setUser] = useState("")
  const [password, setPassword] = useState("")
  const [smtp, setSmtp] = useState("")
  const [send, setSend] = useState(false)
  const [base, setBase] = useState("")
  const named = thingName !== "General"
  const pin = named ? thingName : ""
  const sample = [
    "POST /v1/handle",
    "Authorization: Bearer " + (fresh || "tnr_..."),
    "",
    JSON.stringify(named ? { text: "can I return this coat?", filter: thingName } : { text: "can I return this coat?" }, null, 2),
  ].join("\n")

  function load() {
    api<Channel[]>("/api/channels").then(setHooks).catch((e) => setErr(errText(e)))
    api<{ public_base: string }>("/api/settings").then((s) => setBase(s.public_base || "")).catch(() => {})
    api<Arrival[]>("/api/presets").then(setArrivals).catch(() => {})
    api<{ id: number; label: string; prefix: string }[]>("/api/keys").then(setKeys).catch(() => {})
  }
  useEffect(load, [])
  useEffect(() => {
    if (!arrivals.length) return
    const id = ARRIVAL[instrument] || ""
    setPicked(arrivals.find((row) => row.id === id) || null)
    setSend(false)
  }, [instrument, arrivals.length])

  const mine = picked
    ? hooks.find((row) => String(row.config.reply_kind || "") === picked.id && String(row.config.filter || "") === pin)
    : undefined
  const local = !!mine && /localhost|127\.0\.0\.1/i.test(mine.hook_url)

  useEffect(() => {
    if (!mine) return
    const flag = String(mine.config.send || "")
    setSend(flag === "yes" || flag === "1" || flag === "true" || flag === "on")
  }, [mine?.id])

  async function copy(text: string, which: string) {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(which)
    } catch {
      setCopied("")
    }
  }

  async function give(e: React.FormEvent) {
    e.preventDefault()
    if (!picked || mine) return
    setErr("")
    setNote("")
    const config: Record<string, string> = { reply_kind: picked.id }
    if (pin) config.filter = pin
    if (picked.alt) config.alt_path = picked.alt
    if (send) config.send = "yes"
    if (picked.kind === "telegram") config.bot_token = token
    if (token && picked.kind !== "telegram") config.token = token
    if (sender) config.sender = sender
    if (picked.kind === "email") {
      config.host = host
      config.user = user
      config.password = password
      config.port = "993"
      if (smtp) config.smtp_host = smtp
    }
    try {
      const made = await api<Channel>("/api/channels", {
        method: "POST",
        body: JSON.stringify({
          name: picked.label,
          kind: picked.kind,
          text_path: picked.path || "message.text",
          config,
        }),
      })
      setToken("")
      setPassword("")
      if (picked.kind === "telegram") {
        await api(`/api/channels/${made.id}/telegram`, { method: "POST" })
        setNote("Telegram is connected. Messages to that bot come here.")
      } else if (picked.kind === "email") {
        setNote("Unread mail from that inbox is read here.")
      } else {
        setNote("Copy the address and paste it into the app.")
      }
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function saveBase() {
    setErr("")
    try {
      await api("/api/settings", { method: "PATCH", body: JSON.stringify({ public_base: base.trim().replace(/\/$/, "") }) })
      setNote("Public address saved. Copy the address again.")
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function saveSend() {
    if (!mine) return
    setErr("")
    const config: Record<string, string> = { send: send ? "yes" : "" }
    if (token) config.token = token
    if (sender) config.sender = sender
    if (smtp) config.smtp_host = smtp
    try {
      await api(`/api/channels/${mine.id}`, { method: "PATCH", body: JSON.stringify({ config }) })
      setToken("")
      setPassword("")
      setNote(send ? "The reply goes back to the person." : "The desk only reads.")
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function makeKey(e: React.FormEvent) {
    e.preventDefault()
    setErr("")
    try {
      const res = await api<{ token: string }>("/api/keys", {
        method: "POST",
        body: JSON.stringify({ label: thingName }),
      })
      setFresh(res.token)
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  const needsSendFields = send && picked && picked.kind !== "telegram" && picked.kind !== "email"
  const emailSend = send && picked?.kind === "email"

  return (
    <>
      {published ? <p>Customers hear v{published}.</p> : <p className="warn">Customers hear nothing yet. Release the lines first.</p>}
      <p className="muted">Pick the app. Copy the address and paste it there. You do not write a request. Answers come from {thingName}.</p>
      {err && <p className="banner bad">{err}</p>}
      {note && <p className="ok">{note}</p>}
      <div className="row">
        {arrivals.map((row) => (
          <button
            key={row.id}
            className={picked?.id === row.id ? "chip on" : "chip"}
            type="button"
            onClick={() => { setPicked(row); setNote(""); setSend(false) }}
          >
            {row.label}
          </button>
        ))}
      </div>
      {picked && <p className="muted">{picked.blurb}</p>}
      {mine && mine.kind !== "email" && (
        <article className="panel">
          <p style={{ wordBreak: "break-all" }}>{mine.hook_url}</p>
          <button className="btn" type="button" onClick={() => copy(mine.hook_url, "hook")}>{copied === "hook" ? "Copied" : "Copy the address"}</button>
          <p className="muted">{mine.last_in ? `Last message: ${mine.last_in}` : "Nothing has arrived here yet."}</p>
          <p className="muted">Paste it where the app asks for a webhook. If it asks for a verify token, paste the last piece of that address.</p>
          {local && (
            <>
              <p className="warn">This address is only on this computer. WhatsApp cannot reach it until you put the public https address.</p>
              <label className="field">
                <span>Public address of this server</span>
                <input value={base} onChange={(e) => setBase(e.target.value)} placeholder="https://train.example.com" />
              </label>
              <button className="btn ghost" type="button" onClick={saveBase}>Save</button>
            </>
          )}
        </article>
      )}
      {mine && mine.kind === "email" && <p>Reading {String(mine.config.user || "that inbox")}.</p>}
      {mine && (
        <article className="panel">
          {picked?.kind !== "telegram" && (
            <label className="check">
              <input type="checkbox" checked={send} onChange={(e) => setSend(e.target.checked)} />
              Send the reply back
            </label>
          )}
          {needsSendFields && (
            <>
              <label className="field">
                <span>Token for sending</span>
                <input type="password" value={token} onChange={(e) => setToken(e.target.value)} />
              </label>
              <label className="field">
                <span>Phone id, page id, or account</span>
                <input value={sender} onChange={(e) => setSender(e.target.value)} />
              </label>
            </>
          )}
          {emailSend && (
            <label className="field">
              <span>SMTP host</span>
              <input value={smtp} onChange={(e) => setSmtp(e.target.value)} placeholder="smtp.gmail.com" />
            </label>
          )}
          {picked?.kind !== "telegram" && (
            <button className="btn ghost" type="button" onClick={saveSend}>{send ? "Send the reply" : "Only read"}</button>
          )}
          <button className="btn danger" type="button" onClick={() => api(`/api/channels/${mine.id}`, { method: "DELETE" }).then(load)}>
            Remove
          </button>
        </article>
      )}
      {!mine && picked && (
        <form className="panel" onSubmit={give}>
          {picked.kind === "telegram" && (
            <label className="field">
              <span>Bot token</span>
              <input type="password" value={token} onChange={(e) => setToken(e.target.value)} />
            </label>
          )}
          {picked.kind === "email" && (
            <>
              <label className="field">
                <span>IMAP host</span>
                <input value={host} onChange={(e) => setHost(e.target.value)} placeholder="imap.gmail.com" />
              </label>
              <label className="field">
                <span>User</span>
                <input value={user} onChange={(e) => setUser(e.target.value)} />
              </label>
              <label className="field">
                <span>Password</span>
                <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
              </label>
            </>
          )}
          {picked.kind !== "telegram" && (
            <label className="check">
              <input type="checkbox" checked={send} onChange={(e) => setSend(e.target.checked)} />
              Send the reply back
            </label>
          )}
          {needsSendFields && (
            <>
              <label className="field">
                <span>Token for sending</span>
                <input type="password" value={token} onChange={(e) => setToken(e.target.value)} />
              </label>
              <label className="field">
                <span>Phone id, page id, or account</span>
                <input value={sender} onChange={(e) => setSender(e.target.value)} />
              </label>
            </>
          )}
          {emailSend && (
            <label className="field">
              <span>SMTP host</span>
              <input value={smtp} onChange={(e) => setSmtp(e.target.value)} placeholder="smtp.gmail.com" />
            </label>
          )}
          <button className="btn" disabled={picked.kind === "telegram" && token.trim().length < 8 || picked.kind === "email" && (host.trim().length < 3 || user.trim().length < 3)}>
            {picked.kind === "telegram" ? "Connect Telegram" : picked.kind === "email" ? "Read this inbox" : "Give me the address"}
          </button>
        </form>
      )}
      <details>
        <summary>Your own program, if you have one</summary>
        <p className="muted">A gate answers without the model. Any other line needs the model you connected.</p>
        <form onSubmit={makeKey}>
          <button className="btn ghost">Make a key for {thingName}</button>
        </form>
        {fresh && (
          <p>
            Copy it now. It will not be shown again.
            <br />
            <strong>{fresh}</strong>
            <button className="btn ghost" type="button" onClick={() => copy(fresh, "key")}>{copied === "key" ? "Copied" : "Copy the key"}</button>
          </p>
        )}
        {keys.map((row) => (
          <article className="line" key={row.id}>
            <div className="spread">
              <span>{row.label} <span className="muted">{row.prefix}…</span></span>
              <button className="btn danger" type="button" onClick={() => api(`/api/keys/${row.id}`, { method: "DELETE" }).then(load)}>Revoke</button>
            </div>
          </article>
        ))}
        <pre className="sample">{sample}</pre>
      </details>
    </>
  )
}

const PRESETS = [
  { label: "OpenAI", kind: "openai", base: "https://api.openai.com/v1" },
  { label: "Groq", kind: "openai", base: "https://api.groq.com/openai/v1" },
  { label: "OpenRouter", kind: "openai", base: "https://openrouter.ai/api/v1" },
  { label: "Anthropic", kind: "anthropic", base: "https://api.anthropic.com" },
  { label: "Ollama on this machine", kind: "openai", base: "http://127.0.0.1:11434/v1" },
  { label: "Other", kind: "openai", base: "" },
]

function ModelPane({ onChange }: { onChange: () => void }) {
  const [rows, setRows] = useState<Provider[]>([])
  const [form, setForm] = useState({
    label: "OpenAI",
    kind: "openai",
    base_url: "https://api.openai.com/v1",
    model: "",
    embed_model: "",
    api_key: "",
  })
  const [err, setErr] = useState("")
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState(false)

  function load() {
    api<Provider[]>("/api/providers").then(setRows).catch((e) => setErr(errText(e)))
  }
  useEffect(load, [])

  async function add(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr("")
    try {
      await api("/api/providers", { method: "POST", body: JSON.stringify(form) })
      setForm({ ...form, api_key: "", model: "" })
      load()
      onChange()
    } catch (error) {
      setErr(errText(error))
    } finally {
      setBusy(false)
    }
  }

  async function ping(id: number) {
    setNote("")
    setErr("")
    try {
      const res = await api<{ ok: boolean; detail: string }>(`/api/providers/${id}/ping`, { method: "POST" })
      setNote(res.ok ? `Reached it. ${res.detail}` : res.detail)
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <>
      {err && <p className="banner bad">{err}</p>}
      {note && <p className="banner ok">{note}</p>}
      <form className="panel" onSubmit={add}>
        <div className="row">
          {PRESETS.map((preset) => (
            <button
              type="button"
              key={preset.label}
              className="chip"
              onClick={() => setForm({ ...form, label: preset.label, kind: preset.kind, base_url: preset.base })}
            >
              {preset.label}
            </button>
          ))}
        </div>
        <label className="field">
          <span>Name</span>
          <input value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
        </label>
        <label className="field">
          <span>Base URL</span>
          <input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} />
        </label>
        <div className="split2">
          <label className="field">
            <span>Model id</span>
            <input value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="whatever you pay for" />
          </label>
          <label className="field">
            <span>Embedding model, optional</span>
            <input value={form.embed_model} onChange={(e) => setForm({ ...form, embed_model: e.target.value })} placeholder="text-embedding-3-small" />
          </label>
        </div>
        <label className="field">
          <span>Key</span>
          <input type="password" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} />
        </label>
        <button className="btn" disabled={busy || !form.model.trim()}>Save model</button>
      </form>
      {rows.length === 0 && <p className="muted">No model yet. Try and the check both need one.</p>}
      {rows.map((row) => (
        <article className="line" key={row.id}>
          <div className="spread">
            <strong>{row.label} {row.in_use && <span className="pill live">in use</span>}</strong>
            <span className="muted">{row.key_hint}</span>
          </div>
          <p className="muted">{row.model}</p>
          <p className="muted">{row.base_url}</p>
          <div className="row">
            {!row.in_use && (
              <button className="btn" type="button" onClick={() => api(`/api/providers/${row.id}/use`, { method: "POST" }).then(() => { load(); onChange() })}>
                Use this
              </button>
            )}
            <button className="btn ghost" type="button" onClick={() => ping(row.id)}>Try the connection</button>
            <button className="btn danger" type="button" onClick={() => api(`/api/providers/${row.id}`, { method: "DELETE" }).then(() => { load(); onChange() })}>
              Remove
            </button>
          </div>
        </article>
      ))}
    </>
  )
}

const CAME: Record<string, string> = {
  handoff: "A person takes this",
  reply: "Answered",
  ask: "Needs one detail",
  refuse: "The answer is no",
  quote: "A figure from the rules",
  book: "A time is reserved",
}

function Morning() {
  const [box, setBox] = useState<{ drafts: number; calls: { id: number; thing: string; preview: string; reply: string; action: string; detail: string; mark: string }[] } | null>(null)
  useEffect(() => {
    api<{ drafts: number; calls: { id: number; thing: string; preview: string; reply: string; action: string; detail: string; mark: string }[] }>("/api/inbox")
      .then(setBox)
      .catch(() => {})
  }, [])
  return (
    <section>
      <h2>What came in</h2>
      {box && <p className="muted">Drafts waiting: {box.drafts}</p>}
      {box && box.calls.length === 0 && <p className="muted">Nobody has written yet. Open a thing below and add lines.</p>}
      {(box?.calls || []).map((row) => (
        <article className="line" key={row.id}>
          <p><span className="pill">{row.thing}</span> {CAME[row.action] || row.action}</p>
          <p>{row.preview}</p>
          {row.reply && <p className="muted">{row.reply}</p>}
          {row.detail && <p className="muted">{row.detail}</p>}
        </article>
      ))}
    </section>
  )
}

function DeskKeep({
  role,
  info,
  onSaved,
}: {
  role: string
  info: { notify_email: string; notify_chat: string; ready: boolean; business: string; lang: string; model: string } | null
  onSaved: (row: { notify_email: string; notify_chat: string; ready: boolean; business: string; lang: string; model: string }) => void
}) {
  const [email, setEmail] = useState(info?.notify_email || "")
  const [chat, setChat] = useState(info?.notify_chat || "")
  const [reader, setReader] = useState("")
  const [note, setNote] = useState("")
  const [err, setErr] = useState("")
  useEffect(() => {
    setEmail(info?.notify_email || "")
    setChat(info?.notify_chat || "")
  }, [info?.notify_email, info?.notify_chat])

  if (role === "reader") return <p className="muted">You can read what came in. Only the owner can release lines to customers.</p>

  async function saveNotify() {
    setErr("")
    try {
      const row = await api<{ notify_email: string; notify_chat: string; ready: boolean; business: string; lang: string; model: string }>("/api/desk", {
        method: "POST",
        body: JSON.stringify({ notify_email: email, notify_chat: chat }),
      })
      onSaved(row)
      setNote("Saved. You are told here when a person has to take the customer.")
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function saveReader(e: React.FormEvent) {
    e.preventDefault()
    setErr("")
    try {
      await api("/api/reader", { method: "POST", body: JSON.stringify({ password: reader }) })
      setReader("")
      setNote("The reader signs in with that password and cannot release lines.")
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function download() {
    const blob = await api<unknown>("/api/backup")
    const file = new Blob([JSON.stringify(blob)], { type: "application/json" })
    const url = URL.createObjectURL(file)
    const link = document.createElement("a")
    link.href = url
    link.download = "desk.json"
    link.click()
    URL.revokeObjectURL(url)
  }

  async function restore(file: File) {
    setErr("")
    try {
      const text = await file.text()
      await api("/api/backup", { method: "POST", body: text })
      setNote("The copy is in place. Reload the page.")
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <article className="panel">
      {err && <p className="banner bad">{err}</p>}
      {note && <p className="ok">{note}</p>}
      <h2>Tell you when a person is needed</h2>
      <p className="muted">Mail goes through the inbox you already connected. Telegram goes to the chat id you write here, through the bot you connected above.</p>
      <label className="field">
        <span>Your email</span>
        <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@shop.test" />
      </label>
      <label className="field">
        <span>Your Telegram chat</span>
        <input value={chat} onChange={(e) => setChat(e.target.value)} placeholder="123456789" />
      </label>
      <button className="btn ghost" type="button" onClick={saveNotify}>Save</button>
      <h2>A reader</h2>
      <form onSubmit={saveReader}>
        <label className="field">
          <span>Password for reading what came in</span>
          <input type="password" value={reader} onChange={(e) => setReader(e.target.value)} />
        </label>
        <button className="btn ghost" disabled={reader.trim().length < 8}>Set the password</button>
      </form>
      <h2>A copy of the desk</h2>
      <p className="muted">The file carries lines, files, and addresses to another computer. The owner password is set again there. Keys for your own program are made again too.</p>
      <span className="row">
        <button className="btn ghost" type="button" onClick={download}>Download a copy</button>
        <label className="btn ghost">
          Put a copy in
          <input type="file" accept="application/json" hidden onChange={(e) => { const file = e.target.files?.[0]; if (file) restore(file) }} />
        </label>
      </span>
    </article>
  )
}
