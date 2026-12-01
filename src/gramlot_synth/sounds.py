# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The factory sound library. One sound is the value of `instruments.<id>.synth`.

FACTORY holds the synthesizer sounds of the app. GENERAL_MIDI holds one sound for each of the 128 General
MIDI programs, in program order: 16 families of 8. The oscillators only approximate acoustic instruments.
"""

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


def gm(name, attack, decay, sustain, release, cutoff, resonance, volume, layers, vibrato=(5, 0)):
    """One General MIDI program: its name and the arguments of `sound`. A General MIDI sound plays at the
    written pitch: its main layer has octave 0."""
    return name, lambda: sound(attack, release, cutoff, resonance, volume, layers, vibrato, decay=decay,
                               sustain=sustain)


TRI, SAW, SQR, SIN = "triangle", "sawtooth", "square", "sine"

# The 128 programs of General MIDI 1, family by family, in program order (program 0 is Acoustic Grand Piano).
# A row: name, attack ms, decay ms, sustain %, release ms, cutoff Hz, resonance, volume, layers, vibrato.
GENERAL_MIDI = {family: dict(programs) for family, programs in {
    "Piano": [
        gm("Acoustic Grand Piano", 2, 3000, 0, 1200, 5000, 1, 70,
           [(TRI, 0, 0, 80), (SAW, 0, 2, 20), (SIN, 1, -3, 30), (SIN, -1, 0, 25)]),
        gm("Bright Acoustic Piano", 2, 2500, 0, 1000, 8000, 1, 68, [(TRI, 0, 0, 75), (SAW, 0, 3, 35), (SIN, 1, -3, 35)]),
        gm("Electric Grand Piano", 2, 2500, 10, 900, 6000, 2, 68, [(TRI, 0, 0, 70), (SAW, 0, 5, 30), (SIN, 1, 0, 30)]),
        gm("Honky-tonk Piano", 2, 2200, 0, 900, 6000, 1, 66, [(TRI, 0, -12, 70), (TRI, 0, 12, 70), (SAW, 0, 0, 20)]),
        gm("Electric Piano 1", 5, 1800, 25, 700, 4000, 1, 70, [(SIN, 0, 0, 80), (TRI, 1, 3, 25)]),
        gm("Electric Piano 2", 3, 1500, 20, 600, 7000, 2, 66, [(SIN, 0, 0, 70), (SIN, 2, 0, 30), (TRI, 1, 7, 20)]),
        gm("Harpsichord", 1, 1200, 0, 300, 9000, 2, 62, [(SAW, 0, 0, 60), (SQR, 1, 0, 30), (SAW, 1, 4, 20)]),
        gm("Clavinet", 1, 900, 20, 150, 3500, 4, 64, [(SQR, 0, 0, 60), (SAW, 0, 3, 30)]),
    ],
    "Chromatic Percussion": [
        gm("Celesta", 1, 1500, 0, 800, 9000, 1, 62, [(SIN, 1, 0, 70), (SIN, 2, 0, 30), (TRI, 0, 0, 20)]),
        gm("Glockenspiel", 1, 1800, 0, 1000, 12000, 1, 58, [(SIN, 2, 0, 70), (SIN, 2, 7, 25)]),
        gm("Music Box", 1, 1400, 0, 900, 10000, 1, 60, [(SIN, 1, 0, 70), (TRI, 2, 5, 30)]),
        gm("Vibraphone", 2, 2500, 20, 1500, 6000, 1, 64, [(SIN, 0, 0, 80), (SIN, 2, 0, 25)], (5.5, 6)),
        gm("Marimba", 1, 600, 0, 300, 5000, 1, 70, [(SIN, 0, 0, 85), (SIN, 2, 0, 15)]),
        gm("Xylophone", 1, 400, 0, 200, 9000, 1, 64, [(SIN, 1, 0, 70), (TRI, 2, 0, 30)]),
        gm("Tubular Bells", 1, 3500, 0, 2500, 8000, 1, 60, [(SIN, 0, 0, 70), (SIN, 1, 7, 40), (SIN, 2, -5, 30)]),
        gm("Dulcimer", 1, 1500, 0, 600, 7000, 2, 62, [(TRI, 0, -6, 60), (TRI, 0, 6, 60), (SAW, 1, 0, 20)]),
    ],
    "Organ": [
        gm("Drawbar Organ", 5, 0, 100, 150, 9000, 0.7, 65, [(SIN, 0, 0, 80), (SIN, 1, 0, 50), (SIN, -1, 0, 60)]),
        gm("Percussive Organ", 3, 400, 70, 150, 9000, 1, 65, [(SIN, 0, 0, 80), (SIN, 1, 0, 40), (SIN, 2, 0, 40)]),
        gm("Rock Organ", 5, 0, 100, 150, 6000, 2, 62, [(SQR, 0, 0, 40), (SIN, 1, 0, 50), (SIN, -1, 0, 50)], (6, 8)),
        gm("Church Organ", 80, 0, 100, 600, 7000, 0.7, 62,
           [(SIN, -1, 0, 60), (SIN, 0, 0, 70), (SIN, 1, 0, 50), (SIN, 2, 0, 30)]),
        gm("Reed Organ", 40, 0, 100, 250, 3500, 1, 62, [(SAW, 0, 0, 50), (SQR, 0, 4, 30)]),
        gm("Accordion", 30, 0, 100, 200, 4000, 1, 62, [(SAW, 0, -8, 50), (SAW, 0, 8, 50), (SQR, 1, 0, 20)], (5, 5)),
        gm("Harmonica", 40, 0, 100, 150, 3000, 2, 64, [(SQR, 0, 0, 50), (SAW, 0, 3, 30)], (5, 12)),
        gm("Tango Accordion", 30, 0, 100, 200, 5000, 1, 62, [(SAW, 0, -12, 50), (SAW, 0, 12, 50), (SQR, 0, 0, 25)]),
    ],
    "Guitar": [
        gm("Acoustic Guitar (nylon)", 2, 1500, 0, 500, 3500, 1, 68, [(TRI, 0, 0, 80), (SAW, 0, 3, 15), (SIN, 1, 0, 20)]),
        gm("Acoustic Guitar (steel)", 1, 1800, 0, 500, 6000, 1.5, 66, [(SAW, 0, 0, 45), (TRI, 0, 4, 50), (SIN, 1, 0, 20)]),
        gm("Electric Guitar (jazz)", 3, 1500, 30, 400, 2000, 1, 68, [(TRI, 0, 0, 70), (SIN, 1, 0, 25)]),
        gm("Electric Guitar (clean)", 2, 1500, 30, 400, 4500, 2, 64, [(SAW, 0, 0, 50), (TRI, 0, 5, 40)]),
        gm("Electric Guitar (muted)", 1, 250, 0, 120, 1800, 3, 66, [(SAW, 0, 0, 60), (SQR, 0, 0, 20)]),
        gm("Overdriven Guitar", 3, 0, 100, 300, 3000, 4, 58, [(SAW, 0, -7, 60), (SAW, 0, 7, 60), (SQR, -1, 0, 30)], (5, 6)),
        gm("Distortion Guitar", 3, 0, 100, 300, 4000, 6, 56,
           [(SQR, 0, -10, 60), (SAW, 0, 10, 60), (SQR, -1, 0, 40), (SAW, 1, 0, 20)]),
        gm("Guitar Harmonics", 2, 2000, 0, 800, 8000, 1, 60, [(SIN, 1, 0, 70), (SIN, 2, 0, 30)]),
    ],
    "Bass": [
        gm("Acoustic Bass", 5, 1200, 20, 300, 1200, 1, 80, [(TRI, 0, 0, 80), (SIN, 0, 0, 40)]),
        gm("Electric Bass (finger)", 3, 1000, 40, 200, 1500, 1.5, 80, [(TRI, 0, 0, 70), (SAW, 0, 0, 30)]),
        gm("Electric Bass (pick)", 1, 800, 40, 200, 2500, 2, 78, [(SAW, 0, 0, 60), (TRI, 0, 0, 40)]),
        gm("Fretless Bass", 20, 1500, 50, 300, 1200, 1.5, 80, [(SIN, 0, 0, 80), (TRI, 0, 0, 30)], (5, 6)),
        gm("Slap Bass 1", 1, 500, 30, 150, 4000, 4, 74, [(SAW, 0, 0, 60), (SQR, 1, 0, 20)]),
        gm("Slap Bass 2", 1, 400, 30, 150, 5000, 6, 72, [(SQR, 0, 0, 50), (SAW, 0, 3, 40)]),
        gm("Synth Bass 1", 2, 600, 60, 180, 900, 6, 72, [(SAW, 0, 0, 80), (SQR, 0, 5, 50)]),
        gm("Synth Bass 2", 2, 400, 50, 150, 700, 12, 70, [(SAW, 0, 0, 90)]),
    ],
    "Strings": [
        gm("Violin", 150, 0, 100, 400, 4000, 1, 64, [(SAW, 0, 0, 70), (SAW, 0, 4, 30)], (5.5, 12)),
        gm("Viola", 150, 0, 100, 400, 3200, 1, 64, [(SAW, 0, 0, 70), (TRI, 0, 4, 40)], (5.5, 10)),
        gm("Cello", 180, 0, 100, 450, 2500, 1, 66, [(SAW, 0, 0, 70), (TRI, 0, 3, 40)], (5, 10)),
        gm("Contrabass", 200, 0, 100, 450, 1500, 1, 70, [(SAW, 0, 0, 60), (TRI, 0, 0, 50)], (5, 8)),
        gm("Tremolo Strings", 100, 0, 100, 500, 3500, 1, 62, [(SAW, 0, -8, 60), (SAW, 0, 8, 60)], (8, 15)),
        gm("Pizzicato Strings", 2, 400, 0, 250, 3000, 1, 66, [(TRI, 0, 0, 70), (SAW, 0, 3, 30)]),
        gm("Orchestral Harp", 2, 2000, 0, 1200, 5000, 1, 66, [(TRI, 0, 0, 70), (SIN, 1, 0, 30)]),
        gm("Timpani", 5, 1500, 0, 900, 800, 3, 78, [(SIN, 0, 0, 80), (TRI, 0, -20, 30)]),
    ],
    "Ensemble": [
        gm("String Ensemble 1", 400, 0, 100, 1500, 2800, 1, 65, [(SAW, 0, -8, 70), (SAW, 0, 8, 70), (SAW, -1, 0, 40)],
           (5.5, 8)),
        gm("String Ensemble 2", 700, 0, 100, 1800, 2200, 1, 65, [(SAW, 0, -10, 70), (SAW, 0, 10, 70), (TRI, -1, 0, 40)],
           (5, 6)),
        gm("Synth Strings 1", 300, 0, 100, 1200, 3500, 3, 62, [(SAW, 0, -15, 70), (SAW, 0, 15, 70)]),
        gm("Synth Strings 2", 500, 0, 100, 1500, 2000, 5, 62, [(SAW, 0, -20, 60), (SQR, 0, 20, 50)]),
        gm("Choir Aahs", 600, 0, 100, 1800, 1600, 5, 70, [(TRI, 0, -5, 70), (TRI, 0, 5, 70), (SIN, 1, 0, 30)], (4.5, 12)),
        gm("Voice Oohs", 500, 0, 100, 1500, 900, 4, 70, [(SIN, 0, -4, 80), (TRI, 0, 4, 50)], (4.5, 10)),
        gm("Synth Choir", 400, 0, 100, 1500, 2000, 8, 64, [(TRI, 0, -10, 70), (SAW, 0, 10, 40)], (5, 8)),
        gm("Orchestra Hit", 1, 500, 0, 300, 5000, 2, 62,
           [(SAW, 0, -10, 60), (SAW, 0, 10, 60), (SAW, -1, 0, 50), (SQR, 1, 0, 30)]),
    ],
    "Brass": [
        gm("Trumpet", 40, 0, 100, 200, 3500, 2, 64, [(SAW, 0, 0, 80), (SQR, 0, 3, 20)], (5.5, 8)),
        gm("Trombone", 60, 0, 100, 250, 2200, 2, 66, [(SAW, 0, 0, 80), (TRI, 0, 0, 30)], (5, 6)),
        gm("Tuba", 80, 0, 100, 300, 1200, 1.5, 72, [(SAW, 0, 0, 60), (TRI, 0, 0, 50)]),
        gm("Muted Trumpet", 30, 0, 100, 200, 1800, 6, 62, [(SAW, 0, 0, 70), (SQR, 0, 0, 30)]),
        gm("French Horn", 100, 0, 100, 350, 1500, 1, 66, [(SAW, 0, 0, 50), (TRI, 0, 0, 60)], (5, 5)),
        gm("Brass Section", 50, 0, 100, 300, 3000, 2, 62, [(SAW, 0, -8, 70), (SAW, 0, 8, 70), (SAW, -1, 0, 30)]),
        gm("Synth Brass 1", 20, 600, 70, 250, 2500, 5, 62, [(SAW, 0, -10, 70), (SAW, 0, 10, 70)]),
        gm("Synth Brass 2", 60, 800, 60, 300, 1800, 7, 62, [(SAW, 0, -15, 70), (SQR, 0, 15, 50)]),
    ],
    "Reed": [
        gm("Soprano Sax", 40, 0, 100, 200, 4000, 2, 62, [(SQR, 0, 0, 50), (SAW, 0, 3, 40)], (5.5, 12)),
        gm("Alto Sax", 40, 0, 100, 220, 3200, 2, 64, [(SAW, 0, 0, 60), (SQR, 0, 3, 40)], (5.5, 12)),
        gm("Tenor Sax", 50, 0, 100, 250, 2500, 2.5, 66, [(SAW, 0, 0, 60), (SQR, 0, 0, 40)], (5, 12)),
        gm("Baritone Sax", 60, 0, 100, 250, 1600, 2, 70, [(SAW, 0, 0, 60), (SQR, 0, 0, 50)], (5, 10)),
        gm("Oboe", 40, 0, 100, 200, 3000, 5, 62, [(SQR, 0, 0, 50), (SAW, 0, 0, 40)], (5.5, 8)),
        gm("English Horn", 50, 0, 100, 220, 2200, 4, 64, [(SQR, 0, 0, 50), (SAW, 0, 0, 40)], (5, 8)),
        gm("Bassoon", 50, 0, 100, 220, 1400, 4, 68, [(SQR, 0, 0, 50), (SAW, 0, 0, 50)], (5, 6)),
        gm("Clarinet", 40, 0, 100, 200, 2500, 2, 64, [(SQR, 0, 0, 80), (SIN, 0, 0, 20)], (5, 6)),
    ],
    "Pipe": [
        gm("Piccolo", 60, 0, 100, 200, 6000, 1, 58, [(SIN, 1, 0, 80), (TRI, 1, 0, 20)], (5.5, 12)),
        gm("Flute", 120, 0, 100, 350, 2500, 1, 70, [(SIN, 0, 0, 85), (TRI, 1, 0, 20)], (5, 15)),
        gm("Recorder", 60, 0, 100, 200, 3000, 1, 66, [(TRI, 0, 0, 70), (SIN, 1, 0, 25)], (5, 6)),
        gm("Pan Flute", 120, 0, 100, 400, 2000, 2, 68, [(SIN, 0, 0, 80), (TRI, 0, 4, 30)], (5, 10)),
        gm("Blown Bottle", 150, 0, 100, 400, 1500, 4, 66, [(SIN, 0, 0, 80), (SIN, 0, 6, 30)]),
        gm("Shakuhachi", 150, 0, 100, 450, 1800, 3, 66, [(SIN, 0, 0, 75), (TRI, 0, -6, 30)], (4.5, 18)),
        gm("Whistle", 50, 0, 100, 200, 6000, 1, 60, [(SIN, 1, 0, 85)], (6, 10)),
        gm("Ocarina", 80, 0, 100, 300, 2500, 1, 66, [(SIN, 0, 0, 85), (TRI, 0, 0, 15)], (5, 8)),
    ],
    "Synth Lead": [
        gm("Lead 1 (square)", 5, 0, 100, 300, 3500, 2, 62, [(SQR, 0, 0, 80), (SQR, 0, 8, 60)]),
        gm("Lead 2 (sawtooth)", 5, 0, 100, 350, 6000, 3, 60, [(SAW, 0, 0, 80), (SAW, 0, 7, 60)]),
        gm("Lead 3 (calliope)", 40, 0, 100, 300, 4000, 1, 64, [(TRI, 0, 0, 70), (SIN, 1, 0, 40)], (5, 10)),
        gm("Lead 4 (chiff)", 2, 300, 70, 300, 5000, 3, 62, [(SAW, 0, 0, 60), (SIN, 1, 0, 40)]),
        gm("Lead 5 (charang)", 3, 0, 100, 300, 4000, 6, 58, [(SAW, 0, -10, 70), (SQR, 0, 10, 60)]),
        gm("Lead 6 (voice)", 80, 0, 100, 400, 2000, 6, 64, [(TRI, 0, 0, 70), (SAW, 0, 5, 30)], (5, 12)),
        # A layer moves by octaves only: the fifth of this lead is an octave.
        gm("Lead 7 (fifths)", 5, 0, 100, 300, 4000, 2, 60, [(SAW, 0, 0, 70), (SAW, 1, -2, 50)]),
        gm("Lead 8 (bass + lead)", 5, 0, 100, 300, 3000, 4, 62, [(SAW, 0, 0, 70), (SAW, -1, 0, 60), (SQR, -1, 5, 30)]),
    ],
    "Synth Pad": [
        gm("Pad 1 (new age)", 600, 0, 100, 2000, 4000, 2, 62, [(TRI, 0, -6, 70), (SIN, 1, 0, 40), (SIN, 2, 0, 20)]),
        gm("Pad 2 (warm)", 800, 0, 100, 2000, 1200, 4, 70, [(TRI, 0, -6, 70), (TRI, 0, 6, 70)]),
        gm("Pad 3 (polysynth)", 30, 900, 60, 900, 3000, 3, 60, [(SAW, 0, -12, 70), (SAW, 0, 12, 70), (SAW, -1, 0, 50)]),
        gm("Pad 4 (choir)", 700, 0, 100, 2000, 1500, 6, 66, [(TRI, 0, -5, 70), (TRI, 0, 5, 70), (SIN, 1, 0, 30)],
           (4.5, 12)),
        gm("Pad 5 (bowed)", 900, 0, 100, 2000, 1800, 4, 64, [(SAW, 0, -6, 60), (TRI, 0, 6, 60)], (5, 6)),
        gm("Pad 6 (metallic)", 400, 0, 100, 2500, 6000, 10, 56, [(SQR, 0, -15, 60), (SQR, 1, 15, 40), (SAW, 2, 0, 20)]),
        gm("Pad 7 (halo)", 1000, 0, 100, 3000, 2500, 6, 60, [(SIN, 0, 0, 60), (TRI, 1, -8, 50), (SIN, 2, 8, 30)], (4, 6)),
        gm("Pad 8 (sweep)", 1200, 0, 100, 3000, 800, 14, 62, [(SAW, 0, -10, 70), (SAW, 0, 10, 70)]),
    ],
    "Synth Effects": [
        gm("FX 1 (rain)", 5, 1200, 0, 800, 9000, 8, 56, [(SIN, 2, 0, 60), (TRI, 2, 17, 30)]),
        gm("FX 2 (soundtrack)", 1500, 0, 100, 3000, 2000, 6, 60, [(SAW, 0, -15, 60), (TRI, -1, 15, 60)], (3, 10)),
        gm("FX 3 (crystal)", 2, 2000, 10, 1500, 10000, 4, 56, [(SIN, 1, 0, 60), (SIN, 2, 7, 40), (SIN, 2, -7, 30)]),
        gm("FX 4 (atmosphere)", 300, 2000, 50, 2500, 3000, 5, 60, [(TRI, 0, -10, 60), (SAW, 1, 10, 40)], (4, 8)),
        gm("FX 5 (brightness)", 400, 0, 100, 2500, 10000, 4, 56, [(SAW, 1, -10, 50), (SAW, 1, 10, 50), (SIN, 2, 0, 30)]),
        gm("FX 6 (goblins)", 800, 0, 100, 2500, 1200, 16, 58, [(SQR, 0, -40, 60), (SAW, -1, 40, 50)], (2, 40)),
        gm("FX 7 (echoes)", 50, 2500, 30, 2500, 3000, 8, 58, [(TRI, 0, 0, 60), (SIN, 1, 30, 40), (SIN, 2, -30, 30)]),
        gm("FX 8 (sci-fi)", 300, 0, 100, 3000, 12000, 18, 55, [(SQR, 1, 50, 60), (SAW, 2, -50, 50)]),
    ],
    "Ethnic": [
        gm("Sitar", 2, 2500, 20, 800, 4000, 10, 58, [(SAW, 0, 0, 60), (SAW, 0, 12, 40), (SQR, 1, 0, 20)], (6, 8)),
        gm("Banjo", 1, 700, 0, 300, 5000, 3, 62, [(SAW, 0, 0, 50), (SQR, 0, 5, 40), (TRI, 1, 0, 20)]),
        gm("Shamisen", 1, 900, 0, 300, 4000, 6, 62, [(SAW, 0, 0, 60), (SQR, 0, 0, 30)]),
        gm("Koto", 1, 1500, 0, 700, 5000, 3, 62, [(TRI, 0, 0, 70), (SAW, 0, 3, 30), (SIN, 1, 0, 20)]),
        gm("Kalimba", 1, 900, 0, 500, 6000, 1, 66, [(SIN, 0, 0, 80), (SIN, 2, 5, 20)]),
        gm("Bagpipe", 80, 0, 100, 200, 3000, 4, 58, [(SAW, 0, 0, 60), (SQR, 0, 5, 40), (SAW, -1, 0, 40)], (5, 4)),
        gm("Fiddle", 80, 0, 100, 300, 4500, 2, 62, [(SAW, 0, 0, 70), (SAW, 0, 6, 30)], (6, 14)),
        gm("Shanai", 60, 0, 100, 250, 3000, 6, 60, [(SQR, 0, 0, 60), (SAW, 0, 0, 40)], (6, 14)),
    ],
    "Percussive": [
        gm("Tinkle Bell", 1, 1500, 0, 1000, 12000, 2, 56, [(SIN, 2, 0, 70), (SIN, 2, 13, 30)]),
        gm("Agogo", 1, 500, 0, 300, 8000, 3, 60, [(SIN, 1, 0, 70), (SIN, 2, 20, 30)]),
        gm("Steel Drums", 1, 1200, 0, 600, 6000, 3, 62, [(SIN, 0, 0, 70), (SIN, 1, 10, 30), (TRI, 2, -10, 20)]),
        gm("Woodblock", 1, 120, 0, 80, 4000, 8, 66, [(SIN, 1, 0, 80), (SQR, 1, 0, 10)]),
        gm("Taiko Drum", 1, 900, 0, 500, 500, 4, 82, [(SIN, -1, 0, 90), (TRI, -1, -30, 30)]),
        gm("Melodic Tom", 1, 600, 0, 400, 1200, 3, 76, [(SIN, 0, 0, 80), (TRI, 0, -20, 30)]),
        gm("Synth Drum", 1, 500, 0, 300, 1500, 8, 74, [(SIN, 0, 0, 80), (SQR, 0, -40, 20)]),
        gm("Reverse Cymbal", 2000, 0, 100, 200, 12000, 12, 52, [(SQR, 2, -50, 50), (SAW, 2, 50, 40)]),
    ],
    # The oscillators have no noise: these sounds only suggest their effect.
    "Sound Effects": [
        gm("Guitar Fret Noise", 5, 250, 0, 150, 6000, 12, 50, [(SAW, 1, 50, 40), (SQR, 2, -50, 30)]),
        gm("Breath Noise", 150, 0, 100, 300, 8000, 2, 40, [(SQR, 2, -50, 30), (SAW, 2, 50, 30)]),
        gm("Seashore", 2000, 0, 100, 3000, 3000, 2, 44, [(SQR, 2, -50, 40), (SAW, 2, 45, 40)], (0.5, 50)),
        gm("Bird Tweet", 20, 300, 40, 300, 10000, 4, 56, [(SIN, 2, 0, 80)], (12, 50)),
        gm("Telephone Ring", 5, 0, 100, 100, 6000, 2, 54, [(SQR, 1, 0, 60), (SQR, 1, 30, 40)], (12, 40)),
        gm("Helicopter", 300, 0, 100, 800, 800, 12, 62, [(SQR, -1, 0, 70), (SAW, -2, 20, 50)], (10, 50)),
        gm("Applause", 500, 0, 100, 1500, 6000, 3, 44, [(SQR, 2, -50, 40), (SAW, 2, 50, 40), (SQR, 2, 25, 30)],
           (12, 50)),
        gm("Gunshot", 1, 300, 0, 200, 2000, 10, 70, [(SQR, -1, -50, 60), (SAW, -2, 50, 60)]),
    ],
}.items()}
# The sound name of each General MIDI program, by program number.
GENERAL_MIDI_PROGRAMS = [name for programs in GENERAL_MIDI.values() for name in programs]
