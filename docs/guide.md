# What people actually teach

The desk does not fine-tune weights. You store the rules, you show a few real situations, and the model you already pay reads them when a message comes in. Publish freezes a version. Callers keep that version until you publish again.

The jobs under Jobs are the ones that show up again and again. Loading one writes drafts. Nothing is published until you say so.

## How the teaching goes

Four moves, in whatever order you have the material.

1. Drop a file the business already has. A policy, a menu, a csv of prices, a saved thread, a page, a mailbox export.
2. Write the sentence you would stand behind, or draft sentences from the file and delete the bad ones. Kinds: fact, limit, step, handoff, tone, price, hours.
3. Save the real message and the outcome you wanted. Leave "count this in the check" on for the ones that make the number. Turn it off for examples you are willing to show the model.
4. Run the check. Mark a case ok or bad. A bad mark sticks until the next check. If the number stalls, change the rule or the outcome.

## Who, and what is worth teaching

Shop. Return window, where you ship, one shipping figure, which refunds you will not promise. Stock, tracking, and a refund over the line stay with a person.

Cafe or kitchen. Hours, one price you are willing to say, a table needs a name and a time. Allergy and ingredient questions go to a person. Guessing there is how someone gets hurt.

Appointment desk. Salon, clinic front, garage bay. Hours and what a booking must include. Not medical, dental, or legal advice.

Call-out trade. Where you will drive, the call-out figure, and that a leak or a spark is not a chat. The price of the job comes after a look.

Creator. When you publish, and a short human tone. Rates, sponsorship, addresses, and account access stay with the person.

Rooms. Quiet hours and what a repair report must include. Rent, deposits, and eviction are a person. Do not play lawyer.

Tutor. Lesson times and the name of this week's sheet. Explain the idea. Do not write the assignment. Missed payments go to a person.

Solo practice. Day rate, when half is due, how many revisions. Rush dates and work outside the written scope go back to the person.

Front office. School, club, town counter. Hours and where a form goes. Do not say whether an application will pass.

Personal inbox. Where a parcel can be left, and a short tone. Bills, strange links, the address, and the calendar stay with the person.

A strategy audit, a diagnosis, a legal opinion, and "is this in stock right now" are not jobs for this desk. Those need a person who can see the live system.

## Where it arrives

Pick the app the messages already come from. The desk gives one address. Paste that address into WhatsApp, the site, Slack, or the phone hook. You do not write a request. A program you wrote yourself can still call `POST /v1/handle` with a key. That block stays folded on the same page.

Messengers and the rest are channels.

- Telegram. Bot token, then register. A caption on a photo counts.
- Slack. Event subscription. The url check is answered.
- WhatsApp Cloud API. The text sits at `entry.0.changes.0.value.messages.0.text.body`. The verify token is the last part of the hook URL. A Twilio form uses the field `Body` instead.
- Instagram and Facebook Messenger. `entry.0.messaging.0.message.text`, same verify step. Comments are often a different payload. Change the path if the text is not there.
- SMS. A form, field `Body`.
- Email. IMAP, unread mail. Tick send the reply and set the SMTP host when the answer should go back to the sender. A reply URL can still forward `{text, action, version, channel_id}`.

WhatsApp, Instagram, Facebook, Slack, and SMS send the reply only when you tick send the reply and put the token they already gave you. Leave it off and the desk only reads.

A page you name is read, and the same site's links on that page, up to a handful. A picture or a voice note is read by the model you connected. A YouTube or TikTok link keeps the title, the description, and the comments that are in the page. A file you drop is on for the next practice answer. Callers hear it after you release.

## The tool is already there

The first screen asks what it should learn to answer. Name it, drop the chats and files, ask a customer question, and mark the answer right, wrong, a fact, hours, a price, a lookup, or a person. A correction is on for the next practice answer. Customers still hear the last release until you release. Send the previous release back if the new set is wrong.

Jobs starts from what you already run: the site, WhatsApp, Telegram, Instagram, Facebook, the phone, a voice assistant, the inbox, the shop, delivery, classes, the cafe, a call-out, the booking page, the reviews, the files, or a program you already have. Teach writes the lines off. Use one line when you want it. Publish is what a caller gets. The tool is not connected. A voice assistant still receives words as text and speaks the reply itself. This desk does not place the call.

A review pack is for replies you already post in public. It does not log into Google or Facebook. You paste the review.

The bar at the top is the filter. Main is the pile a caller gets when they do not name one. Add Clinic or Shop when those should not share rules. Each one has its own check and its own published version.

A gate is a rule with words. If the message contains one of those words, the model never sees it. The caller gets the rule sentence, and `rule` says which line it was. Refund, allergy, dental, and a bad review start out that way. You can turn the gate off, or add your own words.

A saved WhatsApp chat, or a paste with two names, can be read as a chat under Sources. That writes cases, and a draft rule when the same reply shows up twice. It does not connect WhatsApp.

Compare, on Today, shows the published answer and the live one on the same hidden cases. Publish when you prefer the live column.

## If it is not there yet

Today can offer an address for later: a chatbot hook, a phone hook, a file, customer lines, sales lines, or an API an agent can call. Each line is optional. Skip it. Teaching does not need it. A chat button only adds the hook: site, Telegram, or WhatsApp.

A backend key already counts as a way in, so the chatbot line stays quiet. A hook that is saved and turned off is left alone. The desk does not require it.

## Make one if you do not have it

Create, on a job, writes the drafts. It does not publish.

Customer service and a sales desk are drafts plus the cases. The sales one stops before payment. Your site calls `/v1/handle`.

A document desk answers from the files you dropped. The reply includes `sources`, the file name and a short excerpt. If the notes do not say it, the rule is to hand off.

Inbound calls get a Phone call channel. The hook reads `SpeechResult`. A booking needs a name and a time. `book` means the time is reserved and the text says when.

Connect saves the webhook you already have for Google Calendar, stock, Google Sheets, n8n, Zapier, or Make. The desk posts to that address. It does not sign into Google. Attaching it does not change what customers hear. Use for the next release, then send the lines that are on. Practice does not call the webhook. A correction from a real message stays a draft. A workflow agent calls a tool you saved: your API, or an n8n webhook. The model picks the name, not the address. Three calls, then a person. A redirect is refused, and a link-local host is not saved. Put the URL under Tools. n8n can also be the caller, the same POST as any other backend. The loop lives here. You do not add another agent framework to this box.

## What the caller receives

`action` is one of `reply`, `ask`, `handoff`, `refuse`, `quote`, `book`.

- reply: you can answer from the rules.
- ask: one detail is missing.
- handoff: a person takes it.
- refuse: the rules say no.
- quote: the text is a figure that was written down. If the number was not in the rules, this action is a lie and the check should fail.
- book: a time is reserved, and the text says when.

`text` is what to show. `version` is the published pack for the filter they named, or Main. `rule` is which line the answer came from. An empty handoff is filled with the channel note only on the way out to Telegram or the reply URL. The API itself still returns the empty text.

Send `filter` when the site already knows this message belongs to the clinic and not the shop. A hook can pin the same name under Channels, in the filter field. Empty stays on Main.
