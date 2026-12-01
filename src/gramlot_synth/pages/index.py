# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The synthesizer page: Page and PageStore in Python, Logic in index_aux.js beside it.

The PageStore is the room of the page: `instruments`, `library`, `sounds` and `master`. The browser
binds them with `dataBinder`. Each instrument has one panel. Data that only the browser uses stays
outside those branches: `focus`, `palettes`, `scope`, `ui`.
"""

from urllib.parse import quote

from gramlot import endpoint, source
from gramlot_py_server.kajennspa import Page as BasePage
from gramlot_py_server.kajennspa import PageStore as BasePageStore

from gramlot_synth.room import Room

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
WHITE_WIDTH = 40
WHITE_HEIGHT = 200
BLACK_WIDTH = 24
BLACK_HEIGHT = 125
FIRST_KEY = 48
OCTAVES = 3
# The scope palettes of the Master panel: Data name and caption.
SCOPES = [("waveform", "Waveform"), ("harmonics", "Harmonics"), ("lissajous", "Lissajous")]
# The waveform choices: value, caption and the SVG path of one icon, drawn on a 24x24 grid.
WAVEFORMS = [
    ("sine", "Sine", "M2 12 C5 2 8 2 12 12 C16 22 19 22 22 12"),
    ("triangle", "Triangle", "M2 12 L7 4 L17 20 L22 12"),
    ("sawtooth", "Saw", "M2 18 L12 6 L12 18 L22 6 L22 18"),
    ("square", "Square", "M2 18 L2 6 L12 6 L12 18 L22 18 L22 6"),
]


# The commands of an instrument panel: name, caption and the SVG path of its icon, on a 24x24 grid.
PANEL_COMMANDS = [
    ("chooser", "Choose sound", "M9 18V5l12-2v13 M9 18a3 3 0 1 1-6 0a3 3 0 1 1 6 0 M21 16a3 3 0 1 1-6 0a3 3 0 1 1 6 0"),
    ("designer", "Design sound", "M4 21v-7 M4 10V3 M12 21v-9 M12 8V3 M20 21v-5 M20 12V3 M1 14h6 M9 8h6 M17 16h6"),
    ("remove", "Remove instrument", "M3 6h18 M8 6V4h8v2 M19 6l-1 14H6L5 6 M10 11v6 M14 11v6"),
]
# The icons of the Design palette toolbar and of the oscillator remove command.
OPEN_ICON = "M3 7V5h7l2 2h9v12H3z M3 10h18"
SAVE_ICON = "M5 3h11l3 3v15H5z M8 3v6h8V3 M8 21v-7h8v7"
ADD_ICON = "M12 5v14 M5 12h14"
CLOSE_ICON = "M6 6l12 12 M18 6L6 18"


def icon(path):
    """An image asset URL with one SVG path; a toolbar paints it with icon_color."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" stroke="#000" '
           'stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/></svg>')
    return "data:image/svg+xml," + quote(svg, safe="-_.!~*'()")


class PageStore(Room, BasePageStore):
    """The room of this page, with one instrument at the start. The MCP tools find it by page ID."""

    def main(self, root):
        super().main(root)
        self.add_instrument()
        self.application.register_room(self.page_id, self)

    def close(self):
        """Closing the page removes its room from the MCP tools."""
        if not self._closed:
            self.application.unregister_room(self.page_id)
        super().close()


