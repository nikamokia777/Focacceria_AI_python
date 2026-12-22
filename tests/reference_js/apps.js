// apps.js — what Wolt / Glovo / Bolt keep from our sales: the numbers of their invoices + the money that arrived.
//
// The invoices are the PDFs docs.js stores from Gmail. Reading a PDF is too heavy for Cloudflare's free plan, so the
// Dashboard page reads each new one once (public/dashboard/invoices.js) and posts the numbers here; they are checked
// (the sum has to close to the tetri) and kept. Nothing is ever sent anywhere.
//
//   GET  /api/dash/apps          { v, inv: [record], todo: [{ id, src, day, files }], failed: [...], bank: {...} }
//   POST /api/dash/apps/parsed   { v, items: [{ id, rec } | { id, err }] }  → { saved, refused }
//   GET  /api/dash/apps/bank     who pays us: incoming bank payments added up by sender (to see an app's name there)
//
// KV apps:inv = { items: { <doc id>: { v, n, at, rec | err } } }   v = reader version, n = number of files then
// A record: see invoices.js; here it also gets id, day (of the e-mail) and bank: { date, amount, with } | null.

import { loadBankState, loadBankSettings, bankConfigured, loadIncoming, INCOMING_FROM } from "./bank.js";

const INV_KEY = "apps:inv";
const DOCS_KEY = "docs:index";
const APPS = ["wolt", "glovo", "bolt"];
const KINDS = new Set(["takeaway", "delivery", "plus", "adds", "commission", "ads", "campfee", "credits", "refund", "platform", "share", "other"]);
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
const r2 = (x) => Math.round((x + Number.EPSILON) * 100) / 100;
const addDays = (day, n) => new Date(Date.parse(day + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);

export const appOf = (name) => (/wolt|ვოლტ/i.test(name) ? "wolt" : /glovo|გლოვო/i.test(name) ? "glovo" : /\bbolt|ბოლტ/i.test(name) ? "bolt" : "");

// the numbers as the page read them → a clean record, or an error text
export function cleanRecord(x, src) {
  if (!x || typeof x !== "object" || x.src !== src) return "bad record";
  const rec = { src, no: String(x.no || "").replace(/[^\w/.-]/g, "").slice(0, 60) };
  for (const f of ["from", "to", "due"]) rec[f] = DAY.test(x[f] || "") ? x[f] : "";
  if (!rec.from || !rec.to || rec.to < rec.from || Date.parse(rec.to) - Date.parse(rec.from) > 45 * 86400000) return "bad period";
  for (const f of ["gross", "promo", "net", "adds", "cash", "carry", "payout"]) {
    const v = Number(x[f]);
    if (x[f] === null || !Number.isFinite(v) || Math.abs(v) > 1e7) return "bad amount " + f;
    rec[f] = r2(v);
  }
  if (!Array.isArray(x.lines) || x.lines.length > 60) return "bad lines";
  rec.lines = [];
  for (const l of x.lines) {
    const amt = Number(l?.amt), vat = Number(l?.vat || 0);
    if (!KINDS.has(l?.k) || !Number.isFinite(amt) || !Number.isFinite(vat)) return "bad line";
    rec.lines.push({ k: l.k, ...(l.label ? { label: String(l.label).slice(0, 80) } : {}), amt: r2(amt), vat: r2(vat) });
  }
  const gap = rec.net + rec.adds - rec.lines.reduce((a, l) => a + l.amt, 0) - rec.cash - rec.carry - rec.payout;
  if (Math.abs(gap) > 0.05) return "the sum does not close: " + r2(gap);
  if (x.corr) rec.corr = true;
  if (x.days && typeof x.days === "object") {
    rec.days = {};
    for (const [d, v] of Object.entries(x.days).slice(0, 45)) if (DAY.test(d) && Number.isFinite(Number(v))) rec.days[d] = r2(Number(v));
  }
  return rec;
}

// Which bank payment belongs to which invoice. rows: [[id, day, tetri, app, sender]]
//   1. the exact amount, after the period;  2. several invoices of one app paid together.
//   A sender we don't recognise counts only with the exact amount to the tetri (and not for small sums).
export function matchBank(invoices, rows) {
  const used = new Set(), found = new Map();
  const near = (day, inv) => day >= inv.to && day <= addDays(inv.due || inv.to, 60);
  const cents = (x) => Math.round(x * 100);
  const todo = () => invoices.filter((i) => i.payout > 0 && !found.has(i.id)).sort((a, b) => a.to.localeCompare(b.to));
  const take = (list, r) => {
    used.add(r[0]);
    for (const i of list) found.set(i.id, { date: r[1], amount: r[2] / 100, ...(list.length > 1 ? { with: list.length } : {}) });
  };
  const sorted = rows.slice().sort((a, b) => a[1].localeCompare(b[1]));
  for (const tol of [0, 99]) for (const inv of todo()) {
    const r = sorted.find((r) => !used.has(r[0]) && r[3] === inv.src && near(r[1], inv) && Math.abs(r[2] - cents(inv.payout)) <= tol);
    if (r) take([inv], r);
  }
  for (const src of APPS) for (const r of sorted.filter((r) => !used.has(r[0]) && r[3] === src)) {
    const open = todo().filter((i) => i.src === src && near(r[1], i));
    search: for (let a = 0; a < open.length; a++) {
      let sum = 0;
      for (let b = a; b < Math.min(open.length, a + 6); b++) {
        sum += cents(open[b].payout);
        if (b > a && Math.abs(sum - r[2]) <= 99) { take(open.slice(a, b + 1), r); break search; }
      }
    }
  }
  for (const inv of todo()) {
    if (inv.payout < 100) continue;
    const r = sorted.find((r) => !used.has(r[0]) && !r[3] && near(r[1], inv) && r[2] === cents(inv.payout));
    if (r) take([inv], r);
  }
  return found;
}

async function load(env) {
  const v = await env.STORE.get(INV_KEY, "json");
  return { items: v?.items && typeof v.items === "object" ? v.items : {} };
}
const docsOf = async (env) => (await env.STORE.get(DOCS_KEY, "json"))?.items || [];
// a document is read once; again when the reader got better or files were added to it
const isRead = (kept, doc, v) => !!kept && kept.v >= v && (!!kept.rec || kept.n === doc.files.length);

export async function handleApps(request, env, sub) {
  const url = new URL(request.url);
  if (sub === "parsed") {
    if (request.method !== "POST") return json({ error: "Method not allowed" }, 405);
    const body = await request.json().catch(() => null);
    const list = Array.isArray(body?.items) ? body.items.slice(0, 200) : [];
    const v = Math.max(1, Math.min(1000, Math.floor(Number(body?.v)) || 1));
    const [kept, docs] = await Promise.all([load(env), docsOf(env)]);
    const byId = new Map(docs.map((d) => [d.id, d]));
    const at = new Date().toISOString(), refused = [];
    let saved = 0;
    for (const x of list) {
      const doc = byId.get(String(x?.id || ""));
      if (!doc || !APPS.includes(doc.src)) { refused.push({ id: String(x?.id || "").slice(0, 60), why: "unknown document" }); continue; }
      const rec = x.err ? String(x.err).slice(0, 200) : cleanRecord(x.rec, doc.src);
      const ok = typeof rec === "object";
      if (!ok) refused.push({ id: doc.id, why: rec });
      if (!ok && kept.items[doc.id]?.rec) continue; // a good reading is never replaced by a failed one
      kept.items[doc.id] = { v, n: doc.files.length, at, ...(ok ? { rec } : { err: rec }) };
      saved++;
    }
    if (saved) await env.STORE.put(INV_KEY, JSON.stringify(kept));
    return json({ saved, refused });
  }
  if (request.method !== "GET") return json({ error: "Method not allowed" }, 405);
  const rows = await loadIncoming(env);
  if (sub === "bank") {
    const by = {};
    for (const r of rows) {
      const s = by[r[4]] = by[r[4]] || { name: r[4], app: r[3], count: 0, sum: 0, first: r[1], last: r[1] };
      s.count++; s.sum = r2(s.sum + r[2] / 100);
      if (r[1] < s.first) s.first = r[1];
      if (r[1] > s.last) s.last = r[1];
    }
    return json({ senders: Object.values(by).sort((a, b) => b.sum - a.sum).slice(0, 200), count: rows.length });
  }
  if (sub) return json({ error: "Not found" }, 404);

  const v = Math.max(0, Math.floor(Number(url.searchParams.get("v"))) || 0); // the page's reader version
  const [kept, docs, state, settings] = await Promise.all([load(env), docsOf(env), loadBankState(env), loadBankSettings(env)]);
  const inv = [], todo = [], failed = [];
  for (const d of docs) {
    if (!APPS.includes(d.src) || !d.files?.length) continue;
    const k = kept.items[d.id];
    const files = d.files.map((f) => ({ fid: f.fid, name: f.name }));
    if (!isRead(k, d, v)) todo.push({ id: d.id, src: d.src, day: d.day, files });
    if (k?.rec) inv.push({ ...k.rec, id: d.id, day: d.day, files });
    else if (k?.err) failed.push({ id: d.id, src: d.src, day: d.day, err: k.err });
  }
  const found = matchBank(inv, rows);
  for (const i of inv) i.bank = found.get(i.id) || null;
  inv.sort((a, b) => a.from.localeCompare(b.from) || a.src.localeCompare(b.src));
  const cfg = bankConfigured(env);
  const sources = [...(cfg.tbc ? ["tbc"] : []), ...(cfg.bog ? settings.bogAccounts.map((i) => "bog:" + i) : [])];
  const seen = {};
  for (const a of APPS) seen[a] = rows.filter((r) => r[3] === a).length;
  return json({
    inv, todo, failed,
    // readTo: every account has been read up to this day
    bank: { on: sources.length > 0 && !!settings.historyFrom, from: INCOMING_FROM > settings.historyFrom ? INCOMING_FROM : settings.historyFrom,
      readTo: sources.map((s) => state.cursors[s] || "").sort()[0] || "", started: await bankStarted(env), seen },
  });
}
const bankStarted = async (env) => !!(await env.STORE.get("dash:bank:in1"));
