/* assistant.js — the assistant: a round icon at the bottom right and a chat panel, the same on every page.

   Assistant.show(on, { lang, role })  after login / on log out; also when the language changes
   Assistant.use(api)                  other answers instead of the server's (tests, the clickable example)

   What the server writes is always shown as text. The panel can open a tab or an inner view and outline a button,
   but it never presses anything on the page: forms, saving, sending and deleting are for the person. */
(function () {
"use strict";

const STR = {
  ka: {
    name: "ასისტენტი", open: "ასისტენტის გახსნა", close: "დახურვა", fresh: "ახალი საუბარი", past: "წინა საუბრები", big: "გადიდება", small: "დაპატარავება",
    hello: "რა გჭირდებათ?", hint: "ვპასუხობ გაყიდვებზე, მიწოდების აპებზე, ცვლებსა და დავალებებზე, მომწოდებლებზე, ფასებზე, შეკვეთებსა და ნაშთებზე. დავწერ პასუხს შეფასებაზე და ვიპოვი საჭირო გვერდს ან ღილაკსაც.", ph: "დაწერეთ კითხვა", send: "გაგზავნა", stop: "გაჩერება", back: "უკან",
    try: ["რა არის შესაკვეთი ამ კვირაში?", "დღეს რამდენი გავყიდეთ?", "ვინ მუშაობს დღეს?", "რომელმა მომწოდებელმა დაგვიწერა არასწორი ფასი?", "რა ვადა იწურება პირველი?", "სად დავამატო ახალი პროდუქტი?"],
    hint_ceo: "ვპასუხობ მოგებაზე, გაყიდვებზე, ვალებზე, ხარჯებზე, მიწოდების აპებზე, კერძების მარჟაზე, თანამშრომლებზე, გადასახადებზე, შრომის კანონზე, ხელშეკრულებებზე, მარკეტინგზე, ფასებზე, შეკვეთებსა და ნაშთებზე. ვიპოვი საჭირო გვერდსაც.",
    try_ceo: ["მომეცი ვალების სია Excel-ში", "რომელ კერძს აქვს ყველაზე პატარა მარჟა და რატომ?", "ამ თვის მოგება რამდენია და რა ამცირებს?", "რამდენი გვმართებს მომწოდებლების?", "როდემდე უნდა გადავიხადოთ დღგ?", "სად დავამატო ახალი პროდუქტი?"],
    think: "ვფიქრობ…", left: n => `დარჩა ${n} სიმბოლო`, sources: "წყაროები", good: "კარგი პასუხია", bad: "ცუდი პასუხია", thanks: "გმადლობთ", why: "რა იყო არასწორი?", tell: "გაგზავნა",
    go: x => x, wait: "გასამტკიცებელია", yes: "დამტკიცება", no: "უარყოფა", until: x => `ძალაშია ${x}-მდე`,
    done: x => `დამტკიცებულია: ${x}`, refused: x => `უარყოფილია: ${x}`, expired: () => "ვადა გაუვიდა, არაფერი შეცვლილა.", changed: () => "არ შესრულდა: მონაცემები ამასობაში შეიცვალა. მკითხეთ თავიდან.", failed: () => "ვერ შესრულდა. შეამოწმეთ გვერდზე.", none: "საუბრები ჯერ არ არის", del: "საუბრის წაშლა", del_ask: "წაიშალოს ეს საუბარი?",
    cost: "ასისტენტის ხარჯი", cost_month: "ამ თვეში", day: "დღე", n: "კითხვა", usd: "ღირს", stopped: "პასუხი გაჩერებულია.", again: "თავიდან",
    lost: "ეს ადგილი გვერდზე ახლა არ ჩანს. სწორ ჩანართში ხართ.", leave: "ფორმაში შეუნახავი ტექსტია. გადავიდეთ და დაიკარგოს?",
    e_net: "პასუხი ვერ მოვიდა. შეამოწმეთ ინტერნეტი.", e_limit: "ძალიან ბევრი კითხვაა. სცადეთ 5 წუთში.", e_budget: "დღევანდელი ლიმიტი ამოიწურა. გვერდების პოვნა ისევ მუშაობს.",
    e_busy: "წინა კითხვაზე პასუხი ჯერ არ დასრულებულა.", e_other: "პასუხი ვერ მომზადდა.",
    mic: "ხმით კითხვა", rec: "გისმენთ", rec_stop: "დასრულება", rec_off: "გაუქმება", hearing: "ხმა ტექსტად გადამყავს…", check: "გადაამოწმეთ ტექსტი და მერე გაგზავნეთ.",
    v_short: "ჩანაწერი ძალიან მოკლეა. სცადეთ თავიდან.", v_silent: "სიტყვები ვერ გავარჩიე. სცადეთ თავიდან, მიკროფონთან ახლოს.", v_denied: "მიკროფონი გამორთულია. ჩართეთ ბრაუზერის პარამეტრებში ამ საიტისთვის.", v_none: "მიკროფონი ვერ ვიპოვე.",
    v_limit: "ძალიან ბევრი ხმოვანი შეტყობინება. სცადეთ რამდენიმე წუთში.", v_other: "ხმა ტექსტად ვერ გადავიყვანე. სცადეთ თავიდან ან დაწერეთ.",
    clip: "ფოტოს ან ფაილის მიმაგრება", unclip: "მიმაგრებულის მოხსნა", reading: "ვკითხულობ…", read_check: "შეამოწმეთ, რა წავიკითხე, და საჭიროებისას შეასწორეთ. ყვითლად მონიშნული ძნელად იკითხებოდა.",
    read_exact: n => `წავიკითხე ${n} სტრიქონი, ზუსტად.`, read_bad: "ფოტო კარგად არ იკითხება. სჯობს, თავიდან გადაიღოთ: სწორად, ახლოდან და კარგ შუქზე.", left_out: x => `საკონტაქტო სვეტები არ გამოვიყენე: ${x}.`,
    u_type: "ამ ფაილს ვერ წავიკითხავ. მიამაგრეთ ფოტო, PDF ან Excel (.xlsx).", u_xls: "ეს ძველი Excel-ის ფაილია (.xls). შეინახეთ .xlsx-ად და თავიდან მიამაგრეთ.", u_too_big: "ფაილი ძალიან დიდია.",
    u_pages: "PDF-ში 10-ზე მეტი გვერდია. მიამაგრეთ მხოლოდ საჭირო გვერდები.", u_empty: "ფაილში ვერაფერი ვიპოვე.", u_refused: "ამ ფაილს ვერ წავიკითხავ.", u_limit: "ძალიან ბევრი ფაილია. სცადეთ რამდენიმე წუთში.",
    u_other: "ფაილი ვერ წავიკითხე. სცადეთ თავიდან.", e_upload: "მიმაგრებული ფაილი აღარ არის. მიამაგრეთ თავიდან.",
    f: { number: "ნომერი", date: "თარიღი", seller: "გამყიდველი", buyer: "მყიდველი", total: "ჯამი" }, c: ["დასახელება", "რაოდ.", "ფასი", "თანხა"],
    kinds: { waybill: "ზედნადები", invoice: "ინვოისი", receipt: "ჩეკი", price_list: "ფასების სია", dish: "კერძის ფოტო", shelf: "თაროს ფოტო", screenshot: "ეკრანის სურათი", other: "ფოტო", table: "ცხრილი" },
    load: x => `ჩამოტვირთვა: ${x}`, load_s: "ჩამოტვირთვა", also: "სხვა ფორმატი:", rows: n => `${n} სტრიქონი`,
    near_limit: "ასისტენტის დღევანდელი ლიმიტის 80% უკვე დახარჯულია.",
    backup: "ამჯერად სათადარიგო მოდელმა უპასუხა. მნიშვნელოვანი რიცხვები გადაამოწმეთ გვერდზე.",
  },
  en: {
    name: "Assistant", open: "Open the assistant", close: "Close", fresh: "New chat", past: "Earlier chats", big: "Expand", small: "Make smaller",
    hello: "What do you need?", hint: "I answer about sales, delivery apps, shifts and tasks, suppliers, prices, orders and stock. I draft review replies, and I also find the right page or button.", ph: "Write a question", send: "Send", stop: "Stop", back: "Back",
    try: ["What do we need to order this week?", "How much did we sell today?", "Who is working today?", "Which supplier charged a wrong price?", "What expires first?", "Where do I add a new product?"],
    hint_ceo: "I answer about profit, sales, debts, expenses, delivery apps, dish margins, staff, taxes, labour law, contracts, marketing, prices, orders and stock. I also find the right page.",
    try_ceo: ["Give me the list of debts in Excel", "Which dish has the smallest margin and why?", "What is this month's profit and what lowers it?", "How much do we owe suppliers?", "By when must we pay VAT?", "Where do I add a new product?"],
    think: "Thinking…", left: n => `${n} characters left`, sources: "Sources", good: "Good answer", bad: "Bad answer", thanks: "Thank you", why: "What was wrong?", tell: "Send",
    go: x => `Open ${x}`, wait: "Waiting for approval", yes: "Approve", no: "Reject", until: x => `Valid until ${x}`,
    done: x => `Approved: ${x}`, refused: x => `Rejected: ${x}`, expired: () => "It ran out, nothing was changed.", changed: () => "Not done: the data changed meanwhile. Ask me again.", failed: () => "It didn't work. Check the page.", none: "No chats yet", del: "Delete this chat", del_ask: "Delete this chat?",
    cost: "Assistant cost", cost_month: "This month", day: "Day", n: "Questions", usd: "Cost", stopped: "The answer was stopped.", again: "Try again",
    lost: "This place is not visible on the page right now. You are on the right tab.", leave: "A form has unsaved text. Leave and lose it?",
    e_net: "No answer came. Check the internet connection.", e_limit: "Too many questions. Try again in 5 minutes.", e_budget: "Today's limit is used up. Finding pages still works.",
    e_busy: "The previous question is still being answered.", e_other: "The answer could not be prepared.",
    mic: "Ask by voice", rec: "Listening", rec_stop: "Finish", rec_off: "Cancel", hearing: "Turning your voice into text…", check: "Check the text, then send it.",
    v_short: "The recording was too short. Try again.", v_silent: "I could not make out any words. Try again, closer to the microphone.", v_denied: "The microphone is blocked. Allow it for this site in the browser's settings.", v_none: "No microphone was found.",
    v_limit: "Too many voice messages. Try again in a few minutes.", v_other: "Your voice could not be turned into text. Try again, or type.",
    clip: "Attach a photo or a file", unclip: "Remove the attachment", reading: "Reading…", read_check: "Check what I read and correct it if needed. Yellow marks what was hard to read.",
    read_exact: n => `I read ${n} rows, exactly.`, read_bad: "The photo is hard to read. Better take it again: straight, close and in good light.", left_out: x => `Contact columns were left out: ${x}.`,
    u_type: "I can't read this file. Attach a photo, a PDF or an Excel file (.xlsx).", u_xls: "This is an old Excel file (.xls). Save it as .xlsx and attach it again.", u_too_big: "The file is too big.",
    u_pages: "The PDF has more than 10 pages. Attach only the pages you need.", u_empty: "I found nothing in the file.", u_refused: "I can't read this file.", u_limit: "Too many files. Try again in a few minutes.",
    u_other: "The file could not be read. Try again.", e_upload: "The attached file is gone. Attach it again.",
    f: { number: "Number", date: "Date", seller: "Seller", buyer: "Buyer", total: "Total" }, c: ["Name", "Qty", "Price", "Sum"],
    kinds: { waybill: "Waybill", invoice: "Invoice", receipt: "Receipt", price_list: "Price list", dish: "Photo of a dish", shelf: "Photo of a shelf", screenshot: "Screenshot", other: "Photo", table: "Table" },
    load: x => `Download: ${x}`, load_s: "Download", also: "Other format:", rows: n => `${n} rows`,
    near_limit: "80% of today's limit for the assistant is already used.",
    backup: "The backup model answered this time. Check important numbers on the page.",
  },
};
const PATH = {
  chat: "M4 5.5h16v11H10l-4.5 3.5v-3.5H4zM8 9.5h8M8 12.8h5", x: "M6 6l12 12M18 6 6 18", plus: "M12 5v14M5 12h14", past: "M12 7.5V12l3 2M4.5 12a7.5 7.5 0 1 0 2.3-5.4L4.5 8.8M4.5 4.8v4h4",
  big: "M14 5h5v5M19 5l-6 6M10 19H5v-5M5 19l6-6", small: "M19 10h-5V5M14 10l6-6M5 14h5v5M10 14l-6 6", send: "M12 19V5.5M6 11l6-6 6 6", stop: "M7.5 7.5h9v9h-9z", go: "M5 12h13M13 6.5l5.5 5.5-5.5 5.5",
  up: "M7.5 11v8.5H4.5V11zM7.5 11l3.8-6.5c1.6 0 2.4 1.2 2 2.7L12.6 10h5.2c1.3 0 2 1 1.7 2.2l-1.4 5.6c-.3 1.1-1 1.7-2.1 1.7H7.5", bin: "M5 7h14M10 7V5h4v2M7 7l.8 12h8.4L17 7", back: "M19 12H6M11 6.5 5.5 12l5.5 5.5",
};
PATH.down = PATH.up;
PATH.mic = "M12 4a2.6 2.6 0 0 1 2.6 2.6v5a2.6 2.6 0 0 1-5.2 0v-5A2.6 2.6 0 0 1 12 4zM6 11.5a6 6 0 0 0 12 0M12 17.5V20.5M9 20.5h6";
PATH.ok = "M5.5 12.5l4.3 4.3 8.7-9.3";
PATH.load = "M12 4.5v10.5M7.5 11l4.5 4.5 4.5-4.5M5.5 19.5h13";
PATH.clip = "M16.5 8.5 9.8 15.2a1.9 1.9 0 0 1-2.7-2.7l7.3-7.3a3.6 3.6 0 0 1 5.1 5.1l-7.6 7.6a5.4 5.4 0 0 1-7.6-7.6L11 3.6";

const MAX = 2000, MARK_MS = 4000, WAIT_MS = 5000, KEEP = "assistant", GO = "assistant_go";
const wide = matchMedia("(min-width: 1280px)"), phone = matchMedia("(max-width: 700px)"), calm = matchMedia("(prefers-reduced-motion: reduce)");
const mem = { get(k) { try { return JSON.parse(sessionStorage.getItem(k)); } catch (_) { return null; } }, set(k, v) { try { v === null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, JSON.stringify(v)); } catch (_) {} } };
const sleep = ms => new Promise(r => setTimeout(r, ms));

// el("p.big", { onclick }, "text", child…): text is always text, never HTML
function el(what, props, ...kids) {
  const [tag, ...cls] = what.split("."), n = document.createElement(tag || "div");
  if (cls.length) n.className = cls.join(" ");
  for (const [k, v] of Object.entries(props || {})) if (v !== undefined && v !== null && v !== false) k in n && typeof v !== "string" ? (n[k] = v) : n.setAttribute(k, v === true ? "" : v);
  n.append(...kids.flat().filter(x => x !== null && x !== undefined && x !== false && x !== ""));
  return n;
}
function icon(name, size = 20) {
  const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("width", size); s.setAttribute("height", size); s.setAttribute("aria-hidden", "true");
  if (name === "down") s.style.transform = "rotate(180deg)";
  p.setAttribute("d", PATH[name]); s.append(p);
  return s;
}

// The only formatting an answer can have: paragraphs, lists, **bold** and source numbers [1]
function inline(text) {
  return text.split(/(\*\*[^*\n]+\*\*|\[\d{1,2}\])/).filter(Boolean).map(x =>
    /^\*\*.+\*\*$/.test(x) ? el("strong", null, x.slice(2, -2)) : /^\[\d+\]$/.test(x) ? el("sup", null, x.slice(1, -1)) : x);
}
function format(text) {
  const out = [];
  let list = null;
  for (const line of String(text || "").split("\n")) {
    const m = line.match(/^\s*(?:([-*•])|(\d+)[.)])\s+(.*)$/), tag = m && (m[1] ? "ul" : "ol");
    if (m) { if (!list || list.localName !== tag) out.push(list = el(tag)); list.append(el("li", null, inline(m[3]))); }
    else { list = null; if (line.trim()) out.push(el("p", null, inline(line.replace(/^#+\s*/, "")))); }
  }
  return out;
}

// ---------- the server ----------
async function call(path, method = "GET", body) {
  const r = await fetch("/api/assistant" + path, { method, credentials: "same-origin", headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
  const b = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(b.error || "HTTP " + r.status), { status: r.status, body: b });
  return b;
}
const server = {
  nav: () => call("/nav"), threads: () => call("/threads"), thread: id => call("/threads/" + encodeURIComponent(id)), remove: id => call("/threads/" + encodeURIComponent(id), "DELETE"),
  waiting: () => call("/actions"), decide: (id, yes) => call(`/actions/${encodeURIComponent(id)}/${yes ? "approve" : "reject"}`, "POST", {}), rate: b => call("/feedback", "POST", b), usage: () => call("/usage"),
  // a recording → its text; the server doesn't keep the sound
  async voice(sound, signal) {
    const r = await fetch("/api/assistant/voice?lang=" + lang, { method: "POST", credentials: "same-origin", signal, headers: { "Content-Type": sound.type || "application/octet-stream" }, body: sound });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(b.error || "other");
    return b.text;
  },
  // a photo, PDF or Excel file → what was read, for the person to check; the server doesn't keep the file
  async upload(file, name, signal) {
    const r = await fetch(`/api/assistant/uploads?lang=${lang}&name=${encodeURIComponent(name)}`, { method: "POST", credentials: "same-origin", signal, headers: { "Content-Type": file.type || "application/octet-stream" }, body: file });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(b.error || "other");
    return b;
  },
  // the answer comes in small events: "event: text\ndata: {…}\n\n"
  async ask(body, on, signal) {
    const r = await fetch("/api/assistant/chat", { method: "POST", credentials: "same-origin", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok) return on("error", { code: (await r.json().catch(() => ({}))).error || "other" });
    const read = r.body.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    for (;;) {
      const { value, done } = await read.read();
      if (done) break;
      buf += value.replace(/\r/g, "");
      for (let i; (i = buf.indexOf("\n\n")) >= 0; buf = buf.slice(i + 2)) {
        const part = buf.slice(0, i), type = (part.match(/^event: (.+)$/m) || [])[1], data = [...part.matchAll(/^data: ?(.*)$/gm)].map(x => x[1]).join("\n");
        if (type) on(type, JSON.parse(data || "{}"));
      }
    }
  },
};

// ---------- state ----------
let api = server, root = null, shown = false, lang = "ka", role = "manager";
let open = false, big = false, view = "chat", thread = "", msgs = [], running = null, places = [], pastList = null, costs = null, waiting = [], draft = "", rec = null, hearing = null, att = null;
const s = k => STR[lang][k];
const q = sel => root.querySelector(sel);
const keep = () => mem.set(KEEP, { open, thread });
const place = id => places.find(p => p.id === id);
const placeName = p => p.title[lang] || p.title.ka;
const button = (cls, ic, label, onclick, more = {}) => el("button." + cls, { type: "button", "aria-label": label, title: label, onclick, ...more }, icon(ic));

function build() {
  root = el("div.as", { hidden: true },
    el("button.as-open", { type: "button", onclick: () => setOpen(true), "aria-controls": "asPanel" }, icon("chat", 27)),
    el("button.as-back", { type: "button", tabIndex: -1, "aria-hidden": "true", onclick: () => setBig(false) }),
    el("aside.as-panel", { id: "asPanel" },
      el("header.as-head"), el("div.as-body"),
      el("form.as-foot", { noValidate: true, onsubmit: e => { e.preventDefault(); running ? stop() : ask(q("textarea").value); } },
        el("div.as-say", { "aria-live": "polite" }), el("div.as-rec", { hidden: true }),
        el("div.as-write", null, el("textarea", { rows: "1", maxLength: MAX, oninput: typing, onkeydown: e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!running) ask(e.target.value); } } }),
          // a label opens the file picker itself: the panel never presses anything
          el("label.as-ib.as-clip", null, icon("clip"), el("input.as-file", { type: "file", accept: "image/*,application/pdf,.pdf,.xlsx,.csv", onchange: e => { attach(e.target.files[0]); e.target.value = ""; } })),
          canRecord && button("as-ib.as-mic", "mic", s("mic"), listen), el("button.as-send", { type: "submit" })),
        el("div.as-left", { hidden: true, "aria-live": "polite" }))));
  document.body.append(root);
  q("textarea").addEventListener("paste", e => { const f = [...(e.clipboardData && e.clipboardData.files || [])][0]; if (f) { e.preventDefault(); attach(f); } }); // a screenshot pasted into the box
  q(".as-panel").addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    e.stopPropagation();
    if (rec) hush(false); else if (view !== "chat") setView("chat"); else if (big) setBig(false); else setOpen(false);
  });
  addEventListener("side-open", e => { if (e.detail !== "assistant" && open) setOpen(false, false); }); // one side panel at a time
  wide.addEventListener("change", layout);
}

// ---------- the voice: first text, then the person checks it and sends it ----------
const LONGEST = 120, clock = n => Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
const canRecord = !!(window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
const say = (text, bad) => { q(".as-say").textContent = text || ""; q(".as-say").classList.toggle("bad", !!bad); };
async function listen() {
  if (running || rec || hearing) return;
  say("");
  const mine = rec = { parts: [] }; // taken at once: a second press while the browser asks for the microphone does nothing
  try { mine.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } }); }
  catch (e) { if (rec === mine) { rec = null; say(s(e.name === "NotAllowedError" ? "v_denied" : "v_none"), true); } return; }
  if (rec !== mine) return mine.stream.getTracks().forEach(t => t.stop()); // cancelled meanwhile
  const type = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find(t => MediaRecorder.isTypeSupported(t));
  mine.by = new MediaRecorder(mine.stream, { ...(type && { mimeType: type }), audioBitsPerSecond: 32000 });
  mine.by.ondataavailable = e => { if (e.data.size) mine.parts.push(e.data); };
  mine.done = new Promise(r => { mine.by.onstop = r; });
  mine.by.start(); mine.at = Date.now();
  const time = el("b", null, "0:00");
  mine.timer = setInterval(() => { const n = Math.floor((Date.now() - mine.at) / 1000); time.textContent = clock(n); if (n >= LONGEST) hush(true); }, 250);
  q(".as-rec").replaceChildren(button("as-ib", "x", s("rec_off"), () => hush(false)), el("i.as-dot"), el("span", { role: "status" }, s("rec")), time, el("span.as-wave", { "aria-hidden": "true" }, Array.from({ length: 5 }, () => el("i"))),
    el("button.as-stop", { type: "button", onclick: () => hush(true) }, icon("ok"), s("rec_stop")));
  q(".as-rec").hidden = false; q(".as-write").hidden = true; q(".as-stop").focus({ preventScroll: true });
}
async function hush(keepIt) {
  const mine = rec, t = q("textarea");
  if (!mine) return;
  rec = null; clearInterval(mine.timer);
  if (!mine.by) return; // the browser was still asking
  const long = Date.now() - mine.at;
  if (mine.by.state !== "inactive") mine.by.stop();
  await mine.done;
  mine.stream.getTracks().forEach(x => x.stop());
  q(".as-rec").hidden = true; q(".as-write").hidden = false; say("");
  if (keepIt && long < 700) say(s("v_short"), true);
  else if (keepIt) {
    const now = hearing = new AbortController();
    say(s("hearing")); root.classList.add("hearing"); typing();
    let text = "", bad = "";
    try { text = await api.voice(new Blob(mine.parts, { type: mine.by.mimeType }), now.signal); } catch (e) { bad = ["silent", "limit"].includes(e.message) ? "v_" + e.message : e.message === "budget" ? "e_budget" : "v_other"; }
    hearing = null; root.classList.remove("hearing");
    if (text) t.value = (t.value.trim() ? t.value.trim() + " " : "") + text;
    say(shown ? s(bad || "check") : "", !!bad);
    typing();
  }
  if (open && view === "chat") { t.focus({ preventScroll: true }); t.setSelectionRange(t.value.length, t.value.length); }
}

