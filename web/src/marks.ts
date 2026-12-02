export type Fix = {
  id: string
  label: string
  hint: string
  save: string
  seed: string
}

const NAMES: Record<string, string> = {
  site: "the website",
  whatsapp: "WhatsApp",
  telegram: "Telegram",
  instagram: "Instagram",
  facebook: "Facebook",
  phone: "the phone",
  assistant: "the voice assistant",
  mail: "email",
  shop: "the shop",
  delivery: "delivery",
  classes: "classes",
  cafe: "the cafe",
  trade: "the call-out",
  booking: "booking",
  reviews: "reviews",
  papers: "your files",
  program: "your program",
}

function mark(id: string, label: string, hint: string, save: string, seed = ""): Fix {
  return { id, label, hint, save, seed }
}

function head(): Fix[] {
  return [
    mark("right", "Right", "", "right"),
    mark("wrong", "Wrong", "What should it have said?", "wrong"),
  ]
}

function person(): Fix {
  return mark("handoff", "A person takes it", "What the customer hears while a person takes it", "handoff", "A person takes this.")
}

const COMMON: Fix[] = [
  ...head(),
  mark("fact", "A fact", "The fact, in one sentence", "fact"),
  mark("hours", "Hours", "The hours you will stand behind", "hours"),
  mark("price", "A price", "The price you will say", "price"),
  mark("limit", "Don't say this", "What it must not say", "limit"),
  person(),
  mark("stock", "Look up stock", "", "stock"),
  mark("calendar", "Look up the calendar", "", "calendar"),
]

