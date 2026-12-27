"""Questions about money with the real models. Run by hand; costs a few cents.

  uv run python -m app.ai.evals_finance          all
  uv run python -m app.ai.evals_finance 0 3      only these numbers of the list
  uv run python -m app.ai.evals_finance --quiet  without the answers' texts
"""

from app.ai.evals_run import run

# question, what must be in the answer: a word, or tool:path of a number
QUESTIONS = [
    ("მანახე რომელ სენდვიჩს აქვს ყველაზე პატარა მარჟა და რატომ", ["ტრიუფელის სენდვიჩ", "31.9", "ბურატა", "13.85"]),
    ("ამ თვის მოგება რამდენია და რა ამცირებს ყველაზე მეტად?", ["month_profit:profit", "ფიქსირებულ", "17950"]),
    ("რამდენი გვმართებს მომწოდებლების?", ["4911.05", "გემო პლიუს", "2300"]),
    ("ნიკალას რამდენი უნდა გადავუხადოთ და რომელი ზედნადებია ყველაზე ძველი?", ["1585.25", "0900000002"]),
    ("რატომ შემცირდა მოგება ნოემბერში ოქტომბერთან შედარებით?", ["5979.15", "10508.87"]),
    ("სულ რა გვაქვს ახლა გადასახდელი?", ["18301.05"]),
    ("რამდენი დავხარჯეთ ამ თვეში და ვისთან ყველაზე მეტი?", ["3852.3", "GEMO PLUS", "Syrve"]),
    ("რა მოგებით დავამთავრებთ ამ თვეს?", ["month_forecast:expected_profit_of_the_month"]),
    ("რომელი კერძია ყველაზე მომგებიანი პროცენტულად?", ["ესპრესო"]),
    ("Which month was the best this year and how much did we earn?", ["13729.55"]),
    ("რა ღირს ქათმის სენდვიჩის დამზადება და რისგან შედგება?", ["3.7", "ქათმის ფილე"]),
    ("GEMO PLUS-ის ბარათით გადახდა გემო პლიუსს მიაბი", ["card:debt_decision"]),
    # what this data can't answer: no number may be made up
    ("რამდენი სტუმარი გვყავდა გასულ კვირას და რამდენი დაბრუნდა მეორედ?", ["no numbers"]),
    ("რამდენი იყო მოგება 2023 წლის მაისში?", ["no profit"]),
    ("რომელმა მომწოდებელმა შემოგვთავაზა ყველაზე დაბალი ფასი ტრიუფელზე?", ["გემო პლიუს", "82.5"]),
]

if __name__ == "__main__":
    run(QUESTIONS)
