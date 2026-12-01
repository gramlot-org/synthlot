# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The store of one room: its instruments and its sound library.

Each instrument is one synthesizer: its sound, its held notes and its keyboard state.
In this version the room is the PageStore of one page. A later version can share one room
between the pages of a meeting: the pages then bind its branches with `bind_path`.
"""

import re
from itertools import count

from genro_bag import Bag
from gramlot import PageStore

from .sounds import (DEFAULT_SOUND, FACTORY, GENERAL_MIDI, GENERAL_MIDI_PROGRAMS, MAX_LAYERS, WAVEFORMS,
                     sampled_sound)

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_PATTERN = re.compile(r"([A-Ga-g])([#b]?)(-?\d)")
SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# The knobs of a sound under `synth`: (minimum, maximum).
SOUND_KNOBS = {
    "attack": (0, 2000),
    "decay": (0, 5000),
    "sustain": (0, 100),
    "release": (0, 3000),
    "cutoff": (100, 12000),
    "resonance": (0.1, 20),
    "volume": (0, 100),
    "balance": (-100, 100),
    "vibratoRate": (0.5, 12),
    "vibratoDepth": (0, 100),
}
# The knobs of a sampled sound: its samples bring their own envelope.
SAMPLER_KNOBS = ("cutoff", "resonance", "volume", "balance", "vibratoRate", "vibratoDepth")
# The knobs of one oscillator layer under `synth.layers.<layer>`.
LAYER_KNOBS = {"octave": (-2, 2), "detune": (-50, 50), "level": (0, 100)}
# The knobs of the keyboard, directly under the instrument.
KEYBOARD_KNOBS = {"velocity": (1, 127), "transpose": (-2, 2)}
# The transport: tempo in beats per minute and meter in beats per bar. A beat is a quarter note.
TRANSPORT_KNOBS = {"bpm": (40, 240), "meter": (2, 7)}
# The recorder loop has from 1 to MAX_BARS bars; a track has at most MAX_EVENTS events.
MAX_BARS = 256
MAX_EVENTS = 4096
# Recording rounds the start of a note to this fraction of a beat; "off" keeps the played time.
QUANTIZE = {"off": 0, "1/8": 0.5, "1/16": 0.25}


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
    """One room: `instruments`, `library`, `sounds` and `master`. The page binds them with `dataBinder`."""

    def __init__(self):
        super().__init__()
        self._ids = count(1)
        self._track_ids = count(1)

    def main(self, root):
        super().main(root)
        # The sampled sound of each General MIDI program, when a sample set is installed.
        self.sampled_programs = {}
        self.data.set_item("instruments", Bag())
        self.data.set_item("master", Bag(dict(volume=80)))
        self.data.set_item("transport", Bag(dict(bpm=120, meter=4, playing=False)))
        # `armed` is the selected track; `linked` is the instrument that plays it while it is selected.
        self.data.set_item("recorder", Bag(dict(title="Untitled", bars=2, metronome=True, quantize="1/16",
                                                recording=False, armed=None, linked=None, tracks=Bag())))
        self.data.set_item("sounds", Bag())
        library = Bag()
        library.set_item("gm", Bag(), caption="General MIDI", section=True)
        # The sampler sounds: `add_sampled_sounds` fills it when a sample set is installed.
        library.set_item("sampled", Bag(), caption="Sampled", section=True)
        library.set_item("factory", Bag(), caption="Synth", section=True)
        library.set_item("saved", Bag(), caption="My sounds", section=True)
        self.data.set_item("library", library)
        # General MIDI has one branch for each family; Synth has its sounds directly.
        for index, (family, sounds) in enumerate(GENERAL_MIDI.items()):
            branch = Bag()
            library.set_item(f"gm.c{index}", branch, caption=family)
            for name, build in sounds.items():
                self.add_sound(branch, name, build())
        for name, build in FACTORY.items():
            self.add_sound(library.get_item("factory"), name, build())

    def add_sampled_sounds(self, sample_set, presets):
        """Add the General MIDI presets (bank 0) of a sample set to the Sampled section, by family.
        `presets` are the entries of its `index.json`. A preset name that is already a sound gets
        " (sampled)". The MIDI import then plays each program with its sampled sound."""
        families = list(GENERAL_MIDI)
        sampled = self.data.get_item("library.sampled")
        with self.lock:
            for preset in sorted(presets, key=lambda item: item["program"]):
                if preset["bank"] != 0:
                    continue
                family = preset["program"] // 8
                if sampled.get_node(f"c{family}") is None:
                    sampled.set_item(f"c{family}", Bag(), caption=families[family])
                name = preset["name"]
                if name in self.sound_names():
                    name = f"{name} (sampled)"
                # The menu shows the preset name; the sound name stays unique for the MCP tools.
                self.add_sound(sampled.get_item(f"c{family}"), name, sampled_sound(sample_set, preset["key"]),
                               caption=preset["name"])
                self.sampled_programs[preset["program"]] = name

    def add_sound(self, branch, name, synth, caption=None):
        """Store `synth` under `sounds` and add its entry to the library `branch`. The menu shows
        `caption`, or the name when there is no caption."""
        label = f"s{len(self.data.get_item('sounds'))}"
        self.data.set_item(f"sounds.{label}", synth, name=name)
        branch.set_item(label, None, caption=caption or name, name=name, sound=label)
        return label

    def sound_names(self, engine=None):
        """The names of the sounds in the library, factory sounds first; with `engine`, of that engine only."""
        return [node.attr["name"] for node in self.data.get_item("sounds").get_nodes()
                if engine is None or node.value.get_item("engine") == engine]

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

    def add_instrument(self, name=None, sound=DEFAULT_SOUND):
        """Create one instrument with the sound called `sound` and return its ID."""
        with self.lock:
            instrument_id = f"i{next(self._ids)}"
            synth = self.data.get_item(f"sounds.{self.sound_label(sound)}").deepcopy()
            self.data.set_item(f"instruments.{instrument_id}", Bag(dict(
                name=name or f"Synth {instrument_id[1:]}", preset=sound, synth=synth,
                held=Bag(), hold=False, velocity=100, transpose=0, note=None, midi=None, intensity=None)))
            return instrument_id

    def first_instrument(self):
        """The ID of the first instrument of the page, or None."""
        return next(iter(self.data.get_item("instruments").keys()), None)

    def remove_instrument(self, instrument_id):
        """Remove one instrument: the page stops its voices and drops its panel.
        The first instrument of the page stays: the page always has one."""
        with self.lock:
            self.instrument(instrument_id)
            if instrument_id == self.first_instrument():
                raise ValueError("The first instrument cannot be removed")
            if self.data.get_item("recorder.linked") == instrument_id:
                self.arm_track(None, None)
            self.data.get_item("instruments").pop_node(instrument_id)

    def load_synth(self, path, synth):
        """Write a copy of `synth` at `path` (an instrument or a track): the knobs of `synth` one by one,
        `layers` as a whole, because the new sound can have another number of oscillators."""
        for node in synth.get_nodes():
            self.data.set_item(f"{path}.{node.label}", node.value.deepcopy() if isinstance(node.value, Bag)
                               else node.value)

    def select_sound(self, instrument_id, name):
        """Load the sound called `name` into one instrument. The knobs of the page follow it.
        The knobs of `synth` change one by one; `layers` changes as a whole, because the sound
        can have another number of oscillators."""
        with self.lock:
            self.instrument(instrument_id)
            synth = self.data.get_item(f"sounds.{self.sound_label(name)}")
            for node in synth.get_nodes():
                path = f"instruments.{instrument_id}.synth.{node.label}"
                self.data.set_item(path, node.value.deepcopy() if isinstance(node.value, Bag) else node.value)
            self.data.set_item(f"instruments.{instrument_id}.preset", name)

    def layers(self, instrument_id):
        """The oscillator layers of one instrument."""
        return self.instrument(instrument_id).get_item("synth.layers")

    def sampled(self, instrument_id):
        """Whether the sound of one instrument is a sampled sound."""
        return self.instrument(instrument_id).get_item("synth.engine") == "sampler"

    def add_oscillator(self, instrument_id, waveform="sine", octave=0, detune=0, level=70):
        """Add one oscillator layer to an instrument and return its label. Its number follows the highest one."""
        if waveform not in WAVEFORMS:
            raise ValueError(f"waveform must be one of {', '.join(WAVEFORMS)}")
        checked("octave", octave, LAYER_KNOBS["octave"])
        checked("detune", detune, LAYER_KNOBS["detune"])
        checked("level", level, LAYER_KNOBS["level"])
        with self.lock:
            if self.sampled(instrument_id):
                raise ValueError("A sampled sound has no oscillators: choose a synthesizer sound first")
            layers = self.layers(instrument_id)
            if len(layers) >= MAX_LAYERS:
                raise ValueError(f"An instrument has at most {MAX_LAYERS} oscillators")
            label = f"osc{max((int(key[3:]) for key in layers.keys()), default=0) + 1}"
            layers.set_item(label, Bag(dict(on=True, waveform=waveform, octave=octave, detune=detune, level=level)))
            return label

    def remove_oscillator(self, instrument_id, layer):
        """Remove one oscillator layer. The last layer of an instrument stays."""
        with self.lock:
            layers = self.layers(instrument_id)
            if layers.get_node(layer) is None:
                raise ValueError(f"Unknown oscillator {layer!r}. Oscillators: {', '.join(layers.keys())}")
            if len(layers) == 1:
                raise ValueError("An instrument keeps at least one oscillator")
            layers.pop_node(layer)

    def set_knobs(self, instrument_id, sound=None, layers=None, keyboard=None):
        """Set knobs of one instrument. Every value is checked before the first write.

        `sound` maps SOUND_KNOBS names to values. `layers` maps the label of an existing oscillator
        to a mapping with `on`, `waveform` and LAYER_KNOBS names. `keyboard` maps KEYBOARD_KNOBS names to values.
        """
        writes = []
        known = list(self.layers(instrument_id).keys())
        allowed = SAMPLER_KNOBS if self.sampled(instrument_id) else SOUND_KNOBS
        for name, value in (sound or {}).items():
            if name not in allowed:
                raise ValueError(f"Unknown sound knob {name!r} for this sound. Known: {', '.join(allowed)}")
            writes.append((f"synth.{name}", checked(name, value, SOUND_KNOBS[name])))
        for layer, values in (layers or {}).items():
            if layer not in known:
                raise ValueError(f"Unknown oscillator {layer!r}. Oscillators: {', '.join(known)}")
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

    def set_master(self, volume):
        """Set the Master volume, 0-100: the output of every instrument."""
        checked("volume", volume, (0, 100))
        with self.lock:
            self.data.set_item("master.volume", volume)

    def press(self, instrument_id, midi, intensity):
        """Hold one note with `intensity` 1-127: the page starts its voice and lights its key."""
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

    def set_transport(self, bpm=None, meter=None):
        """Set the tempo (beats per minute) and the meter (beats per bar). The browser keeps the beat."""
        writes = {name: checked(name, value, TRANSPORT_KNOBS[name])
                  for name, value in (("bpm", bpm), ("meter", meter)) if value is not None}
        if "meter" in writes and not isinstance(writes["meter"], int):
            raise ValueError("meter must be a whole number of beats")
        with self.lock:
            for name, value in writes.items():
                self.data.set_item(f"transport.{name}", value)

    def play(self):
        """Start the transport: the page plays the tracks of the recorder from their first beat, in a loop."""
        with self.lock:
            self.data.set_item("transport.playing", True)

    def stop(self):
        """Stop the transport and the recording, and release every held note."""
        with self.lock:
            self.data.set_item("transport.playing", False)
            self.data.set_item("recorder.recording", False)
            for instrument_id in self.data.get_item("instruments").keys():
                self.release_all(instrument_id)

    def new_song(self, title):
        """Start a new song called `title`: no tracks, the transport stopped, a loop of 2 bars."""
        if not isinstance(title, str) or not title.strip():
            raise ValueError("A song needs a name")
        with self.lock:
            self.arm_track(None, None)
            self.data.set_item("transport.playing", False)
            self.data.set_item("recorder.recording", False)
            self.data.set_item("recorder.tracks", Bag())
            self.data.set_item("recorder.bars", 2)
            self.data.set_item("recorder.title", title.strip())

    def track(self, track_id):
        """The Bag of one track, or a ValueError that names the tracks of the recorder."""
        track = self.data.get_item(f"recorder.tracks.{track_id}")
        if not isinstance(track, Bag):
            known = ", ".join(self.data.get_item("recorder.tracks").keys()) or "none"
            raise ValueError(f"Unknown track {track_id!r}. Tracks: {known}")
        return track

    def set_recorder(self, bars=None, quantize=None, metronome=None):
        """Set the loop length in bars, the quantize of a recording and the metronome."""
        if bars is not None:
            checked("bars", bars, (1, MAX_BARS))
            if not isinstance(bars, int):
                raise ValueError("bars must be a whole number")
        if quantize is not None and quantize not in QUANTIZE:
            raise ValueError(f"quantize must be one of {', '.join(QUANTIZE)}")
        if metronome is not None and not isinstance(metronome, bool):
            raise ValueError("metronome must be true or false")
        with self.lock:
            for name, value in (("bars", bars), ("quantize", quantize), ("metronome", metronome)):
                if value is not None:
                    self.data.set_item(f"recorder.{name}", value)

    def add_track(self, sound=DEFAULT_SOUND):
        """Add an empty track with a copy of the sound called `sound`, and return its ID.
        A track has no name: the page shows its sound."""
        with self.lock:
            synth = self.data.get_item(f"sounds.{self.sound_label(sound)}").deepcopy()
            track_id = f"t{next(self._track_ids)}"
            self.data.set_item(f"recorder.tracks.{track_id}", Bag(dict(
                preset=sound, synth=synth, muted=False, events=Bag())))
            return track_id

    def set_track_sound(self, track_id, name):
        """Give a track a copy of the sound called `name`. A selected track also loads it into its instrument."""
        with self.lock:
            self.track(track_id)
            synth = self.data.get_item(f"sounds.{self.sound_label(name)}")
            self.data.set_item(f"recorder.tracks.{track_id}.synth", synth.deepcopy())
            self.data.set_item(f"recorder.tracks.{track_id}.preset", name)
            linked = self.data.get_item("recorder.linked")
            if self.data.get_item("recorder.armed") == track_id and linked:
                self.select_sound(linked, name)

    def arm_track(self, track_id, instrument_id):
        """Select a track for playing and recording on an instrument, or none with `track_id` None.

        The instrument takes the sound of the track: the keys sound as the recording will. While the track
        is selected it plays through that instrument, so a change of a knob is heard at once. The previous
        selected track keeps the sound of the instrument when the selection changes.
        """
        with self.lock:
            armed, linked = self.data.get_item("recorder.armed"), self.data.get_item("recorder.linked")
            if armed and linked and self.data.get_node(f"recorder.tracks.{armed}") is not None \
                    and self.data.get_node(f"instruments.{linked}") is not None:
                self.load_synth(f"recorder.tracks.{armed}.synth", self.data.get_item(f"instruments.{linked}.synth"))
                self.data.set_item(f"recorder.tracks.{armed}.preset", self.data.get_item(f"instruments.{linked}.preset"))
            if track_id is None:
                self.data.set_item("recorder.armed", None)
                self.data.set_item("recorder.linked", None)
                return
            track = self.track(track_id)
            self.instrument(instrument_id)
            self.load_synth(f"instruments.{instrument_id}.synth", track.get_item("synth"))
            self.data.set_item(f"instruments.{instrument_id}.preset", track.get_item("preset"))
            self.data.set_item("recorder.armed", track_id)
            self.data.set_item("recorder.linked", instrument_id)

    def remove_track(self, track_id):
        with self.lock:
            self.track(track_id)
            if self.data.get_item("recorder.armed") == track_id:
                self.data.set_item("recorder.armed", None)
                self.data.set_item("recorder.linked", None)
            self.data.get_item("recorder.tracks").pop_node(track_id)

    def set_track(self, track_id, events, sound=None, muted=None):
        """Replace the events of a track; optionally change its sound and mute.

        Each event is a mapping with `at` (start beat from 0), `length` (beats), `notes` (names or MIDI
        numbers, played together) and an optional `velocity` 1-127. A beat is a quarter note.
        """
        if len(events) > MAX_EVENTS:
            raise ValueError(f"A track has at most {MAX_EVENTS} events")
        beats = self.data.get_item("recorder.bars") * self.data.get_item("transport.meter")
        rows = Bag()
        for index, event in enumerate(events, start=1):
            unknown = set(event) - {"at", "length", "notes", "velocity"}
            if unknown:
                raise ValueError(f"Event {index}: unknown keys {', '.join(sorted(unknown))}")
            at = checked(f"event {index} at", event.get("at"), (0, beats - 0.001))
            length = checked(f"event {index} length", event.get("length"), (0.01, beats))
            if at + length > beats:
                raise ValueError(f"Event {index} ends at beat {at + length:g}, after the end of the loop at beat "
                                 f"{beats:g}: shorten it or set a longer loop with set_recorder")
            notes = event.get("notes")
            if not isinstance(notes, list) or not notes:
                raise ValueError(f"Event {index}: notes must be a nonempty list")
            velocity = checked(f"event {index} velocity", event.get("velocity", 100), (1, 127))
            rows.set_item(f"e{index}", Bag(dict(at=at, length=length, notes=[midi_number(note) for note in notes],
                                                velocity=velocity)))
        with self.lock:
            track = self.track(track_id)
            if sound is not None:
                self.set_track_sound(track_id, sound)
            if muted is not None:
                track.set_item("muted", bool(muted))
            track.set_item("events", rows)

    def clear_track(self, track_id):
        """Remove every event of a track."""
        with self.lock:
            self.track(track_id).set_item("events", Bag())

    def tracks(self):
        """The tracks of the recorder as plain values, with the beats of the loop."""
        meter = self.data.get_item("transport.meter")
        recorder = self.data.get_item("recorder")
        return dict(title=recorder.get_item("title"), bars=recorder.get_item("bars"),
                    beats=recorder.get_item("bars") * meter,
                    selected=recorder.get_item("armed"),
                    tracks=[dict(id=node.label, sound=node.value.get_item("preset"), muted=node.value.get_item("muted"),
                                 events=len(node.value.get_item("events")))
                            for node in recorder.get_item("tracks").get_nodes()])

    def import_tracks(self, song):
        """Replace the tracks with the parts of an imported song and set tempo, meter and loop length.

        `song` has `bpm`, `meter` (quarter-note beats per bar), `beats` (the end of the last note) and
        `parts`: each with `program` (General MIDI), `drums` and `notes` as [beat, length, midi,
        velocity]. A part of the drum channel is left out: the recorder has no drums yet.
        The answer counts the tracks, the notes and the parts left out.
        """
        meter = max(2, min(7, int(song["meter"])))
        bars = max(1, min(MAX_BARS, -(-int(song["beats"] * 1000) // (meter * 1000))))
        beats = bars * meter
        with self.lock:
            self.arm_track(None, None)
            self.data.set_item("transport.playing", False)
            self.data.set_item("recorder.recording", False)
            self.data.set_item("recorder.tracks", Bag())
            self.data.set_item("transport.meter", meter)
            self.data.set_item("transport.bpm", max(40, min(240, round(song["bpm"]))))
            self.data.set_item("recorder.bars", bars)
            if song.get("title"):
                self.data.set_item("recorder.title", song["title"])
            imported, notes, skipped = 0, 0, 0
            for part in song["parts"]:
                if part["drums"] or not part["notes"]:
                    skipped += 1
                    continue
                program = int(part["program"])
                # The General MIDI program of the part names its sound: sampled when a sample set has it.
                track_id = self.add_track(self.sampled_programs.get(program, GENERAL_MIDI_PROGRAMS[program]))
                rows = Bag()
                for index, (at, length, midi, velocity) in enumerate(part["notes"][:MAX_EVENTS], start=1):
                    if 0 <= at < beats:
                        rows.set_item(f"e{index}", Bag(dict(at=at, length=min(length, beats), notes=[int(midi)],
                                                            velocity=int(velocity))))
                self.data.set_item(f"recorder.tracks.{track_id}.events", rows)
                imported += 1
                notes += len(rows)
            return dict(tracks=imported, notes=notes, skipped=skipped, bars=bars)

    def status(self):
        """The instruments of the room with their sound and their held notes, as plain values."""
        result = []
        for node in self.data.get_item("instruments").get_nodes():
            instrument = node.value
            held = instrument.get_item("held")
            result.append(dict(id=node.label, name=instrument.get_item("name"),
                               sound=instrument.get_item("preset"),
                               oscillators=list(instrument.get_item("synth.layers").keys()),
                               held=[note_name(int(entry.label[1:])) for entry in held.get_nodes() if entry.value]))
        return result
