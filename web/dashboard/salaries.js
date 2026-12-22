/* Salaries from the bank (salaries.js on the server) → employees and fixed-cost lines. Pure functions, window.Salaries.

   A month's salary = all „ხელფასი“ transfers made in that month (usually two: around the 12th and the 28th).
   An employee is linked to a fixed-cost line by employee.line = the category's id. A line with linked employees =
   their real salaries + the people typed into that line by name (e.g. somebody paid in cash). In such a line
     a typed amount without a name   is the old total of the whole line: not counted
     a typed person who is linked    (same ID, account or name) is already in the bank part: not counted twice
   The bank part of
     a finished month   what the bank paid in it
     the current month  per active employee the bigger of "paid so far" and "last month", marked as an estimate
                        while not all of it is paid; an inactive employee counts only with what was paid
   No bank salary in the month → the old typed total stays (else everything typed); but once the line has had a bank
   salary and has typed people, those people alone count. */
(() => {
  const cleanIban = s => String(s || "").replace(/\s+/g, "").toUpperCase().replace(/^(GE\d{2}[A-Z]{2}\d{16})[A-Z]{3}$/, "$1");
  const cleanPid = s => String(s || "").replace(/\s+/g, "");
  const r2 = x => Math.round(x * 100) / 100;
  const isSame = (e, p) => (!!p.pid && cleanPid(e.pid) === p.pid) || p.ibans.includes(cleanIban(e.iban));

  // who is who: { byEmp: { <employee id>: [tx] }, byLine: { <category id>: [employee] }, found: [person], ignored: [person] }
  // Each transfer belongs to one employee only (the first in the list), so a person typed twice isn't counted twice.
  function link(staff, people) {
    const emps = (staff && staff.employees) || [], skip = new Set((staff && staff.ignored) || []);
    const out = { byEmp: {}, byLine: {}, found: [], ignored: [] };
    for (const e of emps) {
      out.byEmp[e.id] = [];
      if (e.line) (out.byLine[e.line] = out.byLine[e.line] || []).push(e);
    }
    for (const p of people || []) {
      const e = emps.find(x => isSame(x, p));
      if (e) out.byEmp[e.id].push(...p.tx.filter(x => !e.from || x[1] >= e.from));
      else (ids(p).some(k => skip.has(k)) ? out.ignored : out.found).push(p);
    }
    for (const k of Object.keys(out.byEmp)) out.byEmp[k].sort((a, b) => b[1].localeCompare(a[1]));
    return out;
  }
  const ids = p => [p.pid, ...p.ibans].filter(Boolean);
  const inMonth = (tx, ym) => (tx || []).filter(x => x[1].slice(0, 7) === ym);
  const sum = tx => r2(tx.reduce((a, x) => a + x[2], 0));
  const prevMonth = ym => { const [y, m] = ym.split("-").map(Number); return m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, "0")}`; };

  // a typed provider of a line with linked employees: "old" (no name), "bank" (one of the employees) or "typed"
  const words = x => String(x || "").toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  function kindOf(p, emps) {
    const w = words(p.name);
    if (!w.length) return "old";
    const same = e => (!!cleanPid(p.pid) && cleanPid(p.pid) === cleanPid(e.pid)) || (!!cleanIban(p.iban) && cleanIban(p.iban) === cleanIban(e.iban))
      || w.every(x => words(e.name).includes(x));
    return emps.some(same) ? "bank" : "typed";
  }

  // a line's cost in a month; null when nobody is linked to it (then everything typed counts, as always)
  // → { auto, amount, paid, est, bank, typed, emps: [{ e, amount, paid }], kinds: [kind of each provider],
  //     counts: [is it in the amount] }
  function line(links, lineId, provs, ym, now) {
    const linked = (links && links.byLine[lineId]) || [];
    if (!linked.length) return null;
    const kinds = provs.map(p => kindOf(p, linked));
    const money = (list, f = () => true) => r2(list.filter(f).reduce((a, p) => a + (Number(p.amount) || 0), 0));
    const isPaid = p => !!(p.paid && p.paid[ym]);
    const emps = linked.map(e => {
      const tx = links.byEmp[e.id], paid = sum(inMonth(tx, ym));
      return { e, paid, amount: ym === now && e.active !== false ? Math.max(paid, sum(inMonth(tx, prevMonth(ym)))) : paid };
    });
    const bank = r2(emps.reduce((a, x) => a + x.amount, 0)), bankPaid = r2(emps.reduce((a, x) => a + x.paid, 0));
    const people = provs.filter((p, i) => kinds[i] === "typed"), typed = money(people);
    const first = linked.flatMap(e => links.byEmp[e.id].map(x => x[1].slice(0, 7))).sort()[0];
    if (!bank && !(typed && first && ym >= first)) {
      const old = provs.filter((p, i) => kinds[i] === "old" && Number(p.amount) > 0), use = old.length ? old : provs;
      return { auto: false, amount: money(use), paid: money(use, isPaid), est: false, bank: 0, typed: money(use), emps, kinds, counts: provs.map(p => use.includes(p)) };
    }
    return { auto: true, amount: r2(bank + typed), paid: r2(bankPaid + money(people, isPaid)), est: bank > bankPaid, bank, typed, emps, kinds, counts: kinds.map(k => k === "typed") };
  }

  // a new employee from a person in the bank; switched off when the last salary is over two months old
  function employee(p, id, today) {
    const age = (Date.parse(today + "T00:00:00Z") - Date.parse(p.last + "T00:00:00Z")) / 864e5;
    return { id, name: p.name, role: "", pay: "month", rate: 0, pid: p.pid, iban: p.ibans[0] || "", from: "", active: age <= 62, line: "" };
  }

  globalThis.Salaries = { link, line, kindOf, employee, ids, inMonth, sum, prevMonth, cleanIban };
})();
