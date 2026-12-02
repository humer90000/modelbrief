import { FormEvent, ReactNode, useEffect, useRef, useState } from "react"
import { Learn, Rule, Source } from "./api"
import { fixesFor, markLine } from "./marks"

const SAID: Record<string, string> = {
  reply: "It can answer",
  ask: "It needs one detail",
  handoff: "A person takes this",
  refuse: "The answer is no",
  quote: "This figure is from the rules",
  book: "A time is reserved",
}

type Tried = {
  action: string
  text: string
  reason: string
  rule: { kind: string; body: string } | null
}

type Card = {
  id: number | null
  name: string
  live: number
  drafts: number
  files: number
  published: number
}

type Instrument = { id: string; title: string; have: string }

const GROUPS: { title: string; ids: string[] }[] = [
  { title: "Messages", ids: ["site", "whatsapp", "telegram", "instagram", "facebook", "phone", "assistant", "mail"] },
  { title: "The work", ids: ["shop", "delivery", "classes", "cafe", "trade", "booking", "reviews", "papers", "program"] },
]

export function Home({
  board,
  owned,
  freshName,
  setFreshName,
  busy,
  onStart,
  onKind,
  onOpen,
  onRemove,
  came,
}: {
  board: Card[]
  owned: Instrument[]
  freshName: string
  setFreshName: (value: string) => void
  busy: string
  onStart: (name: string) => void
  onKind: (item: Instrument) => void
  onOpen: (id: number | null) => void
  onRemove: (id: number) => void
  came: ReactNode
}) {
  return (
    <>
      <header className="top">
        <div>
          <h1>What should it learn to answer?</h1>
          <p className="muted">Pick WhatsApp, the site, mail, or any other one you already run. Then drop old chats and correct the answers.</p>
        </div>
      </header>
      <form className="ask" onSubmit={(e) => { e.preventDefault(); onStart(freshName) }}>
        <label className="field">
          <span>The name you will teach</span>
          <span className="namebox">
            <input value={freshName} onChange={(e) => setFreshName(e.target.value)} placeholder="Reception" />
            <button className="btn" disabled={busy === "new" || freshName.trim().length < 2}>Start</button>
          </span>
        </label>
      </form>
      <h2>What you already run</h2>
      {GROUPS.map((group) => {
        const known = new Set(GROUPS.flatMap((row) => row.ids))
        const extra = group.title === "The work" ? owned.filter((row) => !known.has(row.id)) : []
        const items = group.ids.map((id) => owned.find((row) => row.id === id)).filter((row): row is Instrument => !!row).concat(extra)
        if (!items.length) return null
        return (
          <section key={group.title}>
            <p className="kicker">{group.title}</p>
            <div className="catalog">
              {items.map((item) => (
                <button className="tile pick" type="button" key={item.id} disabled={!!busy} onClick={() => onKind(item)}>
                  <strong>{item.title}</strong>
                  <p>{item.have}</p>
                  <span>{busy === item.id ? "Opening" : "Start this"}</span>
                </button>
              ))}
            </div>
          </section>
        )
      })}
      {board.length > 0 && (
        <>
          <h2>Already started</h2>
          <div className="catalog">
            {board.map((card) => (
              <article className="tile kept" key={card.id ?? "general"}>
                <strong>{card.name}</strong>
                <p className="muted">{card.files} {card.files === 1 ? "file" : "files"} · {card.live} on · {card.drafts} off{card.published ? ` · v${card.published}` : ""}</p>
                <span className="row">
                  <button className="btn" type="button" onClick={() => onOpen(card.id)}>Teach this</button>
                  {card.id != null && (
                    <button className="btn ghost" type="button" disabled={busy === "drop"} onClick={() => onRemove(card.id as number)}>
                      Remove
                    </button>
                  )}
                </span>
              </article>
            ))}
          </div>
        </>
      )}
      <details className="fold">
        <summary>What already came in</summary>
        {came}
      </details>
    </>
  )
}

