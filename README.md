# Modelbrief

This project is in development and testing. It is not a finished release. The install package is in this repository. There is no prebuilt image to pull yet. The script builds one image on the server.

Modelbrief is the brief you keep for a model you already have. That can be one you pay for, or one running on this machine. A shop, a cafe, a clinic desk, or a one-person delivery run puts in the price list, the return rule, and old chats. The model answers with that in front of it. The website, WhatsApp, Facebook, Instagram, Telegram, email, or the booking program you already run keeps sending the message. Modelbrief decides the sentence.

It does not fine-tune the model. The weights stay as they were. The next question starts again from the release you last sent.

People look for this when they want a small business to answer from its own documents: a return policy, a price, opening hours, a booking rule, a delivery area.

The walk-through, with each step and the screens, is in [How to use it](HELP.md).

## A coat, twelve days later

A customer writes: "Can I return this coat? I bought it 12 days ago."

The model answers from the shop lines: "Returns are accepted within 30 days if the item is unused."

You mark that answer. Right keeps it for the check. A return, a price, hours, shipping, or a refund becomes a line you can edit. Customers keep hearing the last release until you press Release.

![The shop. A return question, the model's sentence, and the marks under it.](shots/shop.png)

The first screen is the thing you already run. Messages on one side. The work on the other.

![What should it learn to answer. The site, the messengers, the shop, delivery, and the rest.](shots/home.png)

## Any question, then a correction

You can ask anything a customer might send. The model's answer shows in the thread. If the sentence is short, wrong, or missing a fact, you mark it and write the line you would actually send. The next practice answer can use that line. Customers still hear the last release until you press Release.

A hotel desk is the same page as the shop. The name is just "Hotel reception". A guest asks for a double room on Friday, then asks whether breakfast is included. The model answers both. Breakfast comes back as "served from 7 to 10" and never says it is included, so you mark Hours and rewrite it.

![Hotel reception. A room question and a breakfast question, both answered in the thread.](shots/hotel.png)

![Hours marked on the breakfast answer, with the sentence rewritten before it is saved.](shots/hotel-fix.png)

## What you can do

- Teach one thing at a time. The site, WhatsApp, Telegram, Instagram, Facebook, the phone, a voice assistant, email, the shop, delivery, classes, a cafe, a call-out, booking, reviews, your files, or a program you already run.
- Ask what a customer would ask. Mark the answer.
- Drop a price list, a policy PDF, a saved chat, or a page you already published. The next practice answer can use the parts that match the question.
- Connect a model you already have. A paid one: OpenAI, Groq, OpenRouter, Anthropic. Or a local one on this machine: Ollama, or any server that speaks the OpenAI chat API, including a GGUF you already run. The key, if there is one, stays on this server. A local model needs no key.
- Release a version when you would let a new hire say it. Callers keep the previous version until then.
- Restore the previous release.
- From the program you already have, call this server on localhost. It returns the sentence. Your program sends that sentence on WhatsApp, Facebook, the site, or wherever it already sends.

A shop question and a Facebook question are two filters on the same desk. You do not install it twice. The Facebook program calls the Facebook filter. The shop calls the shop filter.

## What it does not do

- It does not train or fine-tune weights. "Teach" here means rules, files, and your marks, put in front of the model on each answer.
- It does not replace WhatsApp, Facebook, Instagram, the shop, or the booking page. Those stay yours. They send the sentence.
- It does not host a public chat page for your customers.
- It does not take port 80 or 443. Those stay with the site. The desk listens on this machine only.
- A practice question does not call your stock or calendar address. After you release, a real customer message can, if you saved that address.
- Shared PHP hosting that cannot keep a process running cannot hold it. The model key would also be in the wrong place there.

## What you need

A machine you control. The same one that already runs the site, or the program that talks to customers. Shared PHP hosting that cannot keep a process running cannot hold it.

Docker, with Compose. That is the only program you install on the server. The build uses Node to make the screen, then leaves Node out of the image. The running desk is Python. You do not install Python or Node yourself.

A model you already have. A paid one needs its key. A local one, such as Ollama, does not. The script does not ask for the key and does not set the desk password.

## Install

On the server:

```
git clone https://github.com/humer90000/modelbrief.git
cd modelbrief
sh install.sh
```

The script checks for Docker, picks a free high port starting at 18480, writes `.env`, and builds the image. It asks one question. Press Enter and the desk stays on this machine. Or type a name such as `train.shop.com`.

It does not set the password, the model key, or the program that already answers customers. If nginx or Caddy is installed and you typed a name, it writes `desk.proxy.conf` and does not install that snippet. Copy it into the site file you already have, then reload that server yourself. Ports 80 and 443 stay with it.

Open `http://127.0.0.1:<port>` on the server, or through a tunnel. The script prints the port. The first page asks for a password.

The same build without the script:

```
PORT=18480
APP_SECRET=a long random string
```

Save those two lines as `.env`, then:

```
docker compose up -d --build
```

Compose publishes only `127.0.0.1`. Port 8080 is inside the image. SQLite keeps the rules in a Docker volume. This package does not start Postgres.

Your existing program, on this same machine, calls:

```
POST /v1/handle
Authorization: Bearer <the key from the desk>

{"text": "Can I return this coat?", "filter": "The shop"}
```

The response has `text`. Your program sends that text. It does not call the model itself anymore.

Teaching from home is a name such as `train.example.com` on the web server you already use. That name forwards to the local port. The port stays closed on the public internet. Without that name, you open the desk on the server, or through a tunnel.

## Set up

1. Open the desk. Pick a password you will remember. One owner. A reader can have a separate password later, and cannot release.
2. The model button is at the bottom of the side list. For a paid model, paste the base URL, the model id, and the key. For a local model, pick Ollama or Other and point the base URL at the server on this machine, usually `http://127.0.0.1:11434/v1`. Leave the key empty if that server does not ask for one.
3. Pick the thing you already run.
4. Starter lines come in off. Turn on the ones you would say out loud.

Until you release, a caller gets nothing from that thing. Drafts stay on the desk.

## Teach

Type any message a customer would send. A coat return, a room on Friday, breakfast, a late checkout. The answer lands in the thread, and you correct the one that is off. The marks depend on the thing. A shop gets product, order, return, shipping, price, stock, refund, and hours. Facebook gets the reply, a photo, a complaint, hours, and a price. The other instruments have their own set.

- Right. The sentence was good. The check keeps this one.
- Wrong, a fact, hours, a price, or a mark that matches the instrument. You write the sentence. The next practice answer can use that line. Customers hear it after Release.
- A person takes it. You write what the customer reads while a person handles it.
- Look up stock, or the calendar, when the answer has to ask a program you already run.

Drop a file on the same page, or paste an old chat. An included file is searched for the next answer. A pasted chat feeds the check. A repeated reply can become a draft line, and that line stays off until you turn it on.

Run the check when you want a number. It uses questions you marked, including ones the model does not get to copy from. Release when the number is one you would stand behind.

## What it is built with

Python 3.12. FastAPI and Uvicorn serve the desk. SQLAlchemy stores the rules in SQLite. httpx calls the model you connected. pypdf and python-docx read the files you drop. The screen is React and TypeScript, built with Vite, then served by the same process. Docker builds that into one image. Node is used only during the build.

The Python libraries are in `requirements.txt`. The screen's libraries are in `web/package.json`. `requirements-dev.txt` adds pytest, and that is only for the tests in this repository.

## Later

A published image, so the script can pull it instead of building on the server. That image would still listen on this machine only, and it would still not fine-tune a model or replace the tool that talks to the customer.
