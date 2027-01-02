"""rs.ge refuses addresses outside Georgia (2 Jan 2027): with RSGE_PROXY set, rs.ge requests, and only they, go through
that Georgian address."""

import asyncio

import httpx
import pytest

from app.integrations import rsge


async def _socks_server(seen: list):
    """A pretend SOCKS5 proxy: it writes down where it was asked to connect, then refuses."""

    async def one(reader, writer):
        try:
            _, n = await reader.readexactly(2)
            await reader.readexactly(n)
            writer.write(b"\x05\x00")  # no password
            _, _, _, atyp = await reader.readexactly(4)
            if atyp == 3:
                host = (await reader.readexactly((await reader.readexactly(1))[0])).decode()
            else:
                host = ".".join(str(b) for b in await reader.readexactly(4 if atyp == 1 else 16))
            port = int.from_bytes(await reader.readexactly(2), "big")
            seen.append((host, port))
            writer.write(b"\x05\x01\x00\x01\x00\x00\x00\x00\x00\x00")  # general failure
            await writer.drain()
        finally:
            writer.close()

    server = await asyncio.start_server(one, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def test_without_the_setting_rsge_uses_the_usual_client(env):
    assert rsge.rsge_http(env) is env.http


async def test_with_the_setting_rsge_goes_through_the_georgian_address(env, monkeypatch):
    seen: list = []
    server, port = await _socks_server(seen)
    monkeypatch.setattr(env.settings, "RSGE_PROXY", f"socks5://127.0.0.1:{port}")
    monkeypatch.setattr(env.settings, "RSGE_SERVICE_USER", "user")
    monkeypatch.setattr(env.settings, "RSGE_SERVICE_PASSWORD", "pass")
    try:
        client = rsge.rsge_http(env)
        assert client is not env.http and rsge.rsge_http(env) is client  # one client, kept
        with pytest.raises(httpx.ProxyError):
            await rsge.soap_call(env, "get_server_time", [])
        assert seen == [("services.rs.ge", 443)]
    finally:
        await client.aclose()
        server.close()
        await server.wait_closed()
