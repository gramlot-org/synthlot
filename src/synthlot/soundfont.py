# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""Convert a SoundFont (SF2 or SF3) into the sample set that the browser sampler plays.

The reader follows the SoundFont 2.04 specification: a RIFF `sfbk` file with the sample data in `sdta`
and the presets in `pdta`. An SF3 file has the same structure, but each sample is an Ogg Vorbis stream:
its `start` and `end` are byte offsets in `smpl`, and its loop points are frames from its own start.

`build` writes one folder:

- `index.json`: the presets, by bank and program, with their names;
- `presets/<bank>-<program>.json`: the zones of a preset;
- `samples/<id>.ogg`: each sample once, shared by every zone that plays it;
- `LICENSE.md`: the license text of the SoundFont, when the caller gives it.

A zone holds what the browser needs to play one note: the key and velocity ranges, the sample, its root
key and tuning, its loop, its level, its pan and its volume envelope in seconds.
"""

import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

# Generator operators of the SoundFont 2.04 specification, section 8.1.2.
START_OFFSET, END_OFFSET, LOOP_START_OFFSET, LOOP_END_OFFSET = 0, 1, 2, 3
START_COARSE, END_COARSE, LOOP_START_COARSE, LOOP_END_COARSE = 4, 12, 45, 50
PAN = 17
DELAY_VOL, ATTACK_VOL, HOLD_VOL, DECAY_VOL, SUSTAIN_VOL, RELEASE_VOL = 33, 34, 35, 36, 37, 38
INSTRUMENT, KEY_RANGE, VEL_RANGE = 41, 43, 44
ATTENUATION, COARSE_TUNE, FINE_TUNE, SAMPLE_ID, SAMPLE_MODES = 48, 51, 52, 53, 54
SCALE_TUNING, ROOT_KEY = 56, 58
RANGES = {KEY_RANGE, VEL_RANGE}
UNSIGNED = {INSTRUMENT, SAMPLE_ID, SAMPLE_MODES, SCALE_TUNING}
# Generators that a preset zone adds to the instrument zone (section 9.4). The others stay the instrument's.
ADDITIVE = {PAN, DELAY_VOL, ATTACK_VOL, HOLD_VOL, DECAY_VOL, SUSTAIN_VOL, RELEASE_VOL, ATTENUATION,
            COARSE_TUNE, FINE_TUNE}
# Default values of the generators the converter reads (section 8.1.3).
DEFAULTS = {DELAY_VOL: -12000, ATTACK_VOL: -12000, HOLD_VOL: -12000, DECAY_VOL: -12000, SUSTAIN_VOL: 0,
            RELEASE_VOL: -12000, PAN: 0, ATTENUATION: 0, COARSE_TUNE: 0, FINE_TUNE: 0, SAMPLE_MODES: 0,
            SCALE_TUNING: 100, ROOT_KEY: -1}
VORBIS = 0x10


@dataclass
class Sample:
    name: str
    start: int
    end: int
    loop_start: int
    loop_end: int
    rate: int
    pitch: int
    correction: int
    kind: int


@dataclass
class Zone:
    generators: dict = field(default_factory=dict)

    def value(self, operator, default=None):
        return self.generators.get(operator, default)


@dataclass
class Preset:
    name: str
    program: int
    bank: int
    global_zone: Zone
    zones: list


@dataclass
class Instrument:
    name: str
    global_zone: Zone
    zones: list


class SoundFont:
    """The presets, instruments and samples of one SoundFont file, and the bytes of its sample data."""

    def __init__(self, path):
        data = Path(path).read_bytes()
        if data[:4] != b"RIFF" or data[8:12] != b"sfbk":
            raise ValueError(f"{path} is not a SoundFont: it has no RIFF sfbk header")
        chunks = self.lists(data, 12, len(data))
        self.smpl = chunks["sdta"]["smpl"]
        pdta = chunks["pdta"]
        self.samples = self.read_samples(pdta["shdr"])
        self.instruments = self.read_instruments(pdta["inst"], pdta["ibag"], pdta["igen"])
        self.presets = self.read_presets(pdta["phdr"], pdta["pbag"], pdta["pgen"])

    @staticmethod
    def lists(data, start, end):
        """The LIST chunks between `start` and `end`, each as a dict of its sub-chunks."""
        result = {}
        offset = start
        while offset < end:
            chunk_id, size = data[offset:offset + 4], struct.unpack_from("<I", data, offset + 4)[0]
            body = offset + 8
            if chunk_id == b"LIST":
                kind = data[body:body + 4].decode("ascii")
                result[kind] = {}
                inner = body + 4
                while inner < body + size:
                    sub_id, sub_size = data[inner:inner + 4], struct.unpack_from("<I", data, inner + 4)[0]
                    result[kind][sub_id.decode("ascii")] = data[inner + 8:inner + 8 + sub_size]
                    inner += 8 + sub_size + (sub_size & 1)
            offset = body + size + (size & 1)
        return result

    @staticmethod
    def name(raw):
        return raw.split(b"\0", 1)[0].decode("latin-1").strip()

    def read_samples(self, shdr):
        samples = []
        for offset in range(0, len(shdr) - 46, 46):  # The last record is the terminal "EOS".
            name, start, end, loop_start, loop_end, rate, pitch, correction, kind = struct.unpack_from(
                "<20sIIIIIBb2xH", shdr, offset)
            samples.append(Sample(self.name(name), start, end, loop_start, loop_end, rate, pitch, correction, kind))
        return samples

    @staticmethod
    def read_zones(bags, generators, first, last):
        """The zones of the bags from `first` to `last` (excluded), each with its generators."""
        zones = []
        for bag in range(first, last):
            gen_start = struct.unpack_from("<H", bags, bag * 4)[0]
            gen_end = struct.unpack_from("<H", bags, (bag + 1) * 4)[0]
            zone = Zone()
            for index in range(gen_start, gen_end):
                operator = struct.unpack_from("<H", generators, index * 4)[0]
                if operator in RANGES:
                    low, high = struct.unpack_from("<BB", generators, index * 4 + 2)
                    zone.generators[operator] = (low, high)
                else:
                    form = "<H" if operator in UNSIGNED else "<h"
                    zone.generators[operator] = struct.unpack_from(form, generators, index * 4 + 2)[0]
            zones.append(zone)
        return zones

    def split_global(self, zones, terminal):
        """A first zone without the terminal generator is the global zone of its preset or instrument."""
        if zones and terminal not in zones[0].generators:
            return zones[0], zones[1:]
        return Zone(), zones

    def read_instruments(self, inst, ibag, igen):
        instruments = []
        for offset in range(0, len(inst) - 22, 22):
            name, bag = struct.unpack_from("<20sH", inst, offset)
            next_bag = struct.unpack_from("<H", inst, offset + 22 + 20)[0]
            global_zone, zones = self.split_global(self.read_zones(ibag, igen, bag, next_bag), SAMPLE_ID)
            instruments.append(Instrument(self.name(name), global_zone, zones))
        return instruments

    def read_presets(self, phdr, pbag, pgen):
        presets = []
        for offset in range(0, len(phdr) - 38, 38):
            name, program, bank, bag = struct.unpack_from("<20sHHH", phdr, offset)
            next_bag = struct.unpack_from("<H", phdr, offset + 38 + 24)[0]
            global_zone, zones = self.split_global(self.read_zones(pbag, pgen, bag, next_bag), INSTRUMENT)
            presets.append(Preset(self.name(name), program, bank, global_zone, zones))
        return presets

    def sample_bytes(self, sample):
        """The bytes of a compressed (Ogg Vorbis) sample, as a file of its own."""
        if not sample.kind & VORBIS:
            raise ValueError(f"Sample {sample.name!r} is not compressed: the converter reads SF3 files only")
        return self.smpl[sample.start:sample.end]


def intersect(first, second):
    """The common part of two (low, high) ranges, or None when they do not meet."""
    low, high = max(first[0], second[0]), min(first[1], second[1])
    return (low, high) if low <= high else None


def seconds(timecents):
    """A time generator in timecents as seconds; -12000 and less is no time."""
    return 0.0 if timecents <= -12000 else round(2 ** (timecents / 1200), 4)


def zones_of(soundfont, preset):
    """The zones a browser plays for `preset`: each instrument zone under each preset zone, with the
    generators of the global zones, the preset values added, and the ranges intersected."""
    result = []
    for preset_zone in preset.zones:
        preset_gens = {**preset.global_zone.generators, **preset_zone.generators}
        instrument = soundfont.instruments[preset_gens[INSTRUMENT]]
        for instrument_zone in instrument.zones:
            gens = {**DEFAULTS, **instrument.global_zone.generators, **instrument_zone.generators}
            keys = intersect(gens.get(KEY_RANGE, (0, 127)), preset_gens.get(KEY_RANGE, (0, 127)))
            velocities = intersect(gens.get(VEL_RANGE, (0, 127)), preset_gens.get(VEL_RANGE, (0, 127)))
            if keys is None or velocities is None:
                continue
            for operator in ADDITIVE & preset_gens.keys():
                gens[operator] += preset_gens[operator]
            sample = soundfont.samples[gens[SAMPLE_ID]]
            root = gens[ROOT_KEY] if gens[ROOT_KEY] >= 0 else sample.pitch
            loop_start = sample.loop_start + gens.get(LOOP_START_OFFSET, 0) + 32768 * gens.get(LOOP_START_COARSE, 0)
            loop_end = sample.loop_end + gens.get(LOOP_END_OFFSET, 0) + 32768 * gens.get(LOOP_END_COARSE, 0)
            result.append(dict(
                keys=list(keys), velocities=list(velocities), sample=gens[SAMPLE_ID], rate=sample.rate,
                root=root, tune=gens[COARSE_TUNE] * 100 + gens[FINE_TUNE] + sample.correction,
                scale=gens[SCALE_TUNING],
                loop=gens[SAMPLE_MODES] in (1, 3), loopStart=loop_start / sample.rate,
                loopEnd=loop_end / sample.rate,
                # Attenuation is in centibels; SoundFont players use 0.4 of it (the EMU8000 convention).
                gain=round(10 ** (-0.4 * gens[ATTENUATION] / 200), 4),
                pan=max(-1.0, min(1.0, gens[PAN] / 500)),
                delay=seconds(gens[DELAY_VOL]), attack=seconds(gens[ATTACK_VOL]), hold=seconds(gens[HOLD_VOL]),
                decay=seconds(gens[DECAY_VOL]),
                sustain=round(10 ** (-max(0, min(1440, gens[SUSTAIN_VOL])) / 200), 4),
                release=seconds(gens[RELEASE_VOL])))
    return result


# General MIDI uses bank 0 for the melodic programs and bank 128 for the drum kits.
GENERAL_MIDI_BANKS = (0, 128)


def build(source, target, license_path=None, banks=GENERAL_MIDI_BANKS):
    """Write the sample set of the presets of `banks` of the SoundFont `source` into the folder `target`.
    The answer counts the presets and the samples written."""
    soundfont = SoundFont(source)
    target = Path(target)
    (target / "presets").mkdir(parents=True, exist_ok=True)
    (target / "samples").mkdir(parents=True, exist_ok=True)
    index, used = [], set()
    for preset in sorted((item for item in soundfont.presets if item.bank in banks),
                         key=lambda item: (item.bank, item.program)):
        zones = zones_of(soundfont, preset)
        used.update(zone["sample"] for zone in zones)
        key = f"{preset.bank}-{preset.program}"
        (target / "presets" / f"{key}.json").write_text(json.dumps(dict(
            name=preset.name, bank=preset.bank, program=preset.program, zones=zones), separators=(",", ":")))
        index.append(dict(key=key, name=preset.name, bank=preset.bank, program=preset.program))
    for sample_id in sorted(used):
        (target / "samples" / f"{sample_id}.ogg").write_bytes(soundfont.sample_bytes(soundfont.samples[sample_id]))
    (target / "index.json").write_text(json.dumps(dict(source=Path(source).name, presets=index), indent=1))
    if license_path:
        (target / "LICENSE.md").write_text(Path(license_path).read_text())
    return dict(presets=len(index), samples=len(used))
