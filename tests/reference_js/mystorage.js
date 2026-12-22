// mystorage.js — MyStorage: our own count of the warehouse (PriceCheck → საწყობი → MyStorage).
//
// Syrve only learns about goods late (market purchases typed in later, waybills confirmed later,
// semi-finished goods only when sold), so MyStorage keeps its own number per Syrve storage item:
//
//   MyStorage = what was counted at the start (the first Excel stocktake)
//             + waybills approved in Telegram since then (bot: photo / number → Approve)
//             + bazaar purchases written in Telegram („მივიღეთ:“, confirmed with ✅)
//             + semi-finished goods cooked („მოვამზადეთ:“, ✅) − the ingredients their recipe used
//             − what Syrve's sales took out by recipe (TRANSACTIONS „SESSION_WRITEOFF“)
//             − Syrve write-off acts (TRANSACTIONS „WRITEOFF“: spoiled, expired, marketing, founders…)
//             ± hand edits on the website (each kept with its time, old and new amount)
//
// From Syrve it takes only sales, write-offs and recipes; arrivals come from Telegram. Syrve's own
// incoming invoices, reconciliations and production don't change it.
//
// Semi-finished goods we track (counted in a stocktake, cooked through Telegram or edited by hand):
// Syrve writes off a sold dish's ingredients all the way down („ASSEMBLE“, checked live: all 33), so for
// such a semi-finished good MyStorage gives those ingredients back and takes the semi-finished good itself
// instead — its ingredients already left when the batch was cooked. Per day: dishes sold (OLAP SALES) ×
// the recipe tree (Syrve's recipes valid today, semi.js). It can go negative until a batch is written.
//
// Times are day boundaries: a stocktake counted "before opening" on D starts at D 00:00, one counted
// "after closing" on D at D+1 00:00, so Syrve's day totals fit it exactly. Approvals, Telegram entries
// and edits carry their own restaurant-time stamp ("YYYY-MM-DDTHH:MM").
//
// Later stocktakes don't change MyStorage: each one lists where the counted amount differs from Syrve
// and from MyStorage (at the count time), separately. "Confirm" moves a line to History; MyStorage is
// corrected by hand (the „= counted“ button is such a hand edit).
//
// A waybill line belongs to a storage item through the item's linked PriceCheck products (the links
// agreed for the old „საწყობი RS“ column, see stockrs.js) and is converted to the item's unit there.
// A Telegram line belongs to the item whose name it matches (or that the website linked the name to).
//
// KV keys:
//   my:state   { t0: "YYYY-MM-DD" (start boundary) | "", base: { itemId: counted }, edits: { itemId: [[at, delta, from, to, note]] } }
//   my:wb      { items: { token: { n, seller, tin, at, lines: [[name, code, unitId, qty, sum]] } } }  approved waybills
//              (the bot's log keeps only its last 600 records, so they are copied here for good)
//   my:takes   [{ id, at, day, mode, b, file, first, rows: [[itemId, name, unit, counted, syrve, my]], miss, done: { "s:<id>" | "m:<id>": at } }]
//   my:tg      { buys: [entry], cooks: [entry] }  confirmed Telegram lines
//              entry: { id, at, by, name, rawQty, rawUnit, item, qty (item unit) | null, total (₾, buys) | null,
//                       shelf (days, cooks), uses: [[itemId, qty]] (cooks: ingredients taken, fixed at ✅) }
//   my:file:<takeId>  { name, data (base64) }  the uploaded Excel file of a stocktake, to download again
//   my:alias   { normalized name: itemId }  names linked on the website
//   my:shelf   { itemId: days }  shelf life of a semi-finished good (typed once, kept until changed)
//   dash:cache:myout2:<from>:<to>  Syrve sales / write-offs per item and day + dishes sold per day

import { withSyrve, xmlRecords, nowLocal, localDate, cached } from "./dashboard.js";
import { loadLog } from "./store.js";
import { matcher, convert, famOf, prodsOf, rsUnitLabel, FACTOR_KEY } from "./stockrs.js";
import { normalizeWaybillNumber } from "./rsge.js";
import { matchProduct, normName } from "./orders.js";
import { loadSemiBase } from "./semi.js";
import { loadBase, syrveCosts, unitCost } from "./menu.js";

const STATE_KEY = "my:state";
const WB_KEY = "my:wb";
const TAKES_KEY = "my:takes";
const TG_KEY = "my:tg";
const ALIAS_KEY = "my:alias";
const SHELF_KEY = "my:shelf";
const MAX_TAKES = 24;
const MAX_EDITS = 200; // per item
const COST_BUDGET = 10; // Syrve cost-price reports per page load (fallback prices for cooked batches)
const UNIT_IDS = { "ცალი": "1", "კგ": "2", "გრ": "3", "ლ": "4", "ტ": "5" };

const num = (v) => Number(String(v ?? "").replace(",", ".")) || 0;
const r3 = (n) => Math.round(n * 1000) / 1000;
const r2 = (n) => Math.round(n * 100) / 100;
const eq = (a, b) => Math.abs(a - b) < 0.0005;
export const addDays = (day, n) => new Date(Date.parse(day + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);
export const isDay = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v || "") && !isNaN(Date.parse(v));
const nowStamp = (env) => nowLocal(env).toISOString().slice(0, 16);
const toLocal = (env, iso) => {
  const t = Date.parse(iso || "");
  return isNaN(t) ? nowStamp(env) : new Date(t + Number(env.TZ_OFFSET ?? 4) * 3600000).toISOString().slice(0, 16);
};
// Syrve OLAP days come as "2026-11-18…" or "18.11.2026…"
const isoDay = (s) => {
  s = String(s || "");
  const ru = s.match(/^(\d{2})\.(\d{2})\.(\d{4})/);
  return ru ? `${ru[3]}-${ru[2]}-${ru[1]}` : s.slice(0, 10);
};

// ── stored data ──────────────────────────────────────────────────────────────

