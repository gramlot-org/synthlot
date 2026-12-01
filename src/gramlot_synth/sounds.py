# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The factory sound library. One sound is the value of `instruments.<id>.synth`."""

from genro_bag import Bag

# An instrument has from 1 to MAX_LAYERS oscillator layers: osc1, osc2, ...
MAX_LAYERS = 8
WAVEFORMS = ("sine", "triangle", "sawtooth", "square")
DEFAULT_SOUND = "Init saw"


def sound(attack, release, cutoff, resonance, volume, layers, vibrato=(5, 0), decay=0, sustain=100):
    """One sound: envelope, filter, volume, its oscillator layers and vibrato.

    Each layer is (waveform, octave, detune in cents, level). `vibrato` is (rate in Hz, depth in cents).
    After the attack, the level falls in about `decay` ms to `sustain` percent of the peak.
    With `sustain` 100 the level stays at the peak and `decay` has no effect.
    """
    rate, depth = vibrato
    result = Bag(dict(attack=attack, decay=decay, sustain=sustain, release=release, cutoff=cutoff,
                      resonance=resonance, volume=volume, balance=0, vibratoRate=rate, vibratoDepth=depth))
    oscillators = Bag()
    for index, (waveform, octave, detune, level) in enumerate(layers, start=1):
        oscillators.set_item(f"osc{index}", Bag(dict(on=True, waveform=waveform, octave=octave,
                                                     detune=detune, level=level)))
    result.set_item("layers", oscillators)
    return result


FACTORY = {
    "Keys": {
        "Acoustic piano": lambda: sound(2, 1200, 5000, 1, 70,
                                        [("triangle", 0, 0, 80), ("sawtooth", 0, 2, 20), ("sine", 1, -3, 30),
                                         ("sine", -1, 0, 25)], decay=3000, sustain=0),
        "Organ": lambda: sound(5, 150, 9000, 0.7, 65, [("sine", 0, 0, 80), ("sine", 1, 0, 50), ("sine", -1, 0, 60)]),
        "Electric piano": lambda: sound(5, 700, 4000, 1, 70, [("sine", 0, 0, 80), ("triangle", 1, 3, 25)]),
        "Clav": lambda: sound(2, 150, 3500, 3, 65, [("square", 0, 0, 60), ("triangle", 1, 0, 40)]),
        "Bells": lambda: sound(2, 2500, 8000, 1, 60,
                               [("sine", 0, 0, 70), ("sine", 2, 0, 35), ("triangle", 1, 7, 25)]),
    },
    "Bass": {
        "Sub bass": lambda: sound(5, 200, 800, 1, 80, [("sine", -1, 0, 90), ("triangle", 0, 0, 30)]),
        "Saw bass": lambda: sound(2, 180, 900, 6, 70, [("sawtooth", -1, 0, 80), ("square", -1, 5, 50)]),
        "Acid": lambda: sound(2, 120, 600, 16, 65, [("sawtooth", -1, 0, 90)]),
    },
    "Lead": {
        "Init saw": lambda: sound(10, 400, 2000, 1, 70, [("sawtooth", 0, 0, 80)]),
        "Square lead": lambda: sound(5, 300, 3500, 2, 65, [("square", 0, 0, 80), ("square", 0, 8, 60)]),
        "Bright lead": lambda: sound(5, 350, 7000, 3, 60, [("sawtooth", 0, 0, 80), ("sawtooth", 1, 5, 45)]),
        "Flute": lambda: sound(120, 350, 2500, 1, 70, [("sine", 0, 0, 85), ("triangle", 1, 0, 20)], (5, 15)),
    },
    "Pad": {
        "Soft pad": lambda: sound(800, 2000, 1200, 4, 70, [("triangle", 0, -6, 70), ("triangle", 0, 6, 70)]),
        "Supersaw": lambda: sound(30, 900, 5000, 2, 60,
                                  [("sawtooth", 0, -12, 70), ("sawtooth", 0, 12, 70), ("sawtooth", -1, 0, 50)]),
        "Strings": lambda: sound(400, 1500, 2800, 1, 65,
                                 [("sawtooth", 0, -8, 70), ("sawtooth", 0, 8, 70), ("sawtooth", -1, 0, 40)],
                                 (5.5, 8)),
        "Choir": lambda: sound(600, 1800, 1600, 5, 70,
                               [("triangle", 0, -5, 70), ("triangle", 0, 5, 70), ("sine", 1, 0, 30)], (4.5, 12)),
        "Dark drone": lambda: sound(1500, 3000, 500, 8, 70,
                                    [("sawtooth", -2, 0, 70), ("square", -1, 3, 50), ("sine", 0, 0, 40)]),
    },
    "FX": {
        "Sci-fi": lambda: sound(300, 3000, 12000, 18, 55, [("square", 1, 50, 60), ("sawtooth", 2, -50, 50)]),
        "Metal hit": lambda: sound(0, 1200, 6000, 12, 55,
                                   [("square", 0, 0, 60), ("square", 1, 37, 50), ("sawtooth", 2, -23, 40)]),
    },
}
