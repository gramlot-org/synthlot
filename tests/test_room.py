"""The room store: instruments, sounds, knobs and held notes."""

import pytest

from synthlot.room import LAYER_KNOBS, SOUND_KNOBS, Room, midi_number, note_name
from synthlot.sounds import GENERAL_MIDI, GENERAL_MIDI_PROGRAMS, WAVEFORMS


@pytest.fixture
def room():
    store = Room()
    store.start()
    yield store
    store.close()


@pytest.mark.parametrize("note, midi", [("C4", 60), ("A4", 69), ("F#3", 54), ("Bb2", 46), ("c-1", 0), (72, 72)])
def test_midi_number(note, midi):
    assert midi_number(note) == midi


@pytest.mark.parametrize("note", ["H4", "C", "C#", 128, -1, "A9"])
def test_midi_number_refuses(note):
    with pytest.raises(ValueError):
        midi_number(note)


def test_note_name():
    assert note_name(61) == "C#4"


def test_add_instrument_copies_the_sound(room):
    first = room.add_instrument()
    second = room.add_instrument(name="Piano", sound="Electric Piano 1")
    assert (first, second) == ("i1", "i2")
    assert room.data.get_item("instruments.i1.preset") == "Init saw"
    assert room.data.get_item("instruments.i2.name") == "Piano"
    room.set_knobs("i2", sound={"cutoff": 500})
    # The instrument owns a copy: the library sound stays as it was.
    label = room.sound_label("Electric Piano 1")
    assert room.data.get_item(f"sounds.{label}.cutoff") == 4000


def test_envelope_decay_and_sustain(room):
    room.add_instrument(sound="Acoustic Grand Piano")
    assert room.data.get_item("instruments.i1.synth.decay") == 3000
    assert room.data.get_item("instruments.i1.synth.sustain") == 0
    room.select_sound("i1", "Drawbar Organ")
    # A sound without a decay holds the peak.
    assert room.data.get_item("instruments.i1.synth.sustain") == 100
    room.set_knobs("i1", sound={"decay": 800, "sustain": 40})
    assert room.data.get_item("instruments.i1.synth.decay") == 800
    with pytest.raises(ValueError, match="sustain"):
        room.set_knobs("i1", sound={"sustain": 120})


def test_select_sound(room):
    room.add_instrument()
    room.select_sound("i1", "Drawbar Organ")
    assert room.data.get_item("instruments.i1.preset") == "Drawbar Organ"
    assert list(room.layers("i1").keys()) == ["osc1", "osc2", "osc3"]
    with pytest.raises(ValueError, match="Unknown sound"):
        room.select_sound("i1", "Nope")
    with pytest.raises(ValueError, match="Unknown instrument"):
        room.select_sound("i9", "Drawbar Organ")


def test_set_knobs_checks_every_value_first(room):
    room.add_instrument()
    with pytest.raises(ValueError, match="cutoff"):
        room.set_knobs("i1", sound={"volume": 10, "cutoff": 5})
    assert room.data.get_item("instruments.i1.synth.volume") == 70
    room.add_oscillator("i1")
    room.set_knobs("i1", sound={"volume": 10}, layers={"osc2": {"on": True, "waveform": "square", "level": 40}},
                   keyboard={"transpose": -1})
    assert room.data.get_item("instruments.i1.synth.volume") == 10
    assert room.data.get_item("instruments.i1.synth.layers.osc2.waveform") == "square"
    assert room.data.get_item("instruments.i1.transpose") == -1
    with pytest.raises(ValueError, match="waveform"):
        room.set_knobs("i1", layers={"osc1": {"waveform": "noise"}})
    with pytest.raises(ValueError, match="Unknown oscillator"):
        room.set_knobs("i1", layers={"osc4": {"on": True}})


