"""What each role may ask the assistant and approve. The only place where this is decided; prompts never decide it.

The CEO may everything. The manager gets no profit, supplier debts, bank data, salaries or contracts from the assistant.
(The site's own tabs show both people the same as before.)
"""

AGENTS = ("finance", "accountant", "lawyer", "purchasing", "stock_kitchen", "delivery", "staff_tasks", "sales", "marketing")
CEO_ONLY_AGENTS = {"finance", "accountant", "lawyer"}


def may_ask(role: str, agent: str) -> bool:
    return role == "ceo" or (role == "manager" and agent in AGENTS and agent not in CEO_ONLY_AGENTS)


def may_decide(role: str, required_role: str) -> bool:
    """required_role: the lowest role that may approve an action ("manager" = both)."""
    return role == "ceo" or (role == "manager" and required_role == "manager")


def may_use(role: str, tool_role: str) -> bool:
    """tool_role: the lowest role that may read with this tool."""
    return may_decide(role, tool_role)
