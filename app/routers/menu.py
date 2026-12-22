"""Dashboard → „მენიუ“: dishes, cost prices, margins, one dish's recipe, recipe cards and the month-by-month diagram."""

from fastapi import Depends, Query

from app.core.dash import dash_router, date_range
from app.core.deps import require_login
from app.core.env import Env
from app.core.web import err, ok
from app.services import menu

router = dash_router("menu")


@router.get("/syrve/menu")
async def menu_list(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None, fresh: str | None = None):
    f, t = date_range(env, frm, to)
    return ok(await menu.build_menu(env, f, t, fresh == "1"))


@router.get("/syrve/menu/monthly")
async def menu_monthly(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None,
                       months: str | None = None, fresh: str | None = None):
    date_range(env, frm, to)  # the old route checked the range here too
    return ok(await menu.build_menu_monthly(env, 12 if months == "12" else 6, fresh == "1"))


@router.get("/syrve/menu/products")
async def menu_products(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None, q: str = ""):
    date_range(env, frm, to)
    return ok(await menu.search_products(env, q[:60]))


@router.get("/syrve/menu/price")
async def menu_price(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None, id: str = ""):  # noqa: A002
    date_range(env, frm, to)
    r = await menu.product_price(env, id.lower()[:100])
    return ok(r, 404 if r.get("error") else 200)


@router.get("/syrve/menu/recipes")
async def menu_recipes(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None, ids: str = ""):
    date_range(env, frm, to)
    lst = list(dict.fromkeys(s.strip() for s in ids.lower().split(",") if s.strip()))[:200]
    return ok(await menu.dish_recipes(env, [s[:100] for s in lst]))


@router.get("/syrve/menu/dish")
async def menu_dish(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None,
                    id: str = "", fresh: str | None = None):  # noqa: A002
    f, t = date_range(env, frm, to)
    did = id.lower()[:100]
    if not did:
        return err("id required")
    d = await menu.build_dish(env, did, f, t, fresh == "1")
    return ok(d, 404 if d.get("error") else 200)
