// menu.js — the Dashboard's MENU tab: what we sell, how much, at what price, what it costs
// to make (Syrve recipes, fully broken down) and the margin.
//
// Everything comes from Syrve (read only), nothing is calculated from stock or invoices:
//   products   /v2/entities/products/list      name, type, unit, group, menu price (defaultSalePrice)
//   recipes    /v2/assemblyCharts/getAll       recipe cards valid today: ingredients per output amount
//   costs      /reports/ingredientEntry        Syrve's own cost prices, as shown on the recipe card. One report per
//                product, one row per dish it goes into (the dish is the row's nested <sourceProduct>):
//                sourceProductCostNorm = cost of one unit of the product ("Price per unit"); 0 for a
//                                        semi-finished product, whose cost is that of its own recipe
//                dishCostNorm          = total cost of the dish (the card's total), on first-level rows
//   sales      /v2/reports/olap (SALES)        quantity and revenue per dish, per hour or day
//   delivery   /v2/reports/olap (SALES)        the price each delivery app charged (below)
//
// One ingredientEntry call per product, so costs are kept in KV for COST_TTL and fetched a batch at a
// time (the page asks again until all are in; the 15-minute cron fills them in the background).
// Food cost % = cost ÷ menu price with VAT (as on Syrve's card).
// Margin is on the price without VAT: (price / 1.18 − cost) / (price / 1.18).

import { withSyrve, localDate, ddmmyyyy, cached, xmlRecords } from "./dashboard.js";

const VAT = 0.18;
const MAX_DEPTH = 8;
const BASE_TTL = 3600;                     // products, recipes and costs change rarely
const SELLABLE = new Set(["DISH"]);        // listed even when nothing was sold
const RECIPES_PATH = "/v2/assemblyCharts/getAll";
const COSTS_KEY = "menu:syrve-costs2";     // 2: dish totals are now stored (the old store has none)
const COST_TTL = 3 * 3600;                 // Syrve cost prices are re-read after 3 hours
const PAGE_BUDGET = 30;                    // ingredientEntry calls per page request (Cloudflare limits outgoing calls)
const CRON_BUDGET = 40;

