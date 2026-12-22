// expprobe.js — a one-off, READ-ONLY check for the planned „ხარჯები“ (expenses) tab in Debts (Dec 2026).
// GET /api/dash/probe/expenses — reads the bank payments already stored in KV and a few Syrve answers.
// Nothing is written anywhere (no KV writes, no bank calls, nothing sent to Syrve but GET / OLAP reads).
//
// It answers:
//   1. how TBC describes a card purchase (BOG's card lines are known: last 4 digits + shop)
//   2. how to recognise transfers between our own accounts at TBC (BOG marks them)
//   3. what Syrve has for cash taken out of the terminal: cash-shift fields, the pay-ins / pay-outs of a
//      shift, the accounts (reasons), and the TRANSACTIONS types touching the cash accounts

import { loadBankSettings, loadPayments, loadBankData } from "./bank.js";
import { withSyrve, localDate } from "./dashboard.js";

const CARDISH = /ბარათ|card|pos\b|\*{3,}|mcc|ობიექტი|მერჩანტ|merchant|purchase|შესყიდვ|გადახდა -/i;
const addDays = (day, n) => new Date(Date.parse(day + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);
const cut = (v, n = 4000) => { const s = typeof v === "string" ? v : JSON.stringify(v); return s.length > n ? s.slice(0, n) + "…" : s; };

export async function probeExpenses(env) {
  const out = { at: new Date().toISOString() };

  // ── 1–2: stored bank rows [id, date, tetri, recipientKey, purpose(80), card?, account?] ──
  try {
    const settings = await loadBankSettings(env);
    const [rows, { recipients }] = await Promise.all([loadPayments(env, settings.historyFrom), loadBankData(env)]);
    const rec = (r) => recipients[r[3]] || [];
    const line = (r) => ({ id: r[0].split(":")[0], date: r[1], amount: r[2] / 100, to: rec(r)[0] || "", tin: rec(r)[1] || "", iban: rec(r)[2] || "", rk: r[3], purpose: r[4], account: r[6] || "" });
    const bog = rows.filter((r) => r[0].startsWith("bog:")), tbc = rows.filter((r) => r[0].startsWith("tbc:"));
    const ownRk = new Set(Object.entries(recipients).filter(([, v]) => v[4] === 1).map(([k]) => k));
    const ourTins = [...new Set(Object.entries(recipients).filter(([, v]) => v[4] === 1).map(([, v]) => v[1]).filter(Boolean))];
    const ourAccounts = [...new Set([...settings.bogAccounts, ...rows.map((r) => r[6]).filter(Boolean)])];
    const tbcOwn = tbc.filter((r) => ourTins.includes(rec(r)[1]) || ourAccounts.includes(String(rec(r)[2] || "").toUpperCase()));
    const freq = {};
    for (const r of tbc) { const k = String(r[4] || "").slice(0, 28); freq[k] = (freq[k] || 0) + 1; }
    out.bank = {
      total: rows.length, bog: bog.length, tbc: tbc.length,
      first: rows.reduce((m, r) => (!m || r[1] < m ? r[1] : m), ""), last: rows.reduce((m, r) => (r[1] > m ? r[1] : m), ""),
      bogAccounts: settings.bogAccounts, tbcAccounts: [...new Set(tbc.map((r) => r[6]).filter(Boolean))],
      bogCards: bog.filter((r) => r[5]).length, cardsLast4: [...new Set(rows.filter((r) => r[5]).map((r) => r[0].split(":")[0] + " ••" + r[5][0]))],
      bogOwn: bog.filter((r) => ownRk.has(r[3])).length, ourTins, ourAccounts,
      bogOwnSample: bog.filter((r) => ownRk.has(r[3])).slice(-5).map(line),
      tbcOwnGuess: tbcOwn.length, tbcOwnSample: tbcOwn.slice(-8).map(line),
      tbcCardLike: tbc.filter((r) => CARDISH.test(r[4] || "")).length,
      tbcCardSample: tbc.filter((r) => CARDISH.test(r[4] || "")).slice(-25).map(line),
      tbcNoPartner: tbc.filter((r) => !rec(r)[1] && !rec(r)[2]).length,
      tbcNoPartnerSample: tbc.filter((r) => !rec(r)[1] && !rec(r)[2]).slice(-20).map(line),
      tbcTopPurposes: Object.entries(freq).sort((a, b) => b[1] - a[1]).slice(0, 30),
    };
  } catch (e) { out.bankError = String(e.message || e).slice(0, 300); }

  // ── 3: Syrve cash ──
  const today = localDate(env), from = addDays(today, -10);
  try {
    out.syrve = await withSyrve(env, async (get, post) => {
      const s = {};
      try {
        const shifts = JSON.parse(await get("/v2/cashshifts/list", { openDateFrom: from, openDateTo: today, status: "ANY" }));
        s.shifts = shifts.length;
        s.shiftFields = Object.keys(shifts[0] || {});
        s.shiftSample = cut(shifts.slice(-2), 3000);
        s.payments = [];
        for (const sh of shifts.slice(-4)) {
          try {
            const p = JSON.parse(await get(`/v2/cashshifts/payments/list/${sh.id}`, { hideAccepted: "false" }));
            s.payments.push({ shift: sh.id, keys: Object.keys(p || {}), body: cut(p, 5000) });
          } catch (e) { s.payments.push({ shift: sh.id, error: String(e.message || e).slice(0, 200) }); }
        }
      } catch (e) { s.shiftError = String(e.message || e).slice(0, 300); }
      try {
        const acc = JSON.parse(await get("/v2/entities/list", { rootType: "Account" }));
        s.accounts = acc.filter((a) => !a.deleted).map((a) => [a.name, a.type || a.accountType || "", a.code || ""]).slice(0, 150);
        s.accountFields = Object.keys(acc[0] || {});
      } catch (e) { s.accountError = String(e.message || e).slice(0, 300); }
      try {
        const r = await post("/v2/reports/olap", {
          reportType: "TRANSACTIONS", buildSummary: false, groupByRowFields: ["TransactionType", "Account.Name"], aggregateFields: ["Sum.ResignedSum"],
          filters: { "DateTime.Typed": { filterType: "DateRange", periodType: "CUSTOM", from: addDays(today, -30), to: addDays(today, 1), includeLow: true, includeHigh: false } },
        });
        const rows = (r.data || []).filter((x) => !/^(SESSION_WRITEOFF|WRITEOFF|INVOICE|INCOMING_INVOICE)$/.test(x.TransactionType));
        s.txTypes = rows.map((x) => [x.TransactionType, x["Account.Name"], Math.round(Number(x["Sum.ResignedSum"]) * 100) / 100]).slice(0, 120);
      } catch (e) { s.txError = String(e.message || e).slice(0, 300); }
      return s;
    });
  } catch (e) { out.syrveError = String(e.message || e).slice(0, 300); }
  return out;
}
