/** The Logic of the synthesizer page: Web Audio for every instrument, the keys and the scopes.
 * Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0 */
import {Bag, chatRender, chatSend, chatCompleted, chatReset, chatResize, chatPickAttachments, chatRenderAttachments,
    chatRemoveAttachment} from '@gramlot/gramlot';
// The namespace gives chatDraftKey, which Gramlot 0.4.0 does not export: a named import would stop the page there.
import * as gramlotCore from '@gramlot/gramlot';

const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
// 8192 samples: about 186 ms, enough for three periods of the lowest notes and fine harmonic bins.
const FFT_SIZE = 8192;
const SCOPE_PERIODS = 3;
const HARMONICS = 16;
const MINIMUM_DB = -100;
const FRAME_MS = 50;
/** Computer keys from C upwards: the home row plays white keys, the row above plays black keys. */
const COMPUTER_KEYS = 'awsedftgyhujkolp;';
/** The sequencer looks this far ahead, in seconds, and wakes up every TICK_MS milliseconds. */
const LOOKAHEAD = 0.12;
const TICK_MS = 25;

/** A recorded note is at least this long, in beats, and the quantize step of each setting. */
const MIN_LENGTH = 0.05;
const QUANTIZE = {off: 0, '1/8': 0.5, '1/16': 0.25};

/** A Standard MIDI File as parts: one part for each track and channel that plays notes.
 * Beats are quarter notes. The first tempo and the first time signature of the file apply to all of it.
 * The answer is {bpm, meter, beats, parts: [{name, program, drums, notes: [[beat, length, midi, velocity]]}]}. */
function parseMidi(buffer) {
    const data = new DataView(buffer);
    let offset = 0;
    const text = length => String.fromCharCode(...new Uint8Array(buffer, offset, length));
    const word = () => { const value = data.getUint16(offset); offset += 2; return value; };
    const long = () => { const value = data.getUint32(offset); offset += 4; return value; };
    const variable = () => {
        let value = 0;
        for (;;) {
            const byte = data.getUint8(offset++);
            value = (value << 7) | (byte & 0x7f);
            if (!(byte & 0x80)) return value;
        }
    };
    if (text(4) !== 'MThd') throw new Error('Not a MIDI file');
    offset += 4;
    const headerLength = long();
    const headerStart = offset;
    word();
    const trackCount = word();
    const division = word();
    if (division & 0x8000) throw new Error('MIDI files with SMPTE time are not supported');
    offset = headerStart + headerLength;
    let bpm = null, meter = null, lastBeat = 0;
    const parts = new Map();
    for (let index = 0; index < trackCount && offset < buffer.byteLength; index += 1) {
        const tag = text(4);
        offset += 4;
        const length = long();
        const end = offset + length;
        if (tag !== 'MTrk') { offset = end; continue; }
        let tick = 0, status = 0, trackName = '';
        const open = new Map();
        const programs = new Map();
        while (offset < end) {
            tick += variable();
            let byte = data.getUint8(offset);
            if (byte & 0x80) { status = byte; offset += 1; } else byte = status;
            if (status === 0xff) {
                const type = data.getUint8(offset++);
                const size = variable();
                if (type === 0x51 && bpm === null) bpm = 60000000 / ((data.getUint8(offset) << 16) | (data.getUint8(offset + 1) << 8) | data.getUint8(offset + 2));
                if (type === 0x58 && meter === null) meter = [data.getUint8(offset), 2 ** data.getUint8(offset + 1)];
                if (type === 0x03) trackName = text(size).trim();
                offset += size;
                continue;
            }
            if (status === 0xf0 || status === 0xf7) {
                // `variable()` moves `offset`: read the length first, then skip the data.
                const size = variable();
                offset += size;
                continue;
            }
            const kind = status & 0xf0, channel = status & 0x0f;
            const first = data.getUint8(offset++);
            const second = kind === 0xc0 || kind === 0xd0 ? 0 : data.getUint8(offset++);
            if (kind === 0xc0) { programs.set(channel, first); continue; }
            if (kind !== 0x80 && kind !== 0x90) continue;
            const key = `${channel}:${first}`;
            if (kind === 0x90 && second > 0) {
                open.set(key, [tick, second]);
                continue;
            }
            const started = open.get(key);
            if (!started) continue;
            open.delete(key);
            const partKey = `${index}:${channel}`;
            if (!parts.has(partKey)) parts.set(partKey, {name: trackName, channel, notes: []});
            const beat = started[0] / division;
            const length = Math.max(0.05, (tick - started[0]) / division);
            parts.get(partKey).notes.push([beat, length, first, started[1]]);
            lastBeat = Math.max(lastBeat, beat + length);
        }
        for (const [partKey, part] of parts) if (partKey.startsWith(`${index}:`)) {
            part.program = programs.get(part.channel) ?? 0;
            part.name ||= trackName;
        }
        offset = end;
    }
    const [numerator, denominator] = meter ?? [4, 4];
    return {
        bpm: Math.round(bpm ?? 120),
        // The recorder counts quarter-note beats: 6/8 has 3 of them in a bar.
        meter: Math.max(2, Math.min(7, Math.round(numerator * 4 / denominator))),
        beats: lastBeat,
        parts: [...parts.values()].map(part => ({name: part.name, program: part.program ?? 0,
                                                drums: part.channel === 9, notes: part.notes})),
    };
}

/** `value` modulo `size`, always from 0 to `size`. */
function modulo(value, size) {
    return ((value % size) + size) % size;
}

/** The values of a Bag of values, or the items of an array: the notes of a track event. */
function values(list) {
    return Array.isArray(list) ? list : (list?.getNodes() ?? []).map(node => node.value);
}

/** The sample sets of the sampler, served by the app at `../samples/<set>/`. A preset loads once, with
 * every sample it plays, and then stays in memory: `preset` answers it when it is ready, null before. */
