"""One router per tab. The API paths are the same as the old Worker's, so the current pages work unchanged."""

from app.routers import assistant, auth, bot, dash_data, debts, documents, employees, health, history, live, menu, monthly, orders, products, reports, storage, users

ROUTERS = [
    health.router,
    # PriceCheck and login
    auth.router,
    users.router,
    products.router,
    orders.router,
    history.router,
    bot.router,
    storage.router,
    # Dashboard tabs
    dash_data.router,
    live.router,
    monthly.router,
    menu.router,
    employees.router,
    debts.router,
    documents.router,
    documents.public,
    reports.router,
    assistant.router,
]
