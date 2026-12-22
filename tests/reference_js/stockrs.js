// stockrs.js — linking rs.ge waybill lines to Syrve storage items (used by MyStorage, mystorage.js).
//
// (Until Dec 2026 it also made the Storage tab's „საწყობი RS“ column; MyStorage replaced it.)
//
// A storage item is linked to PriceCheck products (one item can have several, e.g. two suppliers):
// set on the page (stock:cfg items[id].prods), else the matches agreed with the owner (DEFAULT_PRODS).
// A waybill line belongs to a product when its rs.ge code is one of the product's codes AND the
// seller is the product's supplier; a product without a code matches the rs.ge name exactly.
//
// Units: rs.ge კგ / გრ / ტ / ლ lines are converted directly. A line in pieces uses the product's
// typed „ზომა (ნეტო)“, else a factor learned from Syrve earlier (stock:rsfactor, e.g. 1 ცალი on rs.ge
// = 50 კგ in Syrve), else pieces → pieces 1 : 1. Otherwise the line can't be counted (⚠).
//
// KV keys:
//   stock:rsfactor                { <productId>: { f, fam, wb } } piece → Syrve unit factors (read only now)
//   stock:cfg items[id].prods     the item's linked products (set on the page); without it DEFAULT_PRODS

import { nameKey, sameKey, similarKey } from "./names.js";

export const FACTOR_KEY = "stock:rsfactor";

// The matches agreed with the owner on 14 Nov 2026: Syrve product id → PriceCheck product ids.
export const DEFAULT_PRODS = {
  "dc9335ab-abe7-4f2c-b207-6b17774ef49d": [1],       // ფისტა *
  "49202d03-a524-4a50-9167-607cd163f582": [2],       // ნუში *
  "d8f3c3e5-7b83-4899-bcbf-1e95ca7e4f1d": [15],      // თხილი *
  "359c618e-afc2-bd64-019d-49b1adc6e034": [3],       // ზეითუნის ზეთი ექსტრა*
  "558ff6da-8f49-4327-86b0-d83b110ae3f5": [35],      // ზეითუნის ზეთი*
  "a87e6643-aaa8-434f-90a6-d18f1c1101d7": [4],       // ბალზამიკო*
  "8f944f29-436f-469e-a8bc-0f3cc6fc50a2": [6],       // არტიშოკი *
  "2aa6fe6b-20e7-42df-9a8f-f7eef5256d46": [5, 34],   // მზეზე გამომშრალი პომიდორი *
  "359c618e-afc2-bd64-019c-d4f8eba1f36d": [7],       // პროშუტო გრან სასო (კრუდო) *
  "359c618e-afc2-bd64-019c-d4f8eba1f357": [8],       // პროშუტო კოტო *
  "da003390-4251-42d2-bbf7-abef8d4f5067": [9],       // მორტადელა *
  "359c618e-afc2-bd64-019d-140dee30979f": [10, 31],  // სალიამი სალსიჩა *(PICCANTE)
  "359c618e-afc2-bd64-019c-d4f8eba1f57a": [11, 32],  // სალიამი მილანო *(SALAME MILANO/NAPOLI)
  "9694941b-b705-43da-9691-8312d41bd210": [14],      // მასკარპონე *
  "b3bf866f-e9ad-4202-8192-1cd5b8ae583a": [16],      // ლურჯი ობიანი *
  "3b9c813f-3b7b-4799-b803-317109ace17c": [37, 13],  // პარმეზანი *
  "33c087ab-4526-4f92-94ec-ad58045c15a2": [24],      // სტრაჩატელა *
  "b54f763c-a17f-442f-9751-f479b1d9f5c0": [25],      // მოცარელას ბურთები *
  "ad880bf4-0cbb-44bf-9f65-87021464b723": [21],      // ნაღები 35% *
  "61aebfd2-9d75-4bda-b955-2883c3e203f0": [22, 42],  // კარაქი *
  "359c618e-afc2-bd64-019c-d4f8eba1f595": [20],      // რძე ჩვ *
  "359c618e-afc2-bd64-019c-d4f8eba1f37e": [46],      // რძე ყავის *
  "117b89c9-d748-412f-8dad-753d67dc0aa4": [45],      // ყავა მარცვალი*
  "359c618e-afc2-bd64-019c-d4f8eba1f96d": [18],      // რომი კაპიტან მორგანი ლ *
  "a51f5c42-1a90-4054-86e6-6e465d38450b": [26],      // შავი ზეთისხილი *
  "601fc121-e219-4f53-a3c5-885af74371e9": [23, 38],  // ნუტელა*
  "d4cb95a9-f303-4846-a0d2-f4698a967bf7": [27],      // კენკრა კგ *
  "3df10752-3b18-4611-950e-a7a3586b507a": [28],      // სემოლა*
  "c232d3f1-4cb7-451b-a1e9-d5550498f023": [30],      // ფქვილი კაპუტო*
  "1d18db6e-5903-4780-987a-0137cc4fe8c4": [39],      // ფქვილი მადლი*
  "1cfe2ed9-c981-48b5-a1ce-2b6841f2a58f": [33],      // პომიდორი *
  "99e49d16-6ac9-4eed-9a6f-a1485edcb878": [43],      // სავოიარდი* (ტირამისუს ჩხირები)
  "d05d0b3b-5ce1-4c62-98d2-522e7c2e99c3": [47],      // მარილი*
  "b5038b6a-9ac6-47a6-890f-3f4f433891c5": [41],      // მინის ქილა
  "d6f82fb3-914a-4c0a-a267-0b8b311db605": [12],      // ტრუფელი*
  "32298550-1cad-4dcb-840e-e8f917a8dbc1": [49],      // "22" საცხობი ქაღალდი ფურცლებად 40x60
};

