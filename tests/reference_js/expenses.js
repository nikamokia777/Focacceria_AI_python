// expenses.js — Debts → „ხარჯები“: everything that went out, in one list, for a chosen period.
//
//   bank   the outgoing GEL payments bank.js keeps (BOG both accounts, TBC): transfers, BOG card purchases
//          (card ••last4, shop; the purchase day), bank fees („საკომისიო“ in the purpose). Transfers between
//          our own accounts (BOG marks them; at TBC: our company's tax ID or our IBAN) are listed apart.
//   cash   Syrve: per cash shift, its pay-outs (/v2/cashshifts/payments/list/{shift} → payOutsRecords).
//          Checked live 5 Dec 2026 (TRANSACTIONS, 30 days): „PAYOUT“ moves terminal cash to „Главная касса“,
//          „PAY_COLLECTION“ hands it to a person „под отчет“ (account type DEBTS_OF_EMPLOYEES). Pay-outs count as
//          cash expenses; collections are listed apart (owner's choice). A closed shift's records are kept for good.
//   not an expense: a payment or a whole recipient can be marked; it stays listed (grey), out of the totals.
//
// GET  /api/dash/expenses?from&to[&fresh=1]
// POST /api/dash/expenses { action: "mark", id | rk, off } | { action: "card", key: "BOG ••3094", name }
//
// KV keys:
//   dash:exp:marks        { ids: { rowId: 1 }, rks: { recipientKey: 1 } }
//   dash:exp:cards        { "BOG ••3094": name }
//   dash:exp:names1       { at, acc: { id: [name, type] }, emp: { id: name } }  Syrve accounts and employees (12 h)
//   dash:exp:shift1:<id>  a closed shift's pay-outs [[id, day, time, sum, type, accountId, counteragentId, userId, comment]]

import { loadBankSettings, loadPayments, loadBankData } from "./bank.js";
import { withSyrve, xmlRecords } from "./dashboard.js";

const MARKS_KEY = "dash:exp:marks";
const CARDS_KEY = "dash:exp:cards";
const NAMES_KEY = "dash:exp:names1";
const SHIFT_PREFIX = "dash:exp:shift1:";
const NAMES_TTL = 12 * 3600 * 1000;
const SHIFT_BUDGET = 25; // shifts read per request (Cloudflare limits outgoing calls); the page asks again
const FEE = /საკომისიო|commission fee|bank fee/i;

const num = (v) => Number(String(v ?? "").replace(",", ".")) || 0;
const r2 = (x) => Math.round(x * 100) / 100;
const JSON_HEADERS = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };
const out = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: JSON_HEADERS });
const isDay = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v || "") && !isNaN(Date.parse(v));

export async function loadMarks(env) {
  const m = (await env.STORE.get(MARKS_KEY, "json")) || {};
  return { ids: m.ids || {}, rks: m.rks || {} };
}

// ── bank ─────────────────────────────────────────────────────────────────────

// stored row: [id, "YYYY-MM-DD", tetri, recipientKey, purpose(80), card?, account?]
export function bankRows(rows, recipients, ourIbans, from, to, marks) {
  const ownTins = new Set(Object.values(recipients).filter((v) => v[4] === 1).map((v) => v[1]).filter(Boolean));
  const list = [];
  for (const r of rows) {
    const card = Array.isArray(r[5]) ? r[5] : null;
    const date = (card && card[1]) || r[1]; // a card purchase: the day it was made
    if (date < from || date > to) continue;
    const rc = recipients[r[3]] || [];
    const bank = r[0].startsWith("tbc:") ? "TBC" : "BOG";
    const own = rc[4] === 1 || (!!rc[1] && ownTins.has(rc[1])) || (!!rc[2] && ourIbans.has(String(rc[2]).toUpperCase()));
    const kind = own ? "own" : card ? "card" : FEE.test(r[4] || "") ? "fee" : "transfer";
    const offBy = marks.ids[r[0]] ? "id" : marks.rks[r[3]] ? "rk" : "";
    list.push({
      id: r[0], date, booked: r[1], amount: r2(r[2] / 100), kind, bank, account: r[6] || "", card: card ? `${bank} ••${card[0]}` : "",
      to: rc[0] || "", toKa: card ? card[2] || "" : "", tin: rc[1] || "", iban: rc[2] || "", purpose: r[4] || "", rk: r[3], off: !!offBy, offBy,
    });
  }
  return list;
}

// ── Syrve cash ───────────────────────────────────────────────────────────────

// one shift's pay-outs → [[id, day, time, sum, type, accountId, counteragentId, userId, comment]]
export function parsePayOuts(body) {
  const res = [];
  for (const rec of body?.payOutsRecords || body?.payOuts || []) {
    const i = rec.info || rec;
    const sum = Math.abs(num(rec.actualSum ?? i.sum));
    if (!sum) continue;
    const at = String(i.creationDate || i.date || body.operationDay || "");
    res.push([String(i.id || ""), String(i.date || at || body.operationDay || "").slice(0, 10), at.slice(11, 16), r2(sum), String(i.type || i.group || ""),
      String(rec.editedPayAccountId || i.accountId || "").toLowerCase(), String(i.counteragentId || "").toLowerCase(),
      String(i.auth?.user || i.cashierId || "").toLowerCase(), String(i.comment || "")]);
  }
  return res;
}

