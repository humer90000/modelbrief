# Modelbrief

This project is in development and testing. It is not a finished release. The install package is in this repository. There is no prebuilt image to pull yet. The script builds one image on the server.

Modelbrief is the brief you keep for a model you already have. That can be one you pay for, or one running on this machine. A shop, a cafe, a clinic desk, or a one-person delivery run puts in the price list, the return rule, and old chats. The model answers with that in front of it. The website, WhatsApp, Facebook, Instagram, Telegram, email, or the booking program you already run keeps sending the message. Modelbrief decides the sentence.

It does not fine-tune the model. The weights stay as they were. The next question starts again from the release you last sent.

People look for this when they want a small business to answer from its own documents: a return policy, a price, opening hours, a booking rule, a delivery area. It is also handy for a chatbot that answers questions from those documents: a PDF, a guide, a policy, docx, txt, eml, or json. The answer is taken from the parts that match the question.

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
- Drop a price list, a guide, a policy, or a saved chat. A PDF, docx, txt, eml, or json is read from what is inside the file. The next practice answer uses the parts that match the question.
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

## Install

On the server you install two programs: Git and Docker. Git only downloads this repository. Docker builds the desk and keeps it running. Python, Node, and the libraries listed below are fetched during that build. Do not install them with apt, and do not install Postgres.

The machine has to be one you control, with a couple of gigabytes free for the first build. Shared PHP hosting that cannot keep a process running cannot hold it.

A model you already have comes later, from the desk, not from this script. A paid one needs its key. A local one, such as Ollama, does not.

### 1. Check what is already there

```
git --version
docker --version
docker compose version
```

Each line should print a version. If a line says the command is not found, install that piece in the step below, then run the three lines again.

### 2. Git, if the first line failed

Ubuntu or Debian:

```
sudo apt-get update
sudo apt-get install -y git
```

On another system, install Git the way that system usually does, then come back to step 1.

### 3. Docker, if `docker` or `docker compose` failed

Ubuntu. This is Docker Engine from Docker's own repository, and it includes the Compose plugin. The `docker.io` package in Ubuntu is a different build. Use these commands instead.

```
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
```

On Debian the same commands work after you change `linux/ubuntu` to `linux/debian` in both the `curl` line and the `echo` line.

Log out and back in so the group change applies. Until then the next commands need `sudo`. Run step 1 again. Both Docker lines should print a version.

If the system is not Ubuntu or Debian, install Docker Engine and the Compose plugin from Docker's instructions for that system. Then run step 1 again. `docker compose version` has to work. A standalone `docker-compose` binary is not what the script calls.

### 4. Compose only, if Docker itself already works

```
sudo apt-get update
sudo apt-get install -y docker-compose-plugin
```

If apt says the package does not exist, the engine on the machine is not the one from the previous step. Do step 3.

### 5. Start the desk

```
git clone https://github.com/humer90000/modelbrief.git
cd modelbrief
sh install.sh
```

The script checks Docker, picks a free high port starting at 18480, writes `.env`, and builds one image. It asks one question. Press Enter and the desk stays on this machine. Or type a name such as `train.shop.com`.

It does not set the password, the model key, or the program that already answers customers. If nginx or Caddy is installed and you typed a name, it writes `desk.proxy.conf` and does not install that snippet. Copy it into the site file you already have, then reload that server yourself. Ports 80 and 443 stay with the site.

Open `http://127.0.0.1:<port>` on the server, or through a tunnel. The script prints the port. The first page asks for a password.

The same build without the script. Save these two lines as `.env` in this folder. `APP_SECRET` is a long random string you make up once and then leave alone.

```
PORT=18480
APP_SECRET=a long random string
```

Then:

```
docker compose up -d --build
```

Compose publishes only `127.0.0.1`. Port 8080 exists inside the image. SQLite keeps the rules in a Docker volume. A reboot does not empty that volume. `docker compose down -v` does.

### Dependencies the image brings

You do not install this list. The first `docker compose` build does.

- Python 3.12. FastAPI and Uvicorn serve the desk. SQLAlchemy stores the rules in a SQLite file. httpx calls the model you connect. python-multipart takes uploads. pypdf and python-docx read the files you drop. psycopg is installed because the code can also speak Postgres. This package does not start Postgres.
- Node 22, only while the image is built. The screen is React 19 and TypeScript, built with Vite. Node is not in the finished image.
- The pinned lines are `requirements.txt` and `web/package.json`. `requirements-dev.txt` adds pytest, and that is only for the tests in this repository.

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

Drop a file on the same page, or paste an old chat. An included file is searched for the next answer. A pasted chat keeps every question and the reply, with the turns that led up to it, and a later question can use the ones that match. A repeated reply can become a draft line, and that line stays off until you turn it on.

Run the check when you want a number. It uses questions you marked, including ones the model does not get to copy from. Release when the number is one you would stand behind.

## Later

A published image, so the script can pull it instead of building on the server. That image would still listen on this machine only, and it would still not fine-tune a model or replace the tool that talks to the customer.