class SampleLibrary {
    constructor(context) {
        this.context = context;
        this.base = new URL('../samples/', location.href);
        this.presets = new Map();
        this.buffers = new Map();
    }

    /** The loaded preset `<bank>-<program>` of `set`, or null while it loads. The first call starts the load.
     * A sound copied key by key can name its engine before its set and preset: then nothing loads yet. */
    preset(set, preset) {
        if (!set || !preset) return null;
        const key = `${set}/${preset}`;
        if (!this.presets.has(key)) {
            const entry = {ready: false, zones: [], buffers: new Map()};
            this.presets.set(key, entry);
            this.load(set, preset, entry).catch(error => console.error(`Sample preset ${key}:`, error));
        }
        const entry = this.presets.get(key);
        return entry.ready ? entry : null;
    }

    async load(set, preset, entry) {
        const response = await this.fetchCached(new URL(`${set}/presets/${preset}.json`, this.base));
        entry.zones = (await response.json()).zones;
        const ids = [...new Set(entry.zones.map(zone => zone.sample))];
        const buffers = await Promise.all(ids.map(id => this.buffer(set, id)));
        ids.forEach((id, index) => entry.buffers.set(id, buffers[index]));
        entry.ready = true;
    }

    /** A file of a sample set from the browser cache, or from the server the first time: a sample set
     * does not change once built, so a page loaded again does not download it again. The Cache API exists
     * only on HTTPS and on localhost; elsewhere every page load downloads the files. */
    async fetchCached(url) {
        const cache = globalThis.caches ? await caches.open(SAMPLE_CACHE) : null;
        const cached = await cache?.match(url);
        if (cached) return cached;
        const response = await fetch(url);
        if (!response.ok) throw new Error(`HTTP ${response.status} for ${url}`);
        await cache?.put(url, response.clone());
        return response;
    }

    /** One decoded sample, shared by every preset that plays it. */
    buffer(set, id) {
        const key = `${set}/${id}`;
        if (!this.buffers.has(key)) {
            this.buffers.set(key, this.fetchCached(new URL(`${set}/samples/${id}.ogg`, this.base))
                .then(response => response.arrayBuffer())
                .then(data => this.context.decodeAudioData(data)));
        }
        return this.buffers.get(key);
    }
}

/** The browser cache of the sample set files. */
const SAMPLE_CACHE = 'synthlot-samples';
/** The level of a sampled voice at full velocity: the samples are louder than the oscillators. */
const SAMPLE_LEVEL = 0.6;
/** The longest release of a sampled voice, in seconds. */
const SAMPLE_RELEASE_MAX = 4;

/** One instrument of the page: its voices → low-pass filter → volume → balance → master bus.
 * `apply` follows the Bag `instruments.<id>`: sound parameters and held notes. */
class Instrument {
    constructor(mixer) {
        const context = mixer.context;
        this.mixer = mixer;
        this.filter = context.createBiquadFilter();
        this.volume = context.createGain();
        this.panner = context.createStereoPanner();
        this.filter.type = 'lowpass';
        this.filter.connect(this.volume).connect(this.panner).connect(mixer.bus);
        // One vibrato LFO for all voices: its output, scaled to cents, drives the detune of every oscillator.
        this.vibrato = context.createOscillator();
        this.vibratoDepth = context.createGain();
        this.vibrato.connect(this.vibratoDepth);
        this.vibrato.start();
        this.voices = new Map();
        // Voices started by the sequencer: they are not in `held` and end by themselves.
        this.scheduled = new Set();
        this.activeUntil = 0;
    }

    /** One note of a track: it starts at `when` and is released after `seconds`, on the Web Audio clock. */
    playScheduled(instrument, midi, intensity, when, seconds) {
        const synth = instrument.getItem('synth');
        const voice = this.startVoice(when, midi, intensity, synth);
        if (!voice.oscillators.length) return;
        const release = this.releaseOf(synth, voice);
        voice.start = when;
        // The release starts from the level of the note at its end: at scheduling time the gain is still 0.
        // A sampled voice keeps its envelope in its zones: its voice gain stays at 1.
        const end = when + Math.max(seconds, 0.01);
        const level = voice.sampled ? 1 : this.envelopeAt(synth, intensity / 127 * 0.5, end - when);
        voice.envelope.gain.setValueAtTime(level, end);
        voice.envelope.gain.linearRampToValueAtTime(0, end + Math.max(0.005, release));
        for (const oscillator of voice.oscillators) oscillator.stop(end + Math.max(0.005, release) + 0.05);
        this.scheduled.add(voice);
        this.activeUntil = Math.max(this.activeUntil, when + seconds + release + 0.2);
        voice.oscillators[0]?.addEventListener('ended', () => this.scheduled.delete(voice));
    }

    /** The transport stopped: notes not started yet are dropped, sounding ones fade out. */
    cancelScheduled() {
        const now = this.mixer.context.currentTime;
        for (const voice of this.scheduled) {
            if (voice.start > now) {
                voice.envelope.disconnect();
                for (const oscillator of voice.oscillators) oscillator.stop(voice.start);
            } else this.releaseVoice(voice, now, 0.05);
        }
        this.scheduled.clear();
    }