// ---------- a photo, PDF or Excel file: first read, then the person checks it and asks ----------
const FIELDS = ["number", "date", "seller", "buyer", "total"], DOCS = ["waybill", "invoice", "receipt", "price_list"];
const num = v => { const n = Number(String(v).replace(/\s/g, "").replace(",", ".")); return String(v).trim() === "" || isNaN(n) ? null : n; };
const ready = () => !!(att && att.id && !att.busy && !att.error);
// a photo is made smaller and turned the right way here: it goes faster, and the server gets no more than it needs
async function shrink(file) {
  try {
    const b = await createImageBitmap(file, { imageOrientation: "from-image" }), k = Math.min(1, 2000 / Math.max(b.width, b.height));
    const c = el("canvas", { width: Math.round(b.width * k), height: Math.round(b.height * k) });
    c.getContext("2d").drawImage(b, 0, 0, c.width, c.height); if (b.close) b.close();
    return await new Promise(r => c.toBlob(x => r(x || file), "image/jpeg", 0.85));
  } catch (_) { return file; } // the server says when it can't use it
}
async function attach(file) {
  if (!file || running) return;
  unclip(); say("");
  const photo = /^image\//.test(file.type), mine = att = { name: file.name || "photo.jpg", busy: true, file: photo ? "photo" : /pdf$/i.test(file.type) || /\.pdf$/i.test(file.name) ? "pdf" : /\.csv$/i.test(file.name) ? "csv" : "excel",
    thumb: photo ? URL.createObjectURL(file) : "", ctl: new AbortController() };
  draw(); down();
  try {
    const r = await api.upload(photo ? await shrink(file) : file, mine.name, mine.ctl.signal);
    if (att !== mine) return;
    Object.assign(mine, { busy: false, id: r.id, reading: r.reading, ask: r.ask, file: r.file });
  } catch (e) {
    if (att !== mine) return;
    Object.assign(mine, { busy: false, error: STR[lang]["u_" + e.message] || (e.message === "budget" ? s("e_budget") : s("u_other")) });
  }
  draw(); down();
}
function unclip() {
  if (!att) return;
  att.ctl.abort();
  if (att.thumb) URL.revokeObjectURL(att.thumb);
  att = null;
}
const kindName = r => s("kinds")[r && r.kind] || s("kinds").other;
const titleOf = a => [a.reading.number, a.reading.seller].filter(Boolean).join(" · ") || a.name;
function drawAtt(a) {
  const r = a.reading, out = [];
  out.push(el("div.as-att-head", null, a.thumb ? el("img", { src: a.thumb, alt: "" }) : el("i.as-kind." + (a.file === "pdf" ? "pdf" : "excel"), { "aria-hidden": "true" }, a.file === "pdf" ? "PDF" : a.file === "csv" ? "CSV" : "Excel"),
    el("span", null, el("b", null, r ? `${kindName(r)}${r.number ? " · " + r.number : ""}` : a.name), el("small", null, r ? r.description : "")),
    button("as-ib", "x", s("unclip"), () => { unclip(); draw(); })));
  if (a.busy) out.push(el("div.as-wait", { role: "status" }, el("i"), s("reading")));
  else if (a.error) out.push(el("div.as-note.bad", { role: "alert" }, a.error));
  else if (r.exact) {
    out.push(el("p.as-att-note", null, s("read_exact")(r.count || 0)));
    if (r.lines.length) out.push(el("ul", null, r.lines.map(l => el("li", null, l.name + (l.price != null ? ` — ${l.price} ₾` : "")))));
    if ((r.dropped || []).length) out.push(el("p.as-att-note", null, s("left_out")(r.dropped.join(", "))));
  } else {
    if (!r.readable) out.push(el("div.as-note.bad", { role: "status" }, s("read_bad")));
    const fields = FIELDS.filter(f => r[f] != null || DOCS.includes(r.kind));
    if (fields.length || r.lines.length) out.push(el("p.as-att-note", null, s("read_check")));
    if (fields.length) out.push(el("div.as-att-f", null, fields.map(f => el("label" + ((r.unsure || []).includes(f) ? ".unsure" : ""), null, el("span", null, s("f")[f]),
      el("input", { value: r[f] == null ? "" : String(r[f]), inputMode: f === "total" ? "decimal" : undefined, oninput: e => { r[f] = f === "total" ? num(e.target.value) : e.target.value; } })))));
    const COLS = ["name", "quantity", "price", "sum"];
    if (r.lines.length) out.push(el("table.as-att-t", null, el("thead", null, el("tr", null, s("c").map(x => el("th", { scope: "col" }, x)))),
      el("tbody", null, r.lines.map((l, i) => el("tr" + (l.unsure ? ".unsure" : ""), null, COLS.map((k, j) => el("td", null, el("input", { value: l[k] == null ? "" : String(l[k]), "aria-label": `${s("c")[j]} ${i + 1}`,
        inputMode: k === "name" ? undefined : "decimal", oninput: e => { l[k] = k === "name" ? e.target.value : num(e.target.value); } }))))))));
  }
  return el("section.as-att", { "aria-label": s("clip") }, out);
}

