# What the assistant sends to Google and Anthropic

Only when somebody asks the assistant something. Nothing is sent by itself, and nothing at all while `AI_ENABLED=false`.

| Step | Company | What is sent |
|---|---|---|
| Finding places in the app guide | Google | the question; the texts of the app guide (once, when they change) |
| Choosing where the question goes (router) | Anthropic | the question, the last messages of this chat, the role (CEO or manager), the open tab, names of the site's pages |
| How-to answers | Anthropic | the question and the matching pieces of the app guide |
| Finance: choosing what to look up | Anthropic | the question, the last messages of this chat, the names of the tools |
| Finance: the answer | Google | the same, and the results of the tools below |
| Accountant: choosing what to look up | Anthropic | the question, the last messages of this chat, the names of the tools, "LLC, VAT payer" and the size category |
| Accountant: searching the laws | Google | the words to search for; the texts of the four laws (public; once, when they change) |
| Accountant: the answer | Google | the same, and the results of the tools below |
| A question for both | Anthropic | the two finished answers, to join them into one |

When one company doesn't answer, the other gets the same things instead.

## The Finance tools (only for the CEO)

| Tool | What its result holds |
|---|---|
| `month_profit` | one month's income, food cost, write-offs, fixed and variable costs by name, what the delivery apps kept, profit. Salaries as one total, without people |
| `profit_by_month` | the same totals for 12 months |
| `supplier_debts` | suppliers' names, how much we owe, numbers, dates and amounts of unpaid waybills |
| `payments_to_check` | unmatched payments: payee's name, date, amount, possible suppliers |
| `money_spent` | payments between two days: payee's name, date, amount, how it was paid. Salary payments stand under one name, "ხელფასები" |
| `left_to_pay` | totals of unpaid suppliers, fixed and variable costs |
| `month_forecast` | expected income and profit of the month, average income of each weekday |
| `menu_margins`, `dish_cost` | dishes: price, cost, margin, portions sold, ingredients with amounts and costs |
| `propose_debt_match`, `propose_expense_mark` | the payment and the decision on the card |

## The Accountant's tools (only for the CEO)

It also uses `month_profit`, `profit_by_month`, `supplier_debts`, `money_spent` and `left_to_pay` from above.

| Tool | What its result holds |
|---|---|
| `search_rules` | at most 5 passages of public laws. Nothing about the restaurant |
| `documents_list` | Wolt, Glovo and Bolt reports: subject and date of the email, number of files, whether it was sent. Not the files, not the email's text, not the accountant's address |
| `waybills_month` | suppliers' names, amounts and numbers of waybills of one month |
| `propose_send_documents`, `propose_company_category` | which documents, or which category, stand on the card |

A card for sending documents sends them only after the CEO's click, through the restaurant's own Gmail, only to the address written in the Documents tab.

## Never sent

Passwords and keys, account numbers (IBAN), card numbers, personal and tax numbers, phone numbers, people's salaries one by one, whole files.
IBANs, personal numbers and phones are also cut out of every text before it is sent (`safe` in `app/ai/tools/__init__.py`).

Our own server log has only IDs, times and costs: no questions, answers or results. Chats are deleted after 90 days.
