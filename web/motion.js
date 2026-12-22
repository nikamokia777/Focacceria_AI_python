/* motion.js — how the pages move (Dashboard and PriceCheck).
   Motion.go(draw)  changes a tab: the old tab fades out, the new one in, and the tab marker slides.
   Between the pages (main, Dashboard, PriceCheck) the browser itself fades (theme.css: @view-transition),
   and the statistic that was clicked on the main page grows into the page it opens. */
(function () {
"use strict";
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const quiet = t => { if (t) for (const p of [t.ready, t.updateCallbackDone, t.finished]) p.catch(() => {}); };

function go(draw) {
  if (!document.startViewTransition || calm.matches || document.hidden) return draw();
  const t = document.startViewTransition(async () => {
    const p = draw();
    // wait for the new tab's data, but never hold the screen longer than a quarter of a second
    await Promise.race([Promise.resolve(p).catch(() => {}), new Promise(r => setTimeout(r, 260))]);
  });
  quiet(t);
}

// a statistic on the main page that leads to another page: it is the part that grows into that page
document.addEventListener("click", e => {
  const tile = e.target.closest(".tile[data-tab], .profit[data-tab]");
  if (tile && e.target.closest("a[href]")) tile.style.viewTransitionName = "hero";
}, true);
addEventListener("pageshow", () => document.querySelectorAll("[style*=hero]").forEach(el => { el.style.viewTransitionName = ""; }));
addEventListener("pagereveal", e => {
  quiet(e.viewTransition);
  if (!e.viewTransition) return;
  // the page that opens: its title panel takes the statistic's place, once it is drawn
  const head = document.querySelector("#view .section-head, .page-title");
  if (head) { head.style.viewTransitionName = "hero"; e.viewTransition.finished.finally(() => { head.style.viewTransitionName = ""; }); }
});
addEventListener("pageswap", e => quiet(e.viewTransition));

window.Motion = { go };
})();