export function Bench({
  thingName,
  instrument,
  learn,
  rules,
  sources,
  ask,
  setAsk,
  busy,
  role,
  over,
  setOver,
  mine,
  setMine,
  pasteName,
  setPasteName,
  chat,
  setChat,
  pageUrl,
  setPageUrl,
  onAsk,
  onCorrect,
  onFile,
  fileNote,
  onPaste,
  onPageUrl,
  onInclude,
  onRemove,
  onPatch,
  onRelease,
  onRestore,
  onDrill,
  onBack,
  onTarget,
  toolsOpen,
  place,
  tools,
  keep,
}: {
  thingName: string
  instrument: string
  learn: Learn | null
  rules: Rule[]
  sources: Source[]
  ask: string
  setAsk: (value: string) => void
  busy: string
  role: string
  over: boolean
  setOver: (value: boolean) => void
  mine: string
  setMine: (value: string) => void
  pasteName: string
  setPasteName: (value: string) => void
  chat: string
  setChat: (value: string) => void
  pageUrl: string
  setPageUrl: (value: string) => void
  onAsk: () => Promise<Tried | null>
  onCorrect: (kind: string, text: string) => void
  onFile: (files: File[]) => void
  fileNote: string
  onPaste: (e: FormEvent) => void
  onPageUrl: (e: FormEvent) => void
  onInclude: (id: number, on: boolean) => void
  onRemove: (id: number) => void
  onPatch: (id: number, data: Partial<Rule>) => void
  onRelease: () => void
  onRestore: () => void
  onDrill: () => void
  onBack: () => void
  onTarget: (percent: number) => void
  toolsOpen: boolean
  place: ReactNode
  tools: ReactNode
  keep: ReactNode
}) {
  const [thread, setThread] = useState<{ q: string; a: Tried }[]>([])
  const threadEnd = useRef<HTMLDivElement>(null)
  const [fix, setFix] = useState("")
  const [say, setSay] = useState("")
  const [fact, setFact] = useState("")
  const [bar, setBar] = useState(Math.round((learn?.target || 0.9) * 100))
  const connectRef = useRef<HTMLElement>(null)
  const live = rules.filter((row) => row.status === "live")
  const fixes = fixesFor(instrument)
  const hint = fixes.find((row) => row.id === fix)?.hint || ""
  const needsModel = live.some((row) => !row.gate) && !learn?.model_up
  const blocked = !!busy || role === "reader" || live.length === 0 || (learn?.clashes || []).length > 0 || needsModel

  useEffect(() => {
    setBar(Math.round((learn?.target || 0.9) * 100))
  }, [learn?.target])
  useEffect(() => {
    if (!toolsOpen) return
    connectRef.current?.querySelector(".stock")?.scrollIntoView({ block: "nearest" })
  }, [toolsOpen])
  useEffect(() => {
    setThread([])
    setFix("")
  }, [thingName])
  useEffect(() => {
    threadEnd.current?.scrollIntoView({ block: "end" })
  }, [thread.length, busy])

  const latest = thread[thread.length - 1]

  async function send() {
    const q = ask.trim()
    if (q.length < 2 || busy === "try") return
    const row = await onAsk()
    if (!row) return
    setThread((prev) => [...prev, { q, a: row }])
    setAsk("")
    setFix("")
  }

  function pick(id: string) {
    const row = fixes.find((item) => item.id === id)
    if (!row) return
    if (row.save === "right" || row.save === "stock" || row.save === "calendar") {
      onCorrect(row.save, latest?.a.text || "")
      setFix("")
      return
    }
    setFix(row.id)
    if (row.seed) setSay(row.seed)
    else if (row.save === "limit" && latest?.a.text) setSay(`Don't say: ${latest.a.text}`)
    else if (row.save === "wrong") setSay("")
    else setSay(latest?.a.text || "")
  }

  return (
    <>
      <header className="top">
        <div>
          <h1>{thingName}</h1>
          <p className="muted">Ask what a customer would ask. Mark the answer. Customers keep hearing the last release until you release this one.</p>
        </div>
        <button className="btn ghost" type="button" onClick={onBack}>All of them</button>
      </header>
      <div className="work">
      <div className="teachcol">
      <section className="ask stage">
        <h2>Ask it</h2>
        <div className="thread">
          {thread.length === 0 && <p className="muted">Write what a customer would send. The answer lands here, and you mark it.</p>}
          {thread.map((turn, i) => (
            <div key={`${i}-${turn.q}`} className="turn">
              <div className="msg them">{turn.q}</div>
              <div className="msg us">
                <span className={
                  turn.a.reason === "model" || turn.a.action === "handoff" || turn.a.action === "refuse"
                    ? "pill bad"
                    : "pill live"
                }>
                  {turn.a.reason === "model" ? "Could not reach the model" : (SAID[turn.a.action] || turn.a.action)}
                </span>
                <p>{turn.a.text || (turn.a.reason === "gate"
                  ? "Stopped before the model."
                  : turn.a.reason === "model"
                    ? "Fix the model connection, then try again."
                    : "The model sent no sentence. Write what it should have said.")}</p>
                {turn.a.rule && <p className="muted">Because: {turn.a.rule.body}</p>}
              </div>
            </div>
          ))}
          {busy === "try" && <p className="muted">Asking…</p>}
          <div ref={threadEnd} />
        </div>
        {latest && (
          <div className="bubble">
            <p className="muted">{markLine(instrument)}</p>
            <div className="fixes">
              {fixes.map((row) => (
                <button
                  key={row.id}
                  type="button"
                  className={fix === row.id ? `chip tone ${row.save} on` : `chip tone ${row.save}`}
                  disabled={row.save === "right" && !(latest.a.text || "").trim()}
                  onClick={() => pick(row.id)}
                >
                  {row.label}
                </button>
              ))}
            </div>
            {fix && hint && (
              <form onSubmit={(e) => {
                e.preventDefault()
                const chosen = fixes.find((row) => row.id === fix)
                onCorrect(chosen?.save || "fact", say)
                setFix("")
                setSay("")
              }}>
                <label className="field">
                  <span>{hint}</span>
                  <textarea value={say} onChange={(e) => setSay(e.target.value)} />
                </label>
                <button className="btn" disabled={busy === "fix" || say.trim().length < 4}>Save this correction</button>
              </form>
            )}
          </div>
        )}
        {!learn?.model_up && (
          <p className="warn">
            {learn?.model
              ? "The model is saved, but it did not answer a ping. Check the address, or for a local Qwen run qa/serve_model.py in another terminal."
              : "Connect a model. The button is at the bottom of the side list."}
          </p>
        )}
        <form className="composer" onSubmit={(e) => { e.preventDefault(); send() }}>
          <textarea
            value={ask}
            onChange={(e) => setAsk(e.target.value)}
            placeholder="Are you open on Sunday?"
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault()
                send()
              }
            }}
          />
          <button className="btn" disabled={busy === "try" || ask.trim().length < 2}>
            {busy === "try" ? "Asking" : "Send"}
          </button>
        </form>
      </section>
      <section className="ask">
        <h2>What you already know</h2>
        <form className="namebox" onSubmit={(e) => { e.preventDefault(); onCorrect("fact", fact); setFact("") }}>
          <input value={fact} onChange={(e) => setFact(e.target.value)} placeholder="We open at 9 and close at 6." />
          <button className="btn" disabled={busy === "fix" || fact.trim().length < 4}>Add this fact</button>
        </form>
        <div
          className={over ? "drop over" : "drop"}
          onDragOver={(e) => { e.preventDefault(); setOver(true) }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault()
            setOver(false)
            const picked = e.dataTransfer.files ? [...e.dataTransfer.files] : []
            if (picked.length) onFile(picked)
          }}
        >
          <p>Drop files here. A pdf, a spreadsheet, a page, and a note can go in together.</p>
          <label className="btn ghost">
            Choose files
            <input
              type="file"
              multiple
              hidden
              onChange={(e) => {
                const picked = e.target.files ? [...e.target.files] : []
                if (picked.length) onFile(picked)
                e.target.value = ""
              }}
            />
          </label>
          {fileNote && <p className="muted">{fileNote}</p>}
        </div>
        <details className="fold slim">
          <summary>Paste a chat or a page</summary>
          <form onSubmit={onPaste}>
            <label className="field">
              <span>A chat or a note</span>
              <input value={pasteName} onChange={(e) => setPasteName(e.target.value)} placeholder="Name, optional" />
              <textarea value={chat} onChange={(e) => setChat(e.target.value)} placeholder="Customer: are you open Sunday?&#10;You: yes, 10 to 4." />
            </label>
            <label className="field">
              <span>Your name in the chat, if it has two speakers</span>
              <input value={mine} onChange={(e) => setMine(e.target.value)} placeholder="Reception" />
            </label>
            <button className="btn ghost" disabled={busy === "pull" || chat.trim().length < 4}>Read this</button>
          </form>
          <form onSubmit={onPageUrl}>
            <label className="field">
              <span>A page you already published</span>
              <span className="namebox">
                <input value={pageUrl} onChange={(e) => setPageUrl(e.target.value)} placeholder="https://shop.example/returns" />
                <button className="btn ghost" disabled={busy === "pull" || pageUrl.trim().length < 8}>Read the page</button>
              </span>
            </label>
          </form>
        </details>
        {sources.map((row) => (
          <div className="filechip" key={row.id}>
            <span>{row.name}</span>
            <span className="row">
              <button className={row.included ? "switch on" : "switch"} type="button" aria-pressed={row.included} onClick={() => onInclude(row.id, !row.included)}>
                <i />
                <span className="sr">{row.included ? "On" : "Off"}</span>
              </button>
              <button className="btn danger" type="button" onClick={() => onRemove(row.id)}>Remove</button>
            </span>
          </div>
        ))}
      </section>
      <section className="ask">
        <h2>Lines it will use</h2>
        {rules.length === 0 && <p className="muted">No lines yet. A fact or a file adds them.</p>}
        {rules.map((row) => (
          <div className="filechip" key={row.id}>
            <span>{row.body}</span>
            <button
              className={row.status === "live" ? "switch on" : "switch"}
              type="button"
              aria-pressed={row.status === "live"}
              onClick={() => onPatch(row.id, { status: row.status === "live" ? "draft" : "live" })}
            >
              <i />
              <span className="sr">{row.status === "live" ? "On" : "Off"}</span>
            </button>
          </div>
        ))}
        <div className="rangebox">
          <label>
            Ready when the check passes {bar}%
            <br />
            <input
              type="range"
              min={50}
              max={100}
              value={bar}
              onChange={(e) => setBar(Number(e.target.value))}
              onPointerUp={() => onTarget(bar)}
              onKeyUp={() => onTarget(bar)}
            />
          </label>
          <p className="muted">{learn?.total ? `${learn.passed}/${learn.total} passed last check.` : "No check yet."} {learn?.verdict || ""}</p>
        </div>
        {(learn?.clashes || []).map((row) => (
          <p className="warn" key={row.a}>These lines disagree: {row.a} / {row.b}. Turn one off, then release.</p>
        ))}
        {(learn?.misses || []).map((row) => (
          <article className="line" key={row.id}>
            <p>{row.situation}</p>
            <p className="muted">Would have said: {row.last_reply || "—"}</p>
            <p className="muted">You wanted: {row.outcome}</p>
          </article>
        ))}
        <div className="row">
          <button className="btn ghost" type="button" disabled={!!busy} onClick={onDrill}>
            {busy.startsWith("/api/drill") ? "Running" : "Run the check"}
          </button>
          <button className="btn" type="button" disabled={blocked} onClick={onRelease}>
            {busy === "/api/publish" ? "Releasing" : "Release to customers"}
          </button>
          {!!learn?.earlier && role !== "reader" && (
            <button className="btn ghost" type="button" disabled={!!busy} onClick={onRestore}>
              Restore release v{learn.earlier}
            </button>
          )}
        </div>
        {live.length === 0 && rules.length > 0 && (
          <p className="warn">Turn at least one line on before you run the check or release. Stop lines still work in practice while off.</p>
        )}
        {needsModel && <p className="warn">Ordinary lines wait until a model is connected. A stop line can go out without one.</p>}
        {learn?.published ? <p className="muted">Customers hear v{learn.published}.</p> : <p className="muted">Customers hear nothing yet.</p>}
        {learn?.since_publish && <p className="warn">What you just taught is not what customers hear yet.</p>}
      </section>
      </div>
      <aside className="connect" ref={connectRef}>
        <header>
          <h2>Connect {thingName}</h2>
          <p className="muted">This column is only for {thingName}. Teaching stays on the left. Nothing leaves until you release.</p>
        </header>
        <section className="ask">
          <h2>Where messages come in</h2>
          {place}
        </section>
        <section className={toolsOpen ? "ask stock on" : "ask stock"}>
          <h2>Stock and the calendar</h2>
          <p className="muted">Paste the address your program already has. Practice does not call it. Customers do, after you release.</p>
          {tools}
        </section>
        <section className="ask">
          <h2>A copy and a second person</h2>
          {keep}
        </section>
      </aside>
      </div>
    </>
  )
}
