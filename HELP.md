# How to use Modelbrief

Eight steps. You can stop after any of them. Customers hear nothing from a thing until you release it.

This is the brief you keep for a model you already have. You type what a customer would ask, you read the answer, and you correct it. When you release, the program you already run can send that sentence. The model weights are not changed. The next question starts again from the release you last sent.

Install is in the project README. The same pages are on the desk, under **How to use this**.

## 1. Pick a password

Open the desk. The first page asks for a password. There is one owner. Pick one you will remember.

The next visit is the same page, with Sign in instead of Create.

## 2. Pick the thing you already run

The first screen is a list of tools you already use. The site, WhatsApp, Facebook, the phone, the shop, and the rest.

1. Click **Start this** on the one you already run.
2. Or type your own name, such as Hotel reception, and press **Start**.

The teaching page opens. Nothing is connected. Nothing is released. A name you typed yourself gets the general marks: Right, Wrong, a fact, hours, a price, don't say this, a person, stock, and the calendar.

![The first screen. A name field, then the site, the messengers, the shop, and the rest.](shots/home.png)

What you do: click a card, or type a name and press Start.

What happens: the teaching page opens. Customers hear nothing yet.

## 3. Connect the model

The button is at the bottom of the left list, above Sign out. It says **No model** until you save one. Click it.

1. If you already pay a company, pick OpenAI, Groq, OpenRouter, or Anthropic. Paste the base URL, the model id, and the key. Press **Save model**.
2. If the model is on this machine, pick **Ollama on this machine**, or **Other**. The base URL is usually `http://127.0.0.1:11434/v1`. Leave the key empty if that server does not ask for one. Press **Save model**.
3. The button should then say **Connected**. Press **Close**.

The key, if there is one, stays on this server. You can ask a question as soon as the model is connected, even when every line is still off.

## 4. Ask any question

1. Type the message a customer would send.
2. Press **Send**.
3. Read the sentence under the question. Ask another one if you want. A room on Friday, then breakfast, then a late checkout.

The model answers from the lines and files that are on. If none are on, it still answers. A practice question does not call your stock or your calendar.

![Hotel reception. A Friday room question and a breakfast question, both answered.](shots/hotel.png)

What you do: type, press Send, read the sentence.

What happens: both answers land in the thread. Nothing has been released.

## 5. Mark the answer, then write the sentence

The marks sit under the latest answer. They say what should happen next time. They are not a grade.

- **Right.** The sentence is one you would send. It is kept for the check. Right stays off when the model sent no sentence.
- **Wrong.** Write what it should have said. Press **Save this correction**.
- **A fact, Hours, A price, Don't say this**, or a mark that belongs to this thing. The box opens. Rewrite it so it is the sentence you will stand behind. Press **Save this correction**.
- **A person takes it.** Write what the customer reads while a person handles it.
- **Look up stock** or **Look up the calendar.** A real message, after you release, can ask a program you already run. Practice does not call that address.

If the answer box is empty, do not look for Right. Pick Wrong, or A person takes it, and write the sentence the customer should have read.

The next practice answer can use the line you saved. Customers still hear the last release until you press **Release to customers**.

![Hours marked on the breakfast answer. The sentence now says breakfast is included, served from 7 to 10.](shots/hotel-fix.png)

What you do: pick Hours, rewrite the sentence, press Save this correction.

What happens: the line is saved on this thing. Ask again if you want to see the next practice answer use it. Customers still hear the previous release.

## 6. The marks follow the thing

A shop gets product, order, return, shipping, price, stock, refund, and hours. Facebook gets the reply, a photo, a complaint, hours, and a price. The other tools have their own set.

If the model's sentence is already the one you would send, press **Right**. Open a mark only when you need to write or change the line. The box is that line. Edit it, then press **Save this correction**.

![The shop. A coat return question, the model's sentence, and A return open so the line can be edited.](shots/shop.png)

What you do: pick the mark that fits, replace the text with the rule you will stand behind, press Save this correction.

What happens: the line is saved for the shop. It is not what customers hear until you release.

## 7. Add a fact or a file

On the same page, under **What you already know**.

1. Type a sentence you would say out loud, such as "We open at 9 and close at 6." Press **Add this fact**.
2. Drop several files at once, or press **Choose files**. A pdf, a spreadsheet, a page, and a note can go in together. Each one is read by what is inside it.
3. Paste an old chat under **Paste a chat or a page**.

An included file is searched for the next practice answer. A pasted chat keeps every question and the reply, with the turns that led up to it. A later question can use the ones that match. If the same reply shows up twice, it can become a draft line. That line stays off until you turn it on.

![A hotel chat file kept as 500 examples. Two repeated lines stay off.](shots/chat-kept.png)

What you do: drop the export, or paste it. Leave the repeated lines off unless you would say them every time.

What happens: the questions stay on this thing. A later question can use the closest old answers. Customers still hear the last release.

![A Friday room question answered with 120 a night, the price from the uploaded chat.](shots/chat-answer.png)

What you do: ask a question that looks like one in the chat.

What happens: the sentence comes back from that chat. The label above it is the model's own guess. You still mark the answer.

## 8. Release, then let your program send it

**Run the check** uses questions you marked, including ones the model does not get to copy from. The number does not release anything.

**Release to customers** is the step that changes what a real caller hears. Until you press it, a caller gets nothing from this thing. After you press it, callers keep that version until you release again. Restore puts the previous release back.

Two hour lines with different numbers block a release. Ordinary lines cannot be released without a connected model.

The column on the right, **Connect**, belongs only to this thing. Pick where messages come in. Copy the address when you want live messages to pass through. Teaching stays on the left. Nothing leaves until you release.

This desk does not replace WhatsApp, Facebook, the shop, or the booking page. Those stay yours. They already receive the customer, and they send the reply.

One install covers every thing. The shop and Facebook are two filters. From the program you already have, on this same machine:

```
POST /v1/handle
Authorization: Bearer <the key from the desk>

{"text": "Can I return this coat?", "filter": "The shop"}
```

The response has `text`. Your program sends that text. The address is on this machine only, on a high port. Ports 80 and 443 stay with the site.

## What it does not do

- It does not fine-tune the model. Each answer starts again from the last release, plus the lines and files in front of it.
- It does not host a chat page for your customers.
- A practice question does not call your stock or calendar. After you release, a real message can, if you saved that address.
- Shared PHP hosting that cannot keep a process running cannot hold it. The model key would also be in the wrong place there.
