# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The Kajenn application: the synthesizer pages and the MCP tools that play the same room.

The MCP tools write the room store. The pages of the room receive each change through
their PageStore WebSocket, and every browser window plays it.
"""

import asyncio
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from genro_routes import route
from gramlot_py_server.kajennspa import Application
from kajenn.exceptions import HTTPBadRequest

from .room import Room, midi_number

PAGES = Path(__file__).parent / "pages"
MCP_OWNER = "mcp"


@contextmanager
def tool_errors():
    """A ValueError of the room becomes a 400: the MCP client receives it as a tool error it can correct."""
    try:
        yield
    except ValueError as error:
        raise HTTPBadRequest(str(error)) from error


class SynthApplication(Application):
    """The pages of the synthesizer below `pages/`, and one MCP tool for each room operation."""

    mcp_name = "gramlot-synth"

    def __init__(self, room="default", **kwargs):
        kwargs.setdefault("pages", str(PAGES))
        self.room_name = room
        super().__init__(**kwargs)

    def add_pages(self, name, pages, **options):
        dispatcher = super().add_pages(name, pages, **options)
        self.pages_dispatcher = dispatcher
        return dispatcher

    def room(self):
        """The shared store of the room: the pages bind it, the tools write it."""
        return self.pages_dispatcher.gramlot_server.shared_store(("synth", self.room_name), Room)

    @route(channel_channels="mcp")
    def list_instruments(self) -> dict:
        """List the instruments of the room: ID, name, owner, current sound and held notes.
        Each open browser window plays every instrument."""
        return {"instruments": self.room().status()}

    @route(channel_channels="mcp")
    def list_sounds(self) -> dict:
        """List the names of the sounds that select_sound and add_instrument accept."""
        return {"sounds": self.room().sound_names()}

    @route(channel_channels="mcp")
    def add_instrument(self, name: str | None = None, sound: str = "Init saw") -> dict:
        """Add an instrument to the room, owned by the MCP client, and return its ID."""
        with tool_errors():
            return {"id": self.room().add_instrument(MCP_OWNER, name=name, sound=sound)}

    @route(channel_channels="mcp")
    def remove_instrument(self, instrument: str) -> dict:
        """Remove an instrument from the room. The page that owns it loses its panel only when it reloads."""
        with tool_errors():
            self.room().remove_instrument(instrument)
        return {"removed": instrument}

    @route(channel_channels="mcp")
    def select_sound(self, instrument: str, name: str) -> dict:
        """Load a sound of the library (see list_sounds) into an instrument."""
        with tool_errors():
            self.room().select_sound(instrument, name)
        return {"instrument": instrument, "sound": name}

    @route(channel_channels="mcp")
    def set_knobs(self, instrument: str, sound: dict[str, float] | None = None,
                  layers: dict[str, dict[str, Any]] | None = None,
                  keyboard: dict[str, int] | None = None) -> dict:
        """Set knobs of an instrument. Every page shows the new values.
        sound: attack 0-2000 ms, release 0-3000 ms, cutoff 100-12000 Hz, resonance 0.1-20, volume 0-100,
        balance -100..100, vibratoRate 0.5-12 Hz, vibratoDepth 0-100 cents.
        layers: osc1, osc2, osc3, each with on (bool), waveform (sine, triangle, sawtooth, square),
        octave -2..2, detune -50..50 cents, level 0-100.
        keyboard: velocity 1-127, transpose -2..2 octaves."""
        with tool_errors():
            self.room().set_knobs(instrument, sound=sound, layers=layers, keyboard=keyboard)
        return {"instrument": instrument}

    @route(channel_channels="mcp")
    async def play_notes(self, instrument: str, notes: list[str | int], duration_ms: int = 500,
                         velocity: int = 100) -> dict:
        """Play notes together on an instrument for duration_ms, then release them.
        A note is a name such as C4, F#3, Bb2 (C4 is middle C) or a MIDI number. velocity is 1-127.
        The answer comes at once: the notes end after duration_ms."""
        room = self.room()
        with tool_errors():
            numbers = [midi_number(note) for note in notes]
            if not 1 <= velocity <= 127:
                raise ValueError("velocity must be from 1 to 127")
            if not 1 <= duration_ms <= 60000:
                raise ValueError("duration_ms must be from 1 to 60000")
            for midi in numbers:
                room.press(instrument, midi, velocity)
        asyncio.get_running_loop().call_later(duration_ms / 1000, self.release, instrument, numbers)
        return {"instrument": instrument, "notes": numbers, "duration_ms": duration_ms}

    def release(self, instrument, numbers):
        room = self.room()
        for midi in numbers:
            room.release(instrument, midi)

    @route(channel_channels="mcp")
    def stop(self, instrument: str | None = None) -> dict:
        """Release every held note of one instrument, or of every instrument of the room."""
        room = self.room()
        with tool_errors():
            targets = [instrument] if instrument else [entry["id"] for entry in room.status()]
            for target in targets:
                room.release_all(target)
        return {"stopped": targets}
