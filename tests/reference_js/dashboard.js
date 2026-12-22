// dashboard.js — the Dashboard's server side (costs, ratings, tasks + Syrve data).
// worker.js sends every /api/dash/... request here, after checking the CEO password login.
//
// Storage: the same KV as PriceCheck (binding STORE), keys start with "dash:".
// Syrve secrets (Cloudflare → this Worker → Settings → Variables and Secrets, type Secret):
//   SYRVE_URL       https://focacceria.syrve.online
//   SYRVE_LOGIN     Syrve Office user
//   SYRVE_PASSWORD  that user's password (plain — it is hashed here)
// Optional secrets: TZ_OFFSET (hours from UTC, default 4),
//   COMPANY_TIN (our tax ID — transfers to it are between our own accounts, not supplier payments)

import { listOutgoingWaybills } from "./rsge.js";
import { buildMenu, buildDish, buildMenuMonthly, loadBase, searchProducts, productPrice, dishRecipes } from "./menu.js";
import { bankConfigured, loadBankSettings, saveBankSettings, loadBankState, syncStep, bumpVersion, loadVersion } from "./bank.js";
import { syncWaybills, waybillGoods } from "./waybills.js";
import { buildDebts, saveDecision, dropOldDebtsData } from "./debts.js";
import { similar } from "./names.js";
import { runProbe, probeWriteoffs } from "./rsprobe.js";
import { probeExpenses } from "./expprobe.js";
import { handleExpenses } from "./expenses.js";
import { handleDocs } from "./docs.js";
import { handleApps, appOf } from "./apps.js";
import { buildSalaries } from "./salaries.js";

// staff = { employees: [{ id, name, role, pay: "hour" | "shift" | "month", rate, pid, iban, from, active, line: fixed-cost category id }],
//           ignored: [personal IDs / accounts of people found in the bank who are not employees],
//           shifts: [{ id, emp, day: "YYYY-MM-DD", from: "HH:MM", to: "HH:MM", ot: overtime ₾, note }] } — typed in the Employees tab
const DATA_KEYS = ["fixed", "variable", "ratings", "tasks", "staff", "delivery", "newdishes", "recipenames"]; // delivery: the apps' commission % (Menu); newdishes: dishes planned in the Menu tab, never sent to Syrve;
// recipenames: the names typed for the Word recipe cards ({ titles: { dish id: text }, products: { product id: text } })
const DEBTS_RESULT_KEY = "dash:cache:debts-result8"; // the last Debts answer, kept until the data version changes
const JSON_HEADERS = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" };

// ── PDF files ────────────────────────────────────────────────────────────────
// POST   /api/dash/files?name=<file name>   body = the PDF itself  → { id, name, size, at }
// GET    /api/dash/files/<id>[?name=…]      the PDF (opens in the browser; behind the login like everything here)
// DELETE /api/dash/files/<id>
// KV dash:file:<id> = the bytes, metadata { name, size, at }. The page keeps the list ({ id, name, size, at })
// in the provider's record in dash:data:fixed; renaming changes only that list.
const FILE_PREFIX = "dash:file:";
const FILE_MAX = 10 * 1024 * 1024;
const fileName = s => String(s || "").replace(/[\u0000-\u001f\\/:*?"<>|]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 120) || "file.pdf";
async function handleFiles(request, env, id, url) {
  if (!id) {
    if (request.method !== "POST") return json({ error: "Method not allowed" }, 405);
    const len = Number(request.headers.get("content-length") || 0);
    if (len > FILE_MAX) return json({ error: "too_big", max: FILE_MAX }, 413);
    const buf = await request.arrayBuffer();
    if (!buf.byteLength) return json({ error: "empty" }, 400);
    if (buf.byteLength > FILE_MAX) return json({ error: "too_big", max: FILE_MAX }, 413);
    const head = new Uint8Array(buf, 0, Math.min(5, buf.byteLength));
    if (String.fromCharCode(...head) !== "%PDF-") return json({ error: "not_pdf" }, 415);
    const meta = { name: fileName(url.searchParams.get("name")), size: buf.byteLength, at: new Date().toISOString() };
    const fid = crypto.randomUUID().replace(/-/g, "");
    await env.STORE.put(FILE_PREFIX + fid, buf, { metadata: meta });
    return json({ id: fid, ...meta });
  }
  if (!/^[a-f0-9]{32}$/.test(id)) return json({ error: "bad id" }, 400);
  if (request.method === "GET") {
    const r = await env.STORE.getWithMetadata(FILE_PREFIX + id, "arrayBuffer");
    if (!r || !r.value) return json({ error: "not found" }, 404);
    const name = fileName(url.searchParams.get("name") || r.metadata?.name);
    return new Response(r.value, { headers: {
      "Content-Type": "application/pdf", "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
      "Content-Disposition": `inline; filename="file.pdf"; filename*=UTF-8''${encodeURIComponent(name)}`,
    } });
  }
  if (request.method === "DELETE") { await env.STORE.delete(FILE_PREFIX + id); return json({ ok: true }); }
  return json({ error: "Method not allowed" }, 405);
}
const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: JSON_HEADERS });

