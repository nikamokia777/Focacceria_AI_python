// stock.js — the Storage tab in PriceCheck: Syrve's stores and MyStorage (our own count, mystorage.js).
//
// Syrve is only READ. Each item shows Syrve's amount and MyStorage's; typing a new MyStorage amount
// stores a hand edit (typed − MyStorage), so arrivals and sales keep counting from it.
//
// Each product can have a minimum; when its amount (MyStorage, or Syrve's while MyStorage doesn't
// count the item yet) falls to it, the bot posts an alarm in the employees' group with Approve /
// Disapprove (see telegram.js). The alarm fires once and re-arms when the amount is above the minimum again.
//
// A past day (calendar, „Syrve“ view) is read-only: Syrve's stock at the end of that day, like Syrve
// Office's "Stock balance as of <day>"; MyStorage, minimums and alarms belong to today only.
//
// GET/POST /api/stock            the list (POST: { id, min?, prio?, link?, prods?, my? } or { store })
// GET/POST /api/stock/my         stocktakes, History, unlinked waybill lines (POST: import / confirm / fix / delete / file)
// GET      /api/stock/my/file    the Excel file a stocktake was uploaded from (?take)
// GET      /api/stock/my/item    one item's MyStorage movements (?id&from&to)
// GET/POST /api/stock/my/tg      Telegram purchases and cooked batches (?from&to; POST: link / delete / shelf)
//
// KV keys:
//   stock:cfg                 { store, items: { <syrveProductId>: { min, prio, link, prods } } }
//                             (prods: the products whose approved waybills count in MyStorage, see stockrs.js)
//   stock:alarms              { <syrveProductId>: { token, state: "open" | "approved" | "rejected", at } }
//   stockalarm:<token>        one alarm message in Telegram (telegram.js)
//   dash:cache:stock2         today's Syrve answer (reused for 1 minute)
//   dash:cache:stock2:<day>   a past day's Syrve answer (reused for 10 minutes)

import { withSyrve, xmlRecords, nowLocal, localDate, ddmmyyyy } from "./dashboard.js";
import { loadBasePrices } from "./store.js";
import { matchProduct, normName } from "./orders.js";
import { sendStockAlarm } from "./telegram.js";
import { buildMy, addEdit, importTake, takeAction, takeFile, myOverview, myItem, myTg, myTgAction, syncApproved, addDays as shift, isDay } from "./mystorage.js";
import { loadSemiBase } from "./semi.js";

const CFG_KEY = "stock:cfg";
const ALARMS_KEY = "stock:alarms";
const CACHE_KEY = "dash:cache:stock2";
const CACHE_TTL = 60;          // seconds, today
const PAST_CACHE_TTL = 600;    // seconds, a past day
const INVENTORY_DAYS = 62;     // how far back to look for reconciliations
const MAX_ALARMS_PER_RUN = 10; // stay within Cloudflare's per-request limit on outgoing calls
const PRIORITIES = ["red", "yellow", "cyan"];
// Syrve product types that are kept in stores (raw goods and semi-finished products)
const STOCK_TYPES = new Set(["GOODS", "PREPARED"]);