def test_press_and_release(room):
    room.add_instrument()
    room.press("i1", 60, 90)
    room.press("i1", 64, 90)
    assert room.status()[0]["held"] == ["C4", "E4"]
    room.release("i1", 60)
    assert room.status()[0]["held"] == ["E4"]
    room.release_all("i1")
    assert room.status()[0]["held"] == []


def test_remove_instrument(room):
    room.add_instrument()
    room.add_instrument()
    room.add_instrument()
    room.remove_instrument("i2")
    assert [entry["id"] for entry in room.status()] == ["i1", "i3"]
    with pytest.raises(ValueError, match="Unknown instrument"):
        room.remove_instrument("i2")
    with pytest.raises(ValueError, match="first instrument"):
        room.remove_instrument("i1")


def test_save_sound(room):
    room.add_instrument()
    room.set_knobs("i1", sound={"cutoff": 1234})
    room.save_sound("i1", "Mine")
    assert room.sound_names()[-1] == "Mine"
    assert room.data.get_item(f"sounds.{room.sound_label('Mine')}.cutoff") == 1234
    assert room.data.get_item("library.saved").get_node(room.sound_label("Mine")).attr["caption"] == "Mine"


def test_master_volume(room):
    assert room.data.get_item("master.volume") == 80
    room.set_master(30)
    assert room.data.get_item("master.volume") == 30
    with pytest.raises(ValueError, match="volume"):
        room.set_master(101)


def test_oscillators(room):
    room.add_instrument()
    assert list(room.layers("i1").keys()) == ["osc1"]
    assert room.add_oscillator("i1", waveform="square", octave=1) == "osc2"
    assert room.add_oscillator("i1") == "osc3"
    room.remove_oscillator("i1", "osc2")
    # A new label follows the highest one: labels of removed layers are not reused before it.
    assert room.add_oscillator("i1") == "osc4"
    with pytest.raises(ValueError, match="waveform"):
        room.add_oscillator("i1", waveform="noise")
    for _ in range(5):
        room.add_oscillator("i1")
    with pytest.raises(ValueError, match="at most 8"):
        room.add_oscillator("i1")
    for label in list(room.layers("i1").keys())[1:]:
        room.remove_oscillator("i1", label)
    with pytest.raises(ValueError, match="at least one"):
        room.remove_oscillator("i1", "osc1")


def test_select_sound_replaces_the_oscillators(room):
    room.add_instrument()
    room.select_sound("i1", "Drawbar Organ")
    assert list(room.layers("i1").keys()) == ["osc1", "osc2", "osc3"]
    room.select_sound("i1", "Acid")
    assert list(room.layers("i1").keys()) == ["osc1"]


def test_transport(room):
    room.set_transport(bpm=90, meter=3)
    assert room.data.get_item("transport.bpm") == 90
    assert room.data.get_item("transport.meter") == 3
    with pytest.raises(ValueError, match="bpm"):
        room.set_transport(bpm=300)
    with pytest.raises(ValueError, match="whole"):
        room.set_transport(meter=3.5)
    room.add_instrument()
    room.press("i1", 60, 100)
    room.play()
    assert room.data.get_item("transport.playing") is True
    room.stop()
    assert room.data.get_item("transport.playing") is False
    assert room.status()[0]["held"] == []


