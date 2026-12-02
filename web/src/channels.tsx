import { useEffect, useState } from "react"
import { api, Channel, errText } from "./api"

type Preset = {
  id: string
  label: string
  kind: string
  path: string
  alt: string
  blurb: string
}

export function Channels() {
  const [rows, setRows] = useState<Channel[]>([])
  const [presets, setPresets] = useState<Preset[]>([])
  const [preset, setPreset] = useState<Preset | null>(null)
  const [name, setName] = useState("Telegram")
  const [path, setPath] = useState("message.text")
  const [reply, setReply] = useState("")
  const [token, setToken] = useState("")
  const [host, setHost] = useState("")
  const [user, setUser] = useState("")
  const [password, setPassword] = useState("")
  const [send, setSend] = useState(false)
  const [sender, setSender] = useState("")
  const [smtp, setSmtp] = useState("")
  const [base, setBase] = useState("")
  const [err, setErr] = useState("")
  const [note, setNote] = useState("")

  function load() {
    api<Channel[]>("/api/channels").then(setRows).catch((e) => setErr(errText(e)))
    api<{ public_base: string }>("/api/settings").then((s) => setBase(s.public_base)).catch(() => {})
    api<Preset[]>("/api/presets")
      .then((list) => {
        setPresets(list)
        setPreset((cur) => cur ?? list[0] ?? null)
      })
      .catch(() => {})
  }
  useEffect(load, [])

  async function add(e: React.FormEvent) {
    e.preventDefault()
    setErr("")
    const config: Record<string, string> = {}
    if (!preset) return
    if (preset.alt) config.alt_path = preset.alt
    config.reply_kind = preset.id
    if (send) config.send = "yes"
    if (preset.kind === "telegram") config.bot_token = token
    if (token && preset.kind !== "telegram") config.token = token
    if (sender) config.sender = sender
    if (preset.kind === "email") {
      config.host = host
      config.user = user
      config.password = password
      config.port = "993"
      if (smtp) config.smtp_host = smtp
    }
    try {
      await api("/api/channels", {
        method: "POST",
        body: JSON.stringify({
          name: name || preset.label,
          kind: preset.kind,
          text_path: path,
          reply_url: reply,
          config,
        }),
      })
      setToken("")
      setPassword("")
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  async function saveBase() {
    setErr("")
    try {
      await api("/api/settings", { method: "PATCH", body: JSON.stringify({ public_base: base }) })
      setNote("Address saved. Hook URLs below use it.")
      load()
    } catch (error) {
      setErr(errText(error))
    }
  }

  return (
    <>
      <h1>Channels</h1>
      <p className="lede">
        Messengers, social apps, and mail all end up as one situation plus one reply. Your own backend does not need a channel. That key lives under Access.
      </p>
      {err && <p className="bad">{err}</p>}
      {note && <p className="ok">{note}</p>}
      <section className="sheet">
        <h2>Address of this server</h2>
        <p className="muted">Telegram has to reach a public https address. Leave this blank and the hook URL uses whatever you opened in the browser.</p>
        <div className="row">
          <input style={{ flex: 1 }} value={base} onChange={(e) => setBase(e.target.value)} placeholder="https://train.example.com" />
          <button className="btn" type="button" onClick={saveBase}>Save</button>
        </div>
      </section>
      <form className="sheet" onSubmit={add}>
        <div className="row" style={{ marginBottom: 12 }}>
          {presets.map((p) => (
            <button
              type="button"
              key={p.id}
              className={preset?.id === p.id ? "chip on" : "chip"}
              onClick={() => { setPreset(p); setName(p.label); setPath(p.path) }}
            >
              {p.label}
            </button>
          ))}
        </div>
        <p className="muted">{preset?.blurb}</p>
        <label className="field">
          <span>Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        {preset && preset.kind !== "email" && (
          <label className="field">
            <span>Where the text sits</span>
            <input value={path} onChange={(e) => setPath(e.target.value)} />
          </label>
        )}
        {preset?.kind === "telegram" && (
          <label className="field">
            <span>Bot token</span>
            <input type="password" value={token} onChange={(e) => setToken(e.target.value)} />
          </label>
        )}
        {preset?.kind === "email" && (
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
        <label className="check">
          <input type="checkbox" checked={send} onChange={(e) => setSend(e.target.checked)} />
          Send the reply back
        </label>
        {send && preset?.kind !== "telegram" && preset?.kind !== "email" && (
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
        {send && preset?.kind === "email" && (
          <label className="field">
            <span>SMTP host</span>
            <input value={smtp} onChange={(e) => setSmtp(e.target.value)} placeholder="smtp.gmail.com" />
          </label>
        )}
        <label className="field">
          <span>Reply URL, optional</span>
          <input value={reply} onChange={(e) => setReply(e.target.value)} placeholder="https://your-backend/trainer-reply" />
        </label>
        <button className="btn">Add channel</button>
      </form>
      <section className="sheet">
        {rows.length === 0 && <p className="muted">No channels yet.</p>}
        {rows.map((row) => (
          <article className="item" key={row.id}>
            <div className="spread">
              <strong>{row.name}</strong>
              <span className="pill">{row.kind}</span>
            </div>
            {row.kind !== "email" && (
              <p>
                <button className="btn ghost" type="button" onClick={() => copy(row.hook_url)}>Copy hook URL</button>
              </p>
            )}
            <p className="muted" style={{ wordBreak: "break-all" }}>{row.kind === "email" ? row.config.user : row.hook_url}</p>
            {row.kind !== "email" && (
              <p className="muted">If the app asks for a verify token, use the last part of that URL.</p>
            )}
            <label className="field">
              <span>Filter for this hook</span>
              <input
                key={`${row.id}-${String(row.config.filter || "")}`}
                defaultValue={String(row.config.filter || "")}
                placeholder="Main, if empty"
                onBlur={(e) => {
                  const next = e.target.value.trim()
                  if (next === String(row.config.filter || "")) return
                  api(`/api/channels/${row.id}`, {
                    method: "PATCH",
                    body: JSON.stringify({ config: { filter: next } }),
                  }).then(load).catch((err) => setErr(errText(err)))
                }}
              />
            </label>
            {row.last_error && <p className="bad">{row.last_error}</p>}
            <div className="row">
              {row.kind === "telegram" && (
                <button
                  className="btn"
                  onClick={() => api(`/api/channels/${row.id}/telegram`, { method: "POST" }).then(() => setNote("Telegram webhook registered.")).catch((e) => setErr(errText(e)))}
                >
                  Register with Telegram
                </button>
              )}
              <button
                className="btn ghost"
                onClick={() => api(`/api/channels/${row.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !row.enabled }) }).then(load)}
              >
                {row.enabled ? "Pause" : "Resume"}
              </button>
              <button className="btn danger" onClick={() => api(`/api/channels/${row.id}`, { method: "DELETE" }).then(load)}>
                Remove
              </button>
            </div>
          </article>
        ))}
      </section>
    </>
  )
}

function copy(text: string) {
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).catch(() => fallback(text))
    return
  }
  fallback(text)
}

function fallback(text: string) {
  const el = document.createElement("textarea")
  el.value = text
  document.body.appendChild(el)
  el.select()
  document.execCommand("copy")
  el.remove()
}
