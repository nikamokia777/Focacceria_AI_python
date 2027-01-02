"""Small client for the Revenue Service (rs.ge) WayBill Service (port of rsge.js).

Official protocol: https://eservices.rs.ge/Docs/el-zednadebis_protokoli.pdf
Classic ASP.NET SOAP 1.1 (namespace http://tempuri.org/). Every call carries the service user (su) and password (sp).
"""

import re
from dataclasses import dataclass, field

import httpx

from app.core.env import Env
from app.core.js import js_str, parse_float

RSGE_ENDPOINT = "https://services.rs.ge/WayBillService/WayBillService.asmx"
NS = "http://tempuri.org/"


class RsgeError(Exception):
    pass


# ── XML helpers ──────────────────────────────────────────────────────────────
def xml_escape(value) -> str:
    return re.sub(r"[<>&'\"]", lambda m: {"<": "&lt;", ">": "&gt;", "&": "&amp;", "'": "&apos;", '"': "&quot;"}[m.group(0)], js_str(value))


def xml_unescape(value) -> str:
    s = js_str(value)
    s = re.sub(r"&#x([0-9a-fA-F]+);", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"&#(\d+);", lambda m: chr(int(m.group(1), 10)), s)
    return s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'").replace("&amp;", "&")


@dataclass
class Node:
    tag: str
    children: list = field(default_factory=list)
    text: str = ""


_OPEN = re.compile(r"<([A-Za-z_][\w.:-]*)((?:\s+[\w.:-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*)\s*(/?)>", re.ASCII)
_CLOSE = re.compile(r"</([A-Za-z_][\w.:-]*)\s*>", re.ASCII)


def parse_xml(xml_text) -> Node | None:
    """Minimal XML parser, enough for rs.ge's plain element-only documents."""
    s = js_str(xml_text)
    s = re.sub(r"^\ufeff", "", s)
    s = re.sub(r"<\?xml[\s\S]*?\?>", "", s)
    s = re.sub(r"<!--[\s\S]*?-->", "", s)
    pos = 0

    def element() -> Node | None:
        nonlocal pos
        m = _OPEN.match(s, pos)
        if not m:
            return None
        pos = m.end()
        node = Node(tag=re.sub(r"^.*:", "", m.group(1)))
        if m.group(3) == "/":
            return node
        while pos < len(s):
            if s.startswith("<![CDATA[", pos):
                end = s.find("]]>", pos)
                stop = len(s) if end == -1 else end
                node.text += s[pos + 9:stop]
                pos = len(s) if end == -1 else end + 3
            elif s.startswith("</", pos):
                c = _CLOSE.match(s, pos)
                pos = c.end() if c else len(s)
                break
            elif s[pos] == "<":
                child = element()
                if child:
                    node.children.append(child)
                else:
                    pos += 1  # a stray "<": skip it rather than loop forever
            else:
                nxt = s.find("<", pos)
                stop = len(s) if nxt == -1 else nxt
                node.text += xml_unescape(s[pos:stop])
                pos = stop
        node.text = node.text.strip()
        return node

    start = s.find("<")
    if start == -1:
        return None
    pos = start
    return element()


def children_of(node: Node | None, tag: str) -> list:
    return [c for c in node.children if c.tag == tag] if node else []


def child_of(node: Node | None, tag: str) -> Node | None:
    lst = children_of(node, tag)
    return lst[0] if lst else None


def text_of(node: Node | None, tag: str) -> str:
    c = child_of(node, tag)
    return c.text if c else ""


def find_deep(node: Node | None, tag: str) -> Node | None:
    if not node:
        return None
    if node.tag == tag:
        return node
    for c in node.children:
        hit = find_deep(c, tag)
        if hit:
            return hit
    return None


# ── SOAP plumbing ────────────────────────────────────────────────────────────
def build_envelope(method: str, params: list) -> str:
    """params: ordered (name, value) pairs. Empty values are left out (rs.ge rejects empty optional fields)."""
    fields = "".join(f"<{n}>{xml_escape(v)}</{n}>" for n, v in params if v is not None and v != "")
    return ('<?xml version="1.0" encoding="utf-8"?>'
            '<soap:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
            'xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<soap:Body><{method} xmlns="{NS}">{fields}</{method}></soap:Body></soap:Envelope>')


def _credentials(env: Env) -> tuple[str, str]:
    su, sp = env.settings.RSGE_SERVICE_USER, env.settings.RSGE_SERVICE_PASSWORD
    if not su or not sp:
        raise RsgeError("Server is missing RSGE_SERVICE_USER / RSGE_SERVICE_PASSWORD.")
    return su, sp