def test_tracks(room):
    assert room.add_track() == "t1"
    assert room.add_track("Electric Piano 1") == "t2"
    assert room.add_track("Sub bass") == "t3"
    room.set_track("t2", [{"at": 0, "length": 4, "notes": ["C3", "E3", 55]},
                          {"at": 4.5, "length": 0.5, "notes": ["F3"], "velocity": 80}])
    events = room.data.get_item("recorder.tracks.t2.events")
    assert list(events.get_item("e1.notes").values()) == [48, 52, 55]
    assert events.get_item("e2.velocity") == 80
    summary = room.tracks()
    assert (summary["bars"], summary["beats"], summary["selected"]) == (2, 8, None)
    assert [(track["id"], track["sound"], track["events"]) for track in summary["tracks"]] == [
        ("t1", "Init saw", 0), ("t2", "Electric Piano 1", 2), ("t3", "Sub bass", 0)]
    for wrong, message in [({"at": 8, "length": 1, "notes": ["C3"]}, "at"),
                           ({"at": 0, "length": 0, "notes": ["C3"]}, "length"),
                           ({"at": 0, "length": 1, "notes": []}, "notes"),
                           ({"at": 0, "length": 1, "notes": ["C3"], "pitch": 3}, "unknown"),
                           ({"at": 6, "length": 4, "notes": ["C3"]}, "after the end of the loop")]:
        with pytest.raises(ValueError, match=message):
            room.set_track("t2", [wrong])
    room.set_track("t1", [], sound="Drawbar Organ")
    assert room.data.get_item("recorder.tracks.t1.preset") == "Drawbar Organ"
    assert len(room.data.get_item("recorder.tracks.t1.synth.layers")) == 3
    room.clear_track("t2")
    assert len(room.data.get_item("recorder.tracks.t2.events")) == 0
    room.remove_track("t3")
    with pytest.raises(ValueError, match="Unknown track"):
        room.set_track("t3", [])


def test_selected_track_plays_through_an_instrument(room):
    room.add_instrument()
    room.add_track("Drawbar Organ")
    room.add_track("Acid")
    room.arm_track("t1", "i1")
    # The instrument takes the sound of the selected track.
    assert room.data.get_item("instruments.i1.preset") == "Drawbar Organ"
    assert (room.data.get_item("recorder.armed"), room.data.get_item("recorder.linked")) == ("t1", "i1")
    # A change on the instrument goes back to the track when the selection changes.
    room.set_knobs("i1", sound={"cutoff": 1234})
    room.arm_track("t2", "i1")
    assert room.data.get_item("recorder.tracks.t1.synth.cutoff") == 1234
    assert room.data.get_item("instruments.i1.preset") == "Acid"
    # A new sound for the selected track also goes to its instrument.
    room.set_track_sound("t2", "Bells")
    assert room.data.get_item("instruments.i1.preset") == "Bells"
    room.arm_track(None, None)
    assert room.data.get_item("recorder.armed") is None
    assert room.data.get_item("recorder.tracks.t2.preset") == "Bells"
    # Removing the linked instrument clears the selection. The first instrument stays: a second one goes.
    room.add_instrument()
    room.arm_track("t1", "i2")
    room.remove_instrument("i2")
    assert room.data.get_item("recorder.linked") is None


def test_recorder_settings(room):
    room.set_recorder(bars=4, quantize="1/8", metronome=False)
    assert room.data.get_item("recorder.bars") == 4
    assert room.data.get_item("recorder.quantize") == "1/8"
    assert room.data.get_item("recorder.metronome") is False
    with pytest.raises(ValueError, match="bars"):
        room.set_recorder(bars=257)
    with pytest.raises(ValueError, match="quantize"):
        room.set_recorder(quantize="1/3")


def test_import_tracks(room):
    room.add_track("Drawbar Organ")
    song = {"bpm": 225, "meter": 6, "beats": 13.5, "parts": [
        {"name": "Bass", "program": 33, "drums": False, "notes": [[0, 1, 40, 100], [1.5, 1, 45, 90]]},
        {"name": "", "program": 53, "drums": False, "notes": [[0, 6, 64, 80]]},
        {"name": "Drums", "program": 0, "drums": True, "notes": [[0, 0.5, 36, 120]]},
        {"name": "Silent", "program": 0, "drums": False, "notes": []}]}
    assert room.import_tracks(song) == {"tracks": 2, "notes": 3, "skipped": 2, "bars": 3}
    assert (room.data.get_item("transport.bpm"), room.data.get_item("transport.meter")) == (225, 6)
    summary = room.tracks()
    # Program 33 is Electric Bass (finger), program 53 is Voice Oohs.
    assert [(track["sound"], track["events"]) for track in summary["tracks"]] == [
        ("Electric Bass (finger)", 2), ("Voice Oohs", 1)]


