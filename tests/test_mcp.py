"""The MCP face of the application, on a real Kajenn server, and the page it serves."""

import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from kajenn import AsgiServer

from gramlot_synth.site import Site

TOOLS = {"list_instruments", "list_sounds", "add_instrument", "remove_instrument", "select_sound", "set_knobs",
         "play_notes", "stop"}


@asynccontextmanager
async def running_site():
    """Run the site lifespan, then serve an httpx client over ASGI."""
    server = AsgiServer(config=Site)
    incoming, outgoing = asyncio.Queue(), asyncio.Queue()
    lifespan = asyncio.create_task(server({"type": "lifespan"}, incoming.get, outgoing.put))
    await incoming.put({"type": "lifespan.startup"})
    assert (await asyncio.wait_for(outgoing.get(), 30))["type"] == "lifespan.startup.complete"
    async with asyncio.timeout(30):
        while not all(server.is_enabled(code) for code in server.applications):
            await asyncio.sleep(0.01)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server), base_url="http://test") as client:
            yield client
    finally:
        await incoming.put({"type": "lifespan.shutdown"})
        await asyncio.wait_for(lifespan, 30)


class Mcp:
    def __init__(self, client):
        self.client = client
        self.ids = 0

    async def request(self, method, params=None):
        self.ids += 1
        response = await self.client.post("/synth/_meta/mcp", json={
            "jsonrpc": "2.0", "id": self.ids, "method": method, "params": params or {}})
        assert response.status_code == 200, response.text
        return response.json()["result"]

    async def call(self, tool, **arguments):
        return await self.request("tools/call", {"name": tool, "arguments": arguments})


@pytest.fixture
async def mcp():
    async with running_site() as client:
        yield Mcp(client)


async def test_tools_list(mcp):
    tools = (await mcp.request("tools/list"))["tools"]
    assert {tool["name"] for tool in tools} == TOOLS


async def test_play_an_instrument(mcp):
    assert (await mcp.call("add_instrument", name="Piano", sound="Electric piano"))["structuredContent"] == {"id": "i1"}
    played = await mcp.call("play_notes", instrument="i1", notes=["C4", "E4", 67], duration_ms=50)
    assert played["structuredContent"]["notes"] == [60, 64, 67]
    status = (await mcp.call("list_instruments"))["structuredContent"]["instruments"]
    assert status == [{"id": "i1", "name": "Piano", "owner": "mcp", "sound": "Electric piano",
                       "held": ["C4", "E4", "G4"]}]
    await asyncio.sleep(0.2)
    status = (await mcp.call("list_instruments"))["structuredContent"]["instruments"]
    assert status[0]["held"] == []


async def test_room_errors_are_tool_errors(mcp):
    await mcp.call("add_instrument")
    for tool, arguments in [("select_sound", dict(instrument="i1", name="Nope")),
                            ("play_notes", dict(instrument="i1", notes=["H2"])),
                            ("set_knobs", dict(instrument="i1", sound={"cutoff": 1})),
                            ("stop", dict(instrument="i7"))]:
        result = await mcp.call(tool, **arguments)
        assert result["isError"] is True, tool


async def test_knobs_and_sounds(mcp):
    await mcp.call("add_instrument")
    assert "Organ" in (await mcp.call("list_sounds"))["structuredContent"]["sounds"]
    await mcp.call("select_sound", instrument="i1", name="Organ")
    await mcp.call("set_knobs", instrument="i1", sound={"cutoff": 3000}, layers={"osc1": {"waveform": "square"}})
    status = (await mcp.call("list_instruments"))["structuredContent"]["instruments"]
    assert status[0]["sound"] == "Organ"


async def test_page_opens(mcp):
    response = await mcp.client.get("/synth/pages/")
    assert response.status_code == 200
    assert "<title>Gramlot Synth</title>" in response.text