_via: dict[str, httpx.AsyncClient] = {}


def rsge_http(env: Env) -> httpx.AsyncClient:
    """rs.ge refuses addresses outside Georgia. With RSGE_PROXY set, only rs.ge requests go through that Georgian address."""
    proxy = env.settings.RSGE_PROXY
    if not proxy:
        return env.http
    client = _via.get(proxy)
    if client is None or client.is_closed:
        client = _via[proxy] = httpx.AsyncClient(proxy=proxy, timeout=httpx.Timeout(60.0, connect=15.0), follow_redirects=True)
    return client


async def soap_call(env: Env, method: str, params: list) -> Node:
    su, sp = _credentials(env)
    res = await rsge_http(env).post(RSGE_ENDPOINT, content=build_envelope(method, [("su", su), ("sp", sp), *params]).encode("utf-8"),
                              headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{NS}{method}"'})
    raw = res.text
    doc = parse_xml(raw)
    if not res.is_success:
        fault = text_of(find_deep(doc, "Fault"), "faultstring")
        raise RsgeError(f"rs.ge error (HTTP {res.status_code}): {fault or raw[:300]}")
    response = find_deep(doc, f"{method}Response")
    if not response:
        raise RsgeError(f"rs.ge returned an unexpected response: {raw[:300]}")
    return response


def result_document(response: Node, method: str, root_tag: str) -> Node | None:
    """The "…Result" element holds an XML document, as child elements or as an escaped string."""
    result = child_of(response, f"{method}Result")
    if not result:
        return None
    direct = find_deep(result, root_tag)
    if direct:
        return direct
    if result.text:
        return find_deep(parse_xml(result.text), root_tag)
    return None


def _pf(s) -> float:
    """parseFloat(x) || 0"""
    return parse_float(s) or 0


# ── Public API ───────────────────────────────────────────────────────────────
async def check_service_user(env: Env) -> dict:
    response = await soap_call(env, "chek_service_user", [])
    return {"ok": text_of(response, "chek_service_userResult").lower() == "true",
            "unId": text_of(response, "un_id"), "sUserId": text_of(response, "s_user_id")}


def map_waybill_header(w: Node) -> dict:
    return {
        "id": text_of(w, "ID"), "number": text_of(w, "WAYBILL_NUMBER"), "type": text_of(w, "TYPE"), "status": text_of(w, "STATUS"),
        "sellerName": text_of(w, "SELLER_NAME"), "sellerTin": text_of(w, "SELLER_TIN"),
        "buyerName": text_of(w, "BUYER_NAME"), "buyerTin": text_of(w, "BUYER_TIN"),
        "fullAmount": _pf(text_of(w, "FULL_AMOUNT")),
        "createDate": text_of(w, "CREATE_DATE"), "beginDate": text_of(w, "BEGIN_DATE"), "deliveryDate": text_of(w, "DELIVERY_DATE"),
        "comment": text_of(w, "WAYBILL_COMMENT"),
        "isConfirmed": text_of(w, "IS_CONFIRMED"),  # "1" confirmed by the buyer, "-1" rejected, "0" not yet
    }


async def _list_by_number(env: Env, method: str, number: str) -> list:
    response = await soap_call(env, method, [("waybill_number", number)])
    return [map_waybill_header(w) for w in children_of(result_document(response, method, "WAYBILL_LIST"), "WAYBILL")]


async def list_outgoing_waybills(env: Env, from_day: str, to_day: str) -> list:
    """Waybills we issued (we are the seller), created between two days (inclusive)."""
    response = await soap_call(env, "get_waybills", [("create_date_s", f"{from_day}T00:00:00"), ("create_date_e", f"{to_day}T23:59:59")])
    return [map_waybill_header(w) for w in children_of(result_document(response, "get_waybills", "WAYBILL_LIST"), "WAYBILL")]


def _strict_list(response: Node, method: str) -> list:
    """An rs.ge error code (a negative number instead of the list) is raised, never read as "no waybills"."""
    result = child_of(response, f"{method}Result")
    if not result:
        raise RsgeError(f"rs.ge {method}: no result")
    lst = result_document(response, method, "WAYBILL_LIST")
    if lst:
        return children_of(lst, "WAYBILL")
    code = (result.text or text_of(find_deep(result, "RESULT"), "STATUS") or text_of(result, "STATUS")).strip()
    if re.fullmatch(r"-\d+", code):
        raise RsgeError(f"rs.ge {method}: error {code}")
    return []


async def list_buyer_waybills(env: Env, from_day: str, to_day: str) -> list:
    response = await soap_call(env, "get_buyer_waybills_ex", [("create_date_s", f"{from_day}T00:00:00"), ("create_date_e", f"{to_day}T23:59:59")])
    return [map_waybill_header(w) for w in _strict_list(response, "get_buyer_waybills_ex")]


async def list_buyer_goods(env: Env, from_day: str, to_day: str) -> list:
    method = "get_buyer_waybilll_goods_list"  # sic: rs.ge spells it with "lll"
    response = await soap_call(env, method, [("create_date_s", f"{from_day}T00:00:00"), ("create_date_e", f"{to_day}T23:59:59")])
    return [{
        "number": text_of(g, "WAYBILL_NUMBER"), "type": text_of(g, "TYPE"), "status": text_of(g, "STATUS"), "isConfirmed": text_of(g, "IS_CONFIRMED"),
        "sellerTin": text_of(g, "TIN"), "sellerName": text_of(g, "NAME"), "createDate": text_of(g, "CREATE_DATE"),
        "name": text_of(g, "W_NAME"), "code": text_of(g, "BAR_CODE"), "unitId": text_of(g, "UNIT_ID"),
        "quantity": _pf(text_of(g, "QUANTITY")), "price": _pf(text_of(g, "PRICE")), "amount": _pf(text_of(g, "AMOUNT")),
    } for g in _strict_list(response, method)]


async def list_outgoing_waybills_strict(env: Env, from_day: str, to_day: str, itypes: str = "") -> list:
    """Waybills we issued, of one type. rs.ge allows at most 72 hours here (error -1064): ask 3 days at a time."""
    response = await soap_call(env, "get_waybills", [("itypes", itypes), ("create_date_s", f"{from_day}T00:00:00"), ("create_date_e", f"{to_day}T23:59:59")])
    return [map_waybill_header(w) for w in _strict_list(response, "get_waybills")]


async def list_error_codes(env: Env) -> dict:
    response = await soap_call(env, "get_error_codes", [])
    result = child_of(response, "get_error_codesResult")
    lst = (result.children[0] if result.children else (parse_xml(result.text) if result.text else None)) if result else None
    out = {}
    for x in lst.children if lst else []:
        i = text_of(x, "ID")
        if i:
            out[i] = text_of(x, "TEXT")
    return out


async def list_waybill_types(env: Env) -> list:
    response = await soap_call(env, "get_waybill_types", [])
    return [{"id": text_of(x, "ID"), "name": text_of(x, "NAME")}
            for x in children_of(result_document(response, "get_waybill_types", "WAYBILL_TYPES"), "WAYBILL_TYPE")]


async def get_waybill(env: Env, waybill_id: str) -> dict | None:
    """The full waybill, with its goods lines."""
    response = await soap_call(env, "get_waybill", [("waybill_id", waybill_id)])
    w = result_document(response, "get_waybill", "WAYBILL")
    if not w:
        return None
    goods = [{"name": text_of(g, "W_NAME"), "code": text_of(g, "BAR_CODE"), "unitId": text_of(g, "UNIT_ID"), "unitText": text_of(g, "UNIT_TXT"),
              "quantity": _pf(text_of(g, "QUANTITY")), "price": _pf(text_of(g, "PRICE")), "amount": _pf(text_of(g, "AMOUNT"))}
             for g in children_of(child_of(w, "GOODS_LIST"), "GOODS") if text_of(g, "STATUS") != "-1"]  # -1 = deleted line
    return {**map_waybill_header(w), "goods": goods}


def normalize_waybill_number(value) -> str:
    """"ელ-0988938607", "EL 0988938607", "0988938607/1" → "0988938607" (keeps a /sub suffix)"""
    m = re.search(r"\d{6,}(?:/\d+)?", js_str(value), re.ASCII)
    return m.group(0) if m else ""


async def lookup_waybill(env: Env, printed_number) -> dict | None:
    """A waybill by the number printed on it, with its goods; None when rs.ge has no such waybill for us."""
    number = normalize_waybill_number(printed_number)
    if not number:
        return None
    matches = await _list_by_number(env, "get_buyer_waybills", number)
    if not matches:
        matches = await _list_by_number(env, "get_waybills", number)
    if not matches:
        return None
    exact = next((w for w in matches if w["number"] == number), matches[0])
    full = await get_waybill(env, exact["id"])
    if not full:
        return None
    for k, v in exact.items():  # the list view carries names the single view may leave out
        if not full.get(k):
            full[k] = v
    return full
