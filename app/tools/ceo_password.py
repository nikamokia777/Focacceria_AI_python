"""Set the CEO's password from this computer or the server, when Telegram can't be used. The password is typed, not shown.

  docker compose exec backend python -m app.tools.ceo_password
"""

import asyncio
from getpass import getpass

from app.services import auth


async def _main(password: str) -> None:
    from app.core.config import get_settings
    from app.core.env import make_env

    env = make_env(get_settings())
    try:
        await auth.set_password(env, password)
    finally:
        await env.http.aclose()
        await env.db.close()


if __name__ == "__main__":
    first = getpass(f"New CEO password (at least {auth.MIN_PASSWORD} characters): ")
    if first != getpass("The same password again: "):
        raise SystemExit("The two passwords are different. Nothing was changed.")
    try:
        asyncio.run(_main(first))
    except auth.AuthError as e:
        raise SystemExit(f"Not changed: {e}") from None
    print("Done. The CEO can log in with the new password.")