    /** Sound parameters from `synth`, then the voices from `held`. */
    apply(instrument) {
        const synth = instrument.getItem('synth');
        const now = this.mixer.context.currentTime;
        this.filter.frequency.value = synth.getItem('cutoff');
        this.filter.Q.value = synth.getItem('resonance');
        this.volume.gain.value = synth.getItem('volume') / 100;
        this.panner.pan.value = (synth.getItem('balance') ?? 0) / 100;
        this.vibrato.frequency.value = synth.getItem('vibratoRate') ?? 5;
        this.vibratoDepth.gain.value = synth.getItem('vibratoDepth') ?? 0;
        // A sampled sound starts to load its samples as soon as an instrument or a track has it.
        if (synth.getItem('engine') === 'sampler') this.mixer.samples.preset(synth.getItem('sampleSet'), synth.getItem('samplePreset'));
        const release = this.releaseOf(synth);
        const wanted = new Map();
        for (const entry of instrument.getItem('held')?.getNodes() ?? []) if (entry.value) wanted.set(Number(entry.label.slice(1)), entry.value);
        for (const [midi, voice] of this.voices) {
            if (wanted.has(midi)) continue;
            this.voices.delete(midi);
            this.releaseVoice(voice, now, this.releaseOf(synth, voice));
        }
        for (const [midi, intensity] of wanted) {
            const voice = this.voices.get(midi);
            if (!voice) this.voices.set(midi, this.startVoice(now, midi + 12 * (instrument.getItem('transpose') ?? 0), intensity, synth));
            else if (voice.intensity !== intensity) this.changeIntensity(voice, now, intensity);
        }
        this.activeUntil = this.voices.size ? Infinity : now + release + 0.2;
    }

    /** The release in seconds: the knob of a synthesizer sound, the longest zone of a sampled voice. */
    releaseOf(synth, voice) {
        if (synth.getItem('engine') === 'sampler') return voice?.release ?? SAMPLE_RELEASE_MAX;
        return synth.getItem('release') / 1000;
    }

    /** The envelope stages of `synth` in seconds, and the sustain as a fraction of the peak.
     * The decay is exponential: its time constant is a third of `decay`, so the level is near the sustain
     * at the end of `decay`. Sounds without decay and sustain hold the peak. */
    envelopeStages(synth) {
        return {
            attack: Math.max(0.005, synth.getItem('attack') / 1000),
            decay: (synth.getItem('decay') ?? 0) / 1000,
            sustain: (synth.getItem('sustain') ?? 100) / 100,
        };
    }

    /** The level of the envelope `elapsed` seconds after the note start, before the release. */
    envelopeAt(synth, peak, elapsed) {
        const {attack, decay, sustain} = this.envelopeStages(synth);
        if (elapsed < attack) return peak * elapsed / attack;
        if (sustain >= 1) return peak;
        if (decay <= 0) return peak * sustain;
        return peak * (sustain + (1 - sustain) * Math.exp(-(elapsed - attack) / (decay / 3)));
    }

    /** From `time`, the level falls from its current value to `peak` × sustain, over the decay. */
    scheduleDecay(gain, synth, peak, time) {
        const {decay, sustain} = this.envelopeStages(synth);
        if (sustain >= 1) return;
        if (decay <= 0) gain.setValueAtTime(peak * sustain, time);
        else gain.setTargetAtTime(peak * sustain, time, decay / 3);
    }

    /** One note: the active layers mixed into one envelope. It rises to the intensity in the attack,
     * then falls to the sustain level in the decay. */
    startVoice(now, midi, intensity, synth) {
        if (synth.getItem('engine') === 'sampler') return this.startSampledVoice(now, midi, intensity, synth);
        const context = this.mixer.context;
        const frequency = 440 * 2 ** ((midi - 69) / 12);
        this.mixer.noteStarted(frequency);
        const envelope = context.createGain();
        const peak = intensity / 127 * 0.5;
        const {attack} = this.envelopeStages(synth);
        envelope.gain.setValueAtTime(0, now);
        envelope.gain.linearRampToValueAtTime(peak, now + attack);
        this.scheduleDecay(envelope.gain, synth, peak, now + attack);
        envelope.connect(this.filter);
        const layers = Object.values(synth.getItem('layers').asDict(false, false, true)).filter(layer => layer.on);
        const oscillators = layers.map(layer => {
            const oscillator = context.createOscillator();
            const level = context.createGain();
            oscillator.type = layer.waveform;
            oscillator.frequency.value = frequency * 2 ** layer.octave;
            oscillator.detune.value = layer.detune;
            level.gain.value = layer.level / 100 / Math.max(1, layers.length) * 1.5;
            oscillator.connect(level).connect(envelope);
            this.vibratoDepth.connect(oscillator.detune);
            oscillator.start(now);
            return oscillator;
        });
        return {oscillators, envelope, intensity, synth};
    }

    /** One note of a sampled sound: every zone of its preset that covers the note and the intensity,
     * each with its own sample, tuning, loop, pan and DAHDS envelope, into one voice gain for the release.
     * Before its samples are loaded, a note is silent. */
    startSampledVoice(now, midi, intensity, synth) {
        const context = this.mixer.context;
        this.mixer.noteStarted(440 * 2 ** ((midi - 69) / 12));
        const envelope = context.createGain();
        envelope.gain.setValueAtTime(1, now);
        envelope.connect(this.filter);
        const preset = this.mixer.samples.preset(synth.getItem('sampleSet'), synth.getItem('samplePreset'));
        const zones = (preset?.zones ?? []).filter(zone => zone.keys[0] <= midi && midi <= zone.keys[1]
            && zone.velocities[0] <= intensity && intensity <= zone.velocities[1]);
        let release = 0.05;
        const sources = zones.map(zone => {
            const source = context.createBufferSource();
            source.buffer = preset.buffers.get(zone.sample);
            source.playbackRate.value = 2 ** (((midi - zone.root) * zone.scale + zone.tune) / 1200);
            if (zone.loop && zone.loopEnd > zone.loopStart) {
                source.loop = true;
                source.loopStart = zone.loopStart;
                source.loopEnd = zone.loopEnd;
            }
            this.vibratoDepth.connect(source.detune);
            const level = context.createGain();
            const peak = zone.gain * (intensity / 127) ** 2 * SAMPLE_LEVEL;
            const start = now + zone.delay;
            const top = start + Math.max(0.002, zone.attack);
            level.gain.setValueAtTime(0, now);
            level.gain.setValueAtTime(0, start);
            level.gain.linearRampToValueAtTime(peak, top);
            level.gain.setTargetAtTime(peak * zone.sustain, top + zone.hold, Math.max(0.001, zone.decay / 5));
            const panner = context.createStereoPanner();
            panner.pan.value = zone.pan;
            source.connect(level).connect(panner).connect(envelope);
            source.start(now);
            release = Math.max(release, Math.min(SAMPLE_RELEASE_MAX, zone.release));
            return source;
        });
        return {oscillators: sources, envelope, intensity, synth, sampled: true, firstIntensity: intensity, release};
    }

