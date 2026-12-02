# Changes

## 30 Nov 2026, night, simpler screen

The first screen is now the teaching path: what you already run, the lines, a sentence to try, a real example, then the check. The classic desk is one button away, and the classic desk can come back. `POST /api/try` answers from the lines that are on, without publishing. A gate still skips the model.

## 30 Nov 2026, night, filters

A gate stops the model when the incoming words match. The caller gets the rule sentence and which rule it was. Refund, allergy, dental, and a bad review are gates on those jobs. Other rules still go to the model.

More than one filter can sit on the desk. Main is what a caller gets when they do not name one. A named filter has its own rules, cases, check, and published version. The request sends `filter`, or a hook can pin a name.

A WhatsApp export or a two-name transcript can be read as a chat. That writes cases and, when you said the same line twice, a draft rule. Nothing is connected.

Compare shows the published answer and the live one on the same hidden cases. Publishing stays a choice.

## 30 Nov 2026, night, teach

Jobs starts from a tool you already run. Teach writes drafts and does not connect the site, the messenger, the phone, or the program. Reviews you already get are a pack: a calm thank-you, and a bad review goes to a person. The public reply does not promise money. Today’s address lines stay optional, for later.

## 30 Nov 2026, night

The lines on Today are optional. A missing chatbot, phone hook, file, or URL is an offer you can skip. It is not a check, and it does not block the desk. A saved hook that is turned off is left alone.

## 30 Nov 2026, evening

Today says what is missing. A chatbot, a phone hook, a document desk, customer service, a sales desk, or a workflow agent is offered there when that piece is not on the desk. Set up writes the same drafts Create does, and a hook when messages need one. Not now hides that one line. A hook that is saved but turned off is a separate line, with Turn it on. A backend key already counts as a way in, so the chatbot line stays quiet.

A case now needs an outcome. One made from a call says so, and opens on Cases. Doing it twice does not add a second copy. An empty call cannot become a case.

The check counts a one-digit hour. "9" has to show up as 9, not inside 19 or 90. "I cannot" is no longer a handoff. A handoff has to name a person. A file over 15mb is refused while it is still being read. Mail fetch no longer sits on an open read.

## 30 Nov 2026, later

Create. A job can now make the missing piece: drafts, and a channel when the messages need a hook. Customer service, sales, a document desk, inbound calls, and a workflow agent are jobs.

Tools. The owner saves an API or an n8n webhook. The model may call it by name, up to three times, then a person takes over. The host is the saved one. Redirects and link-local addresses are refused.

Answers from files include `sources`. A reserved time is the action `book`. Phone hooks read `SpeechResult`.

## 30 Nov 2026

Jobs. Ten starter desks: shop, kitchen, appointment desk, call-out trade, creator, rooms, tutor, solo practice, front office, personal inbox. Loading writes drafts and cases. A second load does not duplicate them. The screen is under Jobs, and an empty Today points there.

Actions. `refuse` for a no, `quote` for a figure that has to come from the rules. The older three, `reply`, `ask`, and `handoff`, still work. A model that writes a lecture instead of JSON is still scored as a reply.

Rule kinds. `tone`, `price`, and `hours` sit next to fact, limit, step, and handoff. Draft-from-a-file asks for those kinds too.

Files. csv, tsv, and json are read as rows. A formula-looking cell is stored as text. You can open a source and read what was kept. An empty file is rejected.

Channels. WhatsApp Cloud, Instagram, Facebook, and SMS have their usual paths, including a caption fallback. A form body works for Twilio-style SMS. Meta's verify request is answered when the token matches the hook secret.

Docs. This file, `guide.md` for who teaches what, `contract.md` for the calls.
