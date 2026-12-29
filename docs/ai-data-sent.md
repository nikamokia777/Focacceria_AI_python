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
| Purchasing: choosing what to look up | Anthropic | the question, the last messages of this chat, the names of the tools |
| Purchasing: the answer | Google | the same, and the results of the tools below |
| Stock and kitchen: the look-ups and the answer | Anthropic | the question, the last messages of this chat, the names of the tools and the results of the tools below |
| Delivery, Sales, Staff and tasks: the look-ups and the answer | Anthropic | the question, the last messages of this chat, the names of the tools and the results of the tools below |
| Lawyer: choosing what to look up | Anthropic | the question, the last messages of this chat, the names of the tools, "LLC, VAT payer" and the size category |
| Lawyer: searching the laws | Google | the words to search for |
| Lawyer: the answer | Google | the same, and the results of the tools below: **also clauses of the restaurant's contracts** |
| Marketing: choosing what to look up | Anthropic | the question (also a review pasted into it, with the guest's name if it stands there), the last messages of this chat, the names of the tools |
| Marketing: the answer | Google | the same, and the results of the tools below |
| A question for several | Anthropic | the finished answers, to join them into one |
| A voice message → text | Google | the recording (up to 2 minutes), up to 100 names of suppliers, products and dishes, so they are written correctly. Google is told not to store it (`store: false`). We don't keep the sound either |
| An attached photo or PDF → what it shows | Anthropic | the photo (made smaller, without its EXIF data: no place and no phone model) or the PDF (up to 10 pages), "Focacceria" and up to 100 names of suppliers, products and dishes. Anthropic doesn't train on it; by its API terms it keeps it for a limited time (now up to 30 days). We don't keep the file, only what was read |
| An attached Excel or CSV file | nobody | read on our own server. Only what was read goes on, like a photo's reading, without the columns of contacts, phones, accounts, addresses and comments |
| The answer about an attached file | the specialist's company above | what was read, corrected by the person, and our own checks: our product, its agreed price, the differences, whether the lines add up. Never the file |

Every specialist is also told the role of the person (CEO or manager), not the name.

When one company doesn't answer, the other gets the same things instead.

## Files for download (every specialist)

| Tool | What its result holds |
|---|---|
| `make_file` (only for the CEO), `make_file_goods` | the file's title, number of rows, the totals and the first 5 rows. The whole list goes from our database straight into the file; no model sees it |
| `write_document` | only the title. The text itself is written by the model, from the results of the other tools |

The file is made on our own server, not at Google or Anthropic. Only the person who asked can download it. It is deleted with its chat, after 90 days at the latest.

## The Finance tools (only for the CEO)

| Tool | What its result holds |
|---|---|
| `analyze` | only the result of a calculation (at most 30 rows). It is worked out on our server from: months, the apps' costs, fixed and variable costs, sales by day, hour and payment type, payments (salaries as one sum a day, without names), debts, and everything in `analyze_goods` |
| `month_profit` | one month's income, food cost, write-offs, fixed and variable costs by name, what the delivery apps kept, profit, VAT inside the sales. Salaries as one total, without people |
| `profit_by_month` | the same totals for 12 months |
| `supplier_debts` | suppliers' names, how much we owe, numbers, dates and amounts of unpaid waybills |
| `payments_to_check` | unmatched payments: payee's name, date, amount, possible suppliers |
| `money_spent` | payments between two days: payee's name, date, amount, how it was paid. Salary payments stand under one name, "ხელფასები" |
| `left_to_pay` | totals of unpaid suppliers, fixed and variable costs |
| `sales_between` | sales of some days: total, orders, by payment type, by day |
| `month_forecast` | expected income and profit of the month, average income of each weekday |
| `menu_margins`, `dish_cost` | dishes: price, cost, margin, portions sold, ingredients with amounts and costs |
| `propose_debt_match`, `propose_expense_mark` | the payment and the decision on the card |

## The Accountant's tools (only for the CEO)

It also uses `analyze`, `month_profit`, `profit_by_month`, `supplier_debts`, `money_spent` and `left_to_pay` from above.

| Tool | What its result holds |
|---|---|
| `search_rules` | at most 5 passages of public laws. Nothing about the restaurant |
| `documents_list` | Wolt, Glovo and Bolt reports: subject and date of the email, number of files, whether it was sent. Not the files, not the email's text, not the accountant's address |
| `waybills_month` | suppliers' names, amounts and numbers of waybills of one month |
| `propose_send_documents`, `propose_company_category` | which documents, or which category, stand on the card |

## The Lawyer's tools (only for the CEO)

| Tool | What its result holds |
|---|---|
| `search_rules` | at most 5 passages of public laws |
| `contracts_list` | titles of the saved contracts, how many clauses each has |
| `contract_text` | clauses of one contract: at most 10 about the subject, or one clause. When a review of the whole contract is asked for, all of it, part by part. It may hold names, addresses and sums; account, personal and phone numbers are cut out |

The contracts are kept only in the app's own database. They are not in the code and not on GitHub. When no contract was added, nothing of one is sent.

## The tools of Marketing (for the CEO and the manager)

It also uses `menu_margins`, `dish_cost`, `dishes_sold`, `stock_levels` and `analyze_goods`.

| Tool | What its result holds |
|---|---|
| `ratings` | the ratings typed into the Ratings tab: app, rating, number of reviews, date. Not the comment |
| `offer_cost` | one dish: price, cost, margin before and after the offer, portions sold |
| `campaign_budget`, `propose_marketing_limit` | the sum, and the limit up to which the manager decides |

## The tools of Delivery, Sales, and Staff and tasks (for the CEO and the manager)

| Tool | What its result holds |
|---|---|
| `app_costs` | Wolt, Glovo and Bolt in one month: their sales, what they kept and for what, the estimated part |
| `app_invoices`, `app_invoice` | the apps' invoices: number, period, sales, each charge, the amount to be paid out, which invoice is missing. What arrived in the bank only for the CEO. Not the account number, not the file |
| `sales_between`, `compare_sales`, `busy_hours` | sales and orders by day, hour, weekday and payment type |
| `dishes_sold`, `write_offs`, `cancellations` | dishes or goods, quantities, sums. Not who cancelled or wrote off |
| `shifts` | names, role, day, planned hours. Overtime pay only for the CEO. The note of a shift is never sent |
| `attendance` | names, when somebody came and left by Syrve, minutes late |
| `tasks` | title, responsible person, date, done or not. Not the comments |
| `salaries_paid` (only for the CEO; Finance and the Accountant have it too, so its result can also go to Google) | the sum paid by bank in a month and the number of people. Names with their own sums only when the CEO asks about a person or asks who. Never the account or the personal number |
| `propose_task`, `propose_shift` | what stands on the card |

## The tools of Purchasing, and of Stock and kitchen (for the CEO and the manager)

| Tool | What its result holds |
|---|---|
| `analyze_goods` | only the result of a calculation (at most 30 rows), from: waybills and their products, agreed prices, the bazaar, stock, goods used, dishes, recipes, portions sold, write-offs, the apps' ratings, sales, the apps' costs and invoices, shifts with names, tasks. For the manager the tables of profit, fixed and variable costs, payments and debts do not exist |
| `agreed_prices` | products: name, supplier, agreed price, package. Not the supplier's phone |
| `wrong_prices`, `waybill_goods` | from waybills checked in Telegram: supplier's name, waybill number, date, products, quantities, both prices, the comment. Not who checked it |
| `price_changes` | first and last price of each product on checked waybills and at the bazaar |
| `current_order` | products in the order, quantities, supplier, sent or not. Not who added them |
| `order_suggestion` | stock, minimum, expected use, what is ordered already, the amount to order, its cost |
| `bazaar_purchases` | what was bought at the bazaar, amounts and prices. Not who bought it |
| `waybills_month` | as above |
| `stock_levels`, `stock_item` | both counts, minimums, what came in and went out |
| `stocktake_differences` | counted and expected amounts, the difference in GEL. Not who counted |
| `goods_used` | goods used by the recipes of the sold dishes, their cost, the dishes that took them |
| `semi_finished`, `kitchen_plan` | recipes and costs of semi-finished goods, what was cooked, expiry dates. Not who cooked |
| `menu_margins`, `dish_cost` | as above; the manager gets them through Stock and kitchen |
| `propose_order_lines`, `propose_base_price`, `propose_stock_minimum`, `propose_check_task` | what stands on the card |

The manager gets no profit, supplier debts, bank data, salaries or contracts from the assistant. A card with an agreed price is shown to the CEO only, and only the CEO can approve it.

A card for sending documents sends them only after the CEO's click, through the restaurant's own Gmail, only to the address written in the Documents tab.

The morning message (09:00, to the CEO's Telegram) is written by plain rules on our server. No model sees it. It goes only to Telegram.

## Never sent

Passwords and keys, account numbers (IBAN), card numbers, personal and tax numbers, phone numbers, notes of shifts, whole Excel files.
An attached photo or PDF goes to Anthropic whole, so a person's number on it is seen there: the guide (assistant-guide-ka.md) asks to cover such numbers before taking the photo. What was read is cleaned like every other text.
IBANs, personal numbers and phones are also cut out of every text before it is sent (`safe` in `app/ai/tools/__init__.py`).

Our own server log has only IDs, times and costs: no questions, answers or results. Chats are deleted after 90 days.
