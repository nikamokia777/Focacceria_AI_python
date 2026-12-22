// salaries.js — salaries seen in the bank, for the Employees tab and the fixed costs.
//
// A salary = an outgoing transfer (BOG or TBC, read by bank.js) to a person, with „ხელფას…“ in its comment.
// The same person can be stored twice: BOG gives the personal ID and writes the account as "GE…GEL", TBC gives only
// the account. So people are put together by personal ID and by the account number without the currency.
// Left out: card payments, our own accounts, bank fees, the treasury (salary taxes), companies (9-digit codes) and
// payments marked „არ არის ხარჯი“ in Debts → „ხარჯები“.
//
// GET /api/dash/salaries → { people: [{ name, pid, ibans: [..], first, last, tx: [[id, "YYYY-MM-DD", ₾, "BOG"|"TBC", comment]] }], bankFrom, syncAt }
//
// Only reads. Who is an employee, their role and fixed-cost line are typed data (dash:data:staff).

import { loadBankSettings, loadPayments, loadBankData, loadBankState } from "./bank.js";
import { bankRows, loadMarks } from "./expenses.js";

const SALARY = /ხელფას/;
export const cleanIban = (s) => String(s || "").replace(/\s+/g, "").toUpperCase().replace(/^(GE\d{2}[A-Z]{2}\d{16})[A-Z]{3}$/, "$1");

// rows: bankRows() of expenses.js → people, the last paid first; each person's transfers newest first
export function salaryPeople(rows) {
  const list = rows.filter((r) => r.kind === "transfer" && !r.off && SALARY.test(r.purpose) && (r.tin || r.iban)
    && !/^\d{9}$/.test(r.tin) && !/^GE\d{2}NB/i.test(r.iban)).map((r) => ({ ...r, iban: cleanIban(r.iban) }));
  const pidOf = new Map();
  for (const r of list) if (r.tin && r.iban) pidOf.set(r.iban, r.tin);
  const people = new Map();
  for (const r of list) {
    const pid = r.tin || pidOf.get(r.iban) || "", key = pid || r.iban;
    if (!people.has(key)) people.set(key, { name: "", pid, ibans: [], first: r.date, last: r.date, tx: [], named: false });
    const p = people.get(key);
    // the name that comes with the personal ID is the bank's official one
    if (r.to && (!p.name || (r.tin && !p.named))) { p.name = r.to; p.named = !!r.tin; }
    if (r.iban && !p.ibans.includes(r.iban)) p.ibans.push(r.iban);
    if (r.date < p.first) p.first = r.date;
    if (r.date > p.last) p.last = r.date;
    p.tx.push([r.id, r.date, r.amount, r.bank, r.purpose]);
  }
  return [...people.values()].map(({ named, ...p }) => ({ ...p, tx: p.tx.sort((a, b) => b[1].localeCompare(a[1])) }))
    .sort((a, b) => b.last.localeCompare(a.last) || a.name.localeCompare(b.name));
}

export async function buildSalaries(env) {
  const [settings, state, marks, { recipients }] = await Promise.all([loadBankSettings(env), loadBankState(env), loadMarks(env), loadBankData(env)]);
  const rows = await loadPayments(env, settings.historyFrom);
  const ours = new Set(settings.bogAccounts.map((x) => x.toUpperCase()));
  return { people: salaryPeople(bankRows(rows, recipients, ours, settings.historyFrom || "2015-01-01", "9999-12-31", marks)),
    bankFrom: settings.historyFrom, syncAt: state.lastSyncAt };
}