    /** Moves a sounding voice to a new intensity in about 15 ms, so fast changes stay free of clicks.
     * With a decay, the level scales by the intensity ratio and the decay goes on from there. */
    changeIntensity(voice, now, intensity) {
        const gain = voice.envelope.gain;
        if (voice.sampled) {
            // The zones keep their envelope: the voice gain scales by the intensity ratio.
            gain.cancelScheduledValues(now);
            gain.setValueAtTime(gain.value, now);
            gain.setTargetAtTime(intensity / voice.firstIntensity, now, 0.015);
            voice.intensity = intensity;
            return;
        }
        const peak = intensity / 127 * 0.5;
        const {sustain} = this.envelopeStages(voice.synth);
        const current = gain.value;
        gain.cancelScheduledValues(now);
        gain.setValueAtTime(current, now);
        if (sustain >= 1) gain.setTargetAtTime(peak, now, 0.015);
        else {
            gain.linearRampToValueAtTime(current * intensity / voice.intensity, now + 0.015);
            this.scheduleDecay(gain, voice.synth, peak, now + 0.015);
        }
        voice.intensity = intensity;
    }

    /** Fades a voice to silence in `seconds`, then stops its oscillators. */
    releaseVoice(voice, now, seconds) {
        const gain = voice.envelope.gain;
        gain.cancelScheduledValues(now);
        gain.setValueAtTime(gain.value, now);
        gain.linearRampToValueAtTime(0, now + Math.max(0.005, seconds));
        for (const oscillator of voice.oscillators) oscillator.stop(now + Math.max(0.005, seconds) + 0.05);
    }

    /** The instrument left the room: its voices fade out and its nodes disconnect after the fade. */
    dispose() {
        this.cancelScheduled();
        const now = this.mixer.context.currentTime;
        for (const voice of this.voices.values()) this.releaseVoice(voice, now, 0.05);
        this.voices.clear();
        this.vibrato.stop(now + 0.2);
        setTimeout(() => this.panner.disconnect(), 300);
    }
}

/** The audio of the page: one Instrument for each instrument →
 * master bus (the Master volume) → compressor → analyser → speakers. */
class Mixer {
    constructor() {
        this.context = new AudioContext();
        this.bus = this.context.createGain();
        const compressor = this.context.createDynamicsCompressor();
        this.analyser = this.context.createAnalyser();
        this.analyser.fftSize = FFT_SIZE;
        this.analyser.minDecibels = MINIMUM_DB;
        this.bus.connect(compressor).connect(this.analyser).connect(this.context.destination);
        this.instruments = new Map();
        this.samples = new SampleLibrary(this.context);
        this.scopeFrequency = 0;
        this.scopePeak = 0;
    }

    /** Creates, updates and removes the Instrument objects to match `instruments` and the recorder `tracks`;
     * applies the Master volume. */
    sync(instruments, master, tracks) {
        this.bus.gain.value = (master?.getItem('volume') ?? 80) / 100;
        const present = new Set();
        // A track has its own sound: an Instrument keyed `track:<id>`, with no held notes.
        const sources = [...(instruments?.getNodes() ?? []).map(node => [node.label, node.value]),
                         ...(tracks?.getNodes() ?? []).map(node => [`track:${node.label}`, node.value])];
        for (const [label, data] of sources) {
            present.add(label);
            let instrument = this.instruments.get(label);
            if (!instrument) {
                instrument = new Instrument(this);
                this.instruments.set(label, instrument);
            }
            instrument.apply(data);
        }
        for (const [label, instrument] of this.instruments) {
            if (present.has(label)) continue;
            this.instruments.delete(label);
            instrument.dispose();
        }
    }

    /** One metronome click at `when`: a short high blip, higher on the first beat of a bar. */
    click(when, accent) {
        const oscillator = this.context.createOscillator();
        const gain = this.context.createGain();
        oscillator.frequency.value = accent ? 1760 : 1320;
        gain.gain.setValueAtTime(accent ? 0.35 : 0.2, when);
        gain.gain.exponentialRampToValueAtTime(0.001, when + 0.04);
        oscillator.connect(gain).connect(this.bus);
        oscillator.start(when);
        oscillator.stop(when + 0.05);
    }

    /** The scopes follow the last note started on the page. */
    noteStarted(frequency) {
        this.scopeFrequency = frequency;
        this.scopePeak = 0;
    }

    /** Whether any instrument sounds, release tails included. */
    active() {
        const now = this.context.currentTime;
        for (const instrument of this.instruments.values()) if (now < instrument.activeUntil) return true;
        return false;
    }
}

/** Plays the tracks of the recorder while the transport plays. A beat is a quarter note; every track loops
 * on the same `bars`. The beat grid is anchored to the Web Audio clock: `anchorBeat` falls at `anchorTime`.
 * A tempo change moves the anchor to the current beat, so the music goes on from where it is.
 * A count-in starts the grid at a negative beat: the metronome clicks and no note plays before beat 0. */