const num = (v) => Number(String(v ?? "").replace(",", ".")) || 0;
const round3 = (n) => Math.round(n * 1000) / 1000;
const addDays = (day, n) => new Date(Date.parse(day + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);

// The day the Storage tab shows: "YYYY-MM-DD" before today, anything else (missing, future) = today.
export function stockDay(env, day) {
  const today = localDate(env);
  day = String(day || "");
  return /^\d{4}-\d{2}-\d{2}$/.test(day) && !isNaN(Date.parse(day)) && day < today ? day : today;
}

// Syrve dates come as "2026-10-01T23:00:00(+04:00)" or "01.10.2026 23:00" → "YYYY-MM-DDTHH:MM"
function stamp(s) {
  s = String(s || "").trim();
  const ru = s.match(/^(\d{2})\.(\d{2})\.(\d{4})(?:\s+(\d{2}):(\d{2}))?/);
  if (ru) return `${ru[3]}-${ru[2]}-${ru[1]}T${ru[4] || "00"}:${ru[5] || "00"}`;
  return s.slice(0, 16);
}

// ── settings ─────────────────────────────────────────────────────────────────

async function loadCfg(env) {
  const c = (await env.STORE.get(CFG_KEY, "json")) || {};
  return { store: c.store || "", items: c.items || {} };
}
const saveCfg = (env, cfg) => env.STORE.put(CFG_KEY, JSON.stringify(cfg));

export async function loadAlarms(env) {
  return (await env.STORE.get(ALARMS_KEY, "json")) || {};
}
export const saveAlarms = (env, alarms) => env.STORE.put(ALARMS_KEY, JSON.stringify(alarms));

// ── Syrve ────────────────────────────────────────────────────────────────────

// Syrve's stock at the end of `day` (today = everything booked so far).
async function fetchSyrve(env, day) {
  const live = day === localDate(env);
  const asOf = live ? nowLocal(env).toISOString().slice(0, 19) : day + "T23:59:59";
  const from = addDays(day, -INVENTORY_DAYS);
  // Asked with the current time, balance/stores answered with yesterday's closing stock
  // (checked against Syrve Office on 4 Nov 2026), so the end of `day` is asked as the start
  // of the next day — the same numbers as Syrve Office's "Stock balance as of <day>".
  const timestamp = addDays(day, 1) + "T00:00:00";

  return withSyrve(env, async (get) => {
    const balances = JSON.parse(await get("/v2/reports/balance/stores", { timestamp }));
    const bal = {}; // productId → { storeId: amount }
    for (const b of balances) {
      const p = String(b.product || "").toLowerCase();
      if (!p) continue;
      const s = String(b.store || "").toLowerCase();
      bal[p] = bal[p] || {};
      bal[p][s] = round3((bal[p][s] || 0) + num(b.amount));
    }

    const units = {}, groups = {};
    try { for (const u of JSON.parse(await get("/v2/entities/list", { rootType: "MeasureUnit" }))) units[String(u.id).toLowerCase()] = u.name || u.code || ""; } catch (_) {}
    try { for (const g of JSON.parse(await get("/v2/entities/products/group/list"))) groups[String(g.id).toLowerCase()] = g.name || ""; } catch (_) {}

    const products = [];
    for (const p of JSON.parse(await get("/v2/entities/products/list", { includeDeleted: "false" }))) {
      const id = String(p.id || "").toLowerCase();
      if (!id || p.deleted === true) continue;
      if (!STOCK_TYPES.has(p.type) && !bal[id]) continue;
      products.push([id, p.name || p.num || id, units[String(p.mainUnit || "").toLowerCase()] || "", groups[String(p.parent || "").toLowerCase()] || ""]);
    }

    let stores = [];
    try {
      stores = xmlRecords(await get("/corporation/stores"), "corporateItemDto")
        .filter((s) => s.id && (!s.type || s.type === "STORE"))
        .map((s) => ({ id: s.id.toLowerCase(), name: s.name || s.code || s.id }));
    } catch (_) {}

    // reconciliations = Syrve "inventory" documents; one row per product that differed
    const inventories = [];
    let inventoryError = "";
    try {
      const xml = await get("/reports/storeOperations", {
        dateFrom: ddmmyyyy(from), dateTo: ddmmyyyy(day),
        documentTypes: "INCOMING_INVENTORY", productDetalization: "true", showCostCorrections: "false",
      });
      const docs = new Map();
      for (const r of xmlRecords(xml, "storeReportItemDto")) {
        const key = r.documentId || r.documentNum || r.date;
        if (!key) continue;
        if (!docs.has(key)) docs.set(key, { num: r.documentNum || "", date: stamp(r.date || r.dateTime), store: String(r.primaryStore || r.store || "").toLowerCase(), d: {} });
        const p = String(r.product || "").toLowerCase();
        if (!p) continue;
        let amount = num(r.amount);
        if (r.incoming === "false") amount = -Math.abs(amount);
        else if (r.incoming === "true") amount = Math.abs(amount);
        const doc = docs.get(key);
        doc.d[p] = round3((doc.d[p] || 0) + amount);
      }
      inventories.push(...docs.values());
    } catch (e) {
      inventoryError = String(e.message || e).slice(0, 200);
    }

    return { day, asOf, products, bal, stores, inventories, inventoryError };
  });
}

// The cached Syrve answer for `day` (default today); `keep: false` reads fresh data without
// writing the cache (cron).
export async function syrveStock(env, { fresh = false, keep = true, day = localDate(env) } = {}) {
  const live = day === localDate(env);
  const key = live ? CACHE_KEY : CACHE_KEY + ":" + day;
  if (!fresh) {
    const hit = await env.STORE.get(key, "json");
    if (hit && hit.day === day && Date.now() - hit._at < (live ? CACHE_TTL : PAST_CACHE_TTL) * 1000) return hit;
  }
  const value = await fetchSyrve(env, day);
  value._at = Date.now();
  if (keep) await env.STORE.put(key, JSON.stringify(value), { expirationTtl: 3600 });
  return value;
}

// ── the Storage list ─────────────────────────────────────────────────────────

// opts: { day: "YYYY-MM-DD" (default today), fresh, keep }
export async function buildStock(env, opts = {}) {
  const day = stockDay(env, opts.day);
  const live = day === localDate(env);
  const [syrve, cfg, alarms, products] = await Promise.all([
    syrveStock(env, { ...opts, day }), loadCfg(env), loadAlarms(env), loadBasePrices(env),
  ]);
  const store = syrve.stores.some((s) => s.id === cfg.store) ? cfg.store : "";
  // the last reconciliation on or before the day
  const invs = syrve.inventories
    .filter((d) => (!store || !d.store || d.store === store) && d.date.slice(0, 10) <= day)
    .sort((a, b) => b.date.localeCompare(a.date));
  const lastInv = invs[0] || null;

  // PriceCheck products for the order: exact name match for everything (cheap),
  // the fuzzy order matcher only for products that can raise an alarm.
  const byId = new Map(products.map((p) => [p.id, p]));
  const byName = new Map();
  for (const p of products) for (const n of [p.name, p.nameRs]) if (n && !byName.has(normName(n))) byName.set(normName(n), p);

  // MyStorage (today only); it counts the whole warehouse, so it is compared with all stores together
  let my = { info: null, byId: {} };
  if (live) {
    try { my = await buildMy(env, { items: syrve.products.map(([id, name, unit]) => ({ id, name, unit })), cfg, products, fresh: opts.fresh }); }
    catch (e) { my = { info: { error: String(e.message || e).slice(0, 200) }, byId: {} }; }
  }

  const items = syrve.products.map(([id, name, unit, group]) => {
    const c = cfg.items[id] || {};
    const bal = syrve.bal[id] || {};
    const amount = round3(store ? num(bal[store]) : Object.values(bal).reduce((a, b) => a + b, 0));
    const all = round3(Object.values(bal).reduce((a, b) => a + b, 0));
    // a past day is Syrve's number only: MyStorage, minimums and alarms are about today
    const m = my.byId[id] || null;
    const min = live ? c.min ?? null : null;
    let link = null, auto = false;
    if (c.link && c.link !== "none") link = byId.get(Number(c.link)) || null;
    else if (!c.link) {
      link = byName.get(normName(name)) || (c.min != null ? matchProduct(products, name) : null);
      auto = !!link;
    }
    return {
      id, name, unit, group,
      syrve: amount, syrveAll: all,
      my: m ? m.my : null, myRaw: m ? round3(m.raw) : null,
      myParts: m && m.tracked ? { base: m.base, in: m.in, buy: m.buy, cook: m.cook, sale: m.sale, wo: m.wo, edit: m.edit, warn: m.warn, lastIn: m.lastIn, semi: !!m.semi, exp: m.exp ?? null } : null,
      live: m && m.tracked ? m.my : amount, // the amount minimums and alarms use
      min, prio: c.prio || "",
      link: link ? { id: link.id, name: link.name, auto } : null, noLink: c.link === "none",
      inv: lastInv && lastInv.d[id] !== undefined ? lastInv.d[id] : null,
      alarm: live ? alarms[id]?.state || "" : "",
    };
  });

  return {
    day, live, today: localDate(env), asOf: syrve.asOf, store, stores: syrve.stores, items,
    inventory: lastInv ? { num: lastInv.num, date: lastInv.date, count: Object.keys(lastInv.d).length } : null,
    inventoryError: syrve.inventoryError, my: my.info,
    products: products.map((p) => ({ id: p.id, name: p.name, supplier: p.supplier, code: p.code })),
  };
}

// body: { id, min?, prio?, link?, prods?, my? } or { store }
export async function updateStock(env, body) {
  const cfg = await loadCfg(env);
  if ("store" in body) cfg.store = String(body.store || "").toLowerCase();
  const id = String(body.id || "").toLowerCase();
  if (id) {
    const c = cfg.items[id] || {};
    if ("min" in body) {
      const v = body.min === null || body.min === "" ? NaN : num(body.min);
      if (Number.isFinite(v) && v >= 0 && String(body.min).trim() !== "") c.min = round3(v); else delete c.min;
    }
    if ("prio" in body) { if (PRIORITIES.includes(body.prio)) c.prio = body.prio; else delete c.prio; }
    if ("link" in body) {
      if (body.link === "none") c.link = "none";
      else if (Number(body.link) > 0) c.link = Number(body.link);
      else delete c.link;
    }
    // the products whose approved waybills count in MyStorage (an empty list = none)
    if (Array.isArray(body.prods)) c.prods = [...new Set(body.prods.map(Number).filter((x) => Number.isInteger(x) && x > 0))].slice(0, 20);
    // old hand corrections on top of Syrve (before MyStorage) are dropped
    delete c.corr; delete c.corrAt;
    if (Object.keys(c).length) cfg.items[id] = c; else delete cfg.items[id];
  }
  await saveCfg(env, cfg);
  // a hand edit of MyStorage: typed − what MyStorage shows now
  if (id && "my" in body && String(body.my ?? "").trim() !== "") {
    const v = Number(String(body.my).replace(",", "."));
    if (!Number.isFinite(v)) throw new Error("bad_number");
    const it = (await buildStock(env, {})).items.find((x) => x.id === id);
    if (!it) throw new Error("not_found");
    if (it.myRaw === null) throw new Error("no_start");
    const delta = round3(v - it.myRaw);
    if (delta) await addEdit(env, id, delta, it.my, v);
  }
}

// ── MyStorage: stocktakes, History, one item ─────────────────────────────────

// What mystorage.js needs: the storage items (semi = Syrve type PREPARED), links and PriceCheck products.
export async function myCtx(env) {
  const [syrve, cfg, products, semiBase] = await Promise.all([syrveStock(env), loadCfg(env), loadBasePrices(env), loadSemiBase(env).catch(() => null)]);
  const type = (id) => semiBase?.products?.[id]?.[2] || "";
  return { items: syrve.products.map(([id, name, unit, group]) => ({ id, name, unit, group, semi: type(id) === "PREPARED" })), cfg, products };
}
// Syrve's stock at boundary B (B 00:00 = the end of the day before; today or later = now), all stores.
const syrveAt = (env) => (B) => syrveStock(env, { day: stockDay(env, shift(B, -1)) });

const jsonOut = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
const MY_ERRORS = new Set(["bad_day", "before_start", "no_rows", "not_found", "not_latest", "bad_action", "no_start", "bad_number", "bad_file"]);

// GET /api/stock/my/file?take=<id>: the Excel file a stocktake was uploaded from
export async function handleMyFile(request, env) {
  if (request.method !== "GET") return jsonOut({ error: "Method not allowed" }, 405);
  const f = await takeFile(env, new URL(request.url).searchParams.get("take"));
  if (!f) return jsonOut({ error: "not_found" }, 404);
  const ascii = f.name.replace(/[^\x20-\x7e]/g, "_").replace(/["\\]/g, "_");
  const type = /\.xls$/i.test(f.name) ? "application/vnd.ms-excel" : /\.csv$/i.test(f.name) ? "text/csv"
    : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
  return new Response(f.bytes, { headers: {
    "content-type": type, "cache-control": "no-store",
    "content-disposition": `attachment; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(f.name)}`,
  } });
}

export async function handleMy(request, env) {
  try {
    if (request.method === "POST") {
      let body = null;
      try { body = await request.json(); } catch (_) {}
      if (!body || typeof body !== "object") return jsonOut({ error: "Expected { action, ... }" }, 400);
      const ctx = await myCtx(env);
      if (body.action === "import") {
        const take = await importTake(env, body, syrveAt(env), ctx);
        return jsonOut({ ...(await myOverview(env, ctx)), imported: take.id });
      }
      const currentMy = async (id) => (await buildStock(env, {})).items.find((x) => x.id === id)?.my ?? null;
      await takeAction(env, body, currentMy);
      return jsonOut(await myOverview(env, ctx));
    }
    if (request.method !== "GET") return jsonOut({ error: "Method not allowed" }, 405);
    return jsonOut(await myOverview(env, await myCtx(env)));
  } catch (e) {
    const msg = String(e.message || e);
    if (MY_ERRORS.has(msg)) return jsonOut({ error: msg }, 400);
    throw e;
  }
}

export async function handleMyTg(request, env) {
  try {
    const ctx = await myCtx(env);
    const q = new URL(request.url).searchParams;
    const today = localDate(env);
    let to = isDay(q.get("to")) ? q.get("to") : today, from = isDay(q.get("from")) ? q.get("from") : shift(to, -29);
    if (to > today) to = today;
    if (from > to) from = to;
    if (request.method === "POST") {
      let body = null;
      try { body = await request.json(); } catch (_) {}
      if (!body || typeof body !== "object") return jsonOut({ error: "Expected { action, ... }" }, 400);
      await myTgAction(env, body, ctx);
    } else if (request.method !== "GET") return jsonOut({ error: "Method not allowed" }, 405);
    return jsonOut(await myTg(env, from, to, ctx));
  } catch (e) {
    const msg = String(e.message || e);
    if (MY_ERRORS.has(msg)) return jsonOut({ error: msg }, 400);
    throw e;
  }
}

export async function handleMyItem(request, env) {
  if (request.method !== "GET") return jsonOut({ error: "Method not allowed" }, 405);
  const q = new URL(request.url).searchParams;
  const today = localDate(env);
  const to = isDay(q.get("to")) ? q.get("to") : today;
  const from = isDay(q.get("from")) ? q.get("from") : shift(to, -30);
  try {
    return jsonOut(await myItem(env, String(q.get("id") || "").toLowerCase(), from, to, await myCtx(env)));
  } catch (e) {
    if (String(e.message) === "not_found") return jsonOut({ error: "not_found" }, 404);
    throw e;
  }
}

// ── alarms ───────────────────────────────────────────────────────────────────

export async function groupChatId(env) {
  return env.GROUP_CHAT_ID || (await env.STORE.get("group_chat_id"));
}

// Post an alarm for every product at or below its minimum; re-arm the ones that recovered.
// Returns "no_group" when there is no Telegram group to post to yet.
export async function checkStockAlarms(env, data) {
  const alarms = await loadAlarms(env);
  const chatId = await groupChatId(env);
  let changed = false, sent = 0, problem = "";
  for (const it of data.items) {
    const low = it.min !== null && it.live <= it.min;
    if (!low) {
      if (alarms[it.id]) { delete alarms[it.id]; changed = true; it.alarm = ""; }
      continue;
    }
    if (alarms[it.id]) continue;
    if (!chatId || !env.TELEGRAM_BOT_TOKEN) { problem = "no_group"; continue; }
    if (sent >= MAX_ALARMS_PER_RUN) break; // the rest go out on the next check
    const token = await sendStockAlarm(env, chatId, it);
    sent++;
    if (token) { alarms[it.id] = { token, state: "open", at: new Date().toISOString() }; it.alarm = "open"; changed = true; }
  }
  if (changed) await saveAlarms(env, alarms);
  return problem;
}

// Called by telegram.js when someone taps Approve / Disapprove.
export async function setAlarmState(env, productId, token, state) {
  const alarms = await loadAlarms(env);
  const a = alarms[productId];
  if (!a || a.token !== token) return;
  a.state = state;
  await saveAlarms(env, alarms);
}

// A disapproved alarm becomes a Dashboard task labelled "needs to check".
// botAt lets the Dashboard keep it even if a page that loaded earlier saves its task list.
const TASKS_KEY = "dash:data:tasks";
export async function addCheckTask(env, title, by) {
  const d = (await env.STORE.get(TASKS_KEY, "json")) || {};
  const tasks = { daily: d.daily || [], overall: d.overall || [] };
  const id = "st" + crypto.randomUUID().slice(0, 8);
  tasks.overall.push({ id, title, assignee: "", due: "", done: false, createdAt: localDate(env), label: "check", by, note: "", botAt: new Date().toISOString() });
  await env.STORE.put(TASKS_KEY, JSON.stringify(tasks));
  return id;
}
export async function setTaskNote(env, id, note) {
  const d = await env.STORE.get(TASKS_KEY, "json");
  const x = d?.overall?.find((v) => v.id === id);
  if (!x) return false;
  x.note = note;
  x.botAt = new Date().toISOString();
  await env.STORE.put(TASKS_KEY, JSON.stringify(d));
  return true;
}

// Cron (every 15 minutes): keep the approved waybills (the bot's log is short), then fresh Syrve
// numbers for the alarms — the page cache is left alone.
export async function scheduledStockCheck(env) {
  await syncApproved(env);
  const cfg = await loadCfg(env);
  if (!Object.values(cfg.items).some((c) => c.min !== undefined)) return; // no minimums set yet
  const data = await buildStock(env, { fresh: true, keep: false });
  await checkStockAlarms(env, data);
}
