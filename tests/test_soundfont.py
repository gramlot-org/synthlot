"""The SoundFont converter, on a small SF3 file written by the test: one preset, one instrument, one sample."""

import json
import struct

import pytest

from gramlot_synth.soundfont import (ATTACK_VOL, ATTENUATION, INSTRUMENT, KEY_RANGE, ROOT_KEY, SAMPLE_ID,
                                     SAMPLE_MODES, SoundFont, build, zones_of)

OGG = b"OggS1234"


def chunk(chunk_id, body):
    return chunk_id + struct.pack("<I", len(body)) + body + (b"\0" if len(body) % 2 else b"")


def riff_list(kind, *chunks):
    return chunk(b"LIST", kind + b"".join(chunks))


def generator(operator, value):
    if isinstance(value, tuple):
        return struct.pack("<HBB", operator, *value)
    return struct.pack("<Hh", operator, value)


def name(text):
    return text.encode("latin-1").ljust(20, b"\0")


@pytest.fixture
def sf3(tmp_path):
    """Preset "Test" (bank 0, program 5): keys 40-80, 5 dB of attenuation, instrument 0. Instrument "Inst":
    a global zone with a one second attack, then keys 60-127 on sample 0, looped, root key 60."""
    pgen = [generator(KEY_RANGE, (40, 80)), generator(ATTENUATION, 50), generator(INSTRUMENT, 0)]
    igen = [generator(ATTACK_VOL, 0), generator(KEY_RANGE, (60, 127)), generator(ROOT_KEY, 60),
            generator(SAMPLE_MODES, 1), generator(SAMPLE_ID, 0)]
    pdta = riff_list(
        b"pdta",
        chunk(b"phdr", struct.pack("<20sHHHIII", name("Test"), 5, 0, 0, 0, 0, 0)
              + struct.pack("<20sHHHIII", name("EOP"), 0, 0, 1, 0, 0, 0)),
        chunk(b"pbag", struct.pack("<HH", 0, 0) + struct.pack("<HH", len(pgen), 0)),
        chunk(b"pmod", bytes(10)),
        chunk(b"pgen", b"".join(pgen) + bytes(4)),
        chunk(b"inst", struct.pack("<20sH", name("Inst"), 0) + struct.pack("<20sH", name("EOI"), 2)),
        chunk(b"ibag", struct.pack("<HH", 0, 0) + struct.pack("<HH", 1, 0) + struct.pack("<HH", len(igen), 0)),
        chunk(b"imod", bytes(10)),
        chunk(b"igen", b"".join(igen) + bytes(4)),
        # A mono sample (1) compressed with Ogg Vorbis (0x10): its loop is 2 to 6 frames at 8000 Hz.
        chunk(b"shdr", struct.pack("<20sIIIIIBbHH", name("S"), 0, len(OGG), 2, 6, 8000, 60, 0, 0, 0x11)
              + struct.pack("<20sIIIIIBbHH", name("EOS"), 0, 0, 0, 0, 0, 0, 0, 0, 0)))
    body = b"sfbk" + riff_list(b"INFO", chunk(b"ifil", struct.pack("<HH", 2, 4))) + riff_list(
        b"sdta", chunk(b"smpl", OGG)) + pdta
    path = tmp_path / "test.sf3"
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    return path


def test_zones(sf3):
    soundfont = SoundFont(sf3)
    (preset,) = soundfont.presets
    assert (preset.name, preset.bank, preset.program) == ("Test", 0, 5)
    (zone,) = zones_of(soundfont, preset)
    # The key range is the common part of the preset (40-80) and of the instrument zone (60-127).
    assert zone["keys"] == [60, 80] and zone["root"] == 60 and zone["sample"] == 0
    assert zone["loop"] is True and zone["loopStart"] == 2 / 8000 and zone["loopEnd"] == 6 / 8000
    # The global zone gives the attack; the preset adds 50 centibels of attenuation (0.4 of it applies).
    assert zone["attack"] == 1.0 and zone["gain"] == pytest.approx(10 ** -0.1, abs=1e-4)


def test_build(sf3, tmp_path):
    target = tmp_path / "set"
    assert build(sf3, target) == {"presets": 1, "samples": 1}
    index = json.loads((target / "index.json").read_text())
    assert index["presets"] == [{"key": "0-5", "name": "Test", "bank": 0, "program": 5}]
    assert (target / "samples" / "0.ogg").read_bytes() == OGG
    assert len(json.loads((target / "presets" / "0-5.json").read_text())["zones"]) == 1


def test_not_a_soundfont(tmp_path):
    path = tmp_path / "other.bin"
    path.write_bytes(b"not a soundfont")
    with pytest.raises(ValueError, match="not a SoundFont"):
        SoundFont(path)