function layout() {
  if (rec && (!open || !shown)) hush(false);
  root.classList.toggle("open", open); root.classList.toggle("big", big);
  document.body.classList.toggle("as-push", shown && open && !big && wide.matches);
}
function setOpen(v, focus = true) {
  open = v; if (!v) big = false;
  keep(); layout(); draw();
  if (v) { dispatchEvent(new CustomEvent("side-open", { detail: "assistant" })); if (focus) q("textarea").focus({ preventScroll: true }); down(); loadWaiting(); }
  else if (focus) q(".as-open").focus({ preventScroll: true });
}
function setBig(v) { big = v; layout(); head(); down(); }
function setView(v) {
  if (v !== "chat") hush(false);
  view = v; draw();
  if (v === "past") api.threads().then(r => { pastList = r.threads; if (view === "past") draw(); }).catch(() => { pastList = []; draw(); });
  if (v === "cost") api.usage().then(r => { costs = r; if (view === "cost") draw(); }).catch(() => setView("chat"));
  if (v === "chat") { q("textarea").focus({ preventScroll: true }); down(); }
}
function fresh() { if (running) stop(); unclip(); thread = ""; msgs = []; keep(); setView("chat"); loadWaiting(); }
const down = () => { const b = q(".as-body"); b.scrollTop = msgs.length || view !== "chat" ? b.scrollHeight : 0; };
// cards of other chats and of the other person that wait for this one's decision: on the first screen
function loadWaiting() {
  if (!api.waiting || msgs.length) return;
  api.waiting().then(r => { waiting = r.actions; if (view === "chat" && !msgs.length) draw(); }).catch(() => {});
}

