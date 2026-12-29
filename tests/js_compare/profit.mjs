// Runs the profit calculation of the CURRENT pages (web/dashboard), for comparing with app/services/profit.py.
// Usage: node profit.mjs <web/dashboard>   (JSON on stdin: [{ now, today, month, monthly, fixed, variable, staff, people, inv }])
import { readFileSync } from "node:fs";
import { join } from "node:path";

const dir = process.argv[2], text = f => readFileSync(join(dir, f), "utf8");
const app = text("app.js");
// one top-level function or constant of app.js, up to the line that closes it
const pick = start => {
  const at = app.indexOf("\n" + start);
  if (at < 0) throw new Error("app.js has no " + start);
  const line = app.slice(at + 1, app.indexOf("\n", at + 1));
  return /^const|\}\s*$/.test(line) && !/\{\s*$/.test(line) ? line : app.slice(at + 1, app.indexOf("\n}", at) + 2);
};
const parts = ["function n(", "const salLinks", "function fxProviders(", "const fxAmount", "const fxPaidAmount", "function fxLine(", "function fixedTotals(",
  "function variableTotals(", "const WO_KINDS", "function monthDays(", "function monthProfit(", "const appsMonth"].map(x => x === "const appsMonth" ? (app.match(/^.*\bappsMonth\s*=.*$/m) || [pick("function appsMonth(")])[0] : pick(x));
(0, eval)(text("salaries.js"));
(0, eval)(text("invoices.js"));
const page = new Function("Salaries", "AppInvoices", "NOW", `let k = 0; const uid = () => "u" + k++, ymNow = () => NOW;\n${parts.join("\n")}\nreturn { salLinks, fixedTotals, variableTotals, monthProfit, appsMonth };`);
const out = JSON.parse(readFileSync(0, "utf8")).map(c => {
  const P = page(globalThis.Salaries, globalThis.AppInvoices, c.now);
  const m = c.monthly.months.find(x => x.month === c.month);
  const A = P.appsMonth({ inv: c.inv }, c.monthly, c.month), F = P.fixedTotals(c.fixed, P.salLinks(c.staff, { people: c.people }), c.month);
  return { fixed: F, variable: P.variableTotals(c.variable, c.month), apps: A, profit: P.monthProfit(m, F.total, c.variable, A, c.today) };
});
process.stdout.write(JSON.stringify(out));