async function syrveNames(env, get, fresh) {
  const saved = await env.STORE.get(NAMES_KEY, "json");
  if (saved && !fresh && Date.now() - saved.at < NAMES_TTL) return saved;
  const names = { at: Date.now(), acc: {}, emp: {} };
  try { for (const a of JSON.parse(await get("/v2/entities/list", { rootType: "Account" }))) names.acc[String(a.id).toLowerCase()] = [a.name || "", a.type || ""]; } catch (_) {}
  try { for (const e of xmlRecords(await get("/employees"), "employee")) if (e.id) names.emp[e.id.toLowerCase()] = e.name || [e.firstName, e.lastName].filter(Boolean).join(" ") || e.code || ""; } catch (_) {}
  await env.STORE.put(NAMES_KEY, JSON.stringify(names));
  return names;
}

async function syrveCash(env, from, to, fresh, marks) {
  return withSyrve(env, async (get) => {
    const shifts = JSON.parse(await get("/v2/cashshifts/list", { openDateFrom: from, openDateTo: to, status: "ANY" }));
    const names = await syrveNames(env, get, fresh);
    let used = 0, pending = 0;
    const recs = [];
    for (const sh of shifts) {
      const closed = !!sh.closeDate && String(sh.sessionStatus || "") !== "OPEN";
      const key = SHIFT_PREFIX + sh.id + (closed ? "" : ":open");
      let saved = await env.STORE.get(key, "json");
      if (!saved || (fresh && !closed)) {
        if (used >= SHIFT_BUDGET) { pending++; continue; }
        used++;
        saved = parsePayOuts(JSON.parse(await get(`/v2/cashshifts/payments/list/${sh.id}`, { hideAccepted: "false" })));
        await env.STORE.put(key, JSON.stringify(saved), closed ? {} : { expirationTtl: 120 });
      }
      for (const x of saved) recs.push({ x, shift: sh.sessionNumber ?? "" });
    }
    const rows = [];
    for (const { x: [id, day, time, sum, type, accId, caId, userId, comment], shift } of recs) {
      if (day < from || day > to) continue;
      const acc = names.acc[accId] || ["", ""];
      const collection = /COLLECT/i.test(type) || acc[1] === "DEBTS_OF_EMPLOYEES";
      const rowId = "cash:" + (id || `${day}:${time}:${sum}`);
      rows.push({
        id: rowId, date: day, time, amount: sum, kind: collection ? "collection" : "cash", bank: "Syrve", account: acc[0], card: "",
        to: comment || acc[0] || "", reason: acc[0], who: names.emp[userId] || "", counteragent: names.emp[caId] || "", shift, type,
        purpose: comment, rk: "", off: !!marks.ids[rowId], offBy: marks.ids[rowId] ? "id" : "",
      });
    }
    return { rows, pending, shifts: shifts.length };
  });
}

// ── the tab ──────────────────────────────────────────────────────────────────

export async function buildExpenses(env, from, to, fresh = false) {
  const [settings, marks, cards] = await Promise.all([loadBankSettings(env), loadMarks(env), env.STORE.get(CARDS_KEY, "json")]);
  const [rows, { recipients }] = await Promise.all([loadPayments(env, settings.historyFrom), loadBankData(env)]);
  const list = bankRows(rows, recipients, new Set(settings.bogAccounts.map((x) => x.toUpperCase())), from, to, marks);
  let cash = { rows: [], pending: 0, shifts: 0 }, cashError = "";
  try { cash = await syrveCash(env, from, to, fresh, marks); } catch (e) { cashError = String(e.message || e).slice(0, 200); }
  const all = [...list, ...cash.rows].sort((a, b) => (b.date + (b.time || "")).localeCompare(a.date + (a.time || "")) || b.amount - a.amount);
  return { from, to, rows: all, cards: cards || {}, cash: { pending: cash.pending, shifts: cash.shifts, error: cashError }, bankFrom: settings.historyFrom };
}

export async function handleExpenses(request, env, url) {
  if (request.method === "POST") {
    let body = null;
    try { body = await request.json(); } catch (_) {}
    if (!body || typeof body !== "object") return out({ error: "Expected { action }" }, 400);
    if (body.action === "mark") {
      const m = await loadMarks(env);
      const set = (obj, k) => { if (body.off) obj[k] = 1; else delete obj[k]; };
      if (body.rk) set(m.rks, String(body.rk).slice(0, 200));
      else if (body.id) set(m.ids, String(body.id).slice(0, 200));
      else return out({ error: "id or rk required" }, 400);
      await env.STORE.put(MARKS_KEY, JSON.stringify(m));
      return out({ ok: true });
    }
    if (body.action === "card") {
      const c = (await env.STORE.get(CARDS_KEY, "json")) || {};
      const key = String(body.key || "").slice(0, 40), name = String(body.name || "").trim().slice(0, 60);
      if (!key) return out({ error: "key required" }, 400);
      if (name) c[key] = name; else delete c[key];
      await env.STORE.put(CARDS_KEY, JSON.stringify(c));
      return out({ ok: true, cards: c });
    }
    return out({ error: "bad action" }, 400);
  }
  if (request.method !== "GET") return out({ error: "Method not allowed" }, 405);
  const q = url.searchParams;
  const from = q.get("from"), to = q.get("to");
  if (!isDay(from) || !isDay(to) || from > to) return out({ error: "bad range" }, 400);
  return out(await buildExpenses(env, from, to, q.get("fresh") === "1"));
}
