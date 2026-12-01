/** The Logic of the synthesizer page: Web Audio for every instrument, the keys and the scopes.
 * Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0 */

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

/** The values of a Bag of values, or the items of an array: the notes of a pattern event. */
function values(list) {
    return Array.isArray(list) ? list : (list?.getNodes() ?? []).map(node => node.value);
}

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

    /** One note of a pattern: it starts at `when` and is released after `seconds`, on the Web Audio clock. */
    playScheduled(instrument, midi, intensity, when, seconds) {
        const synth = instrument.getItem('synth');
        const voice = this.startVoice(when, midi, intensity, synth);
        const release = synth.getItem('release') / 1000;
        voice.start = when;
        // The release starts from the level of the note: at scheduling time the gain is still 0.
        const end = when + Math.max(seconds, 0.01);
        const level = intensity / 127 * 0.5;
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
        const release = synth.getItem('release') / 1000;
        const wanted = new Map();
        for (const entry of instrument.getItem('held')?.getNodes() ?? []) if (entry.value) wanted.set(Number(entry.label.slice(1)), entry.value);
        for (const [midi, voice] of this.voices) {
            if (wanted.has(midi)) continue;
            this.voices.delete(midi);
            this.releaseVoice(voice, now, release);
        }
        for (const [midi, intensity] of wanted) {
            const voice = this.voices.get(midi);
            if (!voice) this.voices.set(midi, this.startVoice(now, midi + 12 * (instrument.getItem('transpose') ?? 0), intensity, synth));
            else if (voice.intensity !== intensity) this.changeIntensity(voice, now, intensity);
        }
        this.activeUntil = this.voices.size ? Infinity : now + release + 0.2;
    }

    /** One note: the active layers mixed into one envelope that rises to the intensity. */
    startVoice(now, midi, intensity, synth) {
        const context = this.mixer.context;
        const frequency = 440 * 2 ** ((midi - 69) / 12);
        this.mixer.noteStarted(frequency);
        const envelope = context.createGain();
        envelope.gain.setValueAtTime(0, now);
        envelope.gain.linearRampToValueAtTime(intensity / 127 * 0.5, now + Math.max(0.005, synth.getItem('attack') / 1000));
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
        return {oscillators, envelope, intensity};
    }

    /** Moves a sounding voice to a new intensity in about 15 ms, so fast changes stay free of clicks. */
    changeIntensity(voice, now, intensity) {
        const gain = voice.envelope.gain;
        voice.intensity = intensity;
        gain.cancelScheduledValues(now);
        gain.setValueAtTime(gain.value, now);
        gain.setTargetAtTime(intensity / 127 * 0.5, now, 0.015);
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
        this.scopeFrequency = 0;
        this.scopePeak = 0;
    }

    /** Creates, updates and removes the Instrument objects to match `instruments`; applies the Master volume. */
    sync(instruments, master) {
        this.bus.gain.value = (master?.getItem('volume') ?? 80) / 100;
        const present = new Set();
        for (const node of instruments?.getNodes() ?? []) {
            present.add(node.label);
            let instrument = this.instruments.get(node.label);
            if (!instrument) {
                instrument = new Instrument(this);
                this.instruments.set(node.label, instrument);
            }
            instrument.apply(node.value);
        }
        for (const [label, instrument] of this.instruments) {
            if (present.has(label)) continue;
            this.instruments.delete(label);
            instrument.dispose();
        }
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

/** Plays the patterns of every instrument while the transport plays. A beat is a quarter note.
 * The beat grid is anchored to the Web Audio clock: `anchorBeat` falls at `anchorTime`. A tempo change
 * moves the anchor to the current beat, so the music goes on from where it is. */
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

    /** Starts from beat 0 a little after now, so the first notes are not late. */
    start(bpm) {
        this.bpm = bpm;
        this.anchorTime = this.mixer.context.currentTime + 0.1;
        this.anchorBeat = 0;
        this.scheduledUntil = 0;
        this.shownBeat = -1;
        this.timer = setInterval(() => this.tick(), TICK_MS);
        this.tick();
    }

    stop() {
        clearInterval(this.timer);
        this.timer = null;
        for (const instrument of this.mixer.instruments.values()) instrument.cancelScheduled();
        this.show(null);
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

    /** Schedules every event that starts between the last scheduled beat and now + LOOKAHEAD. */
    tick() {
        const now = this.mixer.context.currentTime;
        const from = this.scheduledUntil;
        const until = this.beatAt(now + LOOKAHEAD);
        if (until <= from) return;
        const {instruments, meter} = this.read();
        for (const node of instruments?.getNodes() ?? []) {
            const pattern = node.value.getItem('pattern');
            const instrument = this.mixer.instruments.get(node.label);
            if (!instrument || !pattern?.getItem('enabled')) continue;
            const loop = pattern.getItem('bars') * meter;
            for (const row of pattern.getItem('events')?.getNodes() ?? []) {
                const event = row.value;
                const at = event.getItem('at');
                for (let turn = Math.floor((from - at) / loop); turn * loop + at < until; turn += 1) {
                    const beat = turn * loop + at;
                    if (beat < from) continue;
                    const when = this.timeAt(beat);
                    const seconds = event.getItem('length') * 60 / this.bpm;
                    for (const midi of values(event.getItem('notes'))) {
                        instrument.playScheduled(node.value, midi, event.getItem('velocity'), when, seconds);
                        this.light(node.label, node.value, midi, when - now, seconds);
                    }
                }
            }
        }
        this.scheduledUntil = until;
        const beat = Math.floor(this.beatAt(now));
        if (beat >= 0 && beat !== this.shownBeat) {
            this.shownBeat = beat;
            this.show(`${Math.floor(beat / meter) + 1}.${beat % meter + 1}`);
        }
    }

    /** Lights the screen key of a pattern note while it sounds. The light is only on screen, not in Data. */
    light(instrumentId, instrument, midi, delay, seconds) {
        const key = midi - 12 * (instrument.getItem('transpose') ?? 0);
        const rect = document.querySelector(`[data-instrument="${instrumentId}"] .key[data-midi="${key}"]`);
        if (!rect) return;
        setTimeout(() => rect.classList.add('playing'), Math.max(0, delay * 1000));
        setTimeout(() => rect.classList.remove('playing'), Math.max(0, (delay + seconds) * 1000));
    }
}

export class Logic {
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
        this.mixer.sync(node.GET('instruments'), node.GET('master'));
        if (!this.sequencer?.running && node.GET('transport.playing')) {
            this.transport(node, {playing: true, bpm: node.GET('transport.bpm')});
        }
        return this.mixer;
    }

    /** The transport: Play starts the patterns from beat 0, Stop ends them; a tempo change applies at once.
     * Without audio the transport waits: the first click on the page starts audio and the patterns. */
    transport(node, kwargs) {
        if (!this.mixer) return;
        if (!this.sequencer) {
            this.sequencer = new Sequencer(this.mixer,
                () => ({instruments: node.GET('instruments'), meter: node.GET('transport.meter')}),
                position => node.SET('ui.position', position));
        }
        if (kwargs.playing && !this.sequencer.running) this.sequencer.start(kwargs.bpm);
        else if (!kwargs.playing && this.sequencer.running) this.sequencer.stop();
        else this.sequencer.tempo(kwargs.bpm);
    }

    /** Writes a text that changes only when the events or the bars of a pattern change:
     * the piano roll follows it, and the Pattern switch does not draw the roll again. */
    patternSignature(node, kwargs) {
        const pattern = kwargs.pattern;
        const events = (pattern?.getItem('events')?.getNodes() ?? []).map(row => {
            const event = row.value;
            return `${event.getItem('at')}/${event.getItem('length')}/${values(event.getItem('notes')).join('.')}`;
        });
        const signature = `${pattern?.getItem('bars')}:${events.join(';')}`;
        if (node.GET(kwargs.target) !== signature) node.SET(kwargs.target, signature);
    }

    /** Every change of the instruments or of the Master volume: the Mixer follows it, once audio is on. */
    mixInstruments(_node, kwargs) {
        this.mixer?.sync(kwargs.instruments, kwargs.master);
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