export async function loadState(env) {
  const s = (await env.STORE.get(STATE_KEY, "json")) || {};
  return { t0: s.t0 || "", base: s.base || {}, edits: s.edits || {} };
}
const saveState = (env, s) => env.STORE.put(STATE_KEY, JSON.stringify(s));
export async function loadTakes(env) {
  const t = await env.STORE.get(TAKES_KEY, "json");
  return Array.isArray(t) ? t : [];
}
async function saveTakes(env, t) {
  // the files of stocktakes that fall off the list go with them
  for (const old of t.slice(MAX_TAKES)) if (old.hasFile) await env.STORE.delete(FILE_KEY + old.id);
  await env.STORE.put(TAKES_KEY, JSON.stringify(t.slice(0, MAX_TAKES)));
}

// ── the uploaded Excel files ─────────────────────────────────────────────────

const FILE_KEY = "my:file:";
const MAX_FILE_B64 = 4 * 1024 * 1024; // ~3 MB of Excel
// base64 of the file as sent by the page → the cleaned string, or null when it isn't a usable file
function fileData(v) {
  const s = typeof v === "string" ? v.replace(/\s+/g, "") : "";
  return s && s.length <= MAX_FILE_B64 && /^[A-Za-z0-9+/]+={0,2}$/.test(s) ? s : null;
}
async function saveFile(env, take, name, data) {
  await env.STORE.put(FILE_KEY + take.id, JSON.stringify({ name: String(name || "").slice(0, 120) || "stocktake.xlsx", data }));
  take.hasFile = true;
}
// GET /api/stock/my/file?take=<id> → { name, bytes } | null
export async function takeFile(env, id) {
  const f = await env.STORE.get(FILE_KEY + String(id || ""), "json");
  if (!f || !f.data) return null;
  const bin = atob(f.data);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return { name: f.name, bytes };
}
export async function loadTg(env) {
  const d = (await env.STORE.get(TG_KEY, "json")) || {};
  return { buys: d.buys || [], cooks: d.cooks || [] };
}
const saveTg = (env, d) => env.STORE.put(TG_KEY, JSON.stringify(d));
export const loadAliases = async (env) => (await env.STORE.get(ALIAS_KEY, "json")) || {};
export const loadShelf = async (env) => (await env.STORE.get(SHELF_KEY, "json")) || {};

// Copies new approvals from the bot's log; a waybill no longer approved there is dropped.
export async function syncApproved(env) {
  const saved = (await env.STORE.get(WB_KEY, "json")) || {};
  const items = { ...(saved.items || {}) };
  let changed = false;
  for (const r of await loadLog(env)) {
    if (r.kind !== "waybill" || !r.token) continue;
    if (r.status === "approved") {
      if (items[r.token]) continue;
      items[r.token] = {
        n: normalizeWaybillNumber(r.number) || String(r.number || ""), seller: r.seller || "", tin: r.sellerTin || "",
        at: toLocal(env, r.decidedAt || r.createdAt),
        lines: (r.rows || []).map((x) => [String(x.n || ""), String(x.c || ""), UNIT_IDS[String(x.u || "").trim()] || "", num(x.q), Math.round(num(x.p) * num(x.q) * 100) / 100]),
      };
      changed = true;
    } else if (items[r.token]) { delete items[r.token]; changed = true; }
  }
  if (changed) await env.STORE.put(WB_KEY, JSON.stringify({ items }));
  return items;
}

// ── approved waybill lines → storage items ───────────────────────────────────

// items: [{ id, unit }] → { per: Map(itemId → [line]), unmatched: [line] }
// line: { token, n, seller, at, name, code, qty, unit, sum, amt (item unit) | null, how }
export function assignWaybills(items, cfg, products, factors, wbs) {
  const pById = new Map(products.map((p) => [p.id, p]));
  const linked = [];
  for (const it of items) for (const pid of prodsOf(it.id, cfg.items?.[it.id])) {
    const p = pById.get(Number(pid));
    if (p) linked.push({ p, item: it });
  }
  const find = matcher(linked);
  const per = new Map(), unmatched = [];
  for (const [token, wb] of Object.entries(wbs)) {
    for (const [name, code, unitId, qty, sum] of wb.lines) {
      const line = { token, n: wb.n, seller: wb.seller, at: wb.at, name, code, qty, unit: rsUnitLabel(unitId) || "", sum, amt: null, how: null };
      const hit = linked.length ? find({ code, name }, wb.tin, wb.seller) : null;
      if (!hit) { unmatched.push(line); continue; }
      const c = convert({ unitId, qty }, hit.p, famOf(hit.item.unit), factors);
      line.amt = c.amt === null ? null : r3(c.amt);
      line.how = c.how;
      line.pid = hit.p.id;
      if (!per.has(hit.item.id)) per.set(hit.item.id, []);
      per.get(hit.item.id).push(line);
    }
  }
  for (const list of per.values()) list.sort((a, b) => a.at.localeCompare(b.at));
  unmatched.sort((a, b) => b.at.localeCompare(a.at));
  return { per, unmatched };
}

// ── Syrve: sales and write-offs per item and day, dishes sold per day ────────

// [from, to] inclusive → { by: { itemId: { day: [sales, writeoffs] } }, dish: { day: { dishId: sold } }, dishError }
async function olapOut(env, from, to) {
  return withSyrve(env, async (get, post) => {
    const stores = new Set();
    try { for (const s of xmlRecords(await get("/corporation/stores"), "corporateItemDto")) if (s.name) stores.add(s.name); } catch (_) {}
    const r = await post("/v2/reports/olap", {
      reportType: "TRANSACTIONS", buildSummary: false,
      groupByRowFields: ["Account.Name", "Product.Id", "TransactionType", "DateTime.Typed"], aggregateFields: ["Amount"],
      filters: {
        "DateTime.Typed": { filterType: "DateRange", periodType: "CUSTOM", from, to: addDays(to, 1), includeLow: true, includeHigh: false },
        TransactionType: { filterType: "IncludeValues", values: ["SESSION_WRITEOFF", "WRITEOFF"] },
      },
    });
    const by = {};
    for (const row of r.data || []) {
      // the store side (the store's account) carries what goes out: Amount < 0
      if (!(stores.size ? stores.has(row["Account.Name"]) : num(row.Amount) < 0)) continue;
      const id = String(row["Product.Id"] || "").toLowerCase();
      const day = isoDay(row["DateTime.Typed"]);
      if (!id || !day) continue;
      const x = ((by[id] ||= {})[day] ||= [0, 0]);
      x[row.TransactionType === "WRITEOFF" ? 1 : 0] -= num(row.Amount);
    }
    // dishes sold per day (the same SALES report as the Menu tab) — for tracked semi-finished goods
    const dish = {};
    let dishError = "";
    try {
      const s = await post("/v2/reports/olap", {
        reportType: "SALES", buildSummary: false, groupByRowFields: ["DishId", "OpenDate.Typed"], aggregateFields: ["DishAmountInt"],
        filters: {
          "OpenDate.Typed": { filterType: "DateRange", periodType: "CUSTOM", from, to: addDays(to, 1), includeLow: true, includeHigh: false },
          OrderDeleted: { filterType: "IncludeValues", values: ["NOT_DELETED"] },
        },
      });
      for (const row of s.data || []) {
        const id = String(row.DishId || "").toLowerCase(), day = isoDay(row["OpenDate.Typed"]), n = num(row.DishAmountInt);
        if (id && day && n) (dish[day] ||= {})[id] = ((dish[day] || {})[id] || 0) + n;
      }
    } catch (e) { dishError = String(e.message || e).slice(0, 200); }
    return { by, dish, dishError };
  });
}

