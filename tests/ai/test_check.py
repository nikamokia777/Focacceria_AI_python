"""The check of numbers: another way of writing is fine, another number is not."""

import pytest

from app.ai.check import Known, wrong

DATA = Known('{"income": 33064.52, "profit": -2121.96, "margin_percent": 31.9, "cost": 13.85, "price": 24, "waybill": "0900000002", "date": "2026-11-22", "count": 0}',
             "2026-12 is unfinished: day 25 of 31", "2026-12-25")


@pytest.mark.parametrize("text", [
    "შემოსავალი 33 064.52 ₾", "33,064.52 GEL", "33\u00a0064,52 ₾", "33.064,52", "ზარალი −2 121.96 ₾", "მარჟა 31.9% და 31,9 %", "24.00 ₾", "ზედნადები 0900000002, 22.11.2026", "22 ნოემბერს",
    "2026 წლის 22 ნოემბერი", "November 22, 2026", "22.11", "2026-11-22", "დეკემბერი 2026", "2026 წლის დეკემბერი", "1. პირველი\n2. მეორე", "[1][2] 24 ₾ [1, 2]", "1 კგ ფასი 24 ₾", "31-დან 25-ე დღე", "0 გადახდა",
    "December 2026 (day 25 of 31)"])
def test_other_ways_of_writing_are_accepted(text):
    assert wrong(text, DATA) == []


@pytest.mark.parametrize("text,bad", [
    ("შემოსავალი 33 065 ₾", ["33 065"]), ("დაახლოებით 33 ათასი", ["33"]), ("მარჟა 32%", ["32"]), ("ფასი 24.5 ₾", ["24.5"]), ("23 ნოემბერს", ["23 ნოემბერს"]), ("22.11.2025", ["22.11.2025"]),
    ("2025 წლის დეკემბერი", ["2025 წლის დეკემბერი"]), ("3 მიზეზი", ["3"]), ("24 ₾, ანუ 7 ₾-ით მეტი", ["7"]), ("ზედნადები 0900000003", ["0900000003"]), ("1 350 ₾", ["1 350"]), ("22 ₾", ["22"]), ("11 ვალი", ["11"])])
def test_a_rounded_counted_or_made_up_number_is_found(text, bad):
    assert wrong(text, DATA) == bad


def test_a_deadline_of_a_law_is_a_day_of_every_year():
    rule = Known("ანგარიშგება წარედგინება არაუგვიანეს 1 ოქტომბრისა")
    assert wrong("1 ოქტომბრამდე", rule) == [] and wrong("October 1", rule) == []
    assert wrong("2 ოქტომბრამდე", rule) and wrong("2027 წლის 1 ოქტომბრამდე", rule)


def test_days_of_one_month_written_together():
    period = Known('{"from":"2026-12-01","to":"2026-12-25"}')
    assert wrong("1–25.12.2026 და 01-25.12.2026", period) == []
    assert wrong("2–25.12.2026", period) == ["2–25.12.2026"] and wrong("1–26.12.2026", period) and wrong("1–25.11.2026", period)
