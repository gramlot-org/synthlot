# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The synthesizer room: Page and PageStore in Python, Logic in index_aux.js beside it.

The page binds three branches of the room store: `instruments`, `library` and `sounds`.
It shows one panel for each instrument it owns. The browser plays every instrument of the room.
Data that only this window uses stays outside the bound branches: `focus`, `mix`, `scope`, `ui`.
"""

from urllib.parse import quote

from genro_bag import Bag
from gramlot import endpoint, source
from gramlot_py_server.kajennspa import Page as BasePage
from gramlot_py_server.kajennspa import PageStore as BasePageStore

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
WHITE_WIDTH = 40
WHITE_HEIGHT = 200
BLACK_WIDTH = 24
BLACK_HEIGHT = 125
FIRST_KEY = 48
OCTAVES = 3
LAYERS = ["osc1", "osc2", "osc3"]
# The waveform choices: value, caption and the SVG path of one icon, drawn on a 24x24 grid.
WAVEFORMS = [
    ("sine", "Sine", "M2 12 C5 2 8 2 12 12 C16 22 19 22 22 12"),
    ("triangle", "Triangle", "M2 12 L7 4 L17 20 L22 12"),
    ("sawtooth", "Saw", "M2 18 L12 6 L12 18 L22 6 L22 18"),
    ("square", "Square", "M2 18 L2 6 L12 6 L12 18 L22 18 L22 6"),
]


def wave_icon(path):
    """An image asset URL with one waveform path; the toolbar paints it with icon_color."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" stroke="#000" '
           'stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/></svg>')
    return "data:image/svg+xml," + quote(svg, safe="-_.!~*'()")


def always():
    """Every page of the server may join the room: there is no login in this version."""
    return True


class PageStore(BasePageStore):
    """Binds the room branches and keeps `panels`: the instruments this page owns."""

    def main(self, root):
        self.room = self.application.room()
        self.bind_path("instruments", self.room, "instruments", writable=True, authorize=always)
        self.bind_path("library", self.room, "library", authorize=always)
        self.bind_path("sounds", self.room, "sounds", authorize=always)
        self.data.set_item("panels", Bag())
        self.add_panel()

    def add_panel(self):
        """A new instrument of the room, owned by this page, with its panel."""
        instrument_id = self.room.add_instrument(self.page_id)
        self.data.set_item(f"panels.{instrument_id}", True)
        return instrument_id

    def remove_panel(self, instrument_id):
        """Remove one instrument of this page and its panel."""
        if self.data.get_node(f"panels.{instrument_id}") is None:
            raise ValueError(f"Instrument {instrument_id!r} does not belong to this page")
        self.data.pop_node(f"panels.{instrument_id}")
        self.room.remove_instrument(instrument_id)

    def close(self):
        """Closing the page removes its instruments from the room."""
        room = getattr(self, "room", None)
        if room is not None and not self._closed:
            room.remove_instruments(self.page_id)
        super().close()