// Finished days are reused for 30 minutes (a write-off act can be typed in later), today for a minute.
export async function rangeOut(env, from, to, fresh = false) {
  const today = localDate(env);
  if (to > today) to = today;
  const by = {}, dish = {};
  let dishError = "";
  if (!from || from > to) return { by, dish, dishError };
  const merge = (part) => {
    for (const [id, days] of Object.entries(part.by)) Object.assign((by[id] ||= {}), days);
    Object.assign(dish, part.dish || {});
    if (part.dishError) dishError = part.dishError;
  };
  const yesterday = addDays(today, -1);
  if (from <= yesterday) merge(await cached(env, `myout2:${from}:${to < yesterday ? to : yesterday}`, 1800, fresh, () => olapOut(env, from, to < yesterday ? to : yesterday)));
  if (to === today) merge(await cached(env, `myout2:${today}:${today}`, 60, fresh, () => olapOut(env, today, today)));
  return { by, dish, dishError };
}

// ── semi-finished goods: recipes ─────────────────────────────────────────────

const isSemi = (base, id) => base?.products?.[id]?.[2] === "PREPARED";
const hasRecipe = (base, id) => !!base?.charts?.[id]?.items?.length;
// "write off the ingredients" (Syrve's ASSEMBLE); a card without a value counts as that too
const assembles = (c) => !/DIRECT|PRODUCT/i.test(String(c?.writeoff || ""));

// What Syrve writes off for `q` of a product at a sale: ingredients all the way down, except under a card
// that writes off the product itself.
function syrveLeaves(base, pid, q, out, depth = 0) {
  const c = base.charts[pid];
  if (depth < 8 && c && c.items.length && assembles(c)) {
    for (const [cid, g] of c.items) syrveLeaves(base, cid, (q * g) / c.out, out, depth + 1);
  } else out[pid] = (out[pid] || 0) + q;
  return out;
}

// Per item and day, what MyStorage takes out on top of Syrve because of tracked semi-finished goods:
// + the semi-finished good used by the dishes sold, − the ingredients Syrve wrote off for it.
// since: { semiId: first day it is tracked }
export function semiFix(base, dishDays, since) {
  const fix = {};
  if (!base || !Object.keys(since).length) return fix;
  const add = (id, day, q) => { const x = (fix[id] ||= {}); x[day] = (x[day] || 0) + q; };
  const walk = (pid, q, day, depth) => {
    const c = base.charts[pid];
    if (!c || depth > 8) return;
    for (const [cid, g] of c.items) {
      const x = (q * g) / c.out;
      if (since[cid] && day >= since[cid]) {
        add(cid, day, x);
        for (const [leaf, lq] of Object.entries(syrveLeaves(base, cid, x, {}))) add(leaf, day, -lq);
      } else if (isSemi(base, cid) && hasRecipe(base, cid)) walk(cid, x, day, depth + 1);
    }
  };
  for (const [day, dishes] of Object.entries(dishDays || {})) for (const [d, n] of Object.entries(dishes)) walk(d, n, day, 0);
  return fix;
}

// What cooking `qty` of a semi-finished good takes from the warehouse: its recipe's gross amounts; a
// tracked semi-finished ingredient is taken as itself, an untracked one through its own recipe.
export function cookUses(base, id, qty, tracked) {
  const uses = {};
  const go = (pid, q, depth) => {
    const c = base.charts[pid];
    for (const [cid, g] of c.items) {
      const x = (q * g) / c.out;
      if (!tracked.has(cid) && depth < 8 && isSemi(base, cid) && hasRecipe(base, cid)) go(cid, x, depth + 1);
      else uses[cid] = (uses[cid] || 0) + x;
    }
  };
  if (base && hasRecipe(base, id)) go(id, qty, 0);
  return Object.entries(uses).map(([k, v]) => [k, Math.round(v * 1e6) / 1e6]);
}

// The first day each semi-finished good is tracked: counted at the start, cooked, or edited by hand.
function trackedSince(state, tg, base) {
  const since = {};
  if (!state.t0) return since;
  const from = state.t0 + "T00:00";
  const mark = (id, at) => { if (!isSemi(base, id) || at < from) return; const d = at.slice(0, 10); if (!since[id] || d < since[id]) since[id] = d; };
  for (const id of Object.keys(state.base)) mark(id, from);
  for (const c of tg.cooks) if (c.item && c.qty !== null) mark(c.item, c.at);
  for (const [id, list] of Object.entries(state.edits)) for (const e of list) mark(id, e[0]);
  return since;
}
export async function trackedNow(env) {
  const [state, tg, base] = await Promise.all([loadState(env), loadTg(env), loadSemiBase(env).catch(() => null)]);
  return new Set(Object.keys(trackedSince(state, tg, base)));
}

// ── one item's amount ────────────────────────────────────────────────────────

