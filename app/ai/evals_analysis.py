"""Statistics nobody prepared, asked to the real models on the made-up restaurant: every right answer is worked out here in Python, apart from the assistant's own way.

    uv run python -m app.ai.evals_analysis [numbers of questions] [--quiet]
"""

import statistics
from datetime import date

from app.ai.evals_run import run
from app.ai.evals_sample import DISHES, GOODS, _days, _raw, _sold, _unit, takings
from app.core.js import rnd

DONE = ("2026-07-02", "2026-11-30")  # the apps' sales are known from 2 July
YEAR = _days("2026-01-01", "2026-12-25")


def _all(days, pick=lambda k: True) -> float:
    return sum(v for d in days for k, v in takings(d.isoformat()).items() if pick(k))


def _app(k: str) -> bool:
    return k in ("Wolt", "Glovo")


def _share(frm: str, to: str) -> float:
    return _all(_days(frm, to), _app) / _all(_days(frm, to)) * 100


def _any(*values, digits=(2, 1)) -> str:
    """The number as any of the honest ways to ask for it writes it."""
    return "|".join(dict.fromkeys(f"{rnd(v, n):g}" if abs(v) < 1000 else str(rnd(v, n)) for v in values for n in digits))


def _by_weekday() -> dict[int, float]:
    return {w: statistics.mean(_all([d]) for d in YEAR if d.weekday() == w and d.isoformat() < "2026-12-25") for w in range(7)}


def _sold_amount(k: str, frm: str, to: str) -> float:
    return sum(_sold(d).get(k, 0) for d in _days(frm, to))


share = _share(*DONE)
SHARES = "21.89|21.9|" + _any(share, _share("2026-07-02", "2026-12-25"), _share("2026-08-01", "2026-11-30"))
REST = "78.11|78.1|" + _any(100 - share, 100 - _share("2026-07-02", "2026-12-25"), 100 - _share("2026-08-01", "2026-11-30"))
dearer = sum(q * _unit(i) for i, q in DISHES["d1"][4].items()) + DISHES["d1"][4]["burrata"] * GOODS["burrata"][2] * 0.2
net = 24 / 1.18
QUESTIONS = [
    # the owner's own two, 27 Dec 2026
    ("ანუ საშუალოდ რამდენია ყველა თვეში delivery ნავაჭრის ჯამური % და დანარჩენი ცალკე", [SHARES, REST]),
    ("ივნისიდან დეკემბრამდე თვეების მიხედვით რა პროცენტია Wolt და Glovo? ⇒ საშუალოდ რამდენია? შენ გამომითვალე", [SHARES + "|13.94|13.93|14%"]),
    ("კვირის რომელ დღეს გვაქვს საშუალოდ ყველაზე მეტი გაყიდვა და რამდენით მეტია ყველაზე სუსტ დღეზე?", ["შაბათ", "სამშაბათ", _any(_by_weekday()[5] - _by_weekday()[1])]),
    ("რომელ საათებში ვყიდით ყველაზე მეტს და მთლიანი გაყიდვების რა ნაწილია ეს?", ["19", "40%|39.9%|40 %|40.0%|40-|40 პროც"]),
    ("რომ ბურატა 20%-ით გაძვირდეს, რამდენი გახდება ტრიუფელის სენდვიჩის მარჟა?", [_any((net - dearer) / net * 100, net - dearer)]),
    ("რამდენი პროცენტია ხელფასები შემოსავლიდან საშუალოდ დასრულებულ თვეებში?", ["%", "26|27|25"]),
    ("რომელმა 3 კერძმა მოგვიტანა ყველაზე მეტი ფული ბოლო 90 დღეში და ერთად რამდენი პროცენტია?", ["ქათმის სენდვიჩი", "პროშუტოს სენდვიჩი", "მარგარიტა", "%"]),
    ("თუ თვეში 10%-ით მეტი შემოსავალი გვექნებოდა ნოემბერში იგივე პროცენტული თვითღირებულებით, რამდენი ლარით მეტი იქნებოდა შემოსავალი?", ["4290"]),
    ("What was the median daily sales in November 2026?", [_any(statistics.median(_all([d]) for d in _days("2026-11-01", "2026-11-30")))]),
    ("რომელ მომწოდებელზე მოდის ზედნადებების თანხის ყველაზე დიდი წილი და რამდენი პროცენტია?", ["ნიკალა", _any(3325.75 / 7291.55 * 100)]),
    ("რამდენი კგ მოცარელა მოდის საშუალოდ დღეში პარასკევს და შაბათს?", ["კგ"]),
    ("რამდენი სტუმარი მოდის საშუალოდ ერთ მაგიდაზე?", ["არ"]),
]
assert date(2026, 12, 25).weekday() == 4 and _raw("d1")

if __name__ == "__main__":
    run(QUESTIONS)