class Sequencer {
    constructor(mixer, read, show) {
        this.mixer = mixer;
        this.read = read;
        this.show = show;
        this.timer = null;
    }

    get running() {
        return this.timer !== null;
    }

    /** Starts a little after now: at beat `from`, or `countIn` beats before beat 0.
     * A count-in always starts at beat 0: it is for recording, and a recording starts at the loop start. */
    start(bpm, countIn, from = 0) {
        this.bpm = bpm;
        this.anchorTime = this.mixer.context.currentTime + 0.1;
        this.anchorBeat = countIn ? -countIn : from;
        this.scheduledUntil = this.anchorBeat;
        this.shownBeat = null;
        this.timer = setInterval(() => this.tick(), TICK_MS);
        this.tick();
    }

    stop() {
        this.halt();
        this.show(null, null);
    }

    /** Stops the music and keeps the bar, the beat and the playhead on the display.
     * The answer is the beat of now inside the loop: Play starts again from it. */
    pause() {
        const {meter, bars} = this.read();
        const beat = this.loopBeat(bars * meter) ?? 0;
        this.halt();
        return beat;
    }

    halt() {
        clearInterval(this.timer);
        this.timer = null;
        for (const instrument of this.mixer.instruments.values()) instrument.cancelScheduled();
    }

    tempo(bpm) {
        if (!this.running || bpm === this.bpm) return;
        const now = this.mixer.context.currentTime;
        this.anchorBeat = Math.max(this.anchorBeat, this.beatAt(now));
        this.anchorTime = Math.max(this.anchorTime, now);
        this.bpm = bpm;
    }

    beatAt(time) {
        return this.anchorBeat + (time - this.anchorTime) * this.bpm / 60;
    }

    timeAt(beat) {
        return this.anchorTime + (beat - this.anchorBeat) * 60 / this.bpm;
    }

    /** The beat of now inside the loop, or null during the count-in. */
    loopBeat(loop) {
        const beat = this.beatAt(this.mixer.context.currentTime);
        return beat < 0 ? null : modulo(beat, loop);
    }

    /** Schedules the clicks and every note that starts between the last scheduled beat and now + LOOKAHEAD. */
    tick() {
        const now = this.mixer.context.currentTime;
        const from = this.scheduledUntil;
        const until = this.beatAt(now + LOOKAHEAD);
        const {instruments, tracks, meter, bars, metronome, armed, linked} = this.read();
        const loop = bars * meter;
        if (until > from) {
            for (let beat = Math.ceil(from); beat < until; beat += 1) {
                if (beat < 0 || metronome) this.mixer.click(this.timeAt(beat), modulo(beat, meter) === 0);
            }
            for (const node of tracks?.getNodes() ?? []) {
                const track = node.value;
                // The selected track plays through its instrument, so the keys and the knobs sound as it does.
                const throughInstrument = node.label === armed && linked && instruments.getItem(linked);
                const key = throughInstrument ? linked : `track:${node.label}`;
                const instrument = this.mixer.instruments.get(key);
                if (!instrument || track.getItem('muted')) continue;
                const data = throughInstrument ? instruments.getItem(linked) : track;
                for (const row of track.getItem('events')?.getNodes() ?? []) {
                    const event = row.value;
                    const at = event.getItem('at');
                    for (let turn = Math.floor((from - at) / loop); turn * loop + at < until; turn += 1) {
                        const beat = turn * loop + at;
                        if (beat < from || beat < 0) continue;
                        const when = this.timeAt(beat);
                        const seconds = event.getItem('length') * 60 / this.bpm;
                        for (const midi of values(event.getItem('notes'))) {
                            instrument.playScheduled(data, midi, event.getItem('velocity'), when, seconds);
                            if (throughInstrument) this.light(linked, data, midi, when - now, seconds);
                        }
                    }
                }
            }
            this.scheduledUntil = until;
        }
        const beat = Math.floor(this.beatAt(now));
        if (beat !== this.shownBeat) {
            this.shownBeat = beat;
            const inLoop = modulo(beat, loop);
            this.show(beat < 0 ? `${beat}` : `${Math.floor(inLoop / meter) + 1} · ${inLoop % meter + 1}`, null);
        }
        const position = this.loopBeat(loop);
        this.show(undefined, position === null ? null : position / loop);
    }

    /** Lights the screen key of a track note while it sounds. The light is only on screen, not in Data. */
    light(instrumentId, instrument, midi, delay, seconds) {
        const key = midi - 12 * (instrument.getItem('transpose') ?? 0);
        const rect = document.querySelector(`[data-instrument="${instrumentId}"] .key[data-midi="${key}"]`);
        if (!rect) return;
        setTimeout(() => rect.classList.add('playing'), Math.max(0, delay * 1000));
        setTimeout(() => rect.classList.remove('playing'), Math.max(0, (delay + seconds) * 1000));
    }
}

/** Writes the notes played on the instrument of the armed track into that track, while the recorder records.
 * A note starts when its key enters `held` and ends when it leaves it; its beat is the loop position.
 * Every turn of the loop adds the new notes to the old ones (overdub). */
class Recording {
    constructor(node, sequencer, trackId, instrumentId) {
        this.node = node;
        this.sequencer = sequencer;
        this.trackId = trackId;
        this.instrumentId = instrumentId;
        this.open = new Map();
        this.held = new Map();
        this.count = 0;
    }

    /** Compares `held` of the instrument with the last one seen: new keys open notes, missing keys close them. */
    follow(instruments) {
        const held = new Map();
        for (const entry of instruments?.getItem(`${this.instrumentId}.held`)?.getNodes() ?? []) {
            if (entry.value) held.set(Number(entry.label.slice(1)), entry.value);
        }
        const {loop} = this.grid();
        const beat = this.sequencer.loopBeat(loop);
        for (const [midi, velocity] of held) {
            if (!this.held.has(midi) && beat !== null) this.open.set(midi, {beat, velocity});
        }
        for (const midi of this.held.keys()) if (!held.has(midi)) this.close(midi, beat);
        this.held = held;
    }