// Telegram entries and semi-finished corrections per item: { buys: [[at, qty]], cooks: [[at, qty]], uses: [[at, qty]], fix: { day: qty } }
function tgPer(tg, fix) {
  const per = {};
  const get = (id) => (per[id] ||= { buys: [], cooks: [], uses: [], fix: {} });
  for (const b of tg.buys) if (b.item && b.qty !== null) get(b.item).buys.push([b.at, b.qty]);
  for (const c of tg.cooks) {
    if (!c.item || c.qty === null) continue;
    get(c.item).cooks.push([c.at, c.qty]);
    for (const [id, q] of c.uses || []) get(id).uses.push([c.at, q]);
  }
  for (const [id, days] of Object.entries(fix)) get(id).fix = days;
  return per;
}

// MyStorage of one item at boundary B (exclusive; "9999-12-31" = now).
export function itemAt(id, state, lines, outDays, B = "9999-12-31", x = null) {
  const t0 = state.t0, from = t0 + "T00:00", lim = B + "T00:00";
  const inside = (at) => at >= from && at < lim;
  let inQ = 0, warn = 0, lastIn = null;
  for (const l of lines) {
    if (!inside(l.at)) continue;
    if (l.amt === null) { warn++; continue; }
    inQ += l.amt;
    lastIn = { at: l.at, amt: l.amt, n: l.n };
  }
  let buy = 0, cook = 0, used = 0;
  for (const [at, q] of x?.buys || []) if (inside(at)) { buy += q; if (!lastIn || at >= lastIn.at) lastIn = { at, amt: q, n: "" }; }
  for (const [at, q] of x?.cooks || []) if (inside(at)) cook += q;
  for (const [at, q] of x?.uses || []) if (inside(at)) used += q;
  let sale = 0, wo = 0;
  for (const [d, [s, w]] of Object.entries(outDays || {})) if (d >= t0 && d < B) { sale += s; wo += w; }
  for (const [d, q] of Object.entries(x?.fix || {})) if (d >= t0 && d < B) sale += q;
  const edits = (state.edits[id] || []).filter((e) => inside(e[0]));
  const edit = edits.reduce((a, e) => a + e[1], 0);
  const base = state.base[id];
  // counted at the start, or anything arrived / cooked / edited since (as in the owner's example: flour and
  // tomatoes weren't counted, they appear when they arrive)
  const tracked = base !== undefined || edits.length > 0 || lastIn !== null || (x?.cooks || []).some(([at]) => inside(at));
  const raw = (base || 0) + inQ + buy + cook - used - sale - wo + edit;
  return { tracked, my: tracked ? r3(raw) : null, raw, base: base ?? null, in: r3(inQ), buy: r3(buy), cook: r3(cook - used), sale: r3(sale), wo: r3(wo), edit: r3(edit), warn, lastIn };
}

// Everything MyStorage needs, with Syrve read up to `outTo`.
async function inputs(env, ctx, outTo, fresh = false) {
  const [state, wbs, factors, tg] = await Promise.all([loadState(env), syncApproved(env), env.STORE.get(FACTOR_KEY, "json"), loadTg(env)]);
  const { per, unmatched } = assignWaybills(ctx.items, ctx.cfg, ctx.products, factors || {}, wbs);
  let out = { by: {}, dish: {}, dishError: "" }, error = "", base = null;
  if (state.t0) {
    try { out = await rangeOut(env, state.t0, outTo, fresh); } catch (e) { error = String(e.message || e).slice(0, 200); }
  }
  if (tg.cooks.length || Object.keys(state.base).length || Object.keys(state.edits).length) {
    try { base = await loadSemiBase(env); } catch (e) { error = error || String(e.message || e).slice(0, 200); }
  }
  const since = trackedSince(state, tg, base);
  const fix = Object.keys(since).length ? semiFix(base, out.dish, since) : {};
  return { state, per, unmatched, out, tg, x: tgPer(tg, fix), since, error: error || (Object.keys(since).length ? out.dishError : "") };
}

// Everything the Storage list needs: { info, byId: { itemId: itemAt(...) } }
export async function buildMy(env, { items, cfg, products, fresh = false }) {
  const inp = await inputs(env, { items, cfg, products }, localDate(env), fresh);
  const { state, unmatched } = inp;
  const info = { t0: state.t0, unmatched: unmatched.filter((l) => !state.t0 || l.at >= state.t0 + "T00:00").length, error: inp.error };
  const byId = {};
  if (!state.t0) return { info, byId };
  const shelf = await loadShelf(env);
  for (const it of items) {
    const m = itemAt(it.id, state, inp.per.get(it.id) || [], inp.out.by[it.id], "9999-12-31", inp.x[it.id]);
    if (inp.since[it.id]) { m.semi = true; m.exp = oldestExpiry(inp.tg.cooks.filter((c) => c.item === it.id), m.my, shelf[it.id]); }
    byId[it.id] = m;
  }
  info.tracked = Object.values(byId).filter((x) => x.tracked).length;
  info.unlinkedTg = inp.tg.buys.concat(inp.tg.cooks).filter((e) => (!e.item || e.qty === null) && (!state.t0 || e.at >= state.t0 + "T00:00")).length;
  return { info, byId };
}

// The expiry of a batch: cooked day + shelf life (the one in force when it was cooked, else today's)
const expiryOf = (c, shelfNow) => {
  const d = c.shelf ?? shelfNow;
  return d === undefined || d === null || d === "" ? null : addDays(c.at.slice(0, 10), Number(d));
};
// The oldest batch still in stock if the oldest are used first: the newest batches that make up `amount`.
function oldestExpiry(cooks, amount, shelfNow) {
  if (amount === null || amount <= 0) return null;
  let left = amount, last = null;
  for (const c of [...cooks].filter((c) => c.qty > 0).sort((a, b) => b.at.localeCompare(a.at))) {
    last = c; left -= c.qty;
    if (left <= 1e-9) break;
  }
  return last ? expiryOf(last, shelfNow) : null;
}

// ── hand edits ───────────────────────────────────────────────────────────────