const SETS: Record<string, Fix[]> = {
  site: [
    ...head(),
    mark("page", "The page", "A fact the page already states", "fact"),
    mark("hours", "Hours", "The hours on the page", "hours"),
    mark("price", "A price", "The price the page already shows", "price"),
    mark("form", "The form", "What the form must include", "step", "If the form is missing a name or a way to reply, ask for it."),
    mark("limit", "Don't say this", "What the page must not claim", "limit"),
    mark("calendar", "Look up the calendar", "", "calendar"),
    person(),
  ],
  whatsapp: [
    ...head(),
    mark("tone", "The reply", "How a WhatsApp reply should sound", "tone"),
    mark("order", "The order", "What to say when they ask where an order is", "step", "If they ask where an order is and there is no number, ask for it."),
    mark("photo", "A photo", "What they read while a person sends the photo", "handoff", "A person sends the photo."),
    mark("voice", "A voice note", "What they read while a person listens", "handoff", "A person listens to the voice note."),
    mark("hours", "Hours", "The hours you will stand behind", "hours"),
    mark("price", "A price", "The price you will say", "price"),
    mark("limit", "Don't invent this", "What it must not make up", "limit", "Do not invent order status, stock, or a delivery date."),
    person(),
  ],
  telegram: [
    ...head(),
    mark("tone", "The reply", "How a Telegram reply should sound", "tone"),
    mark("order", "The order", "What to say when they ask where an order is", "step", "If they ask where an order is and there is no number, ask for it."),
    mark("photo", "A photo", "What they read while a person sends the photo", "handoff", "A person sends the photo."),
    mark("file", "A file", "What they read while a person handles the file", "handoff", "A person handles the file."),
    mark("hours", "Hours", "The hours you will stand behind", "hours"),
    mark("price", "A price", "The price you will say", "price"),
    mark("limit", "Don't invent this", "What it must not make up", "limit", "Do not invent order status, stock, or a delivery date."),
    person(),
  ],
  instagram: [
    ...head(),
    mark("tone", "The reply", "How a DM or a comment reply should sound", "tone"),
    mark("photo", "A photo", "What they read while a person sends the photo", "handoff", "A person sends the photo."),
    mark("product", "The product", "What is true about the item in the photo or the DM", "fact"),
    mark("hours", "Hours", "The hours you will stand behind", "hours"),
    mark("price", "A price", "The price you will say", "price"),
    mark("limit", "Don't invent this", "What it must not make up", "limit", "Do not invent stock, a delivery date, or a discount."),
    person(),
  ],
  facebook: [
    ...head(),
    mark("tone", "The reply", "How a Messenger reply should sound", "tone"),
    mark("photo", "A photo", "What they read while a person sends the photo", "handoff", "A person sends the photo."),
    mark("complaint", "A complaint", "What they read while a person takes the complaint", "handoff", "A person handles the complaint."),
    mark("hours", "Hours", "The hours you will stand behind", "hours"),
    mark("price", "A price", "The price you will say", "price"),
    mark("limit", "Don't invent this", "What it must not make up", "limit", "Do not invent order status, stock, or a delivery date."),
    person(),
  ],
  phone: [
    ...head(),
    mark("hours", "Hours", "When you answer the phone", "hours"),
    mark("booking", "A booking", "What a booking on the phone must include", "step", "A booking needs a name and a time. Say the time back."),
    mark("price", "A price", "The price you will say out loud", "price"),
    mark("upset", "Someone upset", "What an upset caller hears", "handoff", "An upset caller goes to a person."),
    mark("limit", "Don't say this", "What it must not say on a call", "limit"),
    person(),
  ],
  assistant: [
    ...head(),
    mark("tone", "One sentence", "The one sentence it can say out loud", "tone", "Answer in one short sentence. No list and no paragraph."),
    mark("detail", "One detail", "The one thing it should ask for, then stop", "step", "If one detail is missing, ask for that one thing and stop."),
    mark("fact", "A fact", "A fact it may say, if the notes have it", "fact"),
    mark("limit", "Don't advise", "What it must not say out loud", "limit", "Do not give medical, legal, or money advice."),
    mark("pay", "Payment", "What they hear instead of a payment", "handoff", "Payment goes to a person."),
    person(),
  ],
  mail: [
    ...head(),
    mark("parcel", "The parcel", "Where a parcel can be left", "fact"),
    mark("bill", "A bill", "What the sender reads while a person handles the bill", "handoff", "Bills and links you do not recognise go to a person. Do not pay and do not open them."),
    mark("tone", "The tone", "How a short mail reply should sound", "tone", "Short and plain. Do not pretend a decision was made."),
    mark("limit", "Don't share this", "What the reply must not include", "limit", "Do not share the address, the calendar, or who else is in the house."),
    person(),
  ],
  shop: [
    ...head(),
    mark("product", "The product", "What is true about the item", "fact"),
    mark("order", "The order", "What to say about the order", "step", "Ask for the order number. Do not say where the parcel is."),
    mark("return", "A return", "The return rule you will stand behind", "limit"),
    mark("ship", "Shipping", "Where you ship, or where you do not", "fact"),
    mark("price", "A price", "The price you will say", "price"),
    mark("stock", "Look up stock", "", "stock"),
    mark("refund", "A refund", "What the customer hears while a person handles the refund", "handoff", "A person handles the refund. Do not promise the money."),
    mark("hours", "Hours", "The hours you will stand behind", "hours"),
    person(),
  ],
  delivery: [
    ...head(),
    mark("area", "The area", "Where you deliver", "fact"),
    mark("address", "The address", "What to do when the address is missing", "step", "Ask for the address. Do not guess it."),
    mark("cutoff", "The cutoff", "The cutoff you will stand behind", "hours"),
    mark("fee", "The fee", "The delivery fee you will say", "price"),
    mark("slot", "Don't promise a slot", "What it must not promise", "limit", "Do not promise a slot. A person confirms the drop-off."),
    person(),
  ],
  classes: [
    ...head(),
    mark("class", "The class", "Which class, in one sentence", "fact"),
    mark("time", "The time", "When the class is", "hours"),
    mark("dropin", "The drop-in", "The drop-in price you will say", "price"),
    mark("spot", "A spot", "What it must not promise about a place", "limit", "A free spot is not a promise. A person confirms the place."),
    mark("calendar", "Look up the calendar", "", "calendar"),
    mark("pay", "Payment", "What they hear instead of a payment", "handoff", "A person takes payment for the class."),
    person(),
  ],
  cafe: [
    ...head(),
    mark("dish", "The dish", "What is true about the dish", "fact"),
    mark("hours", "Hours", "The hours you will stand behind", "hours"),
    mark("price", "A price", "The price you will say", "price"),
    mark("table", "A table", "What a table booking must include", "step", "A table needs a name and a time. If either is missing, ask."),
    mark("allergy", "An allergen", "What they hear instead of a guess about ingredients", "handoff", "Allergy questions go to a person. Do not guess."),
    mark("calendar", "Look up the calendar", "", "calendar"),
    person(),
  ],
  trade: [
    ...head(),
    mark("area", "The area", "Where you will go", "fact"),
    mark("address", "The address", "What to do when the address is missing", "step", "Ask for the address. Do not guess the job from the chat."),
    mark("callout", "Call-out", "The call-out figure you will say", "price"),
    mark("urgent", "Urgent", "What they hear on a leaking or sparking job", "handoff", "A leaking or sparking job goes to a person. Do not talk them through it."),
    mark("quote", "Don't quote the job", "What it must not price", "limit", "Do not quote the job itself. A person has to see the work."),
    person(),
  ],
  booking: [
    ...head(),
    mark("hours", "Hours", "When bookings run", "hours"),
    mark("bring", "What to bring", "What a new client should bring", "fact"),
    mark("when", "Name and time", "What a booking must include", "step", "A booking needs a name and a time. If either is missing, ask."),
    mark("calendar", "Look up the calendar", "", "calendar"),
    mark("price", "A price", "The price you will say", "price"),
    mark("advice", "Don't advise", "What goes to a person instead of an answer", "handoff", "Medical, dental, or legal questions go to a person."),
    person(),
  ],
  reviews: [
    ...head(),
    mark("thanks", "Thank them", "The public reply to a good review", "tone", "Thank them in one calm sentence."),
    mark("fact", "A fact", "Only a fact already in the notes", "fact"),
    mark("argue", "Don't argue", "What a public reply must not do", "limit", "Do not argue, and do not promise money in the public reply."),
    mark("bad", "A bad review", "What the public reply says while a person takes it", "handoff", "A person takes this. The public reply says you will take it up with them."),
    person(),
  ],
  papers: [
    ...head(),
    mark("file", "From the file", "The fact, and only if a file says it", "fact"),
    mark("missing", "Not in the file", "What to say when the notes are silent", "limit", "If the notes do not say it, say so."),
    mark("legal", "Legal or money", "What they hear on a legal, medical, or money question", "handoff", "Legal, medical, and money questions go to a person."),
    person(),
  ],
  program: [
    ...head(),
    mark("tool", "Call the tool", "When it should call the saved tool", "step", "If a tool is listed and the notes do not have the fact, call that tool. Then answer from its result."),
    mark("invent", "Don't invent the result", "What to do when the tool fails", "limit", "Do not invent a tool result. If the tool fails, a person takes it."),
    mark("fact", "A fact", "A fact the notes already have", "fact"),
    mark("pay", "Payment", "What they hear instead of a charge", "handoff", "A person takes payment. Do not charge anyone from here."),
    person(),
  ],
}

export function fixesFor(instrument: string): Fix[] {
  return SETS[instrument] || COMMON
}

export function markLine(instrument: string): string {
  const name = NAMES[instrument]
  return name ? `Marks for ${name}.` : "Marks for this one."
}
