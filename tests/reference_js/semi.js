// semi.js — PriceCheck „ნახევარფაბრიკატები“: Syrve's semi-finished goods with their recipes, read the
// same way as the Dashboard's Menu tab (menu.js):
//   products   /v2/entities/products/list    type PREPARED = semi-finished; name, SKU (num), unit, group,
//                                            weight of one unit (unitWeight, for litres / pieces → kg)
//   recipes    /v2/assemblyCharts/getAll     the card valid today: assembledAmount (usage norm) and per line
//                                            amountIn (gross), amountMiddle (net, after cold treatment),
//                                            amountOut (output, after heat treatment), in the product's unit
//   costs      /reports/ingredientEntry      Syrve's own cost prices (menu.js syrveCosts, shared cache)
// Losses: cold = 1 − net ÷ gross, heat = 1 − output ÷ net. Weights in kg: a kg product as is, litres and
// pieces × unitWeight (Syrve's "weight of one unit"); when Syrve sends its own kg figure for a line
// (amountIn1 / amountOut1), that is used instead.
// A line's cost = Syrve's cost price of one unit × gross amount; a semi-finished ingredient is priced from
// its own recipe (Syrve gives 0 for it), exactly like the Menu.
//
// GET /api/semi[?fresh=1] → { items: [{ id, name, sku, unit, group, out, outKg, grossKg, netKg, cost, perUnit,
//   perKg, from, writeoff, lines: [{ n, id, sku, name, unit, gross, grossKg, coldPct, netKg, heatPct, outKg,
//   unitCost, cost, perKg, semi }] }], pending, errors, fields }
// The page asks again while `pending` > 0 (cost prices are read a batch at a time, like the Menu).

import { withSyrve, localDate, cached } from "./dashboard.js";
import { loadBase, syrveCosts, unitCost } from "./menu.js";

const BASE_TTL = 3600;
const COST_BUDGET = 30; // ingredientEntry reports per request (Cloudflare limits outgoing calls)
const num = (v) => (v === undefined || v === null || v === "" ? 0 : Number(v) || 0);
const has = (v) => v !== undefined && v !== null && v !== "";
const r4 = (x) => Math.round(x * 10000) / 10000;
const r2 = (x) => Math.round(x * 100) / 100;
const JSON_HEADERS = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };
const out = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: JSON_HEADERS });

async function fetchSemiBase(env) {
  const today = localDate(env);
  return withSyrve(env, async (get) => {
    const units = {}, groups = {};
    try { for (const u of JSON.parse(await get("/v2/entities/list", { rootType: "MeasureUnit" }))) units[String(u.id).toLowerCase()] = u.name || u.code || ""; } catch (_) {}
    try { for (const g of JSON.parse(await get("/v2/entities/products/group/list"))) groups[String(g.id).toLowerCase()] = g.name || ""; } catch (_) {}
    // id → [name, sku, type, unit, group, unitWeight]
    const products = {};
    let productFields = [];
    for (const p of JSON.parse(await get("/v2/entities/products/list", { includeDeleted: "false" }))) {
      const id = String(p.id || "").toLowerCase();
      if (!id || p.deleted === true || p.type === "MODIFIER") continue;
      if (!productFields.length && p.type === "PREPARED") productFields = Object.keys(p);
      products[id] = [p.name || p.num || id, String(p.num ?? p.code ?? ""), p.type || "", units[String(p.mainUnit || "").toLowerCase()] || "",
        groups[String(p.parent || "").toLowerCase()] || "", has(p.unitWeight) ? num(p.unitWeight) : null];
    }
    // recipe cards valid today; the latest card wins
    const charts = {};
    let chartFields = [], itemFields = [], recipesError = "";
    try {
      const body = JSON.parse(await get("/v2/assemblyCharts/getAll", { dateFrom: today, dateTo: today, includeDeletedProducts: "false", includePreparedCharts: "false" }));
      const list = Array.isArray(body) ? body : body.assemblyCharts || [];
      for (const c of list.sort((a, b) => String(a.dateFrom || "").localeCompare(String(b.dateFrom || "")))) {
        const id = String(c.assembledProductId || "").toLowerCase();
        if (!id) continue;
        if (!chartFields.length) chartFields = Object.keys(c);
        if (!itemFields.length && (c.items || []).length) itemFields = Object.keys(c.items[0]);
        charts[id] = {
          out: num(c.assembledAmount) || 1,
          from: String(c.dateFrom || "").slice(0, 10),
          writeoff: String(c.writeoffStrategy ?? c.writeOffStrategy ?? c.productWriteoffStrategy ?? ""),
          // [productId, gross, net, output, gross kg from Syrve | null, output kg from Syrve | null]
          items: (c.items || []).map((i) => {
            const gross = num(i.amountIn ?? i.amountMiddle ?? i.amountOut);
            const net = has(i.amountMiddle) ? num(i.amountMiddle) : gross;
            const outp = has(i.amountOut) ? num(i.amountOut) : net;
            return [String(i.productId || "").toLowerCase(), gross, net, outp, has(i.amountIn1) ? num(i.amountIn1) : null, has(i.amountOut1) ? num(i.amountOut1) : null];
          }).filter(([pid, g]) => pid && g > 0),
        };
      }
    } catch (e) { recipesError = String(e.message || e).slice(0, 200); }
    return { products, charts, recipesError, fields: { product: productFields, chart: chartFields, item: itemFields } };
  });
}