// delta on top of the computed amount; from / to = MyStorage before and after (for History)
export async function addEdit(env, id, delta, from, to, note = "") {
  const state = await loadState(env);
  if (!state.t0) throw new Error("no_start");
  const t0Stamp = state.t0 + "T00:00";
  const now = nowStamp(env);
  const list = state.edits[id] || [];
  list.push([now < t0Stamp ? t0Stamp : now, r3(delta), from === null ? null : r3(from), r3(to), String(note).slice(0, 80)]);
  state.edits[id] = list.slice(-MAX_EDITS);
  await saveState(env, state);
}

// ── stocktakes ───────────────────────────────────────────────────────────────

const normText = (s) => String(s || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

// body: { day, mode: "open" | "close", file, rows: [{ id?, name?, counted }] }
// syrveAt(B) → { products: [[id, name, unit, group]], bal: { id: { store: amount } } } at boundary B
// ctx: { items, cfg, products } (for the waybill lines)
export async function importTake(env, body, syrveAt, ctx) {
  const today = localDate(env);
  const day = String(body.day || "");
  if (!isDay(day) || day > today) throw new Error("bad_day");
  const mode = body.mode === "close" ? "close" : "open";
  const B = mode === "close" ? addDays(day, 1) : day;
  const state = await loadState(env);
  if (state.t0 && B < state.t0) throw new Error("before_start");

  const syrve = await syrveAt(B);
  const byId = new Map(), byName = new Map();
  for (const p of syrve.products) { byId.set(p[0], p); if (!byName.has(normText(p[1]))) byName.set(normText(p[1]), p); }
  const counted = new Map(), miss = [];
  for (const r of Array.isArray(body.rows) ? body.rows.slice(0, 3000) : []) {
    const raw = String(r.counted ?? "").trim();
    if (raw === "") continue; // not counted
    const v = Number(raw.replace(",", "."));
    const p = byId.get(String(r.id || "").trim().toLowerCase()) || byName.get(normText(r.name));
    if (!p || !Number.isFinite(v)) { miss.push(String(r.name || r.id || "").slice(0, 80)); continue; }
    counted.set(p[0], r3(v));
  }
  if (!counted.size) throw new Error("no_rows");

  const first = !state.t0;
  let myAt = () => null;
  if (!first) {
    const inp = await inputs(env, ctx, addDays(B, -1));
    myAt = (id) => itemAt(id, state, inp.per.get(id) || [], inp.out.by[id], B, inp.x[id]).my;
  }
  const rows = [];
  for (const [id, c] of counted) {
    const p = byId.get(id);
    const s = r3(Object.values(syrve.bal[id] || {}).reduce((a, b) => a + b, 0));
    rows.push([id, p[1], p[2], c, s, myAt(id)]);
  }
  rows.sort((a, b) => a[1].localeCompare(b[1]));
  const take = { id: crypto.randomUUID().slice(0, 8), at: nowStamp(env), day, mode, b: B, file: String(body.file || "").slice(0, 120), first, rows, miss: miss.slice(0, 100), done: {} };
  const data = fileData(body.data);
  if (data) await saveFile(env, take, take.file, data);
  if (first) await saveState(env, { t0: B, base: Object.fromEntries(counted), edits: {} });
  const takes = await loadTakes(env);
  takes.unshift(take);
  await saveTakes(env, takes);
  return take;
}

// The mismatch lines of a stocktake: side "s" = against Syrve, "m" = against MyStorage.
export function takeLines(take) {
  const out = [];
  for (const [id, name, unit, counted, syrve, my] of take.rows) {
    if (!eq(counted, syrve)) out.push({ side: "s", id, name, unit, counted, other: syrve, diff: r3(counted - syrve), done: take.done[`s:${id}`] || "" });
    if (my !== null && my !== undefined && !eq(counted, my)) out.push({ side: "m", id, name, unit, counted, other: my, diff: r3(counted - my), done: take.done[`m:${id}`] || "" });
  }
  return out;
}

// body: { action: "confirm", take, side, ids } | { action: "fix", take, id } | { action: "delete", take }
//     | { action: "file", take, name, data }  (keeps the Excel file of a stocktake uploaded before files were kept)
// fix = MyStorage gets the counted amount (a hand edit of counted − MyStorage at the count time).
export async function takeAction(env, body, currentMy) {
  const takes = await loadTakes(env);
  const take = takes.find((t) => t.id === body.take);
  if (!take) throw new Error("not_found");
  const stamp = nowStamp(env);
  if (body.action === "confirm") {
    const side = body.side === "m" ? "m" : "s";
    for (const id of Array.isArray(body.ids) ? body.ids : []) {
      if (take.rows.some((r) => r[0] === id)) take.done[`${side}:${id}`] = stamp;
    }
  } else if (body.action === "fix") {
    const row = take.rows.find((r) => r[0] === body.id);
    if (!row || row[5] === null || row[5] === undefined) throw new Error("not_found");
    const delta = r3(row[3] - row[5]);
    const now = await currentMy(row[0]);
    if (delta) await addEdit(env, row[0], delta, now, now === null ? delta : now + delta, `= ${take.day}`);
    take.done[`m:${row[0]}`] = stamp;
  } else if (body.action === "delete") {
    // only the newest one; deleting the first stocktake takes MyStorage back to "not started"
    if (takes[0].id !== take.id) throw new Error("not_latest");
    takes.shift();
    if (take.first) await saveState(env, { t0: "", base: {}, edits: {} });
    if (take.hasFile) await env.STORE.delete(FILE_KEY + take.id);
    await saveTakes(env, takes);
    return;
  } else if (body.action === "file") {
    const data = fileData(body.data);
    if (!data) throw new Error("bad_file");
    await saveFile(env, take, body.name || take.file, data);
    if (!take.file) take.file = String(body.name || "").slice(0, 120);
  } else throw new Error("bad_action");
  await saveTakes(env, takes);
}

// ── the MyStorage tab: stocktakes, History, waybill lines nobody links ───────

export async function myOverview(env, ctx) {
  const [state, takes, wbs, factors] = await Promise.all([loadState(env), loadTakes(env), syncApproved(env), env.STORE.get(FACTOR_KEY, "json")]);
  const { unmatched } = assignWaybills(ctx.items, ctx.cfg, ctx.products, factors || {}, wbs);
  const names = new Map(ctx.items.map((it) => [it.id, [it.name, it.unit]]));
  const edits = [];
  for (const [id, list] of Object.entries(state.edits)) {
    for (const [at, delta, from, to, note] of list) edits.push({ id, name: names.get(id)?.[0] || id, unit: names.get(id)?.[1] || "", at, delta, from, to, note });
  }
  edits.sort((a, b) => b.at.localeCompare(a.at));
  return {
    t0: state.t0, today: localDate(env),
    takes: takes.map((t) => ({ id: t.id, at: t.at, day: t.day, mode: t.mode, file: t.file, hasFile: !!t.hasFile, first: t.first, count: t.rows.length, miss: t.miss, lines: takeLines(t) })),
    edits: edits.slice(0, 300),
    unmatched: unmatched.filter((l) => !state.t0 || l.at >= state.t0 + "T00:00").slice(0, 100),
  };
}

// One item's movements in [from, to] (days, inclusive), oldest first, with the amount before and after.
export async function myItem(env, id, from, to, ctx) {
  const it = ctx.items.find((x) => x.id === id);
  if (!it) throw new Error("not_found");
  const today = localDate(env);
  const inp = await inputs(env, ctx, today);
  const { state, tg } = inp;
  const lines = inp.per.get(id) || [];
  const res = { id, name: it.name, unit: it.unit, t0: state.t0, from, to, moves: [], prods: prodsOf(id, ctx.cfg.items?.[id]).map(Number) };
  if (!state.t0) { res.waiting = lines.slice(-30); return res; }
  if (from < state.t0) from = state.t0;
  if (to > today) to = today;
  res.from = from; res.to = to;
  const t0s = state.t0 + "T00:00";
  const names = new Map(ctx.items.map((x) => [x.id, x.name]));
  const moves = [];
  if (state.base[id] !== undefined) moves.push({ at: t0s, kind: "start", qty: state.base[id] });
  for (const l of lines) if (l.at >= t0s) moves.push({ at: l.at, kind: "in", qty: l.amt, n: l.n, seller: l.seller, name: l.name, code: l.code, raw: l.qty, rawUnit: l.unit, how: l.how, sum: l.sum });
  for (const b of tg.buys) if (b.item === id && b.qty !== null && b.at >= t0s) moves.push({ at: b.at, kind: "buy", qty: b.qty, by: b.by, name: b.name, raw: b.rawQty, rawUnit: b.rawUnit, total: b.total });
  for (const c of tg.cooks) {
    if (c.qty === null || !c.item || c.at < t0s) continue;
    if (c.item === id) moves.push({ at: c.at, kind: "cook", qty: c.qty, by: c.by, name: c.name });
    for (const [u, q] of c.uses || []) if (u === id) moves.push({ at: c.at, kind: "used", qty: -r3(q), exact: -q, by: c.by, name: names.get(c.item) || c.name });
  }
  // a day's sales: Syrve's, plus the semi-finished correction (exact: the running balance adds unrounded totals)
  const days = inp.out.by[id] || {}, fix = inp.x[id]?.fix || {};
  for (const d of new Set([...Object.keys(days), ...Object.keys(fix)])) {
    if (d < state.t0) continue;
    const [s, w] = days[d] || [0, 0], f = fix[d] || 0;
    if (Math.abs(s + f) > 1e-9) moves.push({ at: d + "T23:59", kind: "sale", qty: -r3(s + f), exact: -(s + f), semi: Math.abs(f) > 1e-9 });
    if (Math.abs(w) > 1e-9) moves.push({ at: d + "T23:58", kind: "wo", qty: -r3(w), exact: -w });
  }
  for (const [at, delta, f, t, note] of state.edits[id] || []) if (at >= t0s) moves.push({ at, kind: "edit", qty: delta, from: f, to: t, note });
  moves.sort((a, b) => a.at.localeCompare(b.at));
  let run = 0;
  for (const m of moves) {
    m.before = r3(run);
    if (m.qty !== null) run += m.exact ?? m.qty;
    m.after = r3(run);
    delete m.exact;
  }
  res.moves = moves.filter((m) => m.at.slice(0, 10) >= from && m.at.slice(0, 10) <= to);
  return res;
}

// ── Telegram: „მივიღეთ:“ (bazaar purchase) and „მოვამზადეთ:“ (cooked) messages ──

const KINDS = [[/^(მივიღეთ|ვიყიდეთ|bought)(?=[\s:：.,-]|$)/iu, "buy"], [/^(მოვამზადეთ|cooked)(?=[\s:：.,-]|$)/iu, "cook"]];
const UNIT_WORDS = "კილოგრამი|კილო|კ\\.გ|კგ|kg|გრამი|გრ|gr|გ|g|ლარად|ლარის|ლარი|₾|gel|lari|მლ|ml|ლიტრი|ლ|lt|l|ცალი|ცალ|ც|pcs|pc|ქილა|ქილ|შეკვრა|შეკ|ბოთლი|პაკეტი|ყუთი";
const CHUNK = new RegExp(`(?<![\\d.,])(\\d+(?:[.,]\\d+)?)(?![\\d.,%])(?!\\s*%)\\s*(${UNIT_WORDS})?(?![\\p{L}])`, "giu");
const CURRENCY = /^(₾|ლარი|ლარად|ლარის|gel|lari)$/i;
const UNITS = [[/^(კგ|კ\.გ|კილო|კილოგრამი|kg)$/i, "kg", 1, "კგ"], [/^(გრ|გრამი|გ|g|gr)$/i, "kg", 0.001, "გრ"], [/^(ლ|ლიტრი|l|lt)$/i, "l", 1, "ლ"],
  [/^(მლ|ml)$/i, "l", 0.001, "მლ"], [/^(ც|ცალი|ცალ|pcs|pc)$/i, "pc", 1, "ცალი"]];
const unitOf = (u) => { for (const [re, fam, f, label] of UNITS) if (re.test(u)) return { fam, f, label }; return u ? { fam: "", f: 0, label: u } : null; };

export function myKind(text) {
  const first = String(text || "").trim().split("\n")[0].trim();
  for (const [re, kind] of KINDS) if (re.test(first)) return kind;
  return null;
}

// One line: name, amount (+ unit) and, for a purchase, the price paid for the line (₾ / ლარი, or the last number).
export function parseMyLine(raw, kind) {
  const line = String(raw).replace(/^\s*(?:[-•*·–—]+|\d+[.)](?=\s))\s*/, "").trim();
  if (!line) return null;
  const chunks = [...line.matchAll(CHUNK)].map((m) => ({ n: Number(m[1].replace(",", ".")), u: m[2] || "", i: m.index, len: m[0].length }));
  let price = null;
  const cur = chunks.findIndex((c) => CURRENCY.test(c.u));
  if (cur >= 0) price = chunks[cur];
  const rest = chunks.filter((_, k) => k !== cur);
  if (!price && kind === "buy" && rest.length >= 2) price = rest.pop();
  const q = rest[0] || null;
  let name = line;
  for (const c of [q, price].filter(Boolean).sort((a, b) => b.i - a.i)) name = name.slice(0, c.i) + " " + name.slice(c.i + c.len);
  name = name.replace(/[-–—:=,;]+/g, " ").replace(/(^|\s)[x×](?=\s|$)/g, " ").replace(/\s+/g, " ").trim();
  if (!/\p{L}/u.test(name)) return null;
  const u = q ? unitOf(q.u) : null;
  return { raw: line, name, qty: q ? q.n : null, unit: u ? u.label : "", fam: u ? u.fam : "", f: u ? u.f : 0, total: price ? price.n : null };
}