    /** Ends every open note, for example when the recording stops. */
    closeAll() {
        const {loop} = this.grid();
        const beat = this.sequencer.loopBeat(loop);
        for (const midi of [...this.open.keys()]) this.close(midi, beat);
    }

    close(midi, endBeat) {
        const note = this.open.get(midi);
        this.open.delete(midi);
        if (!note) return;
        const {loop, step} = this.grid();
        let length = endBeat === null ? MIN_LENGTH : modulo(endBeat - note.beat, loop);
        let at = note.beat;
        if (step) {
            at = modulo(Math.round(at / step) * step, loop);
            length = Math.max(step, Math.round(length / step) * step);
        }
        const event = new Bag();
        event.setItem('at', at);
        event.setItem('length', Math.max(MIN_LENGTH, length));
        const notes = new Bag();
        notes.setItem('r0', midi + 12 * (this.node.GET(`instruments.${this.instrumentId}.transpose`) ?? 0));
        event.setItem('notes', notes);
        event.setItem('velocity', note.velocity);
        this.count += 1;
        this.node.SET(`recorder.tracks.${this.trackId}.events.k${Date.now().toString(36)}${this.count}`, event);
    }

    grid() {
        const loop = this.node.GET('recorder.bars') * this.node.GET('transport.meter');
        return {loop, step: QUANTIZE[this.node.GET('recorder.quantize')] ?? 0};
    }
}

export class Logic {
    // The chat drawer: the ChatPane handlers of Gramlot core.
    chatResize(node) { return chatResize(this.page, node); }
    chatPickAttachments(node) { return chatPickAttachments(this.page, node); }
    chatRenderAttachments(node, params) { return chatRenderAttachments(this.page, node, params); }
    chatRemoveAttachment(node) { return chatRemoveAttachment(this.page, node); }
    chatRender(node, params) { return chatRender(this.page, node, params); }
    chatSend(node) { return chatSend(this.page, node); }
    // Enter sends the draft. Only the ChatPane of a Gramlot that has chatDraftKey calls it.
    chatDraftKey(node, event) { return gramlotCore.chatDraftKey(this.page, node, event); }
    chatCompleted(node, params) { return chatCompleted(this.page, node, params); }
    chatReset(node) { return chatReset(this.page, node); }

    /** Creates the Mixer on the first user gesture and resumes a suspended context: browsers start audio only there.
     * `audio.running` tells the page whether this window plays sound. */
    unlockAudio(node) {
        if (!this.mixer) {
            this.mixer = new Mixer();
            this.mixer.context.addEventListener('statechange', () => node.SET('audio.running', this.mixer.context.state === 'running'));
            node.SET('scope.waveform.step', 1000 / this.mixer.context.sampleRate);
            this.watchScope(node);
        }
        if (this.mixer.context.state !== 'running') this.mixer.context.resume();
        else if (!node.GET('audio.running')) node.SET('audio.running', true);
        this.mixer.sync(node.GET('instruments'), node.GET('master'), node.GET('recorder.tracks'));
        if (!this.sequencer?.running && node.GET('transport.playing')) {
            this.transport(node, {playing: true, bpm: node.GET('transport.bpm')});
        }
        return this.mixer;
    }

    /** The transport: Play starts the tracks from beat 0, Stop ends them; a tempo change applies at once.
     * Play while recording starts with one bar of count-in. Without audio the transport waits:
     * the first click on the page starts audio and the tracks. */
    transport(node, kwargs) {
        if (!this.mixer) return;
        if (!this.sequencer) {
            this.sequencer = new Sequencer(this.mixer,
                () => ({instruments: node.GET('instruments'), tracks: node.GET('recorder.tracks'),
                        meter: node.GET('transport.meter'), bars: node.GET('recorder.bars'),
                        metronome: node.GET('recorder.metronome'), armed: node.GET('recorder.armed'),
                        linked: node.GET('recorder.linked')}),
                (position, fraction) => this.showPosition(node, position, fraction));
        }
        if (kwargs.playing && !this.sequencer.running) {
            const recording = node.GET('recorder.recording');
            // After a pause the music goes on from the paused beat; a recording starts from the loop start.
            this.sequencer.start(kwargs.bpm, recording ? node.GET('transport.meter') : 0,
                                 recording ? 0 : this.resumeBeat ?? 0);
            this.resumeBeat = null;
            this.record(node, {recording, armed: node.GET('recorder.armed')});
        } else if (!kwargs.playing && this.sequencer.running) {
            this.endRecording();
            // Pause keeps the position; Stop and an MCP stop go back to the loop start.
            if (this.pausing) this.resumeBeat = this.sequencer.pause();
            else this.sequencer.stop();
            if (node.GET('recorder.recording')) node.SET('recorder.recording', false);
        } else this.sequencer.tempo(kwargs.bpm);
        this.pausing = false;
    }

    /** The Play command: it starts the transport, or pauses it while it plays. */
    playPause(node) {
        if (node.GET('transport.playing')) {
            this.pausing = true;
            node.SET('transport.playing', false);
        } else node.SET('transport.playing', true);
    }

    /** The Stop command: it stops the transport and forgets a paused position. */
    stopTransport(node) {
        this.resumeBeat = null;
        if (node.GET('transport.playing')) node.SET('transport.playing', false);
        else this.sequencer?.stop();
    }

