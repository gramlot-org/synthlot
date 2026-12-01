"""The MCP face of the application, on a real Kajenn server, with synthesizer pages open."""

import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from kajenn import AsgiServer

from synthlot.assistant import PHASES, phase
from synthlot.site import Site

TOOLS = {"list_pages", "list_instruments", "list_sounds", "add_instrument", "remove_instrument", "select_sound", "set_knobs",
         "play_notes", "stop", "set_master", "add_oscillator", "remove_oscillator",
         "set_transport", "list_tracks", "set_recorder", "add_track", "set_track", "clear_track",
         "remove_track", "play", "new_song"}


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
        response = await self.client.post("/synthlot/_meta/mcp", json={
            "jsonrpc": "2.0", "id": self.ids, "method": method, "params": params or {}})
        assert response.status_code == 200, response.text
        return response.json()["result"]

    async def call(self, tool, **arguments):
        return await self.request("tools/call", {"name": tool, "arguments": arguments})


async def open_page(client):
    """Open one synthesizer page: its PageStore starts with one instrument, i1."""
    # The mount of the application leads to the page.
    root = await client.get("/synthlot/")
    assert root.status_code == 302 and root.headers["location"] == "/synthlot/pages/"
    response = await client.get("/synthlot/pages/")
    assert response.status_code == 200
    assert "<title>Synthlot</title>" in response.text


@pytest.fixture
async def mcp():
    async with running_site() as client:
        yield Mcp(client)


async def test_no_page_open(mcp):
    result = await mcp.call("list_instruments")
    assert result["isError"] is True
    assert "No synthesizer page is open" in result["content"][0]["text"]


async def test_tools_list(mcp):
    tools = (await mcp.request("tools/list"))["tools"]
    assert {tool["name"] for tool in tools} == TOOLS


async def test_play_an_instrument(mcp):
    await open_page(mcp.client)
    assert (await mcp.call("add_instrument", name="Piano", sound="Electric Piano 1"))["structuredContent"] == {"id": "i2"}
    played = await mcp.call("play_notes", instrument="i2", notes=["C4", "E4", 67], duration_ms=50)
    assert played["structuredContent"]["notes"] == [60, 64, 67]
    status = (await mcp.call("list_instruments"))["structuredContent"]["instruments"]
    assert status == [{"id": "i1", "name": "Synth 1", "sound": "Init saw", "oscillators": ["osc1"], "held": []},
                      {"id": "i2", "name": "Piano", "sound": "Electric Piano 1", "oscillators": ["osc1", "osc2"],
                       "held": ["C4", "E4", "G4"]}]
    await asyncio.sleep(0.2)
    status = (await mcp.call("list_instruments"))["structuredContent"]["instruments"]
    assert status[1]["held"] == []


async def test_pages_are_separate(mcp):
    await open_page(mcp.client)
    await open_page(mcp.client)
    pages = (await mcp.call("list_pages"))["structuredContent"]["pages"]
    assert len(pages) == 2
    first, last = pages[0]["page"], pages[1]["page"]
    await mcp.call("add_instrument", page=first)
    counts = {entry["page"]: len(entry["instruments"]) for entry in
              (await mcp.call("list_pages"))["structuredContent"]["pages"]}
    assert counts == {first: 2, last: 1}
    # Without a page the tools act on the page opened last.
    assert len((await mcp.call("list_instruments"))["structuredContent"]["instruments"]) == 1
    assert (await mcp.call("list_instruments", page="nope"))["isError"] is True


async def test_room_errors_are_tool_errors(mcp):
    await open_page(mcp.client)
    for tool, arguments in [("select_sound", dict(instrument="i1", name="Nope")),
                            ("play_notes", dict(instrument="i1", notes=["H2"])),
                            ("set_knobs", dict(instrument="i1", sound={"cutoff": 1})),
                            ("stop", dict(instrument="i7"))]:
        result = await mcp.call(tool, **arguments)
        assert result["isError"] is True, tool