// path is the part after /api/dash/, e.g. "data/fixed" or "syrve/live"
export async function handleDashboard(request, env, path) {
  const parts = path.split("/").filter(Boolean);
  const url = new URL(request.url);
  try {
    // PDF files (deals / contracts of fixed-cost providers): kept apart from the typed data (its 1 MB limit)
    if (parts[0] === "files") return await handleFiles(request, env, parts[1] || "", url);
    // „დოკუმენტები“: Wolt / Glovo / Bolt reports from Gmail, and the Gmail connection (docs.js)
    if (parts[0] === "docs" || parts[0] === "gmail") return await handleDocs(request, env, parts.join("/"));
    // what Wolt / Glovo / Bolt keep from our sales: invoice numbers and the transfers that arrived (apps.js)
    if (parts[0] === "apps") return await handleApps(request, env, parts[1] || "");
    // Debts → „ხარჯები“: bank, cards and Syrve cash pay-outs (expenses.js)
    if (parts[0] === "expenses") return await handleExpenses(request, env, url);
    // Employees and fixed costs: salaries seen in the bank (salaries.js)
    if (parts[0] === "salaries" && request.method === "GET") return json(await buildSalaries(env));
    // typed data
    if (parts[0] === "data" && DATA_KEYS.includes(parts[1])) {
      const kvKey = "dash:data:" + parts[1];
      if (request.method === "GET") return json({ value: await env.STORE.get(kvKey, "json"), at: new Date().toISOString() });
      if (request.method === "PUT") {
        const body = await request.json().catch(() => null);
        if (!body || !("value" in body)) return json({ error: "Expected { value }" }, 400);
        if (parts[1] === "tasks") await keepBotTasks(env, kvKey, body);
        const text = JSON.stringify(body.value ?? null);
        if (text.length > 1_000_000) return json({ error: "Too much data" }, 400);
        await env.STORE.put(kvKey, text);
        if (parts[1] === "staff") await bumpVersion(env); // Debts leaves employees' salaries out
        return json({ ok: true });
      }
      return json({ error: "Method not allowed" }, 405);
    }

    // Syrve
    if (parts[0] === "syrve" && request.method === "GET") {
      const fresh = url.searchParams.get("fresh") === "1";
      if (parts[1] === "live" || parts[1] === "paytype" || parts[1] === "menu" || parts[1] === "writeoff") {
        // a date range (inclusive); today by default. Ranges that include today are refreshed every minute.
        const today = localDate(env);
        const day = v => (/^\d{4}-\d{2}-\d{2}$/.test(v || "") ? v : "");
        const from = day(url.searchParams.get("from")) || today;
        const to = [day(url.searchParams.get("to")) || from, today].sort()[0];
        if (from > to) return json({ error: "bad range" }, 400);
        const ttl = to >= today ? 60 : 3600;
        if (parts[1] === "menu") {
          if (parts[2] === "monthly") return json(await buildMenuMonthly(env, url.searchParams.get("months") === "12" ? 12 : 6, fresh));
          // test mode: ingredients to add, and one product's cost price (read only)
          if (parts[2] === "products") return json(await searchProducts(env, String(url.searchParams.get("q") || "").slice(0, 60)));
          if (parts[2] === "price") {
            const r = await productPrice(env, String(url.searchParams.get("id") || "").toLowerCase().slice(0, 100));
            return r.error ? json(r, 404) : json(r);
          }
          // recipe cards for the Word download: the dishes' own lines (at most 200 dishes)
          if (parts[2] === "recipes") {
            const ids = [...new Set(String(url.searchParams.get("ids") || "").toLowerCase().split(",").map(s => s.trim()).filter(Boolean))].slice(0, 200).map(s => s.slice(0, 100));
            return json(await dishRecipes(env, ids));
          }
          if (parts[2] === "dish") {
            const id = String(url.searchParams.get("id") || "").toLowerCase().slice(0, 100);
            if (!id) return json({ error: "id required" }, 400);
            const d = await buildDish(env, id, from, to, fresh);
            return d.error ? json(d, 404) : json(d);
          }
          return json(await buildMenu(env, from, to, fresh));
        }
        if (parts[1] === "live") return json(await cached(env, `live4:${from}:${to}`, ttl, fresh, () => syrveLive(env, from, to)));
        if (parts[1] === "writeoff") {
          const kind = String(url.searchParams.get("kind") || "");
          if (!WRITEOFF_KINDS.some(k => k.kind === kind)) return json({ error: "kind required" }, 400);
          return json(await cached(env, `wo:${from}:${to}:${kind}`, ttl, fresh, () => syrveWriteoffs(env, from, to, kind)));
        }
        const name = String(url.searchParams.get("name") || "").slice(0, 100);
        if (!name) return json({ error: "name required" }, 400);
        return json(await cached(env, `pay:${from}:${to}:${name}`, ttl, fresh, () => syrvePayType(env, from, to, name)));
      }
      if (parts[1] === "monthly") return json(await cached(env, "monthly4", 900, fresh, () => syrveMonthly(env)));
      if (parts[1] === "debts") {
        // rs.ge waybills: a little of what is missing per request (the page asks again while something
        // is missing); Refresh also re-reads the current month.
        const waybills = await syncWaybills(env, { budget: 24, current: fresh });
        // reuse the last result until something changes (bank sync, rs.ge waybills, a CEO decision, employees)
        const version = await loadVersion(env);
        const saved = await env.STORE.get(DEBTS_RESULT_KEY);
        let result;
        if (saved && saved.startsWith(version + "\n")) result = JSON.parse(saved.slice(version.length + 1));
        else {
          await dropOldDebtsData(env);
          result = await buildDebts(env);
          await env.STORE.put(DEBTS_RESULT_KEY, version + "\n" + JSON.stringify(result));
        }
        // The sync states change on every sync, even when the debts don't: always send the
        // current ones. (A stale copy made the page think the bank was behind and sync forever.)
        const state = await loadBankState(env);
        Object.assign(result.bank, { lastSyncAt: state.lastSyncAt, errors: state.errors, notes: state.notes, cursors: state.cursors });
        result.waybills = waybills;
        return json(result);
      }
      if (parts[1] === "employees") {
        const month = url.searchParams.get("month") || localDate(env).slice(0, 7);
        if (!/^\d{4}-\d{2}$/.test(month)) return json({ error: "bad month" }, 400);
        return json(await cached(env, "emp:" + month, 300, fresh, () => syrveEmployees(env, month)));
      }
    }
    // Debts: the CEO's answers (debts.js saveDecision)
    if (parts[0] === "debts" && parts[1] === "decide" && request.method === "POST") {
      const body = await request.json().catch(() => ({}));
      const r = await saveDecision(env, body || {});
      return json(r, r.error ? 400 : 200);
    }
    // Debts: the products of one waybill (read when the CEO opens it). a = its amount in the list.
    if (parts[0] === "debts" && parts[1] === "waybill" && request.method === "GET") {
      const r = await waybillGoods(env, url.searchParams.get("n"), url.searchParams.get("a"));
      return r ? json(r) : json({ error: "waybill_not_found" }, 404);
    }
    // one-off read-only check of rs.ge / Syrve / Telegram answers (rsprobe.js)
    if (parts[0] === "probe" && parts[1] === "writeoff" && request.method === "GET") return json(await probeWriteoffs(env));
    // one-off read-only check for the planned „ხარჯები“ tab (expprobe.js)
    if (parts[0] === "probe" && parts[1] === "expenses" && request.method === "GET") return json(await probeExpenses(env));
    if (parts[0] === "probe" && request.method === "GET") return json(await runProbe(env));
    // bank settings / sync / review
    if (parts[0] === "bank") {
      if (parts[1] === "settings" && request.method === "GET") return json({ settings: await loadBankSettings(env), configured: bankConfigured(env) });
      if (parts[1] === "settings" && request.method === "PUT") {
        const body = await request.json().catch(() => ({}));
        return json({ settings: await saveBankSettings(env, body || {}) });
      }
      if (parts[1] === "sync" && request.method === "POST") return json(await syncStep(env));
    }

    return json({ error: "Not found" }, 404);
  } catch (e) {
    return json({ error: String(e && e.message ? e.message : e) }, 502);
  }
}