export function parseMyMessage(text, kindHint = null) {
  const all = String(text || "").split("\n").map((l) => l.trim()).filter(Boolean);
  if (!all.length) return null;
  let kind = kindHint;
  for (const [re, k] of KINDS) {
    const m = all[0].match(re);
    if (m) { kind = k; all[0] = all[0].slice(m[0].length).replace(/^[\s:：.,-]+/, ""); break; }
  }
  if (!kind) return null;
  const lines = all.filter(Boolean).slice(0, 40).map((l) => parseMyLine(l, kind)).filter(Boolean);
  return { kind, lines };
}

const clean = (s) => String(s || "").replace(/ნ\s*\/\s*ფ/g, " ").replace(/\*/g, " ");
// The storage item a written name means: a name linked on the website, else the closest name
// (semi-finished goods first for „მოვამზადეთ:“, the rest first for „მივიღეთ:“).
export function resolveName(name, kind, items, aliases) {
  const a = aliases[normName(name)];
  if (a) { const it = items.find((i) => i.id === a); if (it) return it; }
  const cands = items.map((it) => ({ name: clean(it.name), nameRs: it.name, it }));
  const pref = cands.filter((c) => (kind === "cook" ? c.it.semi : !c.it.semi));
  const hit = matchProduct(pref, clean(name)) || matchProduct(cands, clean(name));
  return hit ? hit.it : null;
}
// A written amount in the item's unit (no unit written = the item's unit); null when it can't be converted.
export function toItemQty(line, item) {
  if (line.qty === null || !(line.qty > 0)) return null;
  if (!line.unit) return line.qty;
  const fam = famOf(item.unit);
  return line.fam && line.fam === fam ? Math.round(line.qty * line.f * 1e6) / 1e6 : null;
}

