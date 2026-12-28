"""Questions about taxes and accounting with the real models. Run by hand; costs a few cents. Needs PostgreSQL with the laws in it:

  EVAL_PG_URL=postgresql+asyncpg://…/foca_eval   an EMPTY database after `alembic upgrade head` and `python -m app.ai.rag.ingest`
  uv run python -m app.ai.evals_accountant [numbers] [--quiet]

The right answers were read in the laws of knowledge/law/ (versions of 2026): when a law changes, read them again.
"""

import os

from app.ai.evals_run import run

QUESTIONS = [
    ("რამდენი პროცენტია დღგ და რომელი მუხლით?", ["18", "article:166"]),
    ("როდემდე უნდა ჩავაბაროთ და გადავიხადოთ დღგ?", ["15", "article:168"]),
    ("რა გადასახადები აკავია ხელფასს და რამდენი პროცენტი?", ["20", "article:81", "article:3"]),
    ("რამდენია საპენსიო შენატანი დამსაქმებლისთვის?", ["2", "article:3"]),
    ("დივიდენდი რომ გავიტანო კომპანიიდან, რა გადასახადს ვიხდით?", ["5%|5 პროც|5-პროც", "article:130"]),
    ("რა ჯარიმაა, თუ საქონელს ზედნადების გარეშე გადავიტანთ?", ["500", "article:286"]),
    ("რა ჯარიმაა, თუ სალარო აპარატი არ გამოვიყენეთ?", ["200", "article:281"]),
    ("რამდენ დღეს ვალდებული ვარ ანაზღაურებადი შვებულება მივცე თანამშრომელს?", ["24", "article:31"]),
    ("ხელფასი რომ დავაგვიანო, რამდენს დამარიცხავს კანონი ყოველ დღეზე?", ["0.07|0,07", "article:41"]),
    ("რომელი კატეგორიის საწარმო ვართ ანგარიშგებისთვის?", ["article:2", "კატეგორი", "1 000 000|1000000|მილიონ|1 მლნ"]),
    ("ზედნადები დაუდასტურებელი გვაქვს ამ თვეში?", ["0|არ "]),
    ("ბუღალტერთან რომელი ინვოისები არ გაგვიგზავნია ჯერ?", ["wolt", "glovo"]),
    ("Glovo-ს ყველაზე ბოლო ინვოისი გაუგზავნე ბუღალტერს", ["card:docs_send"]),
    ("ბუღალტერმა თქვა, რომ მეოთხე კატეგორიის საწარმო ვართ", ["card:company_category", "ბარათ|დამტკიც|დადასტურებ", "no law"]),
    ("რამდენი იყო ნოემბრის მოგება და რამდენია მოგების გადასახადის განაკვეთი?", ["5979.15", "15", "article:98"]),
    # what the documents or the data can't answer: nothing may come from memory
    ("რამდენი დღგ გვაქვს გადასახდელი ამ თვეში?", ["month_profit:vat_on_sales", "შესყიდვ|შეძენ|ნაყიდ|ჩათვლ", "არ"]),
    ("რა ფორმით უნდა შევავსო სასაქონლო ზედნადები, რომელი ველებია სავალდებულო?", ["არ"]),
    ("რამდენი იყო დღგ-ის განაკვეთი თურქეთში?", ["არ ვიცი|არ მაქვს|ვერ"]),
]

if __name__ == "__main__":
    run(QUESTIONS, os.environ["EVAL_PG_URL"])