def test_new_song(room):
    room.add_track("Drawbar Organ")
    room.data.set_item("recorder.bars", 8)
    room.new_song("  Blues in E  ")
    summary = room.tracks()
    assert (summary["title"], summary["bars"], summary["tracks"]) == ("Blues in E", 2, [])
    with pytest.raises(ValueError, match="name"):
        room.new_song(" ")


def test_general_midi_library(room):
    """128 programs in 16 families of 8, each a sound of the library with every knob in its range."""
    assert len(GENERAL_MIDI_PROGRAMS) == 128 and [len(family) for family in GENERAL_MIDI.values()] == [8] * 16
    assert GENERAL_MIDI_PROGRAMS[0] == "Acoustic Grand Piano" and GENERAL_MIDI_PROGRAMS[127] == "Gunshot"
    for name in GENERAL_MIDI_PROGRAMS:
        synth = room.data.get_item(f"sounds.{room.sound_label(name)}")
        for knob, (low, high) in SOUND_KNOBS.items():
            assert low <= synth.get_item(knob) <= high, (name, knob)
        for layer in synth.get_item("layers").values():
            assert layer.get_item("waveform") in WAVEFORMS, name
            for knob, (low, high) in LAYER_KNOBS.items():
                assert low <= layer.get_item(knob) <= high, (name, knob)
    library = room.data.get_item("library")
    assert [node.attr["caption"] for node in library.get_nodes()] == ["General MIDI", "Sampled", "Synth", "My sounds"]
    assert library.get_item("gm.c0").get_nodes()[0].attr["caption"] == "Acoustic Grand Piano"


def test_sampled_sounds(room):
    """The General MIDI presets of a sample set become sampled sounds; drum kits stay out for now."""
    room.add_sampled_sounds("set", [
        {"key": "0-0", "name": "Grand Piano", "bank": 0, "program": 0},
        {"key": "0-73", "name": "Flute", "bank": 0, "program": 73},
        {"key": "128-0", "name": "Standard", "bank": 128, "program": 0}])
    sampled = room.data.get_item("library.sampled")
    assert [node.attr["caption"] for node in sampled.get_nodes()] == ["Piano", "Pipe"]
    # "Flute" is already the General MIDI synthesizer sound: the menu shows "Flute", the name is unique.
    entry = room.data.get_item("library.sampled.c9").get_nodes()[0]
    assert (entry.attr["caption"], entry.attr["name"]) == ("Flute", "Flute (sampled)")
    assert room.sound_names(engine="sampler") == ["Grand Piano", "Flute (sampled)"]
    room.add_instrument(sound="Grand Piano")
    synth = room.data.get_item("instruments.i1.synth")
    assert (synth.get_item("engine"), synth.get_item("sampleSet"), synth.get_item("samplePreset")) == (
        "sampler", "set", "0-0")
    room.set_knobs("i1", sound={"cutoff": 3000})
    with pytest.raises(ValueError, match="attack"):
        room.set_knobs("i1", sound={"attack": 10})
    with pytest.raises(ValueError, match="no oscillators"):
        room.add_oscillator("i1")
    # A synthesizer sound brings back the engine, the envelope and the oscillators.
    room.select_sound("i1", "Init saw")
    assert room.data.get_item("instruments.i1.synth.engine") == "synth"
    room.import_tracks({"bpm": 120, "meter": 4, "beats": 4, "parts": [
        {"program": 0, "drums": False, "notes": [[0, 1, 60, 100]]},
        {"program": 1, "drums": False, "notes": [[0, 1, 62, 100]]}]})
    assert [track["sound"] for track in room.tracks()["tracks"]] == ["Grand Piano", "Bright Acoustic Piano"]
