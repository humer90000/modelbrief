# Contract

## Handle

```
POST /v1/handle
Authorization: Bearer tnr_...
Content-Type: application/json

{"text": "can I return this coat?", "meta": {"from": "shop"}, "filter": "clinic"}
```

`filter` may also sit in `meta.filter`. Empty means the main pile. An unknown name comes back as `handoff` with reason `no such filter`, and the model is not called.

Response:

```
{"ok": true, "action": "reply", "text": "...", "version": 1, "reason": "", "rule": {"id": 3, "kind": "hours", "body": "..."}}
```

`rule` is the line that fits the answer, or null. A gate sets `reason` to `gate` and `action` to `handoff` (or `refuse` when the rule kind is refuse). The text is the rule itself. The model is not called.

`action` is `reply`, `ask`, `handoff`, `refuse`, `quote`, or `book`. If the model does not return one of those, the desk treats the whole answer as a reply and the check scores that text.

`sources` lists the file notes that were pulled in, each with `name` and a short `text`. Empty when nothing matched.

`steps` lists tool calls made for this one message: `name`, `ok`, `detail`. At most three. A fourth request to call a tool comes back as `handoff` with reason `stopped after 3 tool calls`. The model asks with `{"action":"tool","name":"slots","args":{...}}`. Args are short scalars. The URL is the one saved under Tools.

`POST /api/jobs/{id}/load` and `POST /api/instruments/{id}/teach` write drafts only. A second call adds nothing. No channel is created. `GET /api/instruments` lists tools the owner already runs: site, WhatsApp, Telegram, Instagram, Facebook, phone, voice assistant, email, shop, delivery, classes, cafe, call-out, booking, reviews, files, and their own program.

`POST /api/jobs/{id}/create` still writes the drafts and, for a job that needs a hook, one channel. A second create does not add another. `needs_tool` is true for the workflow agent when no tool is saved. The screen uses Teach, not Create.

`GET /api/gaps` is what Today can offer. `offers` are optional: `chat`, `voice`, `papers`, `service`, `sales`, `agent`. Missing one does not block a check or a publish. `blockers` stays empty. `notes` is a model that is not connected, or mail that last failed. A backend key counts as a chat path. A saved hook counts even when it is turned off. `hidden` is what Not now put away.

`POST /api/gaps/{id}` puts that piece on the desk. Chat takes `choice` of `site`, `telegram`, or `whatsapp` and only adds the hook. The others call the same create as the job. `POST /api/gaps/{id}/hide` and `POST /api/gaps/all/show` remember the choice in settings.

`POST /api/cases` needs a situation and an outcome. `POST /api/cases/from-call/{id}` copies the call once. The outcome is still empty until you write it, and an empty outcome is not in the score. A second click returns the same case with `created` false. A call with no text is 400.

`POST /api/tools` saves `name`, `blurb`, `url`, `method`. The URL is http or https, with no user or password in it, and not a link-local host. The call does not follow a redirect.

No key, a revoked key, or no published pack does not call the model. Empty text comes back as `ask`. No pack or no model comes back as `handoff` with a reason.

`POST /api/try` with `text` answers from the live rules of `filter_id` (empty is Main). It does not publish and it does not change the score. A gate still answers before the model. Shorter than 2 characters is 400.

The check uses live rules of one filter. Callers keep that filter's last published pack until the next publish of the same filter. Publishing Clinic does not replace Main.

`POST /api/compare` runs the hidden cases twice: once on the published pack, once on the live rules. It does not change the score. At most 8 cases.

`GET /api/filters` lists named filters. `POST /api/filters` adds one. The name `Main` is reserved. `DELETE` moves that filter's rules and cases back onto Main and takes its published pack offline.

A rule may set `gate` and `words` (comma or newline separated). A phrase has to stand on its own: `pay` does not match `paypal`. Teach and load take `filter_id` and write drafts onto that filter only.

## Files

`POST /api/sources/file` accepts pdf, docx, html, eml, csv, tsv, json, and plain text, up to 15mb. The stored text is capped around 180000 characters.

A csv or tsv becomes one line per row, `column: value`. A comma, semicolon, or tab is picked from the header. A json list, or an object with `products`, `items`, `rows`, `data`, or `messages`, is read the same way. Rows stop at 400.

A cell that starts with `=`, `+`, or `@`, or a minus that is not a number, is stored with a leading quote so it is text.

An empty extract, a header with no rows, or json that does not parse is a 400. Script and style tags in html are dropped.

`GET /api/sources/{id}` returns the text, clipped at 12000 characters for the screen.

`POST /api/sources/{id}/chat` reads a WhatsApp export, or a transcript with two names. `mine` is your name in the file. Blank uses the second name. Customer lines become cases. A sentence you sent twice becomes a draft rule. A second read adds nothing. A file that is not a chat is 400. The messenger is not connected.

## Jobs

`GET /api/jobs` lists the starter jobs and the four teaching moves.

`POST /api/jobs/{id}/load` copies that job's rules in as drafts and its situations in as cases. A second load adds nothing. Drafts are not in the published pack.

## Hooks

`POST /hooks/{id}/{secret}` takes JSON or an `application/x-www-form-urlencoded` body. Anything else is 400. A paused channel or a bad secret is 404.

The text is read from the channel path. A number in the path is a list index. If that misses, `config.alt_path` is tried. Telegram also falls back to `message.caption`.

Slack `type=url_verification` returns the challenge.

`GET` with `hub.mode=subscribe` answers Meta's verify step. `hub.verify_token` must be the secret, the last part of the hook URL. A wrong token is 403 and the challenge is not echoed.

## Rules

Kinds: `fact`, `limit`, `step`, `handoff`, `tone`, `price`, `hours`. Anything else is stored as `fact`. Shorter than 4 characters is rejected. Status is `draft`, `live`, or `shelved`.

## Keys

The full key is shown once. The database stores a hash. Provider and mailbox secrets are stored as they are. The machine is the lock.