class Page(BasePage):
    """Many synthesizers in one page. Each panel is one instrument: the focused panel takes the computer keys.

    The mouse, the computer keys and Hold mode write `held` of the instrument. Each panel opens its own
    Sound and Design palettes. The Master panel sets the output volume and opens the scope palettes,
    which show the output of every instrument.
    """

    title = "Gramlot Synth"

    def main(self, root):
        root.dataBinder("instruments", "instruments")
        root.dataBinder("library", "library")
        root.dataBinder("sounds", "sounds")
        root.dataBinder("master", "master")
        stage = root.div(class_="synth-frame stage")
        bar = stage.div(class_="room-bar")
        bar.h1("Gramlot Synth")
        bar.button("Add instrument", id="add-instrument").dataRpc("add_instrument", result_path="focus")
        bar.button("^audio.label", id="enable-audio", class_="audio-button").dataController(func="unlockAudio")
        self.master_panel(bar.div(class_="master", datapath="master"))
        stage.dataFormula("audio.label", "running ? 'Audio on' : 'Enable audio'", running="^audio.running",
                          _init=True)
        # The panels follow `room_ids`: it changes only when an instrument is added or removed.
        stage.dataFormula("room_ids", "instruments ? instruments.keys().join(',') : ''", instruments="^instruments")
        # A sound tree needs its Bag when it starts: it waits for the first snapshot of the library.
        stage.dataFormula("library_ready", "Boolean(library)", library="^library", _init=True)
        stage.div(class_="panels").remote("instrument_panels", ids="^room_ids", _cachedRemote=True)
        stage.dataController(func="mixInstruments", instruments="^instruments", master="^master")
        stage.dataController(func="keepFocus", ids="^room_ids", focus="=focus")
        stage.p("Click a panel to give it the keys · Shift: hold · Z/X: octave", class_="keys-hint")
        self.scope_palettes(root)

    # -- endpoints ----------------------------------------------------------------------------------

    @endpoint
    def add_instrument(self, **kwargs):
        """A new instrument for this page; the answer is its ID, which takes the focus."""
        return self.store.add_instrument()

    @endpoint
    def remove_instrument(self, instrument, **kwargs):
        self.store.remove_instrument(instrument)

    @endpoint
    def select_sound(self, instrument, selection, **kwargs):
        """Load the library entry at `selection` into the instrument. A category selects nothing."""
        node = self.store.data.get_node(f"library.{selection}")
        if node is not None and "sound" in node.attr:
            self.store.select_sound(instrument, node.attr["caption"])

    @endpoint
    def save_sound(self, instrument, name, **kwargs):
        self.store.save_sound(instrument, name)

    @endpoint
    def add_oscillator(self, instrument, **kwargs):
        return self.store.add_oscillator(instrument)

    @endpoint
    def remove_oscillator(self, instrument, layer, **kwargs):
        self.store.remove_oscillator(instrument, layer)

    # -- page sections ------------------------------------------------------------------------------

    def master_panel(self, master):
        """The output volume of the page and the buttons that open the scope palettes."""
        master.h2("Master")
        master.knob(value="^.volume", min=0, max=100, step=1, size=36, showValue=True, live=True,
                    aria_label="Master volume")
        for name, caption in SCOPES:
            master.button(caption, class_="palette-button").dataController(
                f"this.SET('palettes.{name}', !this.GET('palettes.{name}'))")

    def palette(self, root, title, open_path, geometry, **kwargs):
        """A nonmodal window that the user can move, resize and close, opened by `open_path`.
        `geometry` is (left, top, width, height) as CSS lengths: the place where it opens first.
        The answer is the body of the window."""
        return self.palette_frame(root, title, open_path, geometry).center.contentPane(class_="palette-body",
                                                                                      **kwargs)

    def palette_frame(self, root, title, open_path, geometry):
        """The frame of a palette, for a palette with a toolbar in its top region."""
        left, top, width, height = geometry
        window = root.floatingPane(title=title, open=f"^{open_path}", left=left, top=top, width=width,
                                   height=height, class_="palette")
        return window.frame

    def icon_bar(self, parent, label):
        """A toolbar of orange icons, with the caption of each command as its tooltip."""
        return parent.menu(presentation="bar", labelPosition="tooltip", icon_size=22, icon_color="#ff8a1f",
                           aria_label=label, class_="icon-bar")

    @source
    def instrument_panels(self, root, ids=None, **kwargs):
        """One panel for each instrument of the page."""
        for instrument_id in filter(None, (ids or "").split(",")):
            self.instrument_panel(root, instrument_id)

    def instrument_panel(self, parent, instrument_id):
        """One synthesizer at `instruments.<id>`. Values that only the browser uses go under `ui.<id>`."""
        ui = f"ui.{instrument_id}"
        pane = parent.section(class_=f"^focus:={{}} === '{instrument_id}' ? 'synth focused' : 'synth'",
                              datapath=f"instruments.{instrument_id}", tabindex=0,
                              connect_onfocusin=f"gramlot.logic.focus(this, '{instrument_id}')",
                              connect_onkeydown=f"gramlot.logic.computerKey(this, event, true, '{instrument_id}')",
                              connect_onkeyup=f"gramlot.logic.computerKey(this, event, false, '{instrument_id}')")
        header = pane.header(class_="synth-header")
        header.h2("^.name")
        self.display(header.formlet(columns=5, class_="display"), ui)
        commands = self.icon_bar(header, "Instrument commands")
        for name, caption, path in PANEL_COMMANDS:
            commands.menuline(caption=caption, icon=icon(path), action=f"this.SET('{ui}.{name}', true)")
        # The Remove icon writes `ui.<id>.remove`; the change calls the endpoint.
        header.dataRpc("remove_instrument", instrument=instrument_id, fired=f"^{ui}.remove", _if="fired")
        self.controls(pane.div(class_="panel"))
        self.keyboard(pane.div(class_="keybed"), instrument_id)
        self.sound_chooser(pane, instrument_id)
        self.sound_designer(pane, instrument_id)

    def sound_chooser(self, pane, instrument_id):
        """The sound library of one instrument: a selection loads the sound into it."""
        ui = f"ui.{instrument_id}"
        pane.dataFormula(f"{ui}.chooserTitle", "'Sound · ' + name", name="^.name", _init=True)
        body = self.palette(pane, f"^{ui}.chooserTitle", f"{ui}.chooser", ("40px", "90px", "280px", "420px"))
        # The tree reads `searchText` as text from its start.
        body.dataSetter(f"{ui}.search", "")
        body.textbox(value=f"^{ui}.search", placeholder="Search", width="100%", live=True)
        body.div().remote("sound_tree", instrument=instrument_id, ready="^library_ready", _if="ready",
                          _cachedRemote=True)
        body.dataRpc("select_sound", instrument=instrument_id, selection=f"^{ui}.selection", _if="selection")

    @source
    def sound_tree(self, root, instrument=None, **kwargs):
        ui = f"ui.{instrument}"
        root.tree(storepath="library", selectedPath=f"^{ui}.selection", labelAttribute="caption",
                  hideValues=True, searchText=f"^{ui}.search", selectedLabelClass="chosen-sound")

    def sound_designer(self, pane, instrument_id):
        """The Design palette: a toolbar with Open, Name, Save and Add oscillator, then the oscillators.
        A command icon writes a value under `ui.<id>`; a dataRpc calls the endpoint on that change."""
        ui = f"ui.{instrument_id}"
        pane.dataFormula(f"{ui}.designerTitle", "'Design · ' + name", name="^.name", _init=True)
        pane.dataFormula(f"{ui}.presetName", "preset", preset="^.preset", _init=True)
        frame = self.palette_frame(pane, f"^{ui}.designerTitle", f"{ui}.designer", ("340px", "90px", "360px", "560px"))
        bar = self.icon_bar(frame.top, "Sound commands")
        bar.menuline(caption="Open sound", icon=icon(OPEN_ICON), action=f"this.SET('{ui}.chooser', true)")
        bar.menuline(group=True).textbox(value=f"^{ui}.presetName", placeholder="Name", aria_label="Sound name",
                                         width="10rem")
        bar.menuline(caption="Save sound", icon=icon(SAVE_ICON), action=f"this.SET('{ui}.save', Date.now())")
        bar.spacer(flex=1)
        bar.menuline(caption="Add oscillator", icon=icon(ADD_ICON), action=f"this.SET('{ui}.addOscillator', Date.now())")
        pane.dataRpc("save_sound", instrument=instrument_id, name=f"={ui}.presetName", fired=f"^{ui}.save",
                     _if="fired")
        pane.dataRpc("add_oscillator", instrument=instrument_id, fired=f"^{ui}.addOscillator", _if="fired")
        pane.dataRpc("remove_oscillator", instrument=instrument_id, layer=f"^{ui}.removeOscillator", _if="layer",
                     _onResult=f"this.SET('{ui}.removeOscillator', null)")
        # The list of oscillators follows `layerIds`: it changes only when an oscillator is added or removed.
        pane.dataFormula(f"{ui}.layerIds", "layers ? layers.keys().join(',') : ''", layers="^.synth.layers")
        frame.center.contentPane(class_="palette-body").remote(
            "oscillators", instrument=instrument_id, ids=f"^{ui}.layerIds", _if="ids", _cachedRemote=True)

    @source
    def oscillators(self, root, instrument=None, ids=None, **kwargs):
        """One section for each oscillator of the instrument. The last one has no remove icon."""
        labels = ids.split(",")
        for label in labels:
            self.layer(root.section(class_="layer", datapath=f"instruments.{instrument}.synth.layers.{label}"),
                       instrument, label, removable=len(labels) > 1)

    def display(self, readouts, ui):
        """The current sound, the last note, its MIDI number, its intensity and the Hold state (Shift)."""
        readouts.div("^.preset", lbl="Sound", class_="readout")
        readouts.div("^.note", lbl="Note", class_="readout")
        readouts.div("^.midi", lbl="MIDI", class_="readout")
        readouts.div("^.intensity", lbl="Intensity", class_="readout")
        readouts.dataFormula(f"{ui}.holdText", "hold ? 'ON' : '–'", hold="^.hold", _init=True)
        readouts.div(f"^{ui}.holdText", lbl="Hold", class_="readout")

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

    def layer(self, section, instrument_id, label, removable):
        """One oscillator: on/off, remove, waveform, octave, detune and level."""
        head = section.div(class_="layer-head")
        head.h3(f"Oscillator {label[3:]}")
        head.checkbox(value="^.on", mode="switch", aria_label=f"Oscillator {label[3:]} on")
        if removable:
            self.icon_bar(head, "Oscillator commands").menuline(
                caption="Remove oscillator", icon=icon(CLOSE_ICON),
                action=f"this.SET('ui.{instrument_id}.removeOscillator', '{label}')")
        waves = section.menu(presentation="bar", labelPosition="tooltip", icon_size=28, icon_color="#ff8a1f",
                             aria_label="Waveform", class_="waveforms", width="100%")
        for index, (value, caption, path) in enumerate(WAVEFORMS):
            if index:
                waves.spacer(flex=1)
            waves.menuline(caption=caption, icon=icon(path), checked=f"^.waveform:={{}} === '{value}'",
                           action=f"this.SET('.waveform', '{value}')")
        knobs = section.formlet(columns=3, class_="knobs")
        self.knob(knobs, ".octave", "Octave", -2, 2, 1)
        self.knob(knobs, ".detune", "Detune ¢", -50, 50, 1)
        self.knob(knobs, ".level", "Level", 0, 100, 1)

    def scope_palettes(self, root):
        """The waveform, harmonics and Lissajous figure of the page output, for the last note played."""
        self.signal_chart(self.palette(root, "Waveform", "palettes.waveform",
                                       ("calc(100vw - 490px)", "70px", "460px", "240px"),
                                       datapath="scope.waveform"), "milliseconds", "amplitude", -1, 1, "line")
        self.signal_chart(self.palette(root, "Harmonics", "palettes.harmonics",
                                       ("calc(100vw - 490px)", "330px", "460px", "240px"),
                                       datapath="scope.harmonics"), "harmonic", "level", 0, 1, "bar")
        self.lissajous(self.palette(root, "Lissajous", "palettes.lissajous",
                                    ("calc(100vw - 770px)", "70px", "260px", "280px"),
                                    datapath="scope.lissajous"))

    def lissajous(self, pane):
        """The output against itself a quarter period later. The Logic writes `.points`."""
        plot = pane.svg(viewBox="-1.1 -1.1 2.2 2.2", class_="lissajous-plot", role="img", aria_label="Lissajous figure")
        plot.line(x1=-1, y1=0, x2=1, y2=0, class_="lissajous-axis")
        plot.line(x1=0, y1=-1, x2=0, y2=1, class_="lissajous-axis")
        plot.polyline(points="^.points", class_="lissajous-trace")

    def signal_chart(self, pane, coordinate, measure, minimum, maximum, chart_type):
        """A chart of `.samples`: a line for the waveform, bars for the harmonics."""
        bar = chart_type == "bar"
        pane.chartView(storepath=".samples", rowMode="samples", engine="echarts" if bar else "uplot",
                       chartType=chart_type, captionField=coordinate, valueFields=measure,
                       sampleStart=1 if bar else 0, sampleStep=1 if bar else "^.step", sampleMin=minimum,
                       sampleMax=maximum, seriesOptions="^.options", legend=False, axes=False, height="100%")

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
