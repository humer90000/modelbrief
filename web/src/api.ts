export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function api<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const headers = new Headers(opts.headers)
  if (opts.body && !(opts.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json")
  }
  const res = await fetch(path, { ...opts, headers, credentials: "include" })
  const text = await res.text()
  let data: unknown = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = { detail: text }
    }
  }
  if (!res.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail
    const msg = typeof detail === "string" ? detail : res.statusText
    throw new ApiError(res.status, msg || "request failed")
  }
  return data as T
}

export type Rule = {
  id: number
  body: string
  kind: string
  status: string
  source_id: number | null
  filter_id: number | null
  gate: boolean
  words: string
}

export type Source = {
  id: number
  name: string
  kind: string
  chars: number
  chunks: number
  filter_id: number | null
  included: boolean
  created: string
}

export type CaseRow = {
  id: number
  situation: string
  outcome: string
  tag: string
  holdout: boolean
  must_have: string
  verdict: string | null
  auto_ok: boolean | null
  last_reply: string
  filter_id: number | null
  source_id: number | null
}

export type Provider = {
  id: number
  label: string
  kind: string
  base_url: string
  model: string
  embed_model: string
  in_use: boolean
  key_hint: string
}

export type Channel = {
  id: number
  name: string
  kind: string
  enabled: boolean
  text_path: string
  reply_url: string
  handoff_note: string
  config: Record<string, string | number>
  hook_url: string
  last_error: string
  last_in?: string
}

export type Learn = {
  passed: number
  total: number
  target: number
  stalled: boolean
  verdict: string
  weak: { tag: string; passed: number; total: number }[]
  drafts: number
  live: number
  since_publish: boolean
  published: number
  model: string
  model_up: boolean
  runs: { id: number; passed: number; total: number; note: string; created: string }[]
  calls: {
    id: number
    at: string
    source: string
    preview: string
    body: string
    reply: string
    action: string
    version: number
    ok: boolean
    mark: string
    detail?: string
  }[]
  misses?: { id: number; situation: string; outcome: string; last_reply: string }[]
  clashes?: { a: string; b: string }[]
  earlier?: number
}

export function errText(e: unknown): string {
  if (e instanceof ApiError) return e.message
  if (e instanceof Error) return e.message
  return "something broke"
}