// ── helpers ──────────────────────────────────────────────────────────────────

// The Telegram bot adds tasks (Storage alarms) while a Dashboard page may be open with an
// older list. Keep what the bot added or changed after that page loaded (body.loadedAt).
async function keepBotTasks(env, kvKey, body) {
  const list = body.value?.overall;
  const since = String(body.loadedAt || "");
  if (!Array.isArray(list) || !since) return;
  const current = (await env.STORE.get(kvKey, "json"))?.overall || [];
  const byId = new Map(list.map(x => [x.id, x]));
  for (const c of current) {
    if (!c.botAt || c.botAt <= since) continue;
    const mine = byId.get(c.id);
    if (!mine) list.push(c);
    else if (c.botAt > (mine.botAt || "")) { mine.note = c.note; mine.botAt = c.botAt; }
  }
}

async function sha1(text) {
  const buf = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, "0")).join("");
}

// Cache Syrve answers in KV so we don't log in (and take a license) on every refresh.
export async function cached(env, name, ttl, fresh, fn) {
  const key = "dash:cache:" + name;
  if (!fresh) {
    const hit = await env.STORE.get(key, "json");
    if (hit && hit._at && Date.now() - hit._at < ttl * 1000) return hit;
  }
  const value = await fn();
  value._at = Date.now();
  await env.STORE.put(key, JSON.stringify(value), { expirationTtl: Math.max(60, ttl * 4) });
  return value;
}

// Local (restaurant) date/time helpers
export function nowLocal(env) {
  const off = Number(env.TZ_OFFSET ?? 4);
  return new Date(Date.now() + off * 3600000); // read with getUTC* methods
}
export function localDate(env, d = nowLocal(env)) {
  return d.toISOString().slice(0, 10); // YYYY-MM-DD
}
export function ddmmyyyy(iso) {
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}

// ---------- minimal XML reading (Syrve answers are flat XML) ----------
function decode(s) {
  return s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'").replace(/&amp;/g, "&");
}
// Returns an array of {child: text} objects for every <tag>...</tag> record.
export function xmlRecords(xml, tag) {
  const out = [];
  const re = new RegExp(`<${tag}(?:\\s[^>]*)?>([\\s\\S]*?)</${tag}>`, "g");
  let m;
  while ((m = re.exec(xml))) {
    const rec = {};
    const inner = m[1];
    const fre = /<([A-Za-z_][\w.\-]*)(?:\s[^>]*)?>([^<]*)<\/\1>|<([A-Za-z_][\w.\-]*)(?:\s[^>]*)?\/>/g;
    let f;
    while ((f = fre.exec(inner))) {
      if (f[1]) { if (!(f[1] in rec)) rec[f[1]] = decode(f[2].trim()); }
      else if (f[3] && !(f[3] in rec)) rec[f[3]] = "";
    }
    out.push(rec);
  }
  return out;
}