// a product's amount in kg: kg as is; litres / pieces × the weight of one unit (Syrve's unitWeight)
export function kgOf(p, amount) {
  const unit = String(p?.[3] || "").toLowerCase().replace(/\.$/, "");
  if (["кг", "kg", "კგ"].includes(unit)) return amount;
  if (["г", "g", "გ", "გრ"].includes(unit)) return amount / 1000;
  const w = p?.[5];
  if (w !== null && w !== undefined) return amount * w;
  return ["л", "l", "ლ"].includes(unit) ? amount : 0; // a litre without a weight counts as 1 kg; a piece as 0
}

// products (with type and unit weight) and recipe cards valid today, cached for an hour (also used by MyStorage)
export const loadSemiBase = (env, fresh = false) => cached(env, "semi-base1", BASE_TTL, fresh, () => fetchSemiBase(env));

export async function buildSemi(env, { fresh = false, budget = COST_BUDGET } = {}) {
  const [semiBase, menuBase] = await Promise.all([
    loadSemiBase(env, fresh),
    loadBase(env, fresh),
  ]);
  const P = semiBase.products, C = semiBase.charts;
  const semiIds = Object.keys(P).filter((id) => P[id][2] === "PREPARED");
  // every ingredient of every recipe (nested ones too) needs Syrve's cost price
  const need = new Set();
  for (const id of semiIds) for (const [pid] of C[id]?.items || []) need.add(pid);
  const raw = [...need].filter((id) => !(C[id]?.items.length)); // a semi-finished ingredient is priced from its recipe
  const costs = await syrveCosts(env, menuBase, () => raw, budget);
  const costOf = (pid) => unitCost(menuBase, costs, pid);

  // cost prices not read yet (the page asks again); one Syrve has no price for stays "—" and isn't waited for
  const pending = raw.filter((id) => !costs.store.unit[id]).length;
  const items = semiIds.map((id) => {
    const p = P[id], chart = C[id];
    const base = { id, name: p[0], sku: p[1], unit: p[3], group: p[4], out: chart ? chart.out : null, from: chart?.from || "", writeoff: chart?.writeoff || "" };
    if (!chart || !chart.items.length) return { ...base, lines: [], noRecipe: true };
    let missing = false;
    const exact = { grossKg: 0, netKg: 0, outKg: 0, cost: 0 }; // totals are added up unrounded and rounded once
    const lines = chart.items.map(([pid, gross, net, outp, grossKg1, outKg1], i) => {
      const q = P[pid] || ["?", "", "", "", "", null];
      const c = costOf(pid);
      const unitC = c.cost === null || c.partial ? null : c.cost;
      if (unitC === null) missing = true;
      // Syrve sends amountIn1 / amountOut1 as 0 when it keeps no own kg figure for the line
      const grossKg = grossKg1 > 0 ? grossKg1 : kgOf(q, gross), netKg = kgOf(q, net), outKg = outKg1 > 0 ? outKg1 : kgOf(q, outp);
      const cost = unitC === null ? null : unitC * gross;
      exact.grossKg += grossKg; exact.netKg += netKg; exact.outKg += outKg; exact.cost += cost || 0;
      return {
        n: i + 1, id: pid, sku: q[1], name: q[0], unit: q[3], semi: q[2] === "PREPARED" && !!C[pid]?.items.length,
        gross: r4(gross), grossKg: r4(grossKg), coldPct: gross ? r2((1 - net / gross) * 100) : 0, netKg: r4(netKg),
        heatPct: net ? r2((1 - outp / net) * 100) : 0, outKg: r4(outKg),
        unitCost: unitC === null ? null : r2(unitC), cost: cost === null ? null : r2(cost), perKg: cost !== null && grossKg ? r2(cost / grossKg) : null,
      };
    });
    const cost = missing ? null : exact.cost, outKg = exact.outKg;
    return {
      ...base, lines, grossKg: r4(exact.grossKg), netKg: r4(exact.netKg), outKg: r4(outKg),
      cost: cost === null ? null : r2(cost), perUnit: cost === null ? null : r2(cost / chart.out), perKg: cost !== null && outKg ? r2(cost / outKg) : null,
    };
  }).sort((a, b) => a.name.localeCompare(b.name));
  return { items, pending, errors: { recipes: semiBase.recipesError || undefined, costs: costs.error || undefined }, fields: semiBase.fields };
}

export async function handleSemi(request, env) {
  if (request.method !== "GET") return out({ error: "Method not allowed" }, 405);
  const fresh = new URL(request.url).searchParams.get("fresh") === "1";
  return out(await buildSemi(env, { fresh }));
}
