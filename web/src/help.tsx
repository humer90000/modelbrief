const SHOTS = {
  home: "/help/home.png",
  hotel: "/help/hotel.png",
  fix: "/help/hotel-fix.png",
  shop: "/help/shop.png",
  kept: "/help/chat-kept.png",
  answer: "/help/chat-answer.png",
}

export function Help({ onBack }: { onBack: () => void }) {
  return (
    <>
      <header className="top">
        <div>
          <h1>How to use this</h1>
          <p className="muted">
            Eight steps. You can stop after any of them. Customers hear nothing from a thing until you release it.
          </p>
        </div>
        <button className="btn ghost" type="button" onClick={onBack}>Back</button>
      </header>
      <article className="help">
        <p>
          This is the brief you keep for a model you already have. You type what a customer would ask, you read the answer, and you correct it.
          When you release, the program you already run can send that sentence. The model weights are not changed. The next question starts again from the release you last sent.
        </p>

        <section>
          <h2>1. Pick a password</h2>
          <p>Open the desk. The first page asks for a password. There is one owner. Pick one you will remember.</p>
          <p>The next visit is the same page, with Sign in instead of Create.</p>
        </section>

        <section>
          <h2>2. Pick the thing you already run</h2>
          <p>The first screen is a list of tools you already use. The site, WhatsApp, Facebook, the phone, the shop, and the rest.</p>
          <ol>
            <li>Click <b>Start this</b> on the one you already run.</li>
            <li>Or type your own name, such as Hotel reception, and press <b>Start</b>.</li>
          </ol>
          <p>The teaching page opens. Nothing is connected. Nothing is released. A name you typed yourself gets the general marks: Right, Wrong, a fact, hours, a price, don't say this, a person, stock, and the calendar.</p>
          <figure>
            <img src={SHOTS.home} alt="The first screen. A name field, then the site, the messengers, the shop, and the rest." />
            <figcaption>What should it learn to answer. Click a card, or type a name and press Start.</figcaption>
          </figure>
        </section>

        <section>
          <h2>3. Connect the model</h2>
          <p>The button is at the bottom of the left list, above Sign out. It says <b>No model</b> until you save one. Click it.</p>
          <ol>
            <li>If you already pay a company, pick OpenAI, Groq, OpenRouter, or Anthropic. Paste the base URL, the model id, and the key. Press <b>Save model</b>.</li>
            <li>If the model is on this machine, pick <b>Ollama on this machine</b>, or <b>Other</b>. The base URL is usually <code>http://127.0.0.1:11434/v1</code>. Leave the key empty if that server does not ask for one. Press <b>Save model</b>.</li>
            <li>The button should then say <b>Connected</b>. Press <b>Close</b>.</li>
          </ol>
          <p>The key, if there is one, stays on this server. You can ask a question as soon as the model is connected, even when every line is still off.</p>
        </section>

        <section>
          <h2>4. Ask any question</h2>
          <ol>
            <li>Type the message a customer would send.</li>
            <li>Press <b>Send</b>.</li>
            <li>Read the sentence under the question. Ask another one if you want. A room on Friday, then breakfast, then a late checkout.</li>
          </ol>
          <p>The model answers from the lines and files that are on. If none are on, it still answers. A practice question does not call your stock or your calendar.</p>
          <figure>
            <img src={SHOTS.hotel} alt="Hotel reception. A Friday room question and a breakfast question, both answered." />
            <figcaption>Hotel reception. Two questions, two answers, in the same thread.</figcaption>
          </figure>
        </section>

        <section>
          <h2>5. Mark the answer, then write the sentence</h2>
          <p>The marks sit under the latest answer. They say what should happen next time. They are not a grade.</p>
          <ul>
            <li><b>Right.</b> The sentence is one you would send. It is kept for the check. Right stays off when the model sent no sentence.</li>
            <li><b>Wrong.</b> Write what it should have said. Press <b>Save this correction</b>.</li>
            <li><b>A fact, Hours, A price, Don't say this</b>, or a mark that belongs to this thing. The box opens. Rewrite it so it is the sentence you will stand behind. Press <b>Save this correction</b>.</li>
            <li><b>A person takes it.</b> Write what the customer reads while a person handles it.</li>
            <li><b>Look up stock</b> or <b>Look up the calendar.</b> A real message, after you release, can ask a program you already run. Practice does not call that address.</li>
          </ul>
          <p>If the answer box is empty, do not look for Right. Pick Wrong, or A person takes it, and write the sentence the customer should have read.</p>
          <p>The next practice answer can use the line you saved. Customers still hear the last release until you press <b>Release to customers</b>.</p>
          <figure>
            <img src={SHOTS.fix} alt="Hours marked on the breakfast answer. The sentence now says breakfast is included, served from 7 to 10." />
            <figcaption>The model said breakfast is served from 7 to 10, and never said it is included. Hours is marked, and the sentence is rewritten before it is saved.</figcaption>
          </figure>
        </section>

        <section>
          <h2>6. The marks follow the thing</h2>
          <p>A shop gets product, order, return, shipping, price, stock, refund, and hours. Facebook gets the reply, a photo, a complaint, hours, and a price. The other tools have their own set.</p>
          <p>If the model's sentence is already the one you would send, press <b>Right</b>. Open a mark only when you need to write or change the line. The box is that line. Edit it, then press <b>Save this correction</b>.</p>
          <figure>
            <img src={SHOTS.shop} alt="The shop. A coat return question, the model's sentence, and A return open so the line can be edited." />
            <figcaption>The shop. The question is a coat returned after 12 days. A return opened the box. Replace the text with the rule you will stand behind, then save it.</figcaption>
          </figure>
        </section>

        <section>
          <h2>7. Add a fact or a file</h2>
          <p>On the same page, under <b>What you already know</b>.</p>
          <ol>
            <li>Type a sentence you would say out loud, such as "We open at 9 and close at 6." Press <b>Add this fact</b>.</li>
            <li>Drop several files at once, or press <b>Choose files</b>. A pdf, a spreadsheet, a page, and a note can go in together. Each one is read by what is inside it.</li>
            <li>Paste an old chat under <b>Paste a chat or a page</b>.</li>
          </ol>
          <p>An included file is searched for the next practice answer. A pasted chat keeps every question and the reply, with the turns that led up to it. A later question can use the ones that match. If the same reply shows up twice, it can become a draft line. That line stays off until you turn it on.</p>
          <figure>
            <img src={SHOTS.kept} alt="A hotel chat file kept as 500 examples. Two repeated lines stay off." />
            <figcaption>A WhatsApp export of 500 questions was read as Harbor Desk. The examples stay. The two lines that were said twice stay off until you turn them on.</figcaption>
          </figure>
          <figure>
            <img src={SHOTS.answer} alt="A Friday room question answered with 120 a night, the price from the uploaded chat." />
            <figcaption>Asked again, a double room on Friday came back as 120 a night, the price written in that chat. The label above the sentence is the model's own guess. You still mark it.</figcaption>
          </figure>
        </section>

        <section>
          <h2>8. Release, then let your program send it</h2>
          <p><b>Run the check</b> uses questions you marked, including ones the model does not get to copy from. The number does not release anything.</p>
          <p><b>Release to customers</b> is the step that changes what a real caller hears. Until you press it, a caller gets nothing from this thing. After you press it, callers keep that version until you release again. Restore puts the previous release back.</p>
          <p>Two hour lines with different numbers block a release. Ordinary lines cannot be released without a connected model.</p>
          <p>The column on the right, <b>Connect</b>, belongs only to this thing. Pick where messages come in. Copy the address when you want live messages to pass through. Teaching stays on the left. Nothing leaves until you release.</p>
          <p>This desk does not replace WhatsApp, Facebook, the shop, or the booking page. Those stay yours. They already receive the customer, and they send the reply.</p>
          <p>One install covers every thing. The shop and Facebook are two filters. From the program you already have, on this same machine:</p>
          <pre>{`POST /v1/handle
Authorization: Bearer <the key from the desk>

{"text": "Can I return this coat?", "filter": "The shop"}`}</pre>
          <p>The response has <code>text</code>. Your program sends that text. The address is on this machine only, on a high port. Ports 80 and 443 stay with the site.</p>
        </section>

        <section>
          <h2>What it does not do</h2>
          <ul>
            <li>It does not fine-tune the model. Each answer starts again from the last release, plus the lines and files in front of it.</li>
            <li>It does not host a chat page for your customers.</li>
            <li>A practice question does not call your stock or calendar. After you release, a real message can, if you saved that address.</li>
            <li>Shared PHP hosting that cannot keep a process running cannot hold it. The model key would also be in the wrong place there.</li>
          </ul>
        </section>
      </article>
    </>
  )
}