const num = (v) => (v === undefined || v === null || v === "" ? 0 : Number(v) || 0);
const round = (n, d = 2) => Math.round(n * 10 ** d) / 10 ** d;
const nextDay = (day) => { const d = new Date(day + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };

// ── Syrve: products, recipes, ingredient costs (cached for an hour) ──────────

async function fetchBase(env) {
  const today = localDate(env);
  return withSyrve(env, async (get) => {
    const units = {}, groups = {};
    try { for (const u of JSON.parse(await get("/v2/entities/list", { rootType: "MeasureUnit" }))) units[String(u.id).toLowerCase()] = u.name || u.code || ""; } catch (_) {}
    try { for (const g of JSON.parse(await get("/v2/entities/products/group/list"))) groups[String(g.id).toLowerCase()] = g.name || ""; } catch (_) {}

    // products: id → [name, type, unit, group, menu price]
    const products = {};
    for (const p of JSON.parse(await get("/v2/entities/products/list", { includeDeleted: "false" }))) {
      const id = String(p.id || "").toLowerCase();
      if (!id || p.deleted === true || p.type === "MODIFIER") continue;
      products[id] = [p.name || p.num || id, p.type || "", units[String(p.mainUnit || "").toLowerCase()] || "",
        groups[String(p.parent || "").toLowerCase()] || "", p.defaultSalePrice != null ? num(p.defaultSalePrice) : null];
    }

    // recipes valid today: product → { out: amount the recipe makes, items: [[ingredient, gross amount]] }
    const charts = {};
    let recipesError = "";
    try {
      const body = JSON.parse(await get(RECIPES_PATH, { dateFrom: today, dateTo: today, includeDeletedProducts: "false", includePreparedCharts: "false" }));
      const list = Array.isArray(body) ? body : body.assemblyCharts || [];
      for (const c of list.sort((a, b) => String(a.dateFrom || "").localeCompare(String(b.dateFrom || "")))) {
        const id = String(c.assembledProductId || "").toLowerCase();
        if (!id) continue;
        charts[id] = { // the latest valid card wins
          out: num(c.assembledAmount) || 1,
          items: (c.items || []).map((i) => [String(i.productId || "").toLowerCase(), num(i.amountIn ?? i.amountMiddle ?? i.amountOut)])
            .filter(([pid, q]) => pid && q > 0),
        };
      }
    } catch (e) { recipesError = String(e.message || e).slice(0, 200); }

    // the department the recipe-card costs are calculated for
    let department = env.SYRVE_DEPARTMENT_ID || "";
    if (!department) {
      try { department = (xmlRecords(await get("/corporation/departments"), "corporateItemDto").find((d) => d.type === "DEPARTMENT") || {}).id || ""; } catch (_) {}
    }

    return { products, charts, department, recipesError };
  });
}

// ── Syrve: sales per dish for a date range ───────────────────────────────────

function salesFilters(from, to, extra = {}) {
  return {
    "OpenDate.Typed": { filterType: "DateRange", periodType: "CUSTOM", from, to: nextDay(to), includeLow: true, includeHigh: false },
    OrderDeleted: { filterType: "IncludeValues", values: ["NOT_DELETED"] },
    ...extra,
  };
}
const olap = (post, fields, aggregates, filters) =>
  post("/v2/reports/olap", { reportType: "SALES", buildSummary: false, groupByRowFields: fields, aggregateFields: aggregates, filters }).then((r) => r.data || []);

async function fetchSales(env, from, to) {
  return withSyrve(env, async (get, post) => {
    const agg = ["DishAmountInt", "DishDiscountSumInt", "DishSumInt"];
    let rows, byId = true;
    try { rows = await olap(post, ["DishId", "DishName"], agg, salesFilters(from, to)); }
    catch (_) { rows = await olap(post, ["DishName"], agg, salesFilters(from, to)); byId = false; } // older Syrve: by name
    // days the café sold anything (for "average items sold" per day); a single day needs no count
    let days = from === to ? 1 : null;
    if (days === null) {
      try { days = (await olap(post, ["OpenDate.Typed"], ["DishAmountInt"], salesFilters(from, to))).filter((r) => num(r.DishAmountInt) > 0).length; } catch (_) {}
    }
    return {
      rows: rows.map((r) => ({ id: byId ? String(r.DishId || "").toLowerCase() : "", name: r.DishName || "",
        qty: num(r.DishAmountInt), revenue: num(r.DishDiscountSumInt), menuSum: num(r.DishSumInt) })),
      days,
    };
  });
}

// ── Syrve's cost prices (ingredientEntry), kept in KV ────────────────────────

const recipeOf = (base, pid, path) => {
  const chart = base.charts[pid];
  return chart && chart.items.length && !path.has(pid) && path.size < MAX_DEPTH ? chart : null;
};

// ingredientEntry rows. The dish is only in the nested <sourceProduct>, which xmlRecords skips,
// so each <item> is read here; the row's own fields come before <sourceProduct>.
function entryRows(xml) {
  const field = (s, tag) => { const m = s.match(new RegExp(`<${tag}>([^<]*)</${tag}>`)); return m ? m[1].trim() : ""; };
  return [...xml.matchAll(/<item(?:\s[^>]*)?>([\s\S]*?)<\/item>/g)].map(([, s]) => ({
    level: field(s, "treeLevel"), unitCost: field(s, "sourceProductCostNorm"), dishCost: field(s, "dishCostNorm"),
    dish: ((s.match(/<sourceProduct>\s*<id>([^<]*)<\/id>/) || [])[1] || "").trim().toLowerCase(),
  }));
}

// Reads Syrve's cost prices in batches inside one Syrve login. `pick(store)` says which products to
// read next (it is asked again after every batch, so a list can stop as soon as it has what it needs);
// products read within COST_TTL are skipped unless in `forceIds`. At most `budget` reports per call.
// Returns lookups: unit(id) = cost of one unit; dish(id) = Syrve's total recipe cost.
export async function syrveCosts(env, base, pick, budget, forceIds = []) {
  const store = (await env.STORE.get(COSTS_KEY, "json")) || { unit: {}, dish: {} };
  const force = new Set(forceIds);
  const done = new Set();
  const stale = (id) => !done.has(id) && (force.has(id) || !store.unit[id] || Date.now() - store.unit[id][1] > COST_TTL * 1000);
  let error = "", read = 0;
  // the first report alone (the most shared ingredient often covers the whole menu), then five at a time
  const next = () => pick(store).filter(Boolean).filter(stale).slice(0, Math.min(read ? 5 : 1, budget - read));
  if (budget > 0 && next().length) {
    try {
      await withSyrve(env, async (get) => {
        const date = ddmmyyyy(localDate(env));
        for (let batch = next(); batch.length; batch = next()) {
          read += batch.length;
          await Promise.all(batch.map(async (id) => {
            done.add(id);
            const rows = entryRows(await get("/reports/ingredientEntry", { date, product: id, department: base.department || undefined, includeSubtree: "true" }));
            const own = rows.find((r) => r.level === "1" && r.unitCost !== "") || rows.find((r) => r.unitCost !== "");
            const now = Date.now();
            store.unit[id] = [own ? num(own.unitCost) : null, now];
            for (const r of rows) { // deeper rows can say 0 for the same dish
              if (r.dish && r.level === "1" && num(r.dishCost) > 0) store.dish[r.dish] = [num(r.dishCost), now];
            }
          }));
        }
      });
    } catch (e) { error = String(e.message || e).slice(0, 200); }
    await env.STORE.put(COSTS_KEY, JSON.stringify(store));
  }
  return {
    unit: (id) => (store.unit[id] ? store.unit[id][0] : null),
    dish: (id) => (store.dish[id] ? store.dish[id][0] : null),
    store, error,
  };
}

// Cost of one unit of a product: Syrve's cost price, or, when Syrve gives none (0 for a semi-finished
// product), the sum of its recipe's ingredients × their cost prices — the same arithmetic as the card.
export function unitCost(base, costs, pid, path = new Set()) {
  const u = costs.unit(pid);
  const chart = u ? null : recipeOf(base, pid, path);
  if (!chart) return { cost: u, partial: false };
  path.add(pid);
  let cost = 0, partial = false;
  for (const [child, q] of chart.items) {
    const c = unitCost(base, costs, child, path);
    if (c.cost === null || c.partial) partial = true; else cost += (q / chart.out) * c.cost;
  }
  path.delete(pid);
  return { cost, partial };
}

// Cost of one unit of a dish: Syrve's own total (dishCostNorm) when known, otherwise from its recipe.
function dishCost(base, costs, pid) {
  const own = costs.dish(pid);
  if (own !== null) return { cost: own, partial: false };
  return unitCost(base, costs, pid);
}

// The recipe as a tree; every line priced with Syrve's cost price of that product.
// Semi-finished products show their own recipe underneath (for reading); their line uses
// Syrve's cost price of the semi-finished product, or the sum of its recipe when Syrve has none.
function recipeTree(base, costs, pid, qty, depth = 0, path = new Set()) {
  const p = base.products[pid] || ["?", "", "", "", null];
  const node = { id: pid, name: p[0], unit: p[2], qty: round(qty, 4), semi: false, unitCost: null, cost: null, missing: false, children: [] };
  const chart = recipeOf(base, pid, path);
  if (chart) {
    node.semi = depth > 0;
    path.add(pid);
    node.children = chart.items.map(([child, q]) => recipeTree(base, costs, child, (q / chart.out) * qty, depth + 1, path));
    path.delete(pid);
  }
  if (depth === 0) {
    const own = costs.dish(pid);
    node.cost = own !== null ? own * qty : node.children.reduce((a, c) => a + (c.cost || 0), 0);
    node.missing = own === null && node.children.some((c) => c.missing);
  } else {
    const c = unitCost(base, costs, pid, new Set(path));
    if (c.cost === null || c.partial) node.missing = true;
    else { node.unitCost = round(c.cost, 2); node.cost = round(c.cost * qty, 4); }
  }
  return node;
}

// every product of a recipe tree (to know which cost prices to read)
function treeIds(base, pid, path = new Set(), out = new Set()) {
  const chart = recipeOf(base, pid, path);
  if (!chart) return out;
  path.add(pid);
  for (const [child] of chart.items) { out.add(child); treeIds(base, child, path, out); }
  path.delete(pid);
  return out;
}

// everything reduced to raw ingredients and summed, most expensive first
function flatten(tree) {
  const by = new Map();
  const walk = (n) => {
    if (n.semi) return n.children.forEach(walk);
    const x = by.get(n.id) || { id: n.id, name: n.name, unit: n.unit, qty: 0, cost: 0, missing: false };
    x.qty += n.qty; x.cost += n.cost || 0; x.missing = x.missing || n.missing;
    by.set(n.id, x);
  };
  tree.children.forEach(walk);
  return [...by.values()].map((x) => ({ ...x, qty: round(x.qty, 4), cost: round(x.cost, 4), unitCost: x.qty && !x.missing ? round(x.cost / x.qty, 2) : null }))
    .sort((a, b) => b.cost - a.cost);
}

function economics(price, cost) {
  if (!price) return { price: null, priceNoVat: null, margin: null, foodCostPct: null };
  const noVat = price / (1 + VAT);
  return {
    price: round(price), priceNoVat: round(noVat),
    margin: cost === null ? null : round(((noVat - cost) / noVat) * 100, 1),
    foodCostPct: cost === null ? null : round((cost / price) * 100, 2), // like Syrve's card: of the price with VAT
  };
}

// ── delivery prices: Wolt / Glovo / Bolt ─────────────────────────────────────
// Delivery orders reach Syrve through the apps' integrations, each with its own payment type
// („Wolt Integration“, „Glovo Integration“, „Bolt Integration“ — checked live 5 Dec 2026), and every
// order line carries the price that app charged (e.g. Mortazza Rossa 28 ₾ in the hall, 32 ₾ on the apps).
// One row per order line (pay type, day, order, dish): sum before discounts (DishSumInt) and after
// (DishDiscountSumInt). Checked live 5 Dec: Syrve gets an app's promo price as the price itself (no discount
// recorded) — Glovo sold Caprese Verde at 24.80 (31 −20%) for weeks — while without promos all three apps
// charge the same. So per dish:
//   price = the delivery price, common to the apps: the highest price any app charged in the 14 days before
//           the dish's latest delivery sale (a price cut shows after at most 14 days)
//   now   = what the app charged on its latest order; promo = how much lower that is than `price` (%)
//           (an app whose latest sale is older than those 14 days shows no promo)
//   last  = the day it last sold on that app; looked up to 90 days back, so a dish not sold in the period keeps a price
//   qty   = sold on that app in the chosen period
export const DELIVERY_APPS = [["wolt", /wolt/i], ["glovo", /glovo/i], ["bolt", /bolt/i]];
const DELIVERY_DAYS = 90;
const shiftDay = (day, n) => new Date(Date.parse(day + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);

async function fetchDeliveryLines(env, from, to) {
  return withSyrve(env, async (get, post) => {
    const f = salesFilters(from, to);
    const names = {};
    for (const r of await olap(post, ["PayTypes"], ["DishAmountInt"], f)) {
      const p = String(r.PayTypes || ""), app = DELIVERY_APPS.find(([, re]) => re.test(p));
      if (app) names[p] = app[0];
    }
    if (!Object.keys(names).length) return { lines: [], pays: [] };
    const rows = await olap(post, ["PayTypes", "OpenDate.Typed", "OrderNum", "DishId"], ["DishAmountInt", "DishSumInt", "DishDiscountSumInt"],
      { ...f, PayTypes: { filterType: "IncludeValues", values: Object.keys(names) } });
    const lines = [];
    for (const r of rows) {
      const q = num(r.DishAmountInt), id = String(r.DishId || "").toLowerCase(), app = names[r.PayTypes];
      // [app, day, order number, dish id, amount, sum before discounts, sum paid]
      if (q > 0 && id && app) lines.push([app, String(r["OpenDate.Typed"] || "").slice(0, 10), Number(r.OrderNum) || 0, id, q, num(r.DishSumInt), num(r.DishDiscountSumInt)]);
    }
    return { lines, pays: Object.keys(names) };
  });
}

// lines → { byId: { dishId: { wolt: { price, now, promo, last, qty }, … } }, discounts: Syrve shows discounts separately }
export function deliveryPrices(lines, from, to) {
  const discounts = lines.some((l) => l[5] - l[6] > 0.005);
  const by = {};
  for (const l of lines) if (l[1] <= to) ((by[l[3]] ||= {})[l[0]] ||= []).push(l);
  const byId = {};
  for (const [id, apps] of Object.entries(by)) {
    const all = Object.values(apps).flat();
    const latest = all.reduce((m, l) => (l[1] > m ? l[1] : m), "");
    const lim = shiftDay(latest, -14);
    const price = Math.max(...all.filter((l) => l[1] >= lim).map((l) => l[5] / l[4]));
    const d = {};
    for (const [app, ls] of Object.entries(apps)) {
      ls.sort((a, b) => a[1].localeCompare(b[1]) || a[2] - b[2]);
      const last = ls[ls.length - 1];
      const now = last[6] / last[4];
      d[app] = {
        price: round(price), now: round(now), last: last[1],
        promo: last[1] >= lim && price > 0 && now < price * 0.995 ? Math.round((1 - now / price) * 100) : 0,
        qty: round(ls.filter((l) => l[1] >= from).reduce((a, l) => a + l[4], 0), 3),
      };
    }
    byId[id] = d;
  }
  return { byId, discounts };
}

async function loadDelivery(env, from, to, fresh) {
  const today = localDate(env);
  const start = shiftDay(to, -(DELIVERY_DAYS - 1));
  const data = await cached(env, `menu-delivery1:${to}`, to >= today ? 1800 : 6 * 3600, fresh, () => fetchDeliveryLines(env, start, to));
  return { ...deliveryPrices(data.lines, from, to), pays: data.pays };
}

// ── the MENU list ────────────────────────────────────────────────────────────

export async function loadBase(env, fresh) { return cached(env, "menu-base3", BASE_TTL, fresh, () => fetchBase(env)); }
async function loadSales(env, from, to, fresh) {
  return cached(env, `menu-sales2:${from}:${to}`, to >= localDate(env) ? 120 : 3600, fresh, () => fetchSales(env, from, to));
}

// Which cost prices the list needs: Syrve's dish total comes with any direct ingredient's report, so
// read the ingredients shared by the most dishes first (packaging, dough…) — few calls cover many dishes.
// A dish still without a total after that is priced from its recipe, so the deeper ingredients come last.
function listCostIds(base, dishIds, store) {
  const now = Date.now(), old = (x) => !x || now - x[1] > COST_TTL * 1000;
  const uncovered = dishIds.filter((id) => base.charts[id] && old(store.dish[id]));
  const freq = new Map(), deep = new Set();
  for (const d of uncovered) {
    for (const [child] of base.charts[d].items) if (old(store.unit[child])) freq.set(child, (freq.get(child) || 0) + 1);
    for (const id of treeIds(base, d)) if (old(store.unit[id])) deep.add(id);
  }
  const direct = [...freq.entries()].sort((a, b) => b[1] - a[1]).map(([id]) => id);
  return [...direct, ...[...deep].filter((id) => !freq.has(id))];
}

async function menuCosts(env, base, dishIds, budget) {
  const goods = dishIds.filter((id) => !base.charts[id]); // sold as they are: their own cost price
  return syrveCosts(env, base, (store) => [...listCostIds(base, dishIds, store), ...goods], budget);
}

export async function buildMenu(env, from, to, fresh = false, budget = PAGE_BUDGET) {
  const [base, sales] = await Promise.all([loadBase(env, fresh), loadSales(env, from, to, fresh)]);

  // sales → product id (by id; by name when Syrve gives no id)
  const nameToId = new Map();
  for (const [id, p] of Object.entries(base.products)) {
    const k = p[0].trim().toLowerCase();
    if (!nameToId.has(k) || SELLABLE.has(p[1])) nameToId.set(k, id);
  }
  const sold = new Map();
  for (const r of sales.rows) {
    const id = (r.id && base.products[r.id] ? r.id : nameToId.get(r.name.trim().toLowerCase())) || "name:" + r.name;
    const x = sold.get(id) || { name: r.name, qty: 0, revenue: 0, menuSum: 0 };
    x.qty += r.qty; x.revenue += r.revenue; x.menuSum += r.menuSum;
    sold.set(id, x);
  }

  const ids = new Set([...Object.entries(base.products).filter(([, p]) => SELLABLE.has(p[1])).map(([id]) => id), ...sold.keys()]);
  const known = [...ids].filter((id) => base.products[id]);
  const costs = await menuCosts(env, base, known, budget);
  const dishes = [...ids].map((id) => {
    const p = base.products[id] || [sold.get(id).name, "", "", "", null];
    const s = sold.get(id) || { qty: 0, revenue: 0, menuSum: 0 };
    const c = base.products[id] ? dishCost(base, costs, id) : { cost: null, partial: false };
    const price = p[4] || (s.qty > 0 ? s.menuSum / s.qty : null);
    return {
      id, name: p[0], group: p[3], unit: p[2], type: p[1],
      sold: round(s.qty, 3), revenue: round(s.revenue),
      cost: c.cost === null || c.partial ? null : round(c.cost), costPartial: c.partial, hasRecipe: !!base.charts[id],
      ...economics(price, c.partial ? null : c.cost),
    };
  });
  // delivery prices per app (a failure leaves the column empty, the rest of the list stays)
  let delivery = { byId: {}, discounts: null, pays: [] }, deliveryError = "";
  try { delivery = await loadDelivery(env, from, to, fresh); } catch (e) { deliveryError = String(e.message || e).slice(0, 200); }
  for (const d of dishes) d.delivery = delivery.byId[d.id] || null;
  dishes.sort((a, b) => b.sold - a.sold || b.revenue - a.revenue || a.name.localeCompare(b.name));
  let rank = 0;
  for (const d of dishes) d.rank = d.sold > 0 ? ++rank : null;

  return {
    from, to, dishes, salesDays: sales.days ?? null,
    totals: { sold: round(dishes.reduce((a, d) => a + d.sold, 0), 3), revenue: round(dishes.reduce((a, d) => a + d.revenue, 0)) },
    recipesError: base.recipesError, costError: costs.error, pricesPending: dishes.filter((d) => d.costPartial).length, vat: VAT,
    deliveryError, deliveryPays: delivery.pays, deliveryDiscounts: delivery.discounts,
  };
}

// ── one dish: recipe tree + flat list + when it sold ─────────────────────────

export async function buildDish(env, id, from, to, fresh = false) {
  const menu = await buildMenu(env, from, to, false, 0);
  const dish = menu.dishes.find((d) => d.id === id);
  if (!dish) return { error: "not_found" };
  const base = await loadBase(env, false);

  // every product in this recipe (refreshed on "Refresh"), plus the dish's own Syrve total
  const ids = [...treeIds(base, id)];
  const costs = await syrveCosts(env, base, () => ids, 45, fresh ? ids : []);
  const tree = recipeTree(base, costs, id, 1);
  const c = dishCost(base, costs, id);
  Object.assign(dish, { cost: c.cost === null || c.partial ? null : round(c.cost), costPartial: c.partial, ...economics(dish.price, c.cost === null || c.partial ? null : c.cost) });

  const sales = await cached(env, `menu-dish:${from}:${to}:${id}`, to >= localDate(env) ? 120 : 3600, fresh, () =>
    withSyrve(env, async (get, post) => {
      const filter = { DishName: { filterType: "IncludeValues", values: [dish.name] } };
      const field = from === to ? "HourOpen" : "OpenDate.Typed";
      const rows = await olap(post, [field], ["DishAmountInt", "DishDiscountSumInt"], salesFilters(from, to, filter));
      return {
        byHour: from === to ? rows.map((r) => ({ hour: Number(r.HourOpen), qty: num(r.DishAmountInt), revenue: num(r.DishDiscountSumInt) })).filter((r) => !Number.isNaN(r.hour)).sort((a, b) => a.hour - b.hour) : [],
        byDay: from === to ? [] : rows.map((r) => ({ day: String(r["OpenDate.Typed"] || "").slice(0, 10), qty: num(r.DishAmountInt), revenue: num(r.DishDiscountSumInt) })).filter((r) => r.day).sort((a, b) => a.day.localeCompare(b.day)),
      };
    }).catch((e) => ({ byHour: [], byDay: [], error: String(e.message || e).slice(0, 200) })));

  return { ...dish, tree, flat: flatten(tree), sales, recipesError: base.recipesError, costError: costs.error, pricesPending: ids.filter((x) => costs.unit(x) === null && !costs.store.unit[x]).length };
}

// ── recipe cards (Word download): each dish's own recipe lines, for one portion, from the cached base ──
// { recipes: [{ id, name, lines: [{ id, name, unit, qty, semi }] } | { id, error }], recipesError }
export async function dishRecipes(env, ids) {
  const base = await loadBase(env, false);
  const recipes = ids.map((id) => {
    const p = base.products[id];
    if (!p) return { id, error: "not_found" };
    const chart = recipeOf(base, id, new Set());
    return {
      id, name: p[0],
      lines: chart ? chart.items.map(([c, q]) => {
        const cp = base.products[c] || ["?", "", ""];
        return { id: c, name: cp[0], unit: cp[2], qty: round(q / chart.out, 4), semi: !!recipeOf(base, c, new Set([id])) };
      }) : [],
    };
  });
  return { recipes, recipesError: base.recipesError || "" };
}

// ── test mode: ingredients to add to a recipe (read only, nothing goes to Syrve) ──
// Raw goods and semi-finished products whose name contains `q` (at most 20), with the cost price we
// already know: Syrve's unit cost from KV, or a semi-finished product's recipe priced from KV.
const INGREDIENT_TYPES = new Set(["GOODS", "PREPARED"]);
export async function searchProducts(env, q) {
  const needle = String(q || "").trim().toLowerCase();
  if (needle.length < 2) return { products: [] };
  const base = await loadBase(env, false);
  const store = (await env.STORE.get(COSTS_KEY, "json")) || { unit: {}, dish: {} };
  const known = { unit: (id) => (store.unit[id] ? store.unit[id][0] : null), dish: () => null };
  const products = Object.entries(base.products)
    .filter(([, p]) => INGREDIENT_TYPES.has(p[1]) && String(p[0]).toLowerCase().includes(needle))
    .sort((a, b) => String(a[1][0]).localeCompare(String(b[1][0])))
    .slice(0, 20)
    .map(([id, p]) => {
      const c = unitCost(base, known, id);
      return { id, name: p[0], type: p[1], unit: p[2], cost: c.cost === null || c.partial ? null : round(c.cost, 4) };
    });
  return { products };
}

// One product's cost price for test mode: read from Syrve when it isn't in KV yet (its recipe too).
export async function productPrice(env, id) {
  const base = await loadBase(env, false);
  const p = base.products[id];
  if (!p) return { error: "not_found" };
  const ids = [id, ...treeIds(base, id)];
  const costs = await syrveCosts(env, base, () => ids, 20);
  const c = unitCost(base, costs, id);
  return { id, name: p[0], unit: p[2], cost: c.cost === null || c.partial ? null : round(c.cost, 4), costError: costs.error };
}

// ── month by month (the MENU tab's diagram) ──────────────────────────────────
// Sales per dish and month for the last `months` months, this month included, with the cost Syrve
// booked at the time of sale (ProductCostBase.ProductCost), so a past month's margin uses that month's
// ingredient prices. The page adds the rows up per category. Syrve's month looks like "03 (Март)".

export async function buildMenuMonthly(env, months, fresh = false) {
  const today = localDate(env);
  const [y, m] = today.split("-").map(Number);
  const list = Array.from({ length: months }, (_, i) => new Date(Date.UTC(y, m - months + i, 1)).toISOString().slice(0, 7));
  const [base, sales] = await Promise.all([loadBase(env, false), cached(env, `menu-monthly:${list[0]}:${today}`, 600, fresh, () =>
    withSyrve(env, async (get, post) => ({
      rows: (await olap(post, ["YearOpen", "Mounth", "DishId", "DishName"], ["DishAmountInt", "DishDiscountSumInt", "ProductCostBase.ProductCost"],
        salesFilters(list[0] + "-01", today))).map((r) => ({
        month: `${r.YearOpen}-${String(parseInt(r.Mounth, 10)).padStart(2, "0")}`, id: String(r.DishId || "").toLowerCase(), name: r.DishName || "",
        qty: num(r.DishAmountInt), revenue: num(r.DishDiscountSumInt), cost: num(r["ProductCostBase.ProductCost"]),
      })),
    })))]);
  const rows = sales.rows.filter((r) => list.includes(r.month)).map((r) => {
    const p = base.products[r.id];
    return { ...r, name: p ? p[0] : r.name, group: p ? p[3] : "" };
  });
  return { months: list, rows, vat: VAT };
}

// Cron (every 15 minutes): read missing or old Syrve cost prices in the background.
export async function scheduledMenuCosts(env) {
  const base = await loadBase(env, false);
  const dishIds = Object.entries(base.products).filter(([, p]) => SELLABLE.has(p[1])).map(([id]) => id);
  await menuCosts(env, base, dishIds, CRON_BUDGET);
}
