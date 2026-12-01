# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The shared store of one room: its instruments and its sound library.

Every page of the room binds `instruments`, `library` and `sounds` of this store.
Each instrument is one synthesizer: its sound, its held notes and its keyboard state.
Each browser window plays the sound of every instrument of the room.
"""

import re
from itertools import count

from genro_bag import Bag
from gramlot import PageStore

from .sounds import DEFAULT_SOUND, FACTORY, LAYERS, WAVEFORMS

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_PATTERN = re.compile(r"([A-Ga-g])([#b]?)(-?\d)")
SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# The knobs of a sound under `synth`: (minimum, maximum).
SOUND_KNOBS = {
    "attack": (0, 2000),
    "release": (0, 3000),
    "cutoff": (100, 12000),
    "resonance": (0.1, 20),
    "volume": (0, 100),
    "balance": (-100, 100),
    "vibratoRate": (0.5, 12),
    "vibratoDepth": (0, 100),
}
# The knobs of one oscillator layer under `synth.layers.<layer>`.
LAYER_KNOBS = {"octave": (-2, 2), "detune": (-50, 50), "level": (0, 100)}
# The knobs of the keyboard, directly under the instrument.
KEYBOARD_KNOBS = {"velocity": (1, 127), "transpose": (-2, 2)}


def midi_number(note):
    """The MIDI number of a note: an integer, or a name such as 'C4', 'F#3' or 'Bb2'. C4 is 60."""
    if isinstance(note, int):
        midi = note
    else:
        match = NOTE_PATTERN.fullmatch(str(note).strip())
        if match is None:
            raise ValueError(f"Unknown note {note!r}: write a MIDI number or a name such as C4, F#3 or Bb2")
        letter, accidental, octave = match.groups()
        midi = (int(octave) + 1) * 12 + SEMITONES[letter.upper()] + {"#": 1, "b": -1, "": 0}[accidental]
    if not 0 <= midi <= 127:
        raise ValueError(f"Note {note!r} is outside the MIDI range 0-127")
    return midi


def note_name(midi):
    """The name of a MIDI number, with sharps: 60 is C4."""
    return NOTE_NAMES[midi % 12] + str(midi // 12 - 1)


def checked(name, value, limits):
    """The value, if it is a number within `limits`; else a ValueError for the caller."""
    minimum, maximum = limits
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be a number from {minimum} to {maximum}")
    return value


class Room(PageStore):
    """One room. The application gets it with `GramlotServer.shared_store(("synth", room), Room)`."""

    def __init__(self):
        super().__init__()
        self._ids = count(1)

    def main(self, root):
        self.data.set_item("instruments", Bag())
        self.data.set_item("sounds", Bag())
        library = Bag()
        library.set_item("factory", Bag(), caption="Factory", section=True)
        library.set_item("saved", Bag(), caption="My sounds", section=True)
        self.data.set_item("library", library)
        for index, (category, sounds) in enumerate(FACTORY.items()):
            branch = Bag()
            library.set_item(f"factory.c{index}", branch, caption=category)
            for name, build in sounds.items():
                self.add_sound(branch, name, build())

    def add_sound(self, branch, name, synth):
        """Store `synth` under `sounds` and add its entry to the library `branch`."""
        label = f"s{len(self.data.get_item('sounds'))}"
        self.data.set_item(f"sounds.{label}", synth, name=name)
        branch.set_item(label, None, caption=name, sound=label)
        return label

    def sound_names(self):
        """The names of every sound in the library, factory sounds first."""
        return [node.attr["name"] for node in self.data.get_item("sounds").get_nodes()]

    def sound_label(self, name):
        """The label under `sounds` of the sound called `name`; the last saved one wins."""
        labels = [node.label for node in self.data.get_item("sounds").get_nodes() if node.attr["name"] == name]
        if not labels:
            raise ValueError(f"Unknown sound {name!r}. Known sounds: {', '.join(self.sound_names())}")
        return labels[-1]

    def instrument(self, instrument_id):
        """The Bag of one instrument, or a ValueError that names the instruments of the room."""
        instrument = self.data.get_item(f"instruments.{instrument_id}")
        if not isinstance(instrument, Bag):
            known = ", ".join(self.data.get_item("instruments").keys()) or "none"
            raise ValueError(f"Unknown instrument {instrument_id!r}. Instruments of the room: {known}")
        return instrument

    def add_instrument(self, owner, name=None, sound=DEFAULT_SOUND):
        """Create one instrument with the sound called `sound`. `owner` is the page ID or 'mcp'."""
        with self.lock:
            instrument_id = f"i{next(self._ids)}"
            synth = self.data.get_item(f"sounds.{self.sound_label(sound)}").deepcopy()
            self.data.set_item(f"instruments.{instrument_id}", Bag(dict(
                name=name or f"Synth {instrument_id[1:]}", owner=owner, preset=sound, synth=synth,
                held=Bag(), hold=False, velocity=100, transpose=0, note=None, midi=None, intensity=None)))
            return instrument_id

    def remove_instrument(self, instrument_id):
        """Remove one instrument: every page stops its voices and drops its mixer strip."""
        with self.lock:
            self.instrument(instrument_id)
            self.data.get_item("instruments").pop_node(instrument_id)

    def remove_instruments(self, owner):
        """Remove every instrument of `owner`, for example when its page closes."""
        with self.lock:
            instruments = self.data.get_item("instruments")
            for node in list(instruments.get_nodes()):
                if node.value.get_item("owner") == owner:
                    instruments.pop_node(node.label)

    def select_sound(self, instrument_id, name):
        """Load the sound called `name` into one instrument. The knobs of every page follow it."""
        with self.lock:
            self.instrument(instrument_id)
            synth = self.data.get_item(f"sounds.{self.sound_label(name)}")
            self.write(f"instruments.{instrument_id}.synth", synth)
            self.data.set_item(f"instruments.{instrument_id}.preset", name)

    def write(self, path, value):
        """Write a Bag leaf by leaf, so that every page receives the change of each knob."""
        if isinstance(value, Bag):
            for node in value.get_nodes():
                self.write(f"{path}.{node.label}", node.value)
        else:
            self.data.set_item(path, value)

    def set_knobs(self, instrument_id, sound=None, layers=None, keyboard=None):
        """Set knobs of one instrument. Every value is checked before the first write.

        `sound` maps SOUND_KNOBS names to values. `layers` maps 'osc1'..'osc3' to a mapping with
        `on`, `waveform` and LAYER_KNOBS names. `keyboard` maps KEYBOARD_KNOBS names to values.
        """
        writes = []
        for name, value in (sound or {}).items():
            if name not in SOUND_KNOBS:
                raise ValueError(f"Unknown sound knob {name!r}. Known: {', '.join(SOUND_KNOBS)}")
            writes.append((f"synth.{name}", checked(name, value, SOUND_KNOBS[name])))
        for layer, values in (layers or {}).items():
            if layer not in LAYERS:
                raise ValueError(f"Unknown layer {layer!r}. Known: {', '.join(LAYERS)}")
            for name, value in values.items():
                path = f"synth.layers.{layer}.{name}"
                if name == "on":
                    if not isinstance(value, bool):
                        raise ValueError(f"{layer}.on must be true or false")
                elif name == "waveform":
                    if value not in WAVEFORMS:
                        raise ValueError(f"{layer}.waveform must be one of {', '.join(WAVEFORMS)}")
                elif name in LAYER_KNOBS:
                    checked(f"{layer}.{name}", value, LAYER_KNOBS[name])
                else:
                    raise ValueError(f"Unknown layer knob {name!r}. Known: on, waveform, {', '.join(LAYER_KNOBS)}")
                writes.append((path, value))
        for name, value in (keyboard or {}).items():
            if name not in KEYBOARD_KNOBS:
                raise ValueError(f"Unknown keyboard knob {name!r}. Known: {', '.join(KEYBOARD_KNOBS)}")
            writes.append((name, checked(name, value, KEYBOARD_KNOBS[name])))
        with self.lock:
            self.instrument(instrument_id)
            for path, value in writes:
                self.data.set_item(f"instruments.{instrument_id}.{path}", value)

    def press(self, instrument_id, midi, intensity):
        """Hold one note with `intensity` 1-127: every page starts its voice and lights its key."""
        with self.lock:
            self.instrument(instrument_id)
            self.data.set_item(f"instruments.{instrument_id}.held.n{midi}", intensity)
            self.data.set_item(f"instruments.{instrument_id}.note", note_name(midi))
            self.data.set_item(f"instruments.{instrument_id}.midi", midi)
            self.data.set_item(f"instruments.{instrument_id}.intensity", intensity)

    def release(self, instrument_id, midi):
        """End one held note. An instrument removed meanwhile is ignored: its notes are already gone."""
        with self.lock:
            held = self.data.get_item(f"instruments.{instrument_id}.held")
            if isinstance(held, Bag) and held.get_node(f"n{midi}") is not None:
                held.pop_node(f"n{midi}")

    def release_all(self, instrument_id):
        """End every held note of one instrument."""
        with self.lock:
            self.instrument(instrument_id)
            self.data.set_item(f"instruments.{instrument_id}.held", Bag())

    def save_sound(self, instrument_id, name):
        """Save the current sound of one instrument in My sounds under `name`."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A sound name must be a nonempty text")
        with self.lock:
            synth = self.instrument(instrument_id).get_item("synth").deepcopy()
            self.add_sound(self.data.get_item("library.saved"), name.strip(), synth)
            self.data.set_item(f"instruments.{instrument_id}.preset", name.strip())

    def status(self):
        """The instruments of the room with their sound and their held notes, as plain values."""
        result = []
        for node in self.data.get_item("instruments").get_nodes():
            instrument = node.value
            held = instrument.get_item("held")
            result.append(dict(id=node.label, name=instrument.get_item("name"), owner=instrument.get_item("owner"),
                               sound=instrument.get_item("preset"),
                               held=[note_name(int(entry.label[1:])) for entry in held.get_nodes() if entry.value]))
        return result