// Lines ready for the bot's summary: item, amount in its unit, price per unit and the change since the
// item's previous purchase; expiry for a cooked batch.
export async function resolveMessage(env, kind, lines, items) {
  const [aliases, tg, shelf] = await Promise.all([loadAliases(env), loadTg(env), loadShelf(env)]);
  const today = localDate(env);
  return lines.map((l) => {
    const it = resolveName(l.name, kind, items, aliases);
    const qty = it ? toItemQty(l, it) : null;
    const r = { ...l, item: it ? it.id : null, itemName: it ? it.name : "", itemUnit: it ? it.unit : "", itemQty: qty };
    if (kind === "buy" && it && qty && l.total) {
      r.unitPrice = r2(l.total / qty);
      const prev = tg.buys.filter((b) => b.item === it.id && b.qty && b.total).sort((a, b) => b.at.localeCompare(a.at))[0];
      if (prev) r.prevPrice = r2(prev.total / prev.qty);
    }
    if (kind === "cook" && it && shelf[it.id] !== undefined) r.exp = addDays(today, Number(shelf[it.id]));
    return r;
  });
}

// ✅: the confirmed lines are kept; a cooked batch also fixes the ingredients it took (recipe × amount).
export async function addTgEntries(env, kind, lines, by) {
  const tg = await loadTg(env);
  const at = nowStamp(env);
  let base = null, tracked = new Set(), shelf = {};
  if (kind === "cook") {
    [base, tracked, shelf] = await Promise.all([loadSemiBase(env).catch(() => null), trackedNow(env), loadShelf(env)]);
    for (const l of lines) if (l.item && l.itemQty !== null) tracked.add(l.item); // cooked now = tracked from now
  }
  const list = kind === "cook" ? tg.cooks : tg.buys;
  for (const l of lines) {
    const e = { id: crypto.randomUUID().slice(0, 8), at, by: String(by || "").slice(0, 60), name: l.name.slice(0, 80), rawQty: l.qty, rawUnit: l.unit,
      item: l.item || null, qty: l.itemQty ?? null };
    if (kind === "buy") e.total = l.total ?? null;
    else {
      e.shelf = e.item && shelf[e.item] !== undefined ? Number(shelf[e.item]) : null;
      e.uses = e.item && e.qty !== null && base ? cookUses(base, e.item, e.qty, tracked) : [];
    }
    list.push(e);
  }
  await saveTg(env, tg);
}

// ── the website: purchases and cooked batches ────────────────────────────────

// Our latest price per unit of an item at a time: bazaar purchases, approved waybills, cooked batches.
function priceBook(tg, per, cookCost) {
  const book = {};
  const add = (id, at, p, src) => { if (p > 0 && Number.isFinite(p)) (book[id] ||= []).push([at, p, src]); };
  for (const b of tg.buys) if (b.item && b.qty && b.total) add(b.item, b.at, b.total / b.qty, "buy");
  for (const [id, lines] of per) for (const l of lines) if (l.amt && l.sum) add(id, l.at, l.sum / l.amt, "wb");
  for (const [id, list] of Object.entries(cookCost)) for (const [at, p] of list) add(id, at, p, "cook");
  for (const list of Object.values(book)) list.sort((a, b) => a[0].localeCompare(b[0]));
  return (id, at) => {
    const list = book[id] || [];
    let hit = null;
    for (const x of list) { if (x[0] <= at) hit = x; else break; }
    return hit;
  };
}