async def test_knobs_and_sounds(mcp):
    await open_page(mcp.client)
    assert "Drawbar Organ" in (await mcp.call("list_sounds"))["structuredContent"]["sounds"]
    await mcp.call("select_sound", instrument="i1", name="Drawbar Organ")
    await mcp.call("set_knobs", instrument="i1", sound={"cutoff": 3000}, layers={"osc1": {"waveform": "square"}})
    status = (await mcp.call("list_instruments"))["structuredContent"]["instruments"]
    assert status[0]["sound"] == "Drawbar Organ"


async def test_master_volume(mcp):
    await open_page(mcp.client)
    assert (await mcp.call("set_master", volume=40))["structuredContent"] == {"volume": 40}
    assert (await mcp.call("set_master", volume=140))["isError"] is True


async def test_oscillator_tools(mcp):
    await open_page(mcp.client)
    added = await mcp.call("add_oscillator", instrument="i1", waveform="square", octave=-1)
    assert added["structuredContent"] == {"instrument": "i1", "oscillator": "osc2"}
    assert (await mcp.call("set_knobs", instrument="i1", layers={"osc2": {"level": 30}})).get("isError") is None
    await mcp.call("remove_oscillator", instrument="i1", oscillator="osc2")
    assert (await mcp.call("remove_oscillator", instrument="i1", oscillator="osc1"))["isError"] is True


async def test_track_tools(mcp):
    await open_page(mcp.client)
    assert (await mcp.call("set_transport", bpm=90, meter=3)).get("isError") is None
    assert (await mcp.call("add_track", sound="Electric Piano 1"))["structuredContent"] == {"id": "t1"}
    events = [{"at": 0, "length": 3, "notes": ["C3", "E3", "G3"]}, {"at": 3, "length": 3, "notes": ["F3", "A3", "C4"]}]
    result = await mcp.call("set_track", track="t1", events=events)
    assert result["structuredContent"] == {"track": "t1", "events": 2}
    tracks = (await mcp.call("list_tracks"))["structuredContent"]
    assert (tracks["bars"], tracks["beats"]) == (2, 6)
    assert tracks["tracks"] == [{"id": "t1", "sound": "Electric Piano 1", "muted": False, "events": 2}]
    assert (await mcp.call("play"))["structuredContent"] == {"playing": True}
    assert (await mcp.call("stop"))["structuredContent"] == {"stopped": ["i1"]}
    # An event after the last beat of the loop is a tool error.
    late = [{"at": 6, "length": 1, "notes": ["C3"]}]
    assert (await mcp.call("set_track", track="t1", events=late))["isError"] is True
    assert (await mcp.call("set_recorder", bars=4))["structuredContent"]["bars"] == 4
    await mcp.call("clear_track", track="t1")
    await mcp.call("remove_track", track="t1")
    assert (await mcp.call("list_tracks"))["structuredContent"]["tracks"] == []


async def test_assistant_tools(mcp):
    """The assistant lists the MCP tools without `page` and calls them on its own page."""
    await open_page(mcp.client)
    page = (await mcp.call("list_pages"))["structuredContent"]["pages"][0]["page"]
    application = next(app for app in mcp.client._transport.app.applications.values() if hasattr(app, "rooms"))
    assistant = application.rooms[page].assistant
    tools = await asyncio.to_thread(assistant.tools)
    names = {tool["name"] for tool in tools}
    assert "add_track" in names and "list_pages" not in names
    assert all("page" not in tool["input_schema"].get("properties", {}) for tool in tools)
    # Every tool of the assistant has a status phrase.
    assert names <= set(PHASES)
    outcome = await asyncio.to_thread(assistant.call_tool, "add_track", {"sound": "Drawbar Organ"})
    assert outcome["isError"] is False
    tracks = (await mcp.call("list_tracks", page=page))["structuredContent"]["tracks"]
    assert [track["sound"] for track in tracks] == ["Drawbar Organ"]


def test_phase():
    """The status line is the first line of the text of the model, else the phrase of the tool."""
    assert phase("Writing the bass line\nthen the chords", "set_track") == "Writing the bass line"
    assert phase("  ", "set_track") == "Writing a track…"