// ---------- Syrve session ----------
export async function withSyrve(env, fn) {
  if (!env.SYRVE_URL || !env.SYRVE_LOGIN || !env.SYRVE_PASSWORD) {
    throw new Error("Syrve is not configured (SYRVE_URL / SYRVE_LOGIN / SYRVE_PASSWORD)");
  }
  const base = env.SYRVE_URL.replace(/\/+$/, "") + "/resto/api";
  const pass = await sha1(env.SYRVE_PASSWORD);
  const authRes = await fetch(`${base}/auth?login=${encodeURIComponent(env.SYRVE_LOGIN)}&pass=${pass}`);
  const key = (await authRes.text()).trim();
  if (!authRes.ok || !key || key.length > 100) throw new Error("Syrve login failed (" + authRes.status + ")");

  const get = async (path, query = {}) => {
    const qs = new URLSearchParams();
    qs.append("key", key);
    for (const [k, v] of Object.entries(query)) {
      if (Array.isArray(v)) v.forEach(x => qs.append(k, x));
      else if (v !== undefined && v !== null) qs.append(k, v);
    }
    const res = await fetch(`${base}${path}?${qs}`);
    const text = await res.text();
    if (!res.ok) throw new Error(`Syrve ${path} → ${res.status}: ${text.slice(0, 200)}`);
    return text;
  };

  // OLAP v2 takes a JSON body
  const post = async (path, body) => {
    const res = await fetch(`${base}${path}?key=${encodeURIComponent(key)}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const text = await res.text();
    if (!res.ok) throw new Error(`Syrve ${path} → ${res.status}: ${text.slice(0, 200)}`);
    return JSON.parse(text);
  };

  try {
    return await fn(get, post);
  } finally {
    // Always log out so the API license is freed.
    try { await fetch(`${base}/logout?key=${key}`); } catch (_) {}
  }
}

const num = v => (v === undefined || v === null || v === "" ? 0 : Number(v) || 0);

// ---------- LIVE: sales for a day or a range of days (today by default) ----------
const nextDay = day => { const d = new Date(day + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };

async function syrveLive(env, from, to) {
  const end = nextDay(to); // Syrve's "to" is exclusive

  return withSyrve(env, async (get, post) => {
    const result = { date: from, from, to, total: 0, orders: 0, byPayType: [], byHour: [], byDay: [], source: "olap" };

    // 0) Preferred: OLAP v2 without deleted orders — the same basis as the payment-type details.
    //    Orders are counted per day, so an order paid two ways (card + cash) counts once.
    try {
      const filters = {
        "OpenDate.Typed": { filterType: "DateRange", periodType: "CUSTOM", from, to: end, includeLow: true, includeHigh: false },
        OrderDeleted: { filterType: "IncludeValues", values: ["NOT_DELETED"] },
      };
      const olap = (fields, aggregates, f = filters) => post("/v2/reports/olap", { reportType: "SALES", buildSummary: false, groupByRowFields: fields, aggregateFields: aggregates, filters: f })
        .then(r => r.data || []);
      const ORD = "UniqOrderId.OrdersCount";
      let marketingOrders = 0;
      const marketing = [];
      for (const r of await olap(["PayTypes"], ["DishDiscountSumInt", "DishSumInt", ORD])) {
        const name = r.PayTypes || "—";
        if (isMarketing(name)) { result.byPayType.push({ name, sum: num(r.DishSumInt), kind: "marketing" }); marketingOrders += num(r[ORD]); marketing.push(name); continue; }
        result.byPayType.push({ name, sum: num(r.DishDiscountSumInt) });
        result.total += num(r.DishDiscountSumInt);
      }
      // write-off acts of the three reasons, at cost (per day for the day chart)
      const woDay = {};
      try {
        const wo = await writeoffActs(get, post, from, to);
        for (const k of WRITEOFF_KINDS) {
          const acts = wo.docs.filter(d => d.kind === k.kind);
          result.byPayType.push({ name: k.label, kind: "writeoff", wo: k.kind, sum: r2(acts.reduce((a, d) => a + d.sum, 0)), acts: acts.length });
        }
        for (const d of wo.docs) woDay[d.at.slice(0, 10)] = (woDay[d.at.slice(0, 10)] || 0) + d.sum;
        result.writeoffCheck = wo.check;
      } catch (e) { result.writeoffError = String(e.message || e).slice(0, 200); }
      // The average order per day / hour uses the card's logic: income without marketing ÷ orders without
      // marketing orders. Marketing per day / hour comes from the same report limited to those payment types.
      // net = income without marketing, orders = orders without marketing (missing when Syrve can't say).
      const mFilters = marketing.length ? { ...filters, PayTypes: { filterType: "IncludeValues", values: marketing } } : null;
      const marketingBy = async (field) => {
        const out = {};
        if (!mFilters) return out;
        for (const r of await olap([field], ["DishDiscountSumInt", "DishSumInt", ORD], mFilters)) out[String(r[field] ?? "")] = { sum: num(r.DishDiscountSumInt), menu: num(r.DishSumInt), orders: num(r[ORD]) };
        return out;
      };
      const days = await olap(["OpenDate.Typed"], ["DishDiscountSumInt", ORD]);
      result.orders = Math.max(0, days.reduce((a, r) => a + num(r[ORD]), 0) - marketingOrders);
      if (from !== to) {
        let mDays = null;
        try { mDays = await marketingBy("OpenDate.Typed"); } catch (e) { result.avgError = String(e.message || e).slice(0, 200); }
        result.byDay = days.map(r => {
          const key = String(r["OpenDate.Typed"] ?? ""), m = mDays && (mDays[key] || { sum: 0, menu: 0, orders: 0 });
          const day = { day: key.slice(0, 10), sum: num(r.DishDiscountSumInt) };
          if (m) { day.net = Math.max(0, day.sum - m.sum); day.orders = Math.max(0, num(r[ORD]) - m.orders); }
          // this tab's income: sales + marketing at menu price + write-offs at cost
          day.income = r2((m ? day.net + m.menu : day.sum) + (woDay[day.day] || 0));
          return day;
        }).filter(r => r.day);
        // a day with write-offs but no sales
        for (const [d, sum] of Object.entries(woDay)) if (!result.byDay.some(x => x.day === d)) result.byDay.push({ day: d, sum: 0, net: 0, orders: 0, income: r2(sum) });
        result.byDay.sort((a, b) => a.day.localeCompare(b.day));
        result.salesDays = result.byDay.filter(r => r.sum > 0).length; // a range's hours are averaged over these
      }
      // by hour: one day's hours, or a range's hours summed over all its days (+ orders, for the average order)
      try {
        let rows, withOrders = true;
        try { rows = await olap(["HourOpen"], ["DishDiscountSumInt", ORD]); }
        catch (e) { withOrders = false; result.avgError = String(e.message || e).slice(0, 200); rows = await olap(["HourOpen"], ["DishDiscountSumInt"]); }
        let mHours = null;
        if (withOrders) try { mHours = await marketingBy("HourOpen"); } catch (e) { result.avgError = String(e.message || e).slice(0, 200); }
        result.byHour = rows.map(r => {
          const h = { hour: Number(r.HourOpen), sum: num(r.DishDiscountSumInt) };
          const m = mHours && (mHours[String(r.HourOpen ?? "")] || { sum: 0, menu: 0, orders: 0 });
          if (m) { h.net = Math.max(0, h.sum - m.sum); h.orders = Math.max(0, num(r[ORD]) - m.orders); }
          // sales + marketing at menu price (write-off acts carry the shift's end, not the hour)
          h.income = r2(m ? h.net + m.menu : h.sum);
          return h;
        }).filter(r => !Number.isNaN(r.hour)).sort((a, b) => a.hour - b.hour);
      } catch (_) {}
      if (!result.byPayType.some(p => p.kind === "marketing")) result.byPayType.push({ name: "მარკეტინგი", sum: 0, kind: "marketing" });
      incomeTotals(result);
      result.source = "olap2";
      return result;
    } catch (e) {
      Object.assign(result, { total: 0, orders: 0, byPayType: [], byHour: [], byDay: [], olap2Error: String(e.message || e).slice(0, 200) });
    }

    // 1) Older Syrve versions: OLAP v1 sales by payment type
    try {
      const xml = await get("/reports/olap", {
        report: "SALES", from: ddmmyyyy(from), to: ddmmyyyy(end),
        groupRow: "PayTypes", agr: ["DishDiscountSumInt", "DishSumInt", "UniqOrderId.OrdersCount"],
      });
      const rows = xmlRecords(xml, "r");
      for (const r of rows) {
        const name = r.PayTypes || "—";
        // Marketing (food given away) is shown at menu price but is not income
        if (isMarketing(name)) { result.byPayType.push({ name, sum: num(r.DishSumInt), kind: "marketing" }); continue; }
        const sum = num(r.DishDiscountSumInt);
        result.byPayType.push({ name, sum });
        result.total += sum;
        result.orders += num(r["UniqOrderId.OrdersCount"]);
      }
      // always list marketing, even on days without it
      if (!result.byPayType.some(p => p.kind === "marketing")) result.byPayType.push({ name: "მარკეტინგი", sum: 0, kind: "marketing" });
      incomeTotals(result);
      // 2) by hour for one day, by day for a range (optional — ignore if the field isn't supported)
      try {
        if (from === to) {
          const xh = await get("/reports/olap", {
            report: "SALES", from: ddmmyyyy(from), to: ddmmyyyy(end),
            groupRow: "HourOpen", agr: "DishDiscountSumInt",
          });
          result.byHour = xmlRecords(xh, "r")
            .map(r => ({ hour: Number(r.HourOpen), sum: num(r.DishDiscountSumInt) }))
            .filter(r => !Number.isNaN(r.hour))
            .sort((a, b) => a.hour - b.hour);
        } else {
          const xd = await get("/reports/olap", {
            report: "SALES", from: ddmmyyyy(from), to: ddmmyyyy(end),
            groupRow: "OpenDate.Typed", agr: "DishDiscountSumInt",
          });
          result.byDay = xmlRecords(xd, "r")
            .map(r => ({ day: String(r["OpenDate.Typed"] || "").slice(0, 10), sum: num(r.DishDiscountSumInt) }))
            .filter(r => r.day)
            .sort((a, b) => a.day.localeCompare(b.day));
        }
      } catch (_) {}
    } catch (e) {
      // Fallback: cash shifts of those days
      result.source = "cashshifts";
      result.olapError = String(e.message || e);
      const data = JSON.parse(await get("/v2/cashshifts/list", { openDateFrom: from, openDateTo: to, status: "ANY" }));
      let cash = 0, card = 0, credit = 0;
      for (const s of data) { result.total += num(s.payOrders); cash += num(s.salesCash); card += num(s.salesCard); credit += num(s.salesCredit); }
      result.byPayType = [{ name: "Cash", sum: cash }, { name: "Card", sum: card }, { name: "Credit", sum: credit }].filter(x => x.sum);
    }
    return result;
  });
}

// ---------- one payment type in detail (click on a row in Income now) ----------
// Every order paid with it: when, order number, the customer (B2B buyer), cashier, amount,
// the products sold — and for orders with a customer, our matching rs.ge waybill.
async function syrvePayType(env, from, to, name) {
  const filters = {
    "OpenDate.Typed": { filterType: "DateRange", periodType: "CUSTOM", from, to: nextDay(to), includeLow: true, includeHigh: false },
    PayTypes: { filterType: "IncludeValues", values: [name] },
    OrderDeleted: { filterType: "IncludeValues", values: ["NOT_DELETED"] },
  };
  const KEY = ["OpenDate.Typed", "OrderNum"];
  const keyOf = r => `${String(r["OpenDate.Typed"] || "").slice(0, 10)}#${r.OrderNum}`;

  const out = await withSyrve(env, async (get, post) => {
    const SUM = isMarketing(name) ? "DishSumInt" : "DishDiscountSumInt"; // marketing at menu price
    const olap = (fields, aggregates = [SUM]) =>
      post("/v2/reports/olap", { reportType: "SALES", buildSummary: false, groupByRowFields: fields, aggregateFields: aggregates, filters })
        .then(r => r.data || []);

    const orders = new Map();
    for (const r of await olap(KEY)) {
      orders.set(keyOf(r), { day: String(r["OpenDate.Typed"] || "").slice(0, 10), num: String(r.OrderNum ?? ""), time: "", customer: "", cashier: "", sum: num(r[SUM]), items: [] });
    }
    // Field names differ between Syrve versions: each extra column is asked separately,
    // so one the server doesn't know only leaves that column empty.
    const extra = async (field, apply) => {
      try { for (const r of await olap([...KEY, field])) { const o = orders.get(keyOf(r)); if (o && r[field] != null && r[field] !== "") apply(o, r[field]); } }
      catch (_) {}
    };
    await extra("CloseTime", (o, v) => { o.time = String(v).slice(11, 16); });
    await extra("Cashier", (o, v) => { o.cashier = String(v); });
    await extra("CreditUser", (o, v) => { o.customer = String(v); });
    await extra("Delivery.CustomerName", (o, v) => { o.customer = o.customer || String(v); });
    let itemsError = "";
    if (!isB2B(name)) { // B2B shows only orders and their waybills
      try {
        for (const r of await olap([...KEY, "DishName"], ["DishAmountInt", SUM])) {
          orders.get(keyOf(r))?.items.push({ name: r.DishName || "—", qty: num(r.DishAmountInt), sum: num(r[SUM]) });
        }
      } catch (e) { itemsError = String(e.message || e).slice(0, 200); }
    }
    return { orders: [...orders.values()], itemsError };
  });

  const orders = out.orders.sort((a, b) => (b.day + b.time).localeCompare(a.day + a.time) || Number(b.num) - Number(a.num));
  const result = { name, from, to, b2b: isB2B(name), total: Math.round(orders.reduce((a, o) => a + o.sum, 0) * 100) / 100, orders, itemsError: out.itemsError, waybills: null, waybillError: "" };

  // B2B only: look for the waybill we issued to that buyer on rs.ge
  if (isB2B(name) && orders.some(o => o.customer)) {
    if (!env.RSGE_SERVICE_USER || !env.RSGE_SERVICE_PASSWORD) result.waybillError = "rs.ge is not configured";
    else {
      try {
        const list = (await listOutgoingWaybills(env, addDaysIso(from, -1), [addDaysIso(to, 2), localDate(env)].sort()[0]))
          .filter(w => w.status !== "-1" && w.status !== "-2"); // deleted / cancelled
        const used = new Set();
        result.waybills = list.length;
        for (const o of orders.filter(x => x.customer).sort((a, b) => b.sum - a.sum)) {
          const near = list.filter(w => !used.has(w.id) && similar(w.buyerName, o.customer)
            && Math.abs(Date.parse(String(w.createDate || w.beginDate).slice(0, 10)) - Date.parse(o.day)) <= 2 * 86400000);
          // the closest amount wins
          near.sort((a, b) => Math.abs(a.fullAmount - o.sum) - Math.abs(b.fullAmount - o.sum));
          const w = near[0];
          if (w) { used.add(w.id); o.waybill = { number: w.number, amount: w.fullAmount, status: w.status, buyer: w.buyerName, date: String(w.createDate || "").slice(0, 10) }; }
          else o.waybill = null;
        }
      } catch (e) { result.waybillError = String(e.message || e).slice(0, 200); }
    }
  }
  return result;
}
const isB2B = name => /b2b/i.test(name);
const isMarketing = name => /მარკეტ|market|маркет/i.test(name);
const r2 = x => Math.round(x * 100) / 100;

// „შემოსავალი ახლა“: total = real sales (the Main page and profit use it); income = sales + marketing at
// menu price + the three write-off reasons at cost (this tab's card and %).
function incomeTotals(result) {
  result.marketing = r2(result.byPayType.filter(p => p.kind === "marketing").reduce((a, p) => a + p.sum, 0));
  result.writeoff = r2(result.byPayType.filter(p => p.kind === "writeoff").reduce((a, p) => a + p.sum, 0));
  result.income = r2(result.total + result.marketing + result.writeoff);
}

// ---------- write-off acts (ჩამოწერის აქტი) ----------
// Read live on 14 Nov 2026 (/api/dash/probe/writeoff): /v2/documents/writeoff gives each act's number,
// dateIncoming, status, comment, storeId, accountId (the reason) and items (productId, amount, cost);
// the reasons are write-off accounts (/v2/entities/list?rootType=Account). Syrve doesn't send who made
// an act. Whether an item's `cost` is the line's total or per unit is decided by Syrve's own totals
// (the TRANSACTIONS report, write-offs per account): the reading that matches them is used.
export const WRITEOFF_KINDS = [
  { kind: "spoiled", label: "გაფუჭებული პროდუქცია", re: /გაფუჭებ/ },   // Syrve: „ადგილზე გაფუჭებული პროდუქცია“
  { kind: "expired", label: "ვადაგასული პროდუქცია", re: /ვადაგასულ/ },
  { kind: "marketing", label: "ჩამოწერა მარკეტინგი", re: /^\s*მარკეტინგ/ }, // Syrve: the write-off account „მარკეტინგი“
];
async function writeoffActs(get, post, from, to) {
  const kindOf = {};
  for (const a of JSON.parse(await get("/v2/entities/list", { rootType: "Account" }))) {
    if (a.deleted) continue;
    const k = WRITEOFF_KINDS.find(w => w.re.test(String(a.name || "")));
    if (k) kindOf[String(a.id).toLowerCase()] = k.kind;
  }
  const end = addDaysIso(to, 1);
  const body = JSON.parse(await get("/v2/documents/writeoff", { dateFrom: from, dateTo: end }));
  const docs = [];
  for (const d of Array.isArray(body) ? body : body.response || []) {
    if (d.status && d.status !== "PROCESSED") continue;
    const kind = kindOf[String(d.accountId || "").toLowerCase()];
    const at = String(d.dateIncoming || "").slice(0, 16);
    if (!kind || at.slice(0, 10) < from || at.slice(0, 10) > to) continue;
    docs.push({ id: d.id, num: String(d.documentNumber || ""), at, kind, store: String(d.storeId || "").toLowerCase(), comment: String(d.comment || ""),
      items: (d.items || []).map(i => ({ p: String(i.productId || "").toLowerCase(), amount: num(i.amount), cost: num(i.cost) })) });
  }
  // Syrve's totals per reason
  let syrve = null;
  try {
    const r = await post("/v2/reports/olap", { reportType: "TRANSACTIONS", buildSummary: false, groupByRowFields: ["Account.Name", "TransactionType"],
      aggregateFields: ["Sum.ResignedSum"], filters: { "DateTime.Typed": { filterType: "DateRange", periodType: "CUSTOM", from, to: end, includeLow: true, includeHigh: false } } });
    syrve = {};
    for (const row of r.data || []) {
      if (row.TransactionType !== "WRITEOFF") continue;
      const k = WRITEOFF_KINDS.find(w => w.re.test(String(row["Account.Name"] || "")));
      if (k) syrve[k.kind] = r2((syrve[k.kind] || 0) + num(row["Sum.ResignedSum"]));
    }
  } catch (_) {}
  const items = docs.flatMap(d => d.items);
  const asTotal = items.reduce((a, i) => a + i.cost, 0), asUnit = items.reduce((a, i) => a + i.cost * i.amount, 0);
  const target = syrve ? Object.values(syrve).reduce((a, b) => a + b, 0) : null;
  const perUnit = target !== null && Math.abs(asUnit - target) < Math.abs(asTotal - target);
  for (const d of docs) {
    for (const i of d.items) i.sum = r2(perUnit ? i.cost * i.amount : i.cost);
    d.sum = r2(d.items.reduce((a, i) => a + i.sum, 0));
  }
  return { docs, check: { syrve, acts: r2(perUnit ? asUnit : asTotal), perUnit } };
}

// One reason's acts in detail (click on its row): newest first, with product names.
async function syrveWriteoffs(env, from, to, kind) {
  const k = WRITEOFF_KINDS.find(w => w.kind === kind);
  const [{ docs, check }, stores] = await withSyrve(env, async (get, post) => {
    const wo = await writeoffActs(get, post, from, to);
    const st = {};
    try { for (const s of xmlRecords(await get("/corporation/stores"), "corporateItemDto")) st[String(s.id || "").toLowerCase()] = s.name || s.code || ""; } catch (_) {}
    return [wo, st];
  });
  let products = {};
  try { products = (await loadBase(env, false)).products || {}; } catch (_) {}
  const acts = docs.filter(d => d.kind === kind).sort((a, b) => b.at.localeCompare(a.at)).map(d => ({
    num: d.num, at: d.at, store: stores[d.store] || "", comment: d.comment, sum: d.sum,
    items: d.items.map(i => ({ name: (products[i.p] || [])[0] || "?", unit: (products[i.p] || [])[2] || "", amount: Math.round(i.amount * 1000) / 1000, sum: i.sum })),
  }));
  return { kind, name: k.label, total: r2(acts.reduce((a, d) => a + d.sum, 0)), acts, check };
}

const addDaysIso = (day, n) => { const d = new Date(day + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };

// ---------- MONTHLY: last 12 months — income and the cost of the food sold ----------
// Same basis as Income now (Syrve sales without deleted orders, marketing not counted as income).
// cost = Syrve's cost price of everything sold, marketing included (that food was used too).
// writeoffs = the write-off acts of the three reasons at cost, the same numbers as in „შემოსავალი ახლა“
// (they are not in `cost`, which is only what was sold); null when the acts couldn't be read.
// Older Syrve versions fall back to cash shifts (income only, no cost).
async function syrveMonthly(env) {
  const now = nowLocal(env);
  const start = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - 11, 1));
  const from = start.toISOString().slice(0, 10);
  const to = localDate(env);
  const fresh = () => {
    const months = {};
    for (let i = 0; i < 12; i++) {
      const d = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + i, 1));
      months[d.toISOString().slice(0, 7)] = { month: d.toISOString().slice(0, 7), income: 0, cash: 0, card: 0, credit: 0, shifts: 0, cost: null, writeoffs: null };
    }
    return months;
  };

  return withSyrve(env, async (get, post) => {
    let months = fresh();
    try {
      const filters = {
        "OpenDate.Typed": { filterType: "DateRange", periodType: "CUSTOM", from, to: nextDay(to), includeLow: true, includeHigh: false },
        OrderDeleted: { filterType: "IncludeValues", values: ["NOT_DELETED"] },
      };
      const olap = (fields, aggregates) => post("/v2/reports/olap", { reportType: "SALES", buildSummary: false, groupByRowFields: fields, aggregateFields: aggregates, filters })
        .then(r => r.data || []);
      const apps = { wolt: {}, glovo: {}, bolt: {} }; // sales per day of each delivery app, after our own discounts
      for (const r of await olap(["OpenDate.Typed", "PayTypes"], ["DishDiscountSumInt"])) {
        const m = months[String(r["OpenDate.Typed"] || "").slice(0, 7)];
        const pay = String(r.PayTypes || "");
        if (!m || isMarketing(pay)) continue;
        const sum = num(r.DishDiscountSumInt);
        m.income += sum;
        const app = appOf(pay), day = String(r["OpenDate.Typed"]).slice(0, 10);
        if (app) apps[app][day] = Math.round(((apps[app][day] || 0) + sum) * 100) / 100;
        if (/cash|нал|ნაღდ/i.test(pay)) m.cash += sum;
        else if (/card|карт|ბარათ|visa|master/i.test(pay)) m.card += sum;
        else m.credit += sum;
      }
      let costError = "";
      try {
        const rows = await olap(["OpenDate.Typed"], ["ProductCostBase.ProductCost"]);
        for (const m of Object.values(months)) m.cost = 0;
        for (const r of rows) {
          const m = months[String(r["OpenDate.Typed"] || "").slice(0, 7)];
          if (m) m.cost += num(r["ProductCostBase.ProductCost"]);
        }
      } catch (e) { costError = String(e.message || e).slice(0, 200); }
      let writeoffError = "";
      try {
        const { docs } = await writeoffActs(get, post, from, to);
        for (const m of Object.values(months)) m.writeoffs = Object.fromEntries(WRITEOFF_KINDS.map(k => [k.kind, 0]));
        for (const d of docs) {
          const w = months[d.at.slice(0, 7)]?.writeoffs;
          if (w) w[d.kind] = r2(w[d.kind] + d.sum);
        }
      } catch (e) { writeoffError = String(e.message || e).slice(0, 200); }
      return { months: Object.values(months), source: "olap2", costError, writeoffError, apps };
    } catch (e) {
      months = fresh();
      const shifts = JSON.parse(await get("/v2/cashshifts/list", { openDateFrom: from, openDateTo: to, status: "ANY" }));
      for (const s of shifts) {
        const m = months[String(s.openDate || "").slice(0, 7)];
        if (!m) continue;
        m.income += num(s.payOrders);
        m.cash += num(s.salesCash);
        m.card += num(s.salesCard);
        m.credit += num(s.salesCredit);
        m.shifts += 1;
      }
      return { months: Object.values(months), source: "cashshifts", olap2Error: String(e.message || e).slice(0, 200), costError: "Syrve cost price is not available" };
    }
  });
}