// GET /api/stock/my/tg?from&to → purchases and batches of the period and the one before it (same length)
export async function myTg(env, from, to, ctx) {
  const [tg, shelf, aliases, wbs, factors] = await Promise.all([loadTg(env), loadShelf(env), loadAliases(env), syncApproved(env), env.STORE.get(FACTOR_KEY, "json")]);
  const { per } = assignWaybills(ctx.items, ctx.cfg, ctx.products, factors || {}, wbs);
  const len = Math.round((Date.parse(to) - Date.parse(from)) / 86400000) + 1;
  const prevFrom = addDays(from, -len), prevTo = addDays(from, -1);
  const inRange = (e) => e.at.slice(0, 10) >= prevFrom && e.at.slice(0, 10) <= to;
  const names = new Map(ctx.items.map((it) => [it.id, it]));

  // batch costs, oldest first, so a batch can use an earlier batch of its semi-finished ingredient
  const cooks = [...tg.cooks].sort((a, b) => a.at.localeCompare(b.at));
  const need = new Set();
  let menuBase = null, costs = null, pending = 0, costError = "";
  const cookCost = {};
  const ourPrice = () => priceBook(tg, per, cookCost);
  // first pass: which ingredients have no price of ours at all → Syrve's cost price
  let price = ourPrice();
  for (const c of cooks) for (const [id] of c.uses || []) if (!price(id, c.at)) need.add(id);
  if (need.size) {
    try {
      menuBase = await loadBase(env);
      costs = await syrveCosts(env, menuBase, () => [...need].filter((id) => !(menuBase.charts[id]?.items?.length)), COST_BUDGET);
      pending = [...need].filter((id) => !(menuBase.charts[id]?.items?.length) && !costs.store.unit[id]).length;
      costError = costs.error || "";
    } catch (e) { costError = String(e.message || e).slice(0, 200); }
  }
  const outCooks = [];
  for (const c of cooks) {
    price = ourPrice();
    let total = 0, partial = false;
    const lines = (c.uses || []).map(([id, q]) => {
      const ours = price(id, c.at);
      let p = ours ? ours[1] : null, src = ours ? ours[2] : "";
      if (p === null && costs) { const u = unitCost(menuBase, costs, id); if (u.cost !== null && !u.partial) { p = u.cost; src = "syrve"; } }
      if (p === null) partial = true; else total += p * q;
      return { id, name: names.get(id)?.name || id, unit: names.get(id)?.unit || "", qty: r3(q), price: p === null ? null : r2(p), cost: p === null ? null : r2(p * q), src };
    });
    const cost = c.uses?.length ? r2(total) : null;
    if (c.item && c.qty > 0 && cost !== null && !partial) (cookCost[c.item] ||= []).push([c.at, total / c.qty]);
    if (inRange(c)) outCooks.push({ ...c, itemName: names.get(c.item)?.name || "", unit: names.get(c.item)?.unit || "", cost, partial,
      perUnit: cost !== null && c.qty ? r2(total / c.qty) : null, exp: expiryOf(c, shelf[c.item]), lines });
  }
  const buys = tg.buys.filter(inRange).map((b) => ({ ...b, itemName: names.get(b.item)?.name || "", unit: names.get(b.item)?.unit || "",
    unitPrice: b.qty && b.total ? r2(b.total / b.qty) : null }));
  const unlinked = [...tg.buys.map((e) => ({ ...e, kind: "buy" })), ...tg.cooks.map((e) => ({ ...e, kind: "cook" }))]
    .filter((e) => !e.item || e.qty === null).sort((a, b) => b.at.localeCompare(a.at)).slice(0, 100);
  return {
    from, to, prevFrom, prevTo, buys, cooks: outCooks.reverse(), shelf, unlinked, pending, costError,
    items: ctx.items.map((it) => ({ id: it.id, name: it.name, unit: it.unit, semi: !!it.semi })),
    aliases: Object.keys(aliases).length,
  };
}

// POST /api/stock/my/tg: { action: "link", kind, id, item } | { action: "delete", kind, id } | { action: "shelf", item, days }
export async function myTgAction(env, body, ctx) {
  if (body.action === "shelf") {
    const shelf = await loadShelf(env);
    const v = String(body.days ?? "").trim();
    if (v === "") delete shelf[body.item];
    else { const d = Number(v); if (!Number.isInteger(d) || d < 0 || d > 3650) throw new Error("bad_number"); shelf[body.item] = d; }
    await env.STORE.put(SHELF_KEY, JSON.stringify(shelf));
    return;
  }
  const tg = await loadTg(env);
  const list = body.kind === "cook" ? tg.cooks : tg.buys;
  const e = list.find((x) => x.id === body.id);
  if (!e) throw new Error("not_found");
  if (body.action === "delete") {
    list.splice(list.indexOf(e), 1);
  } else if (body.action === "link") {
    const it = ctx.items.find((x) => x.id === body.item);
    if (!it) throw new Error("not_found");
    const aliases = await loadAliases(env);
    aliases[normName(e.name)] = it.id;
    await env.STORE.put(ALIAS_KEY, JSON.stringify(aliases));
    // every entry with that name and no item yet takes the link (amount converted to the item's unit)
    const tracked = body.kind === "cook" ? await trackedNow(env) : null;
    const base = body.kind === "cook" ? await loadSemiBase(env).catch(() => null) : null;
    for (const x of list) {
      if (x !== e && (x.item || normName(x.name) !== normName(e.name))) continue;
      x.item = it.id;
      const u = unitOf(x.rawUnit);
      x.qty = toItemQty({ qty: x.rawQty, unit: x.rawUnit, fam: u?.fam || "", f: u?.f || 0 }, it);
      if (body.kind === "cook") { tracked.add(it.id); x.uses = x.qty !== null && base ? cookUses(base, it.id, x.qty, tracked) : []; }
    }
  } else throw new Error("bad_action");
  await saveTg(env, tg);
}