class Page(BasePage):
    """A room of synthesizers. Each panel is one instrument: the focused panel takes the computer keys.

    The mouse, the computer keys and Hold mode write `held` of the instrument. The library selection
    and the Sound drawer change the focused instrument. The Scope drawer shows the output of the room.
    """

    title = "Gramlot Synth"

    def main(self, root):
        root.dataBinder("instruments", "instruments")
        root.dataBinder("library", "library")
        root.dataBinder("sounds", "sounds")
        root.dataBinder("panels", "panels")
        border = root.borderContainer(height="100vh", design="sidebar", class_="synth-frame")
        self.sounds_drawer(border.contentPane(region="left", width=220, splitter=True, minSize=160, maxSize=360,
                                              drawer=True, drawer_label="Sounds", class_="sounds-drawer"))
        border.contentPane(region="right", width=340, splitter=True, minSize=280, maxSize=520,
                           drawer="close", drawer_label="Sound", class_="sound-drawer").remote(
            "sound_design", instrument="^focus", _if="instrument")
        self.scope_drawer(border.contentPane(region="bottom", height=250, splitter=True, minSize=180, maxSize=480,
                                             drawer="close", drawer_label="Scope", class_="scope-drawer",
                                             datapath="scope"))
        stage = border.contentPane(region="center", class_="stage")
        bar = stage.div(class_="room-bar")
        bar.h1("Gramlot Synth")
        bar.button("Add instrument", id="add-instrument").dataRpc("add_instrument", result_path="focus")
        bar.button("^audio.label", id="enable-audio", class_="audio-button").dataController(func="unlockAudio")
        stage.dataFormula("audio.label", "running ? 'Audio on' : 'Enable audio'", running="^audio.running",
                          _init=True)
        # The mixer lists every instrument of the room; `room_ids` changes only when one joins or leaves.
        stage.dataFormula("room_ids", "instruments ? instruments.keys().join(',') : ''", instruments="^instruments")
        stage.div(class_="mixer").remote("mixer", ids="^room_ids", _cachedRemote=True)
        stage.div(class_="panels").remote("instrument_panels", panels="^panels", _if="panels")
        stage.dataController(func="mixInstruments", instruments="^instruments", mix="^mix")
        stage.dataController(func="keepFocus", panels="^panels", focus="=focus")
        stage.dataRpc("select_sound", instrument="=focus", selection="^library_selection",
                      _if="instrument && selection")
        stage.p("Click a panel to give it the keys · Shift: hold · Z/X: octave", class_="keys-hint")

    # -- endpoints ----------------------------------------------------------------------------------

    @endpoint
    def add_instrument(self, **kwargs):
        """A new instrument for this page; the answer is its ID, which takes the focus."""
        return self.store.add_panel()

    @endpoint
    def remove_instrument(self, instrument, **kwargs):
        self.store.remove_panel(instrument)

    @endpoint
    def select_sound(self, instrument, selection, **kwargs):
        """Load the library entry at `selection` into the focused instrument. A category selects nothing."""
        node = self.store.room.data.get_node(f"library.{selection}")
        if node is not None and "sound" in node.attr:
            self.store.room.select_sound(instrument, node.attr["caption"])

    @endpoint
    def save_sound(self, instrument, name, **kwargs):
        self.store.room.save_sound(instrument, name)

    # -- page sections ------------------------------------------------------------------------------

    def sounds_drawer(self, drawer):
        """The sound library of the room: a selection loads the sound into the focused instrument."""
        drawer.h2("Sounds", class_="drawer-title")
        drawer.textbox(value="^sound_search", placeholder="Search", id="sound-search", width="100%", live=True)
        # The tree needs its Bag when it starts: it waits for the first snapshot of the room library.
        drawer.dataFormula("library_ready", "Boolean(library)", library="^library", _init=True)
        drawer.div().remote("sound_tree", ready="^library_ready", _if="ready", _cachedRemote=True)

    @source
    def sound_tree(self, root, **kwargs):
        root.tree(storepath="library", selectedPath="^library_selection", labelAttribute="caption",
                  hideValues=True, searchText="^sound_search", selectedLabelClass="chosen-sound",
                  id="sound-library")

    @source
    def mixer(self, root, ids=None, **kwargs):
        """One strip for each instrument of the room: its name, a mute switch and the volume in this window."""
        for instrument_id in filter(None, (ids or "").split(",")):
            strip = root.div(class_="strip", datapath=f"mix.{instrument_id}")
            strip.span(f"^instruments.{instrument_id}.name", class_="strip-name")
            strip.span(f"^instruments.{instrument_id}.preset", class_="strip-sound")
            strip.checkbox(value="^.mute", mode="switch", aria_label="Mute")
            strip.knob(value="^.volume", default=100, min=0, max=100, step=1, size=28, live=True,
                       aria_label="Volume in this window")

    @source
    def instrument_panels(self, root, panels=None, **kwargs):
        """One panel for each instrument of this page."""
        for instrument_id in panels.keys():
            self.instrument_panel(root, instrument_id)

    def instrument_panel(self, parent, instrument_id):
        """One synthesizer, bound to `instruments.<id>` of the room. Window-only values go under `ui.<id>`."""
        ui = f"ui.{instrument_id}"
        pane = parent.section(class_=f"^focus:={{}} === '{instrument_id}' ? 'synth focused' : 'synth'",
                              datapath=f"instruments.{instrument_id}", tabindex=0,
                              connect_onfocusin=f"gramlot.logic.focus(this, '{instrument_id}')",
                              connect_onkeydown=f"gramlot.logic.computerKey(this, event, true, '{instrument_id}')",
                              connect_onkeyup=f"gramlot.logic.computerKey(this, event, false, '{instrument_id}')")
        header = pane.header(class_="synth-header")
        header.h2("^.name")
        self.display(header.formlet(columns=5, class_="display"), ui)
        header.button("Remove", class_="remove-button").dataRpc("remove_instrument", instrument=instrument_id)
        self.controls(pane.div(class_="panel"))
        self.keyboard(pane.div(class_="keybed"), instrument_id)

    def display(self, readouts, ui):
        """The current sound, the last note, its MIDI number, its intensity and the Hold state (Shift)."""
        readouts.div("^.preset", lbl="Sound")
        readouts.div("^.note", lbl="Note")
        readouts.div("^.midi", lbl="MIDI")
        readouts.div("^.intensity", lbl="Intensity")
        readouts.dataFormula(f"{ui}.holdText", "hold ? 'ON' : '–'", hold="^.hold", _init=True)
        readouts.div(f"^{ui}.holdText", lbl="Hold")

    def controls(self, panel):
        """Keys, envelope, filter, vibrato and output. No knob has a default: the room writes every value."""
        keys = self.module(panel, "Keys")
        self.knob(keys, ".velocity", "Key velocity", 1, 127, 1)
        self.knob(keys, ".transpose", "Octave", -2, 2, 1)
        synth = panel.div(datapath=".synth", class_="modules")
        envelope = self.module(synth, "Envelope")
        self.knob(envelope, ".attack", "Attack ms", 0, 2000, 10)
        self.knob(envelope, ".release", "Release ms", 0, 3000, 10)
        filter_ = self.module(synth, "Filter")
        self.knob(filter_, ".cutoff", "Cutoff Hz", 100, 12000, 50)
        self.knob(filter_, ".resonance", "Resonance", 0.1, 20, 0.1)
        vibrato = self.module(synth, "Vibrato")
        self.knob(vibrato, ".vibratoRate", "Rate Hz", 0.5, 12, 0.5)
        self.knob(vibrato, ".vibratoDepth", "Depth ¢", 0, 100, 1)
        output = self.module(synth, "Output")
        self.knob(output, ".volume", "Volume", 0, 100, 1)
        self.knob(output, ".balance", "Balance", -100, 100, 1)

    def knob(self, knobs, path, label, minimum, maximum, step):
        knobs.knob(value=f"^{path}", min=minimum, max=maximum, step=step, lbl=label, lbl_position="BC",
                   showValue=True, live=True)

    def module(self, parent, title):
        """A titled panel section with a formlet of knobs."""
        section = parent.section(class_="module")
        section.h2(title)
        return section.formlet(columns=1, class_="knobs")

    @source
    def sound_design(self, root, instrument=None, **kwargs):
        """The oscillator layers of the focused instrument and the command that saves its sound."""
        pane = root.div(datapath=f"instruments.{instrument}")
        pane.h2("^.name", class_="drawer-title")
        for index, layer in enumerate(LAYERS):
            self.layer(pane.section(class_="layer", datapath=f".synth.layers.{layer}"), index + 1)
        save = pane.section(class_="layer")
        save.h3("Save sound")
        form = save.formlet(columns=1)
        form.textbox(value=f"^ui.{instrument}.presetName", lbl="Name", id="preset-name", width="100%")
        save.button("Save", id="save-preset").dataRpc("save_sound", instrument=instrument,
                                                      name=f"=ui.{instrument}.presetName")

    def layer(self, section, number):
        """One oscillator: on/off, waveform, octave, detune and level."""
        head = section.div(class_="layer-head")
        head.h3(f"Oscillator {number}")
        head.checkbox(value="^.on", mode="switch", aria_label=f"Oscillator {number} on")
        waves = section.menu(presentation="bar", labelPosition="tooltip", icon_size=28, icon_color="#ff8a1f",
                             aria_label="Waveform", class_="waveforms", width="100%")
        for index, (value, caption, path) in enumerate(WAVEFORMS):
            if index:
                waves.spacer(flex=1)
            waves.menuline(caption=caption, icon=wave_icon(path), checked=f"^.waveform:={{}} === '{value}'",
                           action=f"this.SET('.waveform', '{value}')")
        knobs = section.formlet(columns=3, class_="knobs")
        self.knob(knobs, ".octave", "Octave", -2, 2, 1)
        self.knob(knobs, ".detune", "Detune ¢", -50, 50, 1)
        self.knob(knobs, ".level", "Level", 0, 100, 1)

    def scope_drawer(self, drawer):
        """The waveform, harmonics and Lissajous figure of the room output, for the last note played."""
        scopes = drawer.div(class_="scopes")
        self.signal_chart(scopes.section(class_="scope", datapath=".waveform"), "Waveform", "milliseconds",
                          "amplitude", -1, 1, "line")
        self.signal_chart(scopes.section(class_="scope", datapath=".harmonics"), "Harmonics", "harmonic",
                          "level", 0, 1, "bar")
        self.lissajous(scopes.section(class_="scope", datapath=".lissajous"))

    def lissajous(self, pane):
        """The output against itself a quarter period later. The Logic writes `.points`."""
        pane.h2("Lissajous")
        plot = pane.svg(viewBox="-1.1 -1.1 2.2 2.2", class_="lissajous-plot", role="img", aria_label="Lissajous figure")
        plot.line(x1=-1, y1=0, x2=1, y2=0, class_="lissajous-axis")
        plot.line(x1=0, y1=-1, x2=0, y2=1, class_="lissajous-axis")
        plot.polyline(points="^.points", class_="lissajous-trace")

    def signal_chart(self, pane, title, coordinate, measure, minimum, maximum, chart_type):
        """A chart of `.samples`: a line for the waveform, bars for the harmonics."""
        pane.h2(title)
        bar = chart_type == "bar"
        pane.chartView(storepath=".samples", rowMode="samples", engine="echarts" if bar else "uplot",
                       chartType=chart_type, captionField=coordinate, valueFields=measure,
                       sampleStart=1 if bar else 0, sampleStep=1 if bar else "^.step", sampleMin=minimum,
                       sampleMax=maximum, seriesOptions="^.options", legend=False, axes=False, height="160px")

    def keyboard(self, pane, instrument_id):
        """Three octaves plus a final C from FIRST_KEY. The sounding pitch adds the Octave transpose."""
        ui = f"ui.{instrument_id}"
        white_count = OCTAVES * 7 + 1
        drawing = pane.svg(viewBox=f"0 0 {white_count * WHITE_WIDTH} {WHITE_HEIGHT}",
                           class_="keyboard", role="img", aria_label="Keyboard",
                           connect_onpointerdown=f"gramlot.logic.keyboardPress(this, event, '{instrument_id}')",
                           connect_onpointermove=f"gramlot.logic.keyboardGlide(this, event, '{instrument_id}')",
                           connect_onpointerup=f"gramlot.logic.keyboardRelease(this, '{instrument_id}')",
                           connect_onpointerleave=f"gramlot.logic.keyboardRelease(this, '{instrument_id}')")
        defs = drawing.defs()
        white = defs.linearGradient(id=f"white-key-{instrument_id}", x1=0, y1=0, x2=0, y2=1)
        white.stop(offset="0%", stop_color="#f4f4f0")
        white.stop(offset="88%", stop_color="#ffffff")
        white.stop(offset="100%", stop_color="#d8d8d2")
        black = defs.linearGradient(id=f"black-key-{instrument_id}", x1=0, y1=0, x2=0, y2=1)
        black.stop(offset="0%", stop_color="#1a1a1a")
        black.stop(offset="85%", stop_color="#3a3a3a")
        black.stop(offset="100%", stop_color="#111111")
        whites = drawing.g(class_="whites")
        blacks = drawing.g(class_="blacks")
        x = 0
        for midi in range(FIRST_KEY, FIRST_KEY + OCTAVES * 12 + 1):
            name = NOTE_NAMES[midi % 12] + str(midi // 12 - 1)
            if "#" in name:
                blacks.rect(class_=f"^.held.n{midi}:={{}} ? 'key black on' : 'key black'",
                            fill=f"url(#black-key-{instrument_id})", data_midi=midi, x=x - BLACK_WIDTH // 2,
                            y=-4, width=BLACK_WIDTH, height=BLACK_HEIGHT, rx=3)
            else:
                whites.rect(class_=f"^.held.n{midi}:={{}} ? 'key white on' : 'key white'",
                            fill=f"url(#white-key-{instrument_id})", data_midi=midi, x=x + 1, y=-4,
                            width=WHITE_WIDTH - 2, height=WHITE_HEIGHT, rx=5)
                if name.startswith("C"):
                    octave = midi // 12 - 1
                    pane.dataFormula(f"{ui}.labels.c{octave}", f"'C' + ({octave} + (transpose ?? 0))",
                                     transpose="^.transpose", _init=True)
                    whites.text(f"^{ui}.labels.c{octave}", class_="key-label", x=x + WHITE_WIDTH // 2,
                                y=WHITE_HEIGHT - 14, text_anchor="middle")
                x += WHITE_WIDTH