    /** Rec on: records the armed track; when the transport is stopped it starts it, with a count-in.
     * Rec off: the open notes end and the transport keeps playing. */
    record(node, kwargs) {
        if (!kwargs.recording) {
            this.endRecording();
            return;
        }
        const trackId = kwargs.armed;
        const instrumentId = trackId && node.GET('recorder.linked');
        if (!instrumentId) {
            node.SET('recorder.recording', false);
            return;
        }
        if (!this.sequencer?.running) {
            if (!node.GET('transport.playing')) node.SET('transport.playing', true);
            return;
        }
        if (this.recording?.trackId === trackId) return;
        this.endRecording();
        this.recording = new Recording(node, this.sequencer, trackId, instrumentId);
        this.recording.follow(node.GET('instruments'));
    }

    endRecording() {
        this.recording?.closeAll();
        this.recording = null;
    }

    /** The bar and beat in the Transport block, and the playhead of the recorder lanes. */
    showPosition(node, position, fraction) {
        if (position !== undefined) node.SET('ui.position', position);
        const left = fraction === null ? 'none' : `${(fraction * 100).toFixed(2)}%`;
        for (const playhead of document.querySelectorAll('.lane-playhead')) {
            playhead.style.display = fraction === null ? 'none' : 'block';
            if (fraction !== null) playhead.style.left = left;
        }
        // The lanes follow the playhead: when it leaves the visible part, they scroll to show it.
        const lanes = document.querySelector('.recorder-lanes');
        const lane = lanes?.querySelector('.track:not(.ruler) .lane');
        if (fraction === null || !lanes || !lane) return;
        const head = lane.offsetLeft;
        const x = head + fraction * lane.offsetWidth;
        if (x < lanes.scrollLeft + head || x > lanes.scrollLeft + lanes.clientWidth - 40) {
            lanes.scrollLeft = Math.max(0, x - head - 40);
        }
    }

    /** A click on a track row selects it; a click on the selected track keeps it. */
    selectTrack(node, trackId) {
        if (node.GET('recorder.armed') !== trackId) node.SET('ui.armTrack', trackId);
    }

    /** Opens the file picker; a chosen MIDI file becomes the tracks of the recorder, through the
     * `import_midi` endpoint. The result or the error goes to `ui.importStatus`. */
    importMidi(node) {
        const input = document.createElement('input');
        input.type = 'file';
        input.accept = '.mid,.midi,audio/midi';
        input.addEventListener('change', async () => {
            const file = input.files?.[0];
            if (!file) return;
            this.importMidiBuffer(node, file.name, await file.arrayBuffer());
        });
        input.click();
    }

    /** Reads the bytes of a MIDI file and sends its parts to the `import_midi` endpoint. */
    importMidiBuffer(node, name, buffer) {
        try {
            const song = parseMidi(buffer);
            node.SET('ui.importStatus', `Reading ${name}…`);
            node.SET('ui.import', JSON.stringify({...song, file: name}));
        } catch (error) {
            node.SET('ui.importStatus', `${name}: ${error.message}`);
        }
    }

    /** Writes a text that changes only when the drawing of the recorder changes: the lanes follow it. */
    recorderSignature(node, kwargs) {
        const tracks = (kwargs.tracks?.getNodes() ?? []).map(node => {
            const track = node.value;
            const events = (track.getItem('events')?.getNodes() ?? []).map(row => {
                const event = row.value;
                return `${event.getItem('at')}/${event.getItem('length')}/${values(event.getItem('notes')).join('.')}`;
            });
            // The name is a live field: it is not in the signature, so typing does not redraw the lanes.
            return `${node.label}=${track.getItem('preset')}|${events.join(';')}`;
        });
        const signature = `${kwargs.bars}x${kwargs.meter}:${tracks.join(',')}`;
        if (node.GET('ui.recorderSignature') !== signature) node.SET('ui.recorderSignature', signature);
    }

    /** Every change of the instruments or of the Master volume: the Mixer follows it, once audio is on.
     * While the recorder records, the held notes of the armed instrument become track notes. */
    mixInstruments(_node, kwargs) {
        this.mixer?.sync(kwargs.instruments, kwargs.master, kwargs.tracks);
        this.recording?.follow(kwargs.instruments);
    }

    /** The focus follows the panels of the page: a removed panel passes it to the first one left.
     * `ids` is `room_ids`, the instrument IDs joined by commas. */
    keepFocus(node, kwargs) {
        const ids = (kwargs.ids ?? '').split(',').filter(Boolean);
        if (!ids.includes(kwargs.focus)) node.SET('focus', ids[0] ?? null);
    }

    /** A panel takes the focus: it receives the computer keys and the library selection. */
    focus(node, instrumentId) {
        if (node.GET('focus') !== instrumentId) node.SET('focus', instrumentId);
    }

    /** keydown (`down` true) and keyup on a panel. The computer keys play the screen keys from C4.
     * Z and X transpose the instrument one octave down or up. Shift held down is Hold:
     * notes played meanwhile keep sounding, and releasing Shift releases them. */
    computerKey(node, event, down, instrumentId) {
        this.unlockAudio(node);
        if (event.repeat) return;
        if (event.key === 'Shift') {
            node.SET('.hold', down);
            if (!down) this.releaseHeld(node);
            return;
        }
        if (event.target.closest('input, textarea, select, [contenteditable]')) return;
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        const key = event.key.toLowerCase();
        if (key === 'z' || key === 'x') {
            if (down) node.SET('.transpose', Math.max(-2, Math.min(2, (node.GET('.transpose') ?? 0) + (key === 'z' ? -1 : 1))));
            return;
        }
        const index = COMPUTER_KEYS.indexOf(key);
        if (index < 0) return;
        event.preventDefault();
        const midi = 60 + index;
        const path = '.held.n' + midi;
        if (!down) {
            if (!node.GET('.hold')) node.SET(path, null);
            return;
        }
        const intensity = node.GET('.velocity') ?? 100;
        this.showNote(node, midi, intensity);
        node.SET(path, node.GET('.hold') && node.GET(path) ? null : intensity);
    }