// ---------- EMPLOYEES: schedule + attendance for a month ----------
async function syrveEmployees(env, month) {
  const [y, m] = month.split("-").map(Number);
  const from = `${month}-01`;
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const to = `${month}-${String(last).padStart(2, "0")}`;

  return withSyrve(env, async get => {
    const empXml = await get("/employees");
    const people = {};
    for (const e of xmlRecords(empXml, "employee")) {
      if (!e.id) continue;
      const name = e.name || [e.firstName, e.lastName].filter(Boolean).join(" ") || e.code || e.id;
      people[e.id.toLowerCase()] = { name, role: e.mainRoleCode || "", deleted: e.deleted === "true" };
    }

    const schXml = await get("/employees/schedule/", { from, to, withPaymentDetails: "false", revisionFrom: "-1" });
    const shifts = xmlRecords(schXml, "schedule").map(s => ({
      employeeId: (s.employeeId || "").toLowerCase(),
      from: s.dateFrom || "", to: s.dateTo || "",
      type: s.scheduleTypeCode || "",
      department: s.departmentName || "",
    }));

    let attendance = [];
    try {
      const attXml = await get("/employees/attendance/", { from, to, withPaymentDetails: "false", revisionFrom: "-1" });
      attendance = xmlRecords(attXml, "attendance").map(a => ({
        employeeId: (a.employeeId || "").toLowerCase(),
        from: a.dateFrom || "", to: a.dateTo || "",
      }));
    } catch (_) {}

    const nameOf = id => (people[id] ? people[id].name : "—");
    return {
      month, today: localDate(env),
      shifts: shifts.map(s => ({ ...s, name: nameOf(s.employeeId) })),
      attendance: attendance.map(a => ({ ...a, name: nameOf(a.employeeId) })),
    };
  });
}
