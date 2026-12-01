# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The Kajenn application: the synthesizer page and the MCP tools that play it.

Each open page owns one room, its PageStore. The application keeps the open rooms by page ID.
An MCP tool writes one room; the page receives the change through its PageStore WebSocket.
"""

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from genro_routes import route
from gramlot_py_server.kajennspa import Application
from kajenn.exceptions import HTTPBadRequest, HTTPNotFound, Redirect

from .room import midi_number

PAGES = Path(__file__).parent / "pages"
# The files of a sample set and their media types.
SAMPLE_MEDIA_TYPES = {".json": "application/json", ".ogg": "audio/ogg", ".md": "text/markdown"}


class SynthlotApplication(Application):
    """The synthesizer page below `pages/`, and one MCP tool for each room operation."""

    mcp_name = "synthlot"

    def __init__(self, **kwargs):
        kwargs.setdefault("pages", str(PAGES))
        self.rooms = {}
        super().__init__(**kwargs)

    def add_pages(self, name, pages, **options):
        dispatcher = super().add_pages(name, pages, **options)
        self.pages_dispatcher = dispatcher
        return dispatcher

    @route()
    def index(self):
        """The bare mount answers with the page: a redirect to `pages/`."""
        raise Redirect("/" + "/".join(filter(None, (self.mount, "pages"))) + "/")

    @route()
    def samples(self, *parts):
        """A file of a sample set, read from the `samples:` storage mount: `samples/<set>/index.json`,
        `samples/<set>/presets/<bank>-<program>.json` or `samples/<set>/samples/<id>.ogg`."""
        path = "/".join(parts)
        if not parts or any(part in ("", ".", "..") for part in parts) or Path(path).suffix not in SAMPLE_MEDIA_TYPES:
            raise HTTPNotFound(f"Unknown sample file {path!r}")
        node = self.server.storage.node(f"samples:{path}")
        if not node.exists():
            raise HTTPNotFound(f"Unknown sample file {path!r}")
        return self.result_wrapper(node.read_bytes(), media_type=SAMPLE_MEDIA_TYPES[Path(path).suffix])

    def sample_presets(self, sample_set):
        """The presets of an installed sample set, from its `index.json`; none when it is not installed."""
        node = self.server.storage.node(f"samples:{sample_set}/index.json")
        return json.loads(node.read_text())["presets"] if node.exists() else []

    def register_room(self, page_id, room):
        """The PageStore of a page calls it when the page opens."""
        self.rooms[page_id] = room

    def unregister_room(self, page_id):
        """The PageStore of a page calls it when the page closes."""
        self.rooms.pop(page_id, None)

    def room(self, page=None):
        """The room of `page`; without `page`, the room of the page opened last."""
        if not self.rooms:
            raise ValueError("No synthesizer page is open: open the page in a browser first")
        if page is None:
            return self.rooms[list(self.rooms)[-1]]
        if page not in self.rooms:
            raise ValueError(f"Unknown page {page!r}. Open pages: {', '.join(self.rooms)}")
        return self.rooms[page]

    @asynccontextmanager
    async def operation(self):
        """Run room code as the store channel does: inside a Kajenn operation of the pages dispatcher,
        so that a tool never changes a room while the page channel changes it.
        A ValueError of the room becomes a 400: the MCP client receives it as a tool error."""
        async with self.pages_dispatcher._store_request():
            try:
                yield
            except ValueError as error:
                raise HTTPBadRequest(str(error)) from error

    async def run(self, function, *args, **kwargs):
        """Call `function` in a Kajenn operation, on a worker thread as the page channel does."""
        async with self.operation():
            return await self.pages_dispatcher._invoke_page(function, *args, **kwargs)

    @route(channel_channels="mcp")
    async def list_pages(self) -> dict:
        """List the open synthesizer pages and their instruments. Every other tool takes an optional
        page argument; without it the tool acts on the page opened last."""
        return await self.run(lambda: {"pages": [{"page": page_id, "instruments": room.status()}
                                                 for page_id, room in self.rooms.items()]})

    @route(channel_channels="mcp")
    async def list_instruments(self, page: str | None = None) -> dict:
        """List the instruments of a page: ID, name, current sound, oscillators and held notes."""
        return await self.run(lambda: {"instruments": self.room(page).status()})

    @route(channel_channels="mcp")
    async def list_sounds(self, page: str | None = None) -> dict:
        """List the names of the sounds that select_sound, add_instrument and add_track accept.
        `sampled` names the sounds that play recorded samples."""
        return await self.run(lambda: {"sounds": self.room(page).sound_names(),
                                       "sampled": self.room(page).sound_names(engine="sampler")})

    @route(channel_channels="mcp")
    async def add_instrument(self, name: str | None = None, sound: str = "Init saw", page: str | None = None) -> dict:
        """Add an instrument to a page and return its ID. The page shows a new panel."""
        return await self.run(lambda: {"id": self.room(page).add_instrument(name=name, sound=sound)})

    @route(channel_channels="mcp")
    async def remove_instrument(self, instrument: str, page: str | None = None) -> dict:
        """Remove an instrument and its panel from a page."""
        await self.run(lambda: self.room(page).remove_instrument(instrument))
        return {"removed": instrument}

    @route(channel_channels="mcp")
    async def select_sound(self, instrument: str, name: str, page: str | None = None) -> dict:
        """Load a sound of the library (see list_sounds) into an instrument."""
        await self.run(lambda: self.room(page).select_sound(instrument, name))
        return {"instrument": instrument, "sound": name}

    @route(channel_channels="mcp")
    async def add_oscillator(self, instrument: str, waveform: str = "sine", octave: int = 0, detune: int = 0,
                             level: int = 70, page: str | None = None) -> dict:
        """Add an oscillator layer to an instrument (at most 8) and return its label, for example osc2.
        waveform: sine, triangle, sawtooth, square. octave -2..2, detune -50..50 cents, level 0-100."""
        layer = await self.run(lambda: self.room(page).add_oscillator(instrument, waveform=waveform, octave=octave,
                                                                      detune=detune, level=level))
        return {"instrument": instrument, "oscillator": layer}

    @route(channel_channels="mcp")
    async def remove_oscillator(self, instrument: str, oscillator: str, page: str | None = None) -> dict:
        """Remove an oscillator layer of an instrument. The last oscillator stays."""
        await self.run(lambda: self.room(page).remove_oscillator(instrument, oscillator))
        return {"instrument": instrument, "removed": oscillator}

    @route(channel_channels="mcp")
    async def set_knobs(self, instrument: str, sound: dict[str, float] | None = None,
                        layers: dict[str, dict[str, Any]] | None = None,
                        keyboard: dict[str, int] | None = None, page: str | None = None) -> dict:
        """Set knobs of an instrument. The page shows the new values.
        sound: attack 0-2000 ms, decay 0-5000 ms, sustain 0-100 % of the peak, release 0-3000 ms, cutoff 100-12000 Hz, resonance 0.1-20, volume 0-100,
        balance -100..100, vibratoRate 0.5-12 Hz, vibratoDepth 0-100 cents.
        layers: maps an existing oscillator (see list_instruments) to on (bool), waveform (sine, triangle,
        sawtooth, square), octave -2..2, detune -50..50 cents, level 0-100.
        keyboard: velocity 1-127, transpose -2..2 octaves."""
        await self.run(lambda: self.room(page).set_knobs(instrument, sound=sound, layers=layers, keyboard=keyboard))
        return {"instrument": instrument}

    @route(channel_channels="mcp")
    async def set_master(self, volume: float, page: str | None = None) -> dict:
        """Set the Master volume of a page, 0-100: the output of every instrument."""
        await self.run(lambda: self.room(page).set_master(volume))
        return {"volume": volume}

    @route(channel_channels="mcp")
    async def play_notes(self, instrument: str, notes: list[str | int], duration_ms: int = 500,
                         velocity: int = 100, page: str | None = None) -> dict:
        """Play notes together on an instrument for duration_ms, then release them.
        A note is a name such as C4, F#3, Bb2 (C4 is middle C) or a MIDI number. velocity is 1-127.
        The answer comes at once: the notes end after duration_ms."""

        def press():
            numbers = [midi_number(note) for note in notes]
            if not 1 <= velocity <= 127:
                raise ValueError("velocity must be from 1 to 127")
            if not 1 <= duration_ms <= 60000:
                raise ValueError("duration_ms must be from 1 to 60000")
            room = self.room(page)
            for midi in numbers:
                room.press(instrument, midi, velocity)
            return room, numbers

        room, numbers = await self.run(press)
        asyncio.get_running_loop().create_task(self.release_later(room, instrument, numbers, duration_ms / 1000))
        return {"instrument": instrument, "notes": numbers, "duration_ms": duration_ms}

    async def release_later(self, room, instrument, numbers, seconds):
        """Release the notes of play_notes. A page closed meanwhile is ignored."""
        await asyncio.sleep(seconds)

        def release():
            if room in self.rooms.values():
                for midi in numbers:
                    room.release(instrument, midi)

        await self.run(release)

    @route(channel_channels="mcp")
    async def set_transport(self, bpm: float | None = None, meter: int | None = None, page: str | None = None) -> dict:
        """Set the tempo and the meter of a page. bpm: 40-240 beats per minute; a beat is a quarter note.
        meter: 2-7 beats per bar (3 for 3/4, 4 for 4/4)."""
        await self.run(lambda: self.room(page).set_transport(bpm=bpm, meter=meter))
        return {"bpm": bpm, "meter": meter}

    @route(channel_channels="mcp")
    async def new_song(self, name: str, page: str | None = None) -> dict:
        """Start a new song called `name`: it removes every track and stops the transport."""
        await self.run(lambda: self.room(page).new_song(name))
        return {"song": name}

    @route(channel_channels="mcp")
    async def list_tracks(self, page: str | None = None) -> dict:
        """List the song: its title, the loop length in bars and beats, the selected track and the tracks
        with ID, name, sound, mute and number of events."""
        return await self.run(lambda: self.room(page).tracks())

    @route(channel_channels="mcp")
    async def set_recorder(self, bars: int | None = None, quantize: str | None = None, metronome: bool | None = None,
                           page: str | None = None) -> dict:
        """Set the recorder loop: bars 1-256, quantize of keyboard recording (off, 1/8, 1/16), metronome on/off.
        Every track loops on the same number of bars."""
        await self.run(lambda: self.room(page).set_recorder(bars=bars, quantize=quantize, metronome=metronome))
        return {"bars": bars, "quantize": quantize, "metronome": metronome}

    @route(channel_channels="mcp")
    async def add_track(self, sound: str = "Init saw", page: str | None = None) -> dict:
        """Add an empty recorder track with a sound of the library (see list_sounds), and return its ID.
        Each track has its own copy of the sound, for example a piano track and a strings track."""
        return {"id": await self.run(lambda: self.room(page).add_track(sound))}

    @route(channel_channels="mcp")
    async def set_track(self, track: str, events: list[dict[str, Any]], sound: str | None = None,
                        muted: bool | None = None, page: str | None = None) -> dict:
        """Replace the notes of a recorder track. Each event: {"at": start beat from 0, "length": beats,
        "notes": ["C3", "E3", "G3"], "velocity": 1-127}; the notes of one event sound together.
        A beat is a quarter note; the loop has bars x meter beats (see list_tracks and set_transport).
        Example, C then F in 4/4 with a 2-bar loop:
        events=[{"at": 0, "length": 4, "notes": ["C3","E3","G3"]}, {"at": 4, "length": 4, "notes": ["F3","A3","C4"]}].
        Call play to hear it."""
        await self.run(lambda: self.room(page).set_track(track, events, sound=sound, muted=muted))
        return {"track": track, "events": len(events)}

    @route(channel_channels="mcp")
    async def clear_track(self, track: str, page: str | None = None) -> dict:
        """Remove every note of a recorder track."""
        await self.run(lambda: self.room(page).clear_track(track))
        return {"track": track}

    @route(channel_channels="mcp")
    async def remove_track(self, track: str, page: str | None = None) -> dict:
        """Remove a recorder track."""
        await self.run(lambda: self.room(page).remove_track(track))
        return {"removed": track}

    @route(channel_channels="mcp")
    async def play(self, page: str | None = None) -> dict:
        """Start the transport: the page plays every track of the recorder that is not muted, in a loop.
        The browser plays sound only after one click on the page."""
        await self.run(lambda: self.room(page).play())
        return {"playing": True}

    @route(channel_channels="mcp")
    async def stop(self, instrument: str | None = None, page: str | None = None) -> dict:
        """Without instrument: stop the transport and release every held note of the page.
        With instrument: release the held notes of that instrument only."""

        def release():
            room = self.room(page)
            if instrument:
                room.release_all(instrument)
                return [instrument]
            room.stop()
            return [entry["id"] for entry in room.status()]

        return {"stopped": await self.run(release)}