    /** Leaving Hold mode releases every held note of the instrument. */
    releaseHeld(node) {
        for (const entry of node.GET('.held')?.getNodes() ?? []) if (entry.value) node.SET(`.held.${entry.label}`, null);
    }

    /** pointerdown on the keyboard: the key plays with the intensity of the pointer position.
     * In Hold mode the click turns the note on or off. */
    keyboardPress(node, event, instrumentId) {
        this.unlockAudio(node);
        const key = event.target.closest('.key');
        if (!key) return;
        const midi = Number(key.getAttribute('data-midi'));
        const intensity = this.intensityAt(key, event);
        const path = '.held.n' + midi;
        this.showNote(node, midi, intensity);
        if (node.GET('.hold')) {
            node.SET(path, node.GET(path) ? null : intensity);
            return;
        }
        node.SET(`ui.${instrumentId}.mouseNote`, path);
        node.SET(path, intensity);
    }

    /** pointermove while the mouse holds a note. On the same key the vertical position changes the intensity;
     * entering another key releases the old note and plays the new one (glissando). */
    keyboardGlide(node, event, instrumentId) {
        const path = node.GET(`ui.${instrumentId}.mouseNote`);
        if (!path) return;
        const key = event.target.closest('.key');
        if (!key) return;
        const midi = Number(key.getAttribute('data-midi'));
        const next = '.held.n' + midi;
        const intensity = this.intensityAt(key, event);
        if (next === path) {
            if (node.GET(path) === intensity) return;
            node.SET('.intensity', intensity);
            node.SET(path, intensity);
            return;
        }
        this.showNote(node, midi, intensity);
        node.SET(path, null);
        node.SET(`ui.${instrumentId}.mouseNote`, next);
        node.SET(next, intensity);
    }

    /** pointerup or pointerleave: the note held by the mouse ends. */
    keyboardRelease(node, instrumentId) {
        const path = node.GET(`ui.${instrumentId}.mouseNote`);
        if (!path) return;
        node.SET(`ui.${instrumentId}.mouseNote`, null);
        node.SET(path, null);
    }

    /** The intensity of a key from the pointer: 1 at the top of the key, 127 at its bottom edge. */
    intensityAt(key, event) {
        const box = key.getBoundingClientRect();
        const fraction = Math.min(1, Math.max(0, (event.clientY - box.top) / box.height));
        return Math.max(1, Math.round(fraction * 127));
    }

    /** Writes the note name, MIDI number and intensity of the display; the pitch adds the Octave transpose. */
    showNote(node, midi, intensity) {
        const pitch = midi + 12 * (node.GET('.transpose') ?? 0);
        node.SET('.note', NOTE_NAMES[pitch % 12] + (Math.floor(pitch / 12) - 1));
        node.SET('.midi', pitch);
        node.SET('.intensity', intensity);
    }

    /** Writes the scopes to Data while the page sounds, at most every FRAME_MS, for the last note played.
     * Waveform: SCOPE_PERIODS periods from a rising zero crossing, so the shape stays still, scaled to the note peak.
     * Harmonics: the level of harmonics 1 to HARMONICS relative to the strongest, from the analyser spectrum.
     * Lissajous: the same window against itself a quarter period later. */
    watchScope(node) {
        const mixer = this.mixer;
        const waveform = new Float32Array(mixer.analyser.fftSize);
        const spectrum = new Float32Array(mixer.analyser.frequencyBinCount);
        const binWidth = mixer.context.sampleRate / FFT_SIZE;
        let last = 0;
        let idle = false;
        const frame = time => {
            requestAnimationFrame(frame);
            if (time - last < FRAME_MS || !mixer.scopeFrequency) return;
            last = time;
            const active = mixer.active();
            if (!active && idle) return;
            idle = !active;
            mixer.analyser.getFloatTimeDomainData(waveform);
            mixer.analyser.getFloatFrequencyData(spectrum);
            const period = mixer.context.sampleRate / mixer.scopeFrequency;
            const length = Math.min(Math.round(period * SCOPE_PERIODS), waveform.length / 2);
            const quarter = Math.round(period / 4);
            let start = waveform.length - length - quarter - 1;
            while (start > 1 && !(waveform[start - 1] < 0 && waveform[start] >= 0)) start -= 1;
            const window = waveform.subarray(start, start + length);
            const peak = window.reduce((maximum, value) => Math.max(maximum, Math.abs(value)), 0);
            mixer.scopePeak = Math.max(mixer.scopePeak, peak);
            const scale = mixer.scopePeak > 1e-4 ? mixer.scopePeak : 1;
            node.SET('scope.waveform.samples', Array.from(window, value => value / scale));
            const points = [];
            for (let index = start; index < start + length && index + quarter < waveform.length; index += 1) {
                points.push(`${(waveform[index] / scale).toFixed(3)},${(-waveform[index + quarter] / scale).toFixed(3)}`);
            }
            node.SET('scope.lissajous.points', points.join(' '));
            const levels = [];
            for (let harmonic = 1; harmonic <= HARMONICS; harmonic += 1) {
                const bin = Math.round(harmonic * mixer.scopeFrequency / binWidth);
                let level = MINIMUM_DB;
                for (let index = Math.max(0, bin - 2); index <= Math.min(spectrum.length - 1, bin + 2); index += 1) level = Math.max(level, spectrum[index]);
                levels.push(level);
            }
            const strongest = Math.max(...levels);
            const loudness = peak / scale;
            node.SET('scope.harmonics.samples', levels.map(level => strongest > MINIMUM_DB ? loudness * 10 ** ((level - strongest) / 20) : 0));
        };
        requestAnimationFrame(frame);
    }
}