const num = (v) => Number(String(v ?? "").replace(",", ".")) || 0;

// ── units ────────────────────────────────────────────────────────────────────

// Syrve unit name → family
export function famOf(unit) {
  const u = String(unit || "").trim().toLowerCase().replace(/\.$/, "");
  if (["кг", "kg", "კგ"].includes(u)) return "kg";
  if (["л", "l", "ლ", "lt"].includes(u)) return "l";
  if (["шт", "pcs", "pc", "ც", "ცალი"].includes(u)) return "pc";
  return "";
}
// rs.ge UNIT_ID → [family, factor to that family's base unit, label]
const RS_UNITS = { "1": ["pc", 1, "ცალი"], "2": ["kg", 1, "კგ"], "3": ["kg", 0.001, "გრ"], "4": ["l", 1, "ლ"], "5": ["kg", 1000, "ტ"] };
export const rsUnitLabel = (id) => (RS_UNITS[id] || [])[2] || "";
const NET_FAM = { "კგ": "kg", "ლ": "l", "ც": "pc" };

// One line's quantity in the Syrve item's unit: { amt, how } — how: unit | size | learned | pc;
// amt null when it can't be converted.
export function convert(line, product, fam, factors) {
  const u = RS_UNITS[line.unitId];
  if (u && u[0] !== "pc" && u[0] === fam) return { amt: line.qty * u[1], how: "unit" };
  if (u && u[0] !== "pc") return { amt: null, how: null }; // kg on rs.ge, pieces in Syrve: can't tell
  if (product && num(product.netSize) > 0 && NET_FAM[product.netUnit] === fam) return { amt: line.qty * num(product.netSize), how: "size" };
  const f = product && factors[product.id];
  if (f && f.fam === fam && f.f > 0) return { amt: line.qty * f.f, how: "learned" };
  if (u && fam === "pc") return { amt: line.qty, how: "pc" };
  return { amt: null, how: null };
}

// ── matching a waybill line to a product ─────────────────────────────────────

const normCode = (c) => String(c || "").toLowerCase().replace(/\s+/g, "");
// "180 და 204" → ["180და204", "180", "204"]; "CARDOLC cr001" stays one code (+ its parts)
export function codesOf(code) {
  const s = String(code || "").trim();
  if (!s) return [];
  const out = new Set([normCode(s)]);
  for (const part of s.split(/\s+და\s+|[,;/]|\s+/)) if (normCode(part).length >= 2) out.add(normCode(part));
  return [...out];
}
const normText = (s) => String(s || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const noSpace = (s) => normText(s).replace(/ /g, "");
const tinsIn = (s) => String(s || "").match(/\d{9,11}/g) || [];
const nameOnly = (s) => String(s || "").replace(/\(.*?\)/g, " ").replace(/\d{9,11}/g, " ");

// Is the waybill's seller this product's supplier? (an empty supplier accepts any seller)
export function sameSeller(supplier, sellerTin, sellerName) {
  if (!String(supplier || "").trim()) return true;
  if (sellerTin && tinsIn(supplier).includes(String(sellerTin))) return true;
  const a = nameKey(nameOnly(supplier)), b = nameKey(sellerName);
  if (!a.n || !b.n) return false;
  if (sameKey(a, b) || similarKey(a, b)) return true;
  if (noSpace(a.n) && noSpace(a.n) === noSpace(b.n)) return true; // "ბლექსი" / "ბლექ სი"
  // the same word with a different ending: "ლაქტალისი" / "ლაქტალის"
  for (const x of a.wn) for (const y of b.wn) {
    const [s, l] = x.length <= y.length ? [x, y] : [y, x];
    if (s.length >= 5 && l.startsWith(s)) return true;
  }
  return false;
}

// Which product (of the linked ones) a line belongs to: a code match beats a name match.
export function matcher(linked) {
  const byCode = new Map(); // code → [{ p, item }]
  const byName = new Map(); // normalized name → [{ p, item }] (products without a code)
  for (const { p, item } of linked) {
    const codes = codesOf(p.code);
    if (codes.length) for (const c of codes) { if (!byCode.has(c)) byCode.set(c, []); byCode.get(c).push({ p, item }); }
    else for (const n of [p.name, p.nameRs]) {
      const k = normText(n);
      if (k.length < 3) continue;
      if (!byName.has(k)) byName.set(k, []);
      byName.get(k).push({ p, item });
    }
  }
  return (line, tin, seller) => {
    const pick = (list) => (list || []).find(({ p }) => sameSeller(p.supplier, tin, seller));
    return pick(byCode.get(normCode(line.code))) || pick(byName.get(normText(line.name))) || null;
  };
}

// ── per item ─────────────────────────────────────────────────────────────────

// The linked products of a storage item: set on the page (cfg.prods), else the agreed default.
export const prodsOf = (id, c) => (Array.isArray(c?.prods) ? c.prods : DEFAULT_PRODS[id] || []);