// ---------- drawing ----------
function head() {
  q(".as-head").replaceChildren(el("h2", null, s("name")), button("as-ib", "plus", s("fresh"), fresh), button("as-ib", "past", s("past"), () => setView(view === "chat" ? "past" : "chat"), { "aria-pressed": String(view !== "chat") }),
    button("as-ib.as-big", big ? "small" : "big", s(big ? "small" : "big"), () => setBig(!big)), button("as-ib", "x", s("close"), () => setOpen(false)));
}
function draw() {
  if (!root || !shown) return;
  head();
  q(".as-open").setAttribute("aria-label", s("open")); q(".as-open").title = s("open"); q(".as-open").setAttribute("aria-expanded", String(open));
  q(".as-panel").setAttribute("aria-label", s("name"));
  q("textarea").placeholder = s("ph"); q("textarea").setAttribute("aria-label", s("ph"));
  q(".as-foot").hidden = view !== "chat";
  if (canRecord) { q(".as-mic").title = s("mic"); q(".as-mic").setAttribute("aria-label", s("mic")); }
  q(".as-clip").title = s("clip"); q(".as-file").setAttribute("aria-label", s("clip"));
  q(".as-body").replaceChildren(...(view === "past" ? drawPast() : view === "cost" ? drawCost() : drawChat()));
  typing();
}
function typing() {
  const t = q("textarea"), b = q(".as-send"), left = MAX - t.value.length;
  draft = t.value;
  t.style.height = "26px"; t.style.height = Math.min(140, t.scrollHeight) + "px";
  b.replaceChildren(icon(running ? "stop" : "send", 22)); b.disabled = !running && (!!hearing || !!(att && att.busy) || (!t.value.trim() && !ready())); t.readOnly = !!hearing;
  t.placeholder = ready() ? att.ask : s("ph");
  if (canRecord) q(".as-mic").disabled = !!running || !!hearing;
  q(".as-file").disabled = !!running || !!(att && att.busy); q(".as-clip").classList.toggle("off", q(".as-file").disabled);
  b.setAttribute("aria-label", s(running ? "stop" : "send")); b.title = s(running ? "stop" : "send");
  q(".as-left").hidden = left > 200; q(".as-left").textContent = left > 200 ? "" : s("left")(left);
}
function drawChat() {
  if (!msgs.length) return [el("div.as-hello", null, el("b", null, s("hello")), el("span", null, s(role === "ceo" ? "hint_ceo" : "hint"))), ...waiting.map(drawAction),
    att ? drawAtt(att) : el("div.as-try", null, s(role === "ceo" ? "try_ceo" : "try").map(x => el("button", { type: "button", onclick: () => ask(x) }, x, icon("go", 18))))];
  const box = el("div.as-thread", { role: "log", "aria-live": "polite" });
  msgs.forEach(m => box.append(m.role === "user" ? el("div.as-msg.as-q", null, m.upload && el("span.as-chip", null, icon("clip", 15), `${kindName(m.upload)}: ${m.upload.title}`), m.text) : drawAnswer(m)));
  return att ? [box, drawAtt(att)] : [box];
}
// a file to download: the server writes it in the format that is asked for
const KINDS = { excel: "Excel", word: "Word", pdf: "PDF" };
function drawFile(f) {
  const at = kind => ({ href: `/api/assistant/files/${encodeURIComponent(f.id)}/${kind}`, download: "" });
  const others = f.formats.filter(k => k !== f.kind);
  return el("section.as-load", { "aria-label": f.title }, el("div", null, el("i.as-kind." + f.kind, { "aria-hidden": "true" }, KINDS[f.kind]), el("span", null, el("b", null, f.title), f.rows && el("small", null, s("rows")(f.rows))),
      el("a", { ...at(f.kind), "aria-label": s("load")(f.title) }, icon("load"), s("load_s"))),
    others.length && el("p", null, s("also"), others.map(k => el("a", at(k), KINDS[k]))));
}
function drawAnswer(m) {
  const n = el("div.as-msg.as-a", { "aria-busy": String(!!m.busy) });
  m.node = n;
  if (m.text) n.append(...format(m.text));
  if (m.busy && !m.text) n.append(el("div.as-wait", { role: "status" }, el("i"), m.status || s("think")));
  if (m.error) n.append(el("div.as-note.bad", { role: "alert" }, STR[lang]["e_" + m.error] || s("e_other"), " ", m.ask && el("button", { type: "button", onclick: () => ask(m.ask, m) }, s("again"))));
  if (m.stopped) n.append(el("div.as-note", null, s("stopped")));
  if (m.near) n.append(el("div.as-note", { role: "status" }, s("near_limit")));
  if (m.backup) n.append(el("div.as-note", { role: "status" }, s("backup")));
  if (m.note) n.append(el("div.as-note", { role: "status" }, s(m.note)));
  const go = (m.places || []).map(place).filter(Boolean);
  if (go.length) n.append(el("div.as-go", null, go.map(p => el("button", { type: "button", onclick: () => navigate(p.id, m) }, s("go")(placeName(p)), icon("go", 18)))));
  (m.files || []).forEach(f => n.append(drawFile(f)));
  (m.actions || []).forEach(a => n.append(drawAction(a)));
  if ((m.sources || []).length && !m.busy) n.append(el("ul.as-src", { "aria-label": s("sources") }, m.sources.map((x, i) => el("li", null, el("b", null, String(i + 1)),
    /^https:\/\/matsne\.gov\.ge\//.test(x.url || "") ? el("a", { href: x.url, target: "_blank", rel: "noopener noreferrer" }, x["label_" + lang] || x.label_ka) : place(x.nav_id) ? el("button", { type: "button", onclick: () => navigate(x.nav_id, m) }, x["label_" + lang] || x.label_ka) : el("span", null, x["label_" + lang] || x.label_ka)))));
  if (m.id && !m.busy && !m.error) n.append(drawRate(m));
  return n;
}
const redraw = m => { if (m.node && m.node.isConnected) { const b = q(".as-body"), end = b.scrollHeight - b.scrollTop - b.clientHeight < 90; m.node.replaceWith(drawAnswer(m)); if (end) down(); } };

function drawRate(m) {
  const rate = (v, comment) => { m.rated = v; m.thanks = v > 0 || comment !== undefined; redraw(m); api.rate({ message_id: m.id, value: v, comment: comment || "" }).catch(() => {}); };
  const why = m.rated === -1 && !m.thanks && el("form.as-why", { onsubmit: e => { e.preventDefault(); rate(-1, e.target.elements[0].value.trim()); } },
    el("input", { type: "text", maxLength: 500, placeholder: s("why"), "aria-label": s("why") }), el("button.btn", { type: "submit" }, s("tell")));
  return el("div", null, el("div.as-rate", null, button("as-ib", "up", s("good"), () => rate(1), { "aria-pressed": String(m.rated === 1) }), button("as-ib", "down", s("bad"), () => rate(-1), { "aria-pressed": String(m.rated === -1) }),
    m.thanks && el("span", { role: "status" }, s("thanks"))), why);
}

function drawAction(a) {
  const decide = async (yes, e) => {
    e.currentTarget.parentNode.querySelectorAll("button").forEach(b => { b.disabled = true; });
    let next;
    try { next = (await api.decide(a.id, yes)).action; } catch (err) { next = (err.body && err.body.action) || { ...a, error: true }; }
    Object.assign(a, next); msgs.forEach(m => (m.actions || []).includes(a) && redraw(m)); if (waiting.includes(a) && !msgs.length && view === "chat") draw();
  };
  return el("section.as-act", { "aria-label": s("wait") }, el("h3", null, a["summary_" + lang] || a.summary_ka),
    el("div.as-when", null, a.status === "pending" ? `${s("wait")} · ${s("until")(a.expires)}` : ""),
    el("dl", null, (a.rows || []).map(r => el("div", null, el("dt", null, r["label_" + lang] || r.label_ka), el("dd", null, r.before && el("s", null, r.before), el("b", null, r.after))))),
    a.error && el("div.as-note.bad", { role: "alert" }, s("e_other")),
    a.status === "pending" ? el("div.as-btns", null, el("button.yes", { type: "button", onclick: e => decide(true, e) }, s("yes")), el("button", { type: "button", onclick: e => decide(false, e) }, s("no")))
      : el("div.as-done" + (a.status === "done" || a.status === "approved" ? "" : ".no"), { role: "status" }, s({ rejected: "refused", expired: "expired", failed: a.reason === "changed" ? "changed" : "failed" }[a.status] || "done")(a.decided || "")));
}

const title = x => el("h3.as-title", null, button("as-ib", "back", s("back"), () => setView("chat")), x);
function drawPast() {
  const remove = async t => { if (!confirm(s("del_ask"))) return; await api.remove(t.id).catch(() => {}); if (t.id === thread) { thread = ""; msgs = []; keep(); } setView("past"); };
  return [title(s("past")),
    !pastList ? el("div.as-wait", null, el("i")) : !pastList.length ? el("p", null, s("none"))
      : el("ul.as-list", null, pastList.map(t => el("li" + (t.id === thread ? ".on" : ""), null, el("button.pick", { type: "button", onclick: () => load(t.id).then(() => setView("chat")) }, el("span", null, t.title), el("small", null, t.when)), button("as-ib", "bin", s("del"), () => remove(t))))),
    role === "ceo" && el("button.as-link", { type: "button", onclick: () => setView("cost") }, s("cost"))].filter(Boolean);
}
function drawCost() {
  if (!costs) return [title(s("cost")), el("div.as-wait", null, el("i"))];
  return [title(s("cost")), el("p.as-sum", null, el("b", null, "$" + costs.usd), el("span", null, `${s("cost_month")} · ${s("n")}: ${costs.questions}`)),
    el("table.as-cost", null, el("thead", null, el("tr", null, [s("day"), s("n"), s("usd")].map(x => el("th", { scope: "col" }, x)))),
      el("tbody", null, costs.days.map(d => el("tr", null, el("td", null, d.day), el("td", null, String(d.questions)), el("td", null, "$" + d.usd)))))];
}

// ---------- asking ----------
async function load(id) {
  const r = await api.thread(id);
  thread = id; msgs = r.messages; keep();
}
function stop() { if (running) running.abort(); }
async function ask(text, old) {
  text = String(text || "").trim();
  const a = !old && ready() ? att : null;
  if ((!text && !a) || running || hearing || (att && att.busy)) return;
  hush(false); say("");
  // what the person checked goes with the question; an exact reading (Excel) has nothing to correct
  const up = old ? old.up : a && { id: a.id, ...(a.reading.exact ? {} : { ...Object.fromEntries(FIELDS.map(f => [f, a.reading[f]])), lines: a.reading.lines.map(({ name, code, unit, quantity, price, sum }) => ({ name, code, unit, quantity, price, sum })) }) };
  if (a) { text = text || a.ask; unclip(); }
  if (old) msgs.splice(msgs.indexOf(old), 1); else msgs.push({ role: "user", text, upload: a && { kind: a.reading.kind, file: a.file, title: titleOf(a) } });
  const m = { role: "assistant", text: "", busy: true, status: s("think"), ask: text, up }, mine = running = new AbortController();
  msgs.push(m); view = "chat";
  if (!old) q("textarea").value = "";
  draw(); down();
  let target = "";
  const on = (type, d) => {
    if (type === "thread") { thread = d.id; keep(); }
    else if (type === "status") m.status = d["text_" + lang] || d.text_ka;
    else if (type === "text") m.text += d.text;
    else if (type === "replace") m.text = d.text;
    else if (type === "sources") m.sources = d.items;
    else if (type === "navigate") { m.places = d.ids; if (d.now && d.ids.length === 1) target = d.ids[0]; }
    else if (type === "file") (m.files = m.files || []).push(d);
    else if (type === "action") (m.actions = m.actions || []).push(d);
    else if (type === "note") { if (d.code === "near_limit") m.near = true; else if (d.code === "backup") m.backup = true; } // near_limit: only the CEO gets it
    else if (type === "error") m.error = ["limit", "budget", "busy", "upload"].includes(d.code) ? d.code : "other";
    else if (type === "done") m.id = d.message_id;
    redraw(m);
  };
  try { await api.ask({ question: text, thread_id: thread || null, page: location.pathname, tab: location.hash.slice(1), lang, ...(up && { upload: up }) }, on, mine.signal); if (!m.id && !m.error) m.error = "net"; }
  catch (e) { if (mine.signal.aborted) m.stopped = true; else m.error = "net"; }
  m.busy = false;
  if (running === mine) running = null;
  if (!shown) return;
  redraw(m); typing();
  if (target && !m.error && !m.stopped) navigate(target, m);
}

// ---------- opening a place ----------
const here = p => p.replace(/index\.html$|\.html$/, "").replace(/(.)\/$/, "$1") || "/";
// text typed into a form of the page and not saved yet: its field is still there and still has the text
let typed = null;
addEventListener("input", e => { if (e.target.closest && e.target.closest("form, .modal, .nd-panel") && !e.target.closest(".as, .login, .login-card")) typed = e.target; }, true);
const unsaved = () => !!typed && typed.isConnected && typed.getClientRects().length > 0 && !!typed.value && typed.type !== "checkbox";

async function navigate(id, m) {
  const p = place(id);
  if (!p) return;
  const samePage = here(p.page) === here(location.pathname), sameTab = samePage && (p.hash || "") === location.hash.slice(1);
  if (unsaved() && (!sameTab || p.view || typed.closest(".modal")) && !confirm(s("leave"))) return;
  if (!samePage) { mem.set(GO, { id, thread }); keep(); location.href = p.page + (p.hash ? "#" + p.hash : ""); return; }
  if (big) setBig(false);
  if (!wide.matches) { setOpen(false, false); await sleep(calm.matches ? 0 : 240); } // there the panel covers the page: it closes first
  if (window.AppPage && window.AppPage.close) window.AppPage.close();
  if (p.view && window.AppPage) window.AppPage.openView(p.hash, p.view);
  if (p.hash && !sameTab) location.hash = p.hash;
  if (!(await mark(p)) && m) { m.note = "lost"; redraw(m); }
}
// where the page shows which inner view is open
const inner = v => (v === "settings" ? ".modal .modal-head" : v === "buys" || v === "cooks" ? ".my-parts .on" : ".debt-views .on, .doc-box .on, .view-switch .on");
let marked = 0; // the timer of the outline shown now
async function mark(p) {
  const find = () => (p.target ? [...document.querySelectorAll(`[data-assist="${CSS.escape(p.target)}"]`)] : [...document.querySelectorAll(p.view ? inner(p.view) : ".tabs .tab[aria-selected=true], .tabs .tab.on, .main-top h1")]).find(x => x.getClientRects().length);
  await sleep(350); // the tab changes with a short fade
  let n;
  for (const end = Date.now() + WAIT_MS; !(n = find()) && Date.now() < end;) await sleep(120);
  if (!n) return false;
  n.scrollIntoView({ block: "center", behavior: calm.matches ? "auto" : "smooth" });
  if (n.tabIndex < 0) n.tabIndex = -1;
  n.focus({ preventScroll: true });
  document.querySelectorAll(".as-mark").forEach(x => x.classList.remove("as-mark"));
  clearTimeout(marked);
  n.classList.add("as-mark"); marked = setTimeout(() => n.classList.remove("as-mark"), MARK_MS);
  return true;
}

// ---------- on every page ----------
async function show(on, opts = {}) {
  if (!root) { if (!on) return; build(); }
  if (opts.lang) lang = STR[opts.lang] ? opts.lang : "ka";
  if (opts.role) role = opts.role;
  const first = on && !shown;
  shown = !!on; root.hidden = !shown;
  if (!shown) { if (running) stop(); if (hearing) hearing.abort(); unclip(); open = big = false; thread = ""; msgs = []; waiting = []; pastList = costs = null; places = []; view = "chat"; q("textarea").value = ""; mem.set(KEEP, null); layout(); return; }
  if (!first) return draw();
  const was = mem.get(KEEP) || {}, go = mem.get(GO);
  mem.set(GO, null);
  open = !!was.open && !phone.matches && (wide.matches || !go);
  layout(); draw();
  try { places = (await api.nav()).items; } catch (_) { shown = false; root.hidden = true; layout(); return; } // switched off on the server
  if (was.thread) await load(was.thread).catch(() => { thread = ""; });
  draw(); down(); if (open) loadWaiting();
  if (go && place(go.id)) navigate(go.id, msgs[msgs.length - 1]);
}

window.Assistant = { show, use(x) { api = x; }, format };
})();
