// invoices.js — reads the numbers in the Wolt / Glovo / Bolt invoices (PDF text) and their order lists.
// Pure functions: app.js loads the files and gives the text here; the numbers are then kept by the server (apps.js).
//
// A read invoice (amounts in ₾, deductions positive, VAT included):
//   { src, no, from, to, due, gross, promo, net, adds, lines: [{ k, label, amt, vat }], cash, carry, payout, days }
//   gross  sales at menu price           promo  our own discounts            net = gross − promo (what Syrve has)
//   adds   Wolt's later additions to orders (Syrve sometimes has them already)
//   lines  every deduction; k = takeaway | delivery | plus | adds | commission | ads | campfee | credits | refund |
//          platform | share (negative: the app's own part of a campaign) | other (label kept as it is printed)
//   cash   paid to us in cash already    carry  an older debt settled here (both lower the transfer, not the profit)
//   always: net + adds − Σ lines − cash − carry = payout   (checked by the server)
//   days   { "YYYY-MM-DD": net } for Bolt, whose weeks can cross a month
(function (root) {
  "use strict";
  const VERSION = 1;
  const r2 = x => Math.round((x + Number.EPSILON) * 100) / 100;
  const sum = (a, f) => r2(a.reduce((s, x) => s + f(x), 0));
  const iso = (d, m, y) => `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;

  // pdf.js text items of one page → rows, each a list of strings from left to right
  function rowsOf(items) {
    // Glovo's font prints its spaces as characters outside the alphabet (control, zero-width, private)
    const clean = t => String(t || "").replace(/[\u0000-\u001f\u007f-\u00a0\u00ad\u200b-\u200f\u2028-\u202f\ue000-\uf8ff\ufeff\ufffd]/g, " ").trim();
    const list = items.map(i => ({ x: i.transform[4], y: i.transform[5], s: clean(i.str) })).filter(i => i.s).sort((a, b) => b.y - a.y);
    const rows = [];
    for (const it of list) {
      const last = rows[rows.length - 1];
      if (last && Math.abs(last.y - it.y) <= 2.5) last.items.push(it);
      else rows.push({ y: it.y, items: [it] });
    }
    return rows.map(r => r.items.sort((a, b) => a.x - b.x).map(i => i.s));
  }

  // Glovo's PDF maps Georgian letters to other code points, each font shifted by a constant. The shift is found
  // by words every invoice has (the gaps between a word's letters stay the same), then undone. The bold headings
  // have their own shift and stay unreadable: the labels of the amounts are in the regular font, found most often.
  function unshift(rows) {
    const text = rows.flat().join("\n"), shifts = new Map();
    for (const word of ["მომსახურება", "ინვოისი"]) {
      const w = [...word].map(c => c.charCodeAt(0));
      for (let i = 0; i + w.length <= text.length; i++) {
        const off = w[0] - text.charCodeAt(i);
        if (w.every((c, k) => c - text.charCodeAt(i + k) === off)) shifts.set(off, (shifts.get(off) || 0) + 1);
      }
    }
    if (!shifts.size) return rows;
    const off = [...shifts].sort((a, b) => b[1] - a[1])[0][0];
    if (!off) return rows;
    return rows.map(r => r.map(s => [...s].map(c => { const x = c.charCodeAt(0) + off; return c.charCodeAt(0) > 0x24f && x >= 0x10d0 && x <= 0x10f0 ? String.fromCharCode(x) : c; }).join("")));
  }

  const flat = row => row.join("").replace(/\s+/g, "");
  const letters = s => s.replace(/[\d.,%()\-–—:+\s]/g, "");
  // "8 ¦ 123,80" → 8123.80 (a space or a new text piece separates thousands)
  const commaNums = s => (s.match(/-?\d{1,3}(?:[\s\u00a0¦]+\d{3})*,\d{2}(?!\d)/g) || []).map(x => Number(x.replace(/[\s\u00a0¦]/g, "").replace(",", ".")));
  const dotNums = s => (s.match(/-?\d[\d,]*\.\d{2,4}(?!\d)/g) || []).map(x => r2(Number(x.replace(/,/g, ""))));
  const last = a => a[a.length - 1];

  function readWolt(files) {
    const rec = { src: "wolt", no: "", from: "", to: "", due: "", gross: 0, promo: 0, net: null, adds: 0, lines: [], cash: 0, carry: 0, payout: null };
    let invoiceTotal = null, deducted = null;
    for (const rows of files) {
      const all = rows.map(flat);
      const text = all.join("\n");
      if (/გაყიდვებისრეპორტი/.test(text)) continue; // the order list, read only when asked
      const per = text.match(/შუალედი(\d\d)\.(\d\d)\.(\d{4})-(\d\d)\.(\d\d)\.(\d{4})/);
      if (per) { rec.from = iso(per[1], per[2], per[3]); rec.to = iso(per[4], per[5], per[6]); }
      rec.no = text.match(/GEO\/\d+\/\d+\/\d+\/\d+/)?.[0] || rec.no;
      if (/ჩასარიცხითანხა/.test(text)) {                       // the payout report
        rows.forEach((row, i) => {
          const l = all[i], v = last(commaNums(row.join("¦")));
          if (v === undefined) return;
          if (/^სულგაყიდული/.test(l)) rec.gross += v;
          else if (/ფასდაკლებული/.test(l)) rec.promo -= v;
          else if (/^ჯამურიგაყიდული/.test(l)) rec.net = v;
          else if (/დამატებები/.test(l)) rec.adds += v;
          else if (/^ჩამოჭრა/.test(l)) rec.lines.push({ k: "refund", label: "", amt: -v, vat: 0 });
          else if (/ინვოისიმეწარმე/.test(l)) deducted = -v;
          else if (/^ჩასარიცხითანხა/.test(l)) rec.payout = v;
        });
      } else {                                                   // the invoice
        let above = "";
        rows.forEach((row, i) => {
          const s = row.join("¦"), at = s.lastIndexOf("%"), nums = at < 0 ? [] : commaNums(s.slice(at));
          if (/ინვოისისთანხა/.test(all[i])) invoiceTotal = last(commaNums(s));
          if (nums.length === 2) {
            const own = letters(all[i]) ? all[i] : above;        // a long label stands around its amounts
            const label = own.replace(/-?[\d\s]*,\d{2}/g, "").replace(/(\d{1,2}\.\d{2})?%.*$/, m => (/\(/.test(m) ? m.replace(/[\d.%]/g, "") : ""));
            const k = /additions/i.test(own) ? "adds" : /takeaway/i.test(own) ? "takeaway" : /wolt\+/i.test(own) ? "plus"
              : /delivery|მიტანისსაკომისიო/i.test(own) ? "delivery" : /campaign/i.test(own) ? "ads" : /კრედიტ/.test(own) ? "credits"
              : /დაგვიანება|არასწორი/.test(own) ? "refund" : "other";
            rec.lines.push({ k, label: k === "other" ? label.slice(0, 80) : "", amt: nums[1], vat: nums[0] });
          }
          above = letters(all[i]) && !nums.length ? all[i] : "";
        });
      }
    }
    if (rec.net === null || rec.payout === null || invoiceTotal === null) throw new Error("wolt: the payout report or the invoice is missing");
    if (deducted !== null && Math.abs(deducted - invoiceTotal) > 0.02) throw new Error("wolt: the two files are of different invoices");
    return rec;
  }

  function readGlovo(files) {
    const rows = unshift(files[0]), all = rows.map(flat), text = all.join("\n");
    const rec = { src: "glovo", no: text.match(/GE-[A-Z]+\d+/)?.[0] || "", from: "", to: "", due: "", gross: 0, promo: 0, net: null, adds: 0, lines: [], cash: 0, carry: 0, payout: null };
    const D = [...rows.map(r => r.join(" ")).join("\n").matchAll(/(\d{1,2})\/(\d{1,2})\/(\d{4})/g)].map(m => ({ at: m.index, day: iso(m[2], m[1], m[3]) }));
    const per = text.match(/(\d{1,2})\/(\d{1,2})\/(\d{4})&(\d{1,2})\/(\d{1,2})\/(\d{4})/);
    if (per) { rec.from = iso(per[2], per[1], per[3]); rec.to = iso(per[5], per[4], per[6]); }
    rec.due = D.map(x => x.day).sort().pop() || "";              // the day of the transfer
    if (!rec.from && D.length) { rec.from = rec.to = D.map(x => x.day).sort()[0]; rec.corr = true; } // a correction: no period, only its date
    let above = "", service = null;
    for (let i = 0; i < rows.length; i++) {
      const l = all[i], s = rows[i].join(" "), nums = dotNums(s);
      const gel = s.match(/(-?\d[\d,]*(?:\.\d+)?)\s*GEL/);       // whole amounts come without decimals: "99 GEL"
      const v = gel ? r2(Number(gel[1].replace(/,/g, ""))) : undefined;
      if (/18%/.test(l) && nums.length === 3) {                  // a service: excl. VAT, VAT, total
        const own = letters(l.replace(/GEL/g, "")) ? l : above;
        const k = /%[\d.,]+18%/.test(l) || /^\d{9,}/.test(l) ? "commission" : /Prime/i.test(own + above) ? "plus"
          : /მარკეტინგ|ფლეშ/.test(own) ? "ads" : /პლატფორმა|აქტივაცი/.test(own) ? "platform" : "other";
        rec.lines.push({ k, label: k === "other" ? own.replace(/[\d.,%]+/g, " ").trim().slice(0, 80) : "", amt: nums[2], vat: nums[1] });
      } else if (/^გლოვოსჯამურიმომსახურება/.test(l) && nums.length) service = last(nums);
      else if (v !== undefined) {
        if (/^პროდუქციისღირებულება/.test(l)) rec.gross = v;
        else if (/^პარტნიორისფასდაკლება/.test(l) || /^ფლეშშეთავაზებისაქციის/.test(l)) rec.promo += Math.abs(v);
        else if (/^პარტნიორისრეალიზაციის/.test(l)) rec.net = v;
        else if (/^გადასახ/.test(l)) rec.payout = v;
        else if (/ნაღდი/.test(l)) rec.cash += -v;
        else if (/წინაპერიოდის/.test(l)) rec.carry += -v;
        else if (/^ინციდენტის|^კომპენსაცია|საურავი/.test(l)) { if (v) rec.lines.push({ k: "refund", label: "", amt: -v, vat: 0 }); }
      }
      above = letters(l) && !nums.length ? l : "";
    }
    if (rec.net === null || rec.payout === null) throw new Error("glovo: the amounts were not found");
    if (service !== null && !rec.lines.some(l => l.vat) && service) rec.lines.push({ k: "commission", label: "", amt: service, vat: 0 });
    return rec;
  }

  function readBolt(files) {
    for (const rows of files) {
      const all = rows.map(flat), text = all.join("\n");
      if (!/ყოველკვირეულიშემოსავალი/.test(text)) continue;      // the other PDF is only the fee invoice
      const rec = { src: "bolt", no: "", from: "", to: "", due: "", gross: 0, promo: 0, net: null, adds: 0, lines: [], cash: 0, carry: 0, payout: null, days: {} };
      const per = text.match(/პერიოდი:(\d\d)\.(\d\d)\.(\d{4})-(\d\d)\.(\d\d)\.(\d{4})/);
      if (per) { rec.from = iso(per[1], per[2], per[3]); rec.to = iso(per[4], per[5], per[6]); }
      let fees = 0, plus = 0, start = all.findIndex(l => /^ყოველკვირეულადშეჯამება/.test(l));
      rows.forEach((row, i) => {
        const l = all[i], v = last(dotNums(row.join(" ")));
        const day = l.match(/^(\d\d)\.(\d\d)\.(\d{4})ჯამი/);
        if (i < start) { if (day && v) rec.days[iso(day[1], day[2], day[3])] = v; return; }
        if (v === undefined) return;
        if (/^სულგაყიდვები/.test(l)) rec.net = rec.gross = v;
        else if (/^ყოველკვირეულიშემოსავალი/.test(l)) rec.payout = v;
        else if (/^ყოველკვირეულისააგენტოს/.test(l)) fees = -v;
        else if (/^BoltPlus/i.test(l)) plus = -v;
        else if (/^მოიცავს/.test(l)) return;                     // a part of the fees above
        else if (v) {
          const k = /დაბრუნების/.test(l) ? "refund" : /მარკეტინგის/.test(l) ? "ads" : /გამოქვითვაკამპანიებისთვის/.test(l) ? "share" : /კამპანიისგადასახადი/.test(l) ? "campfee" : "other";
          rec.lines.push({ k, label: k === "other" ? l.replace(/-?[\d.,]+$/, "").slice(0, 80) : "", amt: -v, vat: 0 });
        }
      });
      if (rec.net === null || rec.payout === null) throw new Error("bolt: the weekly totals were not found");
      if (fees - plus) rec.lines.unshift({ k: "commission", label: "", amt: r2(fees - plus), vat: 0 });
      if (plus) rec.lines.splice(1, 0, { k: "plus", label: "", amt: plus, vat: 0 });
      return rec;
    }
    throw new Error("bolt: no weekly report among the files");
  }

  // files: for each PDF its rows (rowsOf of every page, joined)
  function read(src, files) {
    const rec = (src === "wolt" ? readWolt : src === "glovo" ? readGlovo : readBolt)(files);
    const by = new Map(); // equal kinds together (two ad campaigns → one line)
    for (const l of rec.lines) {
      const key = l.k + "|" + l.label, x = by.get(key);
      if (x) { x.amt = r2(x.amt + l.amt); x.vat = r2(x.vat + l.vat); } else by.set(key, { ...l, amt: r2(l.amt), vat: r2(l.vat) });
    }
    rec.lines = [...by.values()].filter(l => l.amt || l.vat);
    for (const f of ["gross", "promo", "net", "adds", "cash", "carry", "payout"]) rec[f] = r2(rec[f]);
    return rec;
  }
  const gap = r => r2(r.net + r.adds - sum(r.lines, l => l.amt) - r.cash - r.carry - r.payout);

  // ── the orders of an invoice (only when an invoice doesn't match Syrve) → [{ day, time, id, sum }] ──
  function ordersWolt(files) {
    const out = [];
    for (const rows of files) for (const row of rows) {
      const s = row.join("¦"), d = s.match(/(\d\d)\.(\d\d)\.(\d{4})[¦:\s]+(\d\d)[¦:\s]+(\d\d)[¦:\s]+(\d\d)[¦:\s]/), nums = commaNums(s);
      if (!d || nums.length < 2) continue;
      // (the first order of a page stands on the same line as the table's heading)
      // the price is printed twice (price, price without 0 % VAT): a digit of the order id before it can't slip in
      out.push({ day: iso(d[1], d[2], d[3]), time: `${d[4]}:${d[5]}`, id: "", sum: nums[1] });
    }
    return out;
  }
  function ordersGlovo(sheetRows) {
    return sheetRows.map(r => {
      const d = String(r[1] || "").match(/^(\d\d)-(\d\d)-(\d{4}) (\d\d:\d\d)/);
      return d ? { day: iso(d[1], d[2], d[3]), time: d[4], id: String(r[0] || ""), sum: r2((Number(r[4]) || 0) - (Number(r[10]) || 0)) } : null;
    }).filter(Boolean);
  }
  function ordersBolt(files) {
    const out = [];
    for (const rows of files) for (const row of rows) {
      const s = row.join(" "), d = s.match(/^\d+ (\d\d)\.(\d\d)\.(\d{4}) (\d\d:\d\d) (\S+)/), v = last(dotNums(s));
      if (d && v !== undefined) out.push({ day: iso(d[1], d[2], d[3]), time: d[4], id: d[5], sum: v });
    }
    return out;
  }
  // which orders have no pair: the same day and amount (nearest time first), then the same day within 45 minutes
  // with another amount → { onlyInvoice, onlySyrve, changed: [{ a, b }] }
  function compareOrders(inv, syrve) {
    const mins = o => { const m = String(o.time || "").match(/^(\d\d):(\d\d)/); return m ? m[1] * 60 + +m[2] : null; };
    const dist = (a, b) => { const x = mins(a), y = mins(b); return x === null || y === null ? 1e4 : Math.abs(x - y); };
    const A = inv.slice(), B = syrve.slice(), changed = [];
    const pair = (ok, done) => {
      const all = [];
      A.forEach(a => B.forEach(b => { if (a.day === b.day && ok(a, b)) all.push([dist(a, b), a, b]); }));
      all.sort((x, y) => x[0] - y[0]);
      for (const [, a, b] of all) {
        if (!A.includes(a) || !B.includes(b)) continue;
        A.splice(A.indexOf(a), 1); B.splice(B.indexOf(b), 1);
        if (done) done(a, b);
      }
    };
    pair((a, b) => Math.abs(a.sum - b.sum) < 0.015);
    pair((a, b) => dist(a, b) <= 45, (a, b) => changed.push({ a, b }));
    return { onlyInvoice: A, onlySyrve: B, changed };
  }

  // ── what a month costs ──────────────────────────────────────────────────────
  // inv: the kept records (apps.js), daily: Syrve's sales per day { wolt: { day: sum }, … }
  const APPS = ["wolt", "glovo", "bolt"];
  const shift = (day, n) => new Date(Date.parse(day + "T00:00:00Z") + n * 864e5).toISOString().slice(0, 10);
  const sold = (daily, src, from, to) => {
    let s = 0;
    for (const [d, v] of Object.entries(daily?.[src] || {})) if (d >= from && d <= to) s += v;
    return r2(s);
  };
  // the first day Syrve has this app's sales (the integration started in July 2026; before it they aren't in the income)
  const firstDay = (daily, src) => Object.entries(daily?.[src] || {}).filter(([, v]) => v).map(([d]) => d).sort()[0] || "";
  // one invoice against Syrve and the bank. bank = { on, readTo, seen } from the server
  //   sales: ok | bad | na      money: ok | none (nothing to pay) | wait | reading (the bank isn't read that far) | late | na (this app's transfers were never seen)
  //   state: good | bad | wait | part (the money came, but Syrve didn't have these sales yet)
  // Days after the due day Glovo prints (20 days after the period), for the others after the period's end.
  // Really they pay sooner: Wolt in 1–3 days, Bolt the next day, Glovo in about a week (bank, May–June 2026).
  const LATE = { wolt: 10, glovo: 3, bolt: 10 };
  function check(i, daily, bank, today) {
    const first = firstDay(daily, i.src);
    const c = { syrve: null, diff: 0, addsIn: false, sales: "na", money: "na" };
    if (!i.corr && first && i.from >= first) {
      c.syrve = sold(daily, i.src, i.from, i.to);
      const plain = r2(i.net - c.syrve), withAdds = r2(i.net + i.adds - c.syrve);
      c.addsIn = !!i.adds && Math.abs(withAdds) < Math.abs(plain); // Wolt's later additions: already in Syrve?
      c.diff = c.addsIn ? withAdds : plain;
      c.sales = Math.abs(c.diff) < 1 ? "ok" : "bad";
    }
    if (i.payout <= 0) c.money = "none";
    else if (i.bank) c.money = "ok";
    else if (bank?.on && bank.seen?.[i.src]) {
      const due = shift(i.due || i.to, LATE[i.src]);
      const read = bank.readTo || "";
      c.money = today > due && read > due ? "late" : read < shift(today, -6) && read < due ? "reading" : "wait";
    }
    c.state = c.sales === "bad" || c.money === "late" ? "bad" : (c.money === "ok" || c.money === "none") && (c.sales === "ok" || i.corr) ? "good"
      : (c.money === "ok" || c.money === "none") && c.sales === "na" ? "part" : "wait";
    return c;
  }
  // the first month whose invoices we have from its first day
  function firstMonth(inv) {
    const from = inv.map(i => i.from).sort()[0];
    return !from ? "" : from.endsWith("-01") ? from.slice(0, 7) : shift(from.slice(0, 7) + "-28", 5).slice(0, 7);
  }
  // → null for a month before the invoices, else { apps: { wolt: {...}, glovo, bolt }, total: {...} } with, for each:
  //   sales (Syrve, the whole month), gross, promo, net, lines, vat, billed (deducted by invoices), payout, cash,
  //   estSales / estDays / rate / est (days without an invoice × the app's average), cost = billed − outside + est
  //   outside: deductions for sales that aren't in Syrve (before the integration). Their sales aren't in the income,
  //   so they must not lower the profit either.
  // An invoice that crosses months (Bolt's weeks) is divided by its daily sales.
  function month(inv, daily, ym) {
    const start = firstMonth(inv);
    if (!start || ym < start) return null;
    const a = ym + "-01", z = shift(shift(ym + "-28", 5).slice(0, 8) + "01", -1);
    const costOf = i => r2(sum(i.lines, l => l.amt) - (check(i, daily).addsIn ? 0 : i.adds));
    const out = {};
    for (const src of APPS) {
      const list = inv.filter(i => i.src === src);
      const o = { src, sales: sold(daily, src, a, z), gross: 0, promo: 0, net: 0, adds: 0, vat: 0, billed: 0, payout: 0, cash: 0, carry: 0, lines: [], ids: [], estSales: 0, estDays: 0, est: 0, rate: 0, outside: 0, cost: 0 };
      const first = firstDay(daily, src);
      for (const i of list) {
        if (i.to < a || i.from > z) continue;
        let part = 1;
        if (i.from < a || i.to > z) {
          const by = i.days && Object.keys(i.days).length ? { [src]: i.days } : daily;
          const all = sold(by, src, i.from, i.to), here = sold(by, src, i.from > a ? i.from : a, i.to < z ? i.to : z);
          const len = (x, y) => (Date.parse(y) - Date.parse(x)) / 864e5 + 1;
          part = all > 0 ? here / all : len(i.from > a ? i.from : a, i.to < z ? i.to : z) / len(i.from, i.to);
        }
        if (!part) continue;
        o.ids.push(i.id);
        for (const f of ["gross", "promo", "net", "payout", "cash", "carry"]) o[f] += i[f] * part;
        if (!check(i, daily).addsIn) o.adds += i.adds * part;
        o.billed += costOf(i) * part;
        if (!first || i.to < first) o.outside += costOf(i) * part;
        else if (i.from < first) o.outside += costOf(i) * part * Math.max(0, 1 - sold(daily, src, i.from > a ? i.from : a, i.to < z ? i.to : z) / (i.net * part || 1));
        for (const l of i.lines) {
          const x = o.lines.find(y => y.k === l.k && (y.label || "") === (l.label || ""));
          if (x) { x.amt += l.amt * part; x.vat += l.vat * part; } else o.lines.push({ k: l.k, label: l.label || "", amt: l.amt * part, vat: l.vat * part });
          o.vat += l.vat * part;
        }
      }
      const open = Object.entries(daily?.[src] || {}).filter(([d, v]) => v && d >= a && d <= z && !list.some(i => !i.corr && d >= i.from && d <= i.to));
      o.estDays = open.length;
      o.estSales = r2(open.reduce((s, [, v]) => s + v, 0));
      // the app's average: invoices of this month and the 31 days before it, else the four nearest ones
      const real = list.filter(i => !i.corr && i.net > 0);
      let ref = real.filter(i => i.to >= shift(a, -31) && i.from <= z);
      if (!ref.length) ref = real.slice().sort((x, y) => Math.abs(Date.parse(x.from) - Date.parse(a)) - Math.abs(Date.parse(y.from) - Date.parse(a))).slice(0, 4);
      const net = sum(ref, i => i.net);
      o.rate = net ? sum(ref, costOf) / net : 0;
      o.est = r2(o.estSales * o.rate);
      for (const f of ["gross", "promo", "net", "adds", "vat", "billed", "payout", "cash", "carry", "outside"]) o[f] = r2(o[f]);
      for (const l of o.lines) { l.amt = r2(l.amt); l.vat = r2(l.vat); }
      o.cost = r2(o.billed - o.outside + o.est);
      out[src] = o;
    }
    const total = { lines: [] };
    for (const f of ["sales", "gross", "promo", "net", "adds", "vat", "billed", "payout", "cash", "carry", "estSales", "est", "outside", "cost"]) total[f] = sum(APPS, s => out[s][f]);
    for (const s of APPS) for (const l of out[s].lines) {
      const x = total.lines.find(y => y.k === l.k && y.label === l.label);
      if (x) x.amt = r2(x.amt + l.amt); else total.lines.push({ ...l });
    }
    return { apps: out, total };
  }

  root.AppInvoices = { VERSION, rowsOf, unshift, read, gap, ordersWolt, ordersGlovo, ordersBolt, compareOrders, check, month, firstMonth };
})(typeof window !== "undefined" ? window : globalThis);
